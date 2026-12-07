# Sauvegarde, restauration et bascule PostgreSQL

## Exploitation depuis la phase 2.3

Depuis la racine en PowerShell, `docker-compose.yml` cible
`stockpilot-ai-pgvector`. Les volumes PostgreSQL et médias sont
`stockpilot-ai-pgvector_postgres_data` et
`stockpilot-ai-pgvector_product_images`. Le projet historique
`stockpilot-ai` et ses volumes `stockpilot-ai_postgres_data` et
`stockpilot-ai_product_images` sont conservés à l’arrêt. Les projets
`stockpilot-qual-…` servent exclusivement aux restaurations isolées.
[Rapport de bascule](PHASE_2_3_REPORT.md)

```powershell
docker compose config --quiet
docker compose up -d
docker compose ps
docker compose exec backend alembic current --check-heads
docker compose exec backend python -m app.cli reconcile-stock
py -3.11 scripts/qualify_postgres.py backup --source pgvector
$Backup = 'data/backups/phase21-REMPLACER'
py -3.11 scripts/qualify_postgres.py check-source $Backup
```

`check-source` compare l’état courant au snapshot. En présence d’activité
métier entre les deux commandes, la comparaison peut constater une évolution
légitime. Pour une capture de reprise, geler les écritures et vérifier
l’absence de clients SQL concurrents. Si le frontend et le backend sont
arrêtés, les commandes acceptent aussi `--backend-stopped` et lisent le
volume média via un conteneur éphémère sans réseau, en lecture seule.
Conserver les secrets dans leur emplacement privé et le dossier de sauvegarde
sur un support accessible aux seuls opérateurs autorisés.

Une sauvegarde pgvector se restaure sur un nouveau projet à image épinglée.
Elle inclut déjà la tête Alembic et l’extension. Exemple avec un port libre
dévolu à la restauration uniquement.

```powershell
$VectorImage = 'pgvector/pgvector@sha256:b513c48566e4777cd3370451400000c78eda6a08131d68f4c31d4a76f27bd8fd'
py -3.11 scripts/qualify_postgres.py restore $Backup --target vector --port 55446 --vector-image $VectorImage
```

Pour une nouvelle version de l’application, construire les images, disposer
d’une sauvegarde vérifiée, appliquer `docker compose run --rm --no-deps
backend alembic upgrade head` dans la fenêtre prévue, puis lancer
`docker compose up -d --wait`. Le backend contrôle le graphe unique
`backend/alembic/versions/` au démarrage. L’arrêt ordinaire est
`docker compose stop`.

**Retour arrière.** Avant toute écriture sur la cible, les conteneurs
historiques arrêtés peuvent être relancés via leurs identifiants conservés,
après arrêt de la cible et libération des ports. Une fois la cible ouverte
aux écritures, geler les services et les accès SQL, conserver les deux
ensembles de volumes et sauvegarder l’état pgvector. Identifier les
opérations à préserver depuis le point de bascule, puis valider sur une copie
la reprise ou le rejeu avant de rouvrir un service. La reprise en cours
ne retourne jamais directement sur l’ancien cluster.

Les sections ci-dessous conservent la procédure des qualifications Alpine
et Debian. Les sauvegardes historiques nécessitent `--source alpine` et
une pile source Alpine effectivement démarrée. La [phase 2.2](PHASE_2_2_REPORT.md)
documente la répétition isolée.

## 1. Sauvegarder et vérifier sur Alpine

1. Identifier l’image effectivement démarrée, la version du serveur, la
   révision Alembic, les extensions et les volumes. Éviter les imports,
   changements de catalogue et modifications d’images pendant la capture.
   Avec un backend arrêté, sélectionner `--backend-stopped`.
2. Capturer la base et les médias avec les commandes ci-dessous. Le dump
   logique et l’inventaire des tables partagent un snapshot PostgreSQL
   en lecture seule. Les médias sont relus pour comparer leurs SHA-256
   avant et après le snapshot. Toute différence ou tout fichier
   référencé absent invalide l’exercice. Pour une bascule, imposer un
   gel effectif de toutes les écritures pendant la capture finale.
3. Copier les commandes avec le chemin privé annoncé par `backup`.
   La commande crée les ACL avant d’écrire les fichiers. Garder le
   répertoire sur le poste autorisé. Pour une copie hors machine,
   employer un support chiffré avec rétention et accès convenus. La
   sauvegarde logique couvre la base applicative et les médias. Recenser
   séparément les rôles globaux, les grants, tablespaces, paramètres et
   secrets de déploiement requis pour reconstruire le service.

```powershell
docker compose config --quiet
docker compose ps
docker compose exec -T backend alembic current
py -3.11 scripts/qualify_postgres.py backup --source alpine
$Backup = 'data/backups/phase21-REMPLACER'
py -3.11 scripts/qualify_postgres.py restore $Backup --target alpine --port 55431
py -3.11 scripts/qualify_postgres.py check-source $Backup
```

La restauration travaille dans un projet neuf. Elle contrôle le dump
et le TAR avant lecture, conserve la révision et les extensions, valide
les clés étrangères, compare la liste des tables, leur nombre de
lignes et le SHA-256 agrégé des lignes. Elle compare les fichiers
restaurés octet par octet par empreinte et exécute
`reconcile-stock` avec l’image backend historique sur la copie. Le
propriétaire SQL de la copie est un rôle de qualification jetable.
`--no-owner --no-privileges` est réservé à cette copie. Examiner
les rapports `*-verified.json` dans le répertoire privé.
[pg_dump](https://www.postgresql.org/docs/17/app-pgdump.html) ·
[pg_restore](https://www.postgresql.org/docs/17/app-pgrestore.html)

## 2. Qualifier Debian, pgvector et pg_trgm

L’image officielle `0.8.7-pg17-bookworm` représente environ 157 Mo
compressés sur linux/amd64. Vérifier l’espace disque avant le téléchargement
et épingler le digest. Poursuivre après la vérification Alpine.

```powershell
$VectorImage = 'pgvector/pgvector@sha256:b513c48566e4777cd3370451400000c78eda6a08131d68f4c31d4a76f27bd8fd'
if ([System.IO.DriveInfo]::new((Get-Location).Drive.Name).AvailableFreeSpace -lt 2GB) {
    throw 'Espace insuffisant pour l’image et les copies'
}
docker pull --platform linux/amd64 $VectorImage
if ($LASTEXITCODE -ne 0) { throw 'Téléchargement échoué' }
py -3.11 scripts/qualify_postgres.py restore $Backup --target vector --port 55432 --vector-image $VectorImage
if ($LASTEXITCODE -ne 0) { throw 'Restauration non validée' }

$Clone = Get-Content -Raw "$Backup/vector-connection.json" | ConvertFrom-Json
$env:DATABASE_URL = 'postgresql+psycopg://stockpilot_qual:{0}@127.0.0.1:{1}/stockpilot_restore' -f $Clone.password,$Clone.port
try {
    & backend/.venv/Scripts/alembic.exe -c backend/alembic_phase21.ini upgrade head
    if ($LASTEXITCODE -ne 0) { throw 'Migration de la copie échouée' }
    & backend/.venv/Scripts/alembic.exe -c backend/alembic_phase21.ini current
} finally {
    Remove-Item Env:DATABASE_URL
}

$OutputEncoding = [System.Text.UTF8Encoding]::new($false)
Get-Content -Raw -Encoding UTF8 ai_lab/benchmarks/pg_trgm.sql |
    docker exec -i $Clone.container psql -X -U stockpilot_qual -d stockpilot_restore
Get-Content -Raw -Encoding UTF8 ai_lab/benchmarks/check_restored_indexes.sql |
    docker exec -i $Clone.container psql -X -U stockpilot_qual -d stockpilot_restore
& ai_lab/.venv/Scripts/python.exe ai_lab/benchmarks/vector_exact.py --connection "$Backup/vector-connection.json"
```

Alpine utilise musl et Debian glibc. La restauration logique reconstruit
les index avec les collations cibles. Comparer encodage, fournisseur,
`LC_COLLATE`, `LC_CTYPE`, version enregistrée et version effective.
Vérifier tris, équivalences, contraintes d’unicité et résultats
trigrammes sur les langues du commerce. Les exemples qualifiés ont
le même score trigramme, avec un ordre différent pour la casse et
les accents. Vérifier les tris et la pagination du catalogue avec
ces variantes lors de la recette de bascule. Une réindexation ne
modifie pas les règles locales de comparaison. Pour une divergence sur une
image existante, reconstruire les index concernés sur une copie, répéter
les vérifications, puis actualiser la version de la collation seulement
après reconstruction. Le test `amcheck` doit terminer sans erreur et
afficher zéro anomalie de table et zéro index invalide.
[Collations PostgreSQL](https://www.postgresql.org/docs/17/collation.html) ·
[ALTER COLLATION](https://www.postgresql.org/docs/17/sql-altercollation.html) ·
[amcheck](https://www.postgresql.org/docs/17/amcheck.html)

Pour arrêter les clones de qualification après les mesures, vérifier
le nom enregistré puis arrêter uniquement leurs conteneurs. Conserver
les volumes et le répertoire de sauvegarde. Un nouvel exercice utilise
un nouveau dossier de sauvegarde pour éviter de restaurer par-dessus
des données déjà présentes.

```powershell
foreach ($Target in 'alpine','vector') {
    $Clone = Get-Content -Raw "$Backup/$Target-connection.json" | ConvertFrom-Json
    if ($Clone.project -notmatch '^stockpilot-qual-phase21-[a-z0-9-]+-(alpine|vector)$') {
        throw 'Projet inattendu'
    }
    $Inspection = docker container inspect $Clone.container | ConvertFrom-Json
    $ActualProject = $Inspection.Config.Labels.'com.docker.compose.project'
    if ($ActualProject -ne $Clone.project) { throw 'Conteneur inattendu' }
    docker stop $Clone.container
}
```

## 3. Bascule future, sur validation explicite du propriétaire

1. Choisir une fenêtre avec arrêt des écritures et une personne qui
   décide du retour arrière. Publier la durée de gel, le point de reprise
   et les contacts. Produire un dump final et un TAR après gel, comparer
   leurs empreintes, puis répéter la restauration isolée. Garder
   l’image et les volumes historiques disponibles. Bloquer les accès
   applicatifs au nouveau projet tant que sa recette est en cours.
2. Vérifier le Compose proposé avec la commande ci-dessous. En cas de
   ports utilisés par la pile historique, libérer les ports pendant la
   fenêtre ou réserver des ports temporaires dédiés à la validation.
   Démarrer uniquement PostgreSQL dans le projet
   `stockpilot-ai-pgvector`, sur un volume vide. Vérifier par inspection
   que les montages sont `stockpilot-ai-pgvector_postgres_data` et
   `stockpilot-ai-pgvector_product_images`. Le volume historique reste
   exclusivement attaché à son projet d’origine.
3. Restaurer le dump final dans la base vide via `pg_restore
   --exit-on-error --single-transaction` en créant préalablement les
   rôles attendus. Valider la correspondance des propriétaires et
   privilèges avec l’inventaire historique. Restaurer le TAR dans le
   volume média neuf, avec le même utilisateur système que le backend.
   Utiliser un flux binaire direct depuis Python ou un fichier copié
   dans le conteneur. Les pipes PowerShell Windows 5.1 ne conviennent
   pas au transport d’un dump ou d’un TAR binaire.
4. Avant l’ouverture aux utilisateurs, comparer à nouveau toutes les
   tables du manifeste (révision comprise avant activation), leurs SHA-256,
   le nombre de lignes, les clés étrangères, les extensions, les
   médias, les index et le rapprochement des stocks. Refaire
   l’inventaire en adaptant le compte SQL à ce déploiement. Appliquer
   la migration opt-in depuis un conteneur de maintenance. Le démarrage
   backend vérifie la révision avec le même fichier Alembic. Une
   fois `a21e5173b804` installé, utiliser cette configuration pour
   `current` et les futures migrations du projet pgvector. Vérifier
   connexion, droits, catalogue, image produit et disponibilité stock,
   puis appliquer la décision d’ouverture de la fenêtre.

```powershell
$Cutover = @('-p','stockpilot-ai-pgvector','-f','docker-compose.yml','-f','ai_lab/configs/postgres-cutover.compose.yml')
docker compose @Cutover config --quiet
# Dans une fenêtre approuvée, après identification des ports et des volumes :
# docker compose @Cutover up -d --wait postgres
# Après restauration validée :
# docker compose @Cutover run --rm --no-deps backend alembic -c /app/alembic_phase21.ini upgrade head
# docker compose @Cutover up -d --wait backend frontend
```

## 4. Retour arrière

- **Avant reprise des écritures**. Fermer l’accès au nouveau projet et
  l’arrêter avec `docker compose @Cutover stop`. Démarrer le projet
  historique sur son image et ses volumes habituels. Vérifier santé,
  Alembic, catalogue, image et rapprochement avant réouverture.
- **Après reprise des écritures**. Geler les deux chemins et sauvegarder
  l’état PostgreSQL/médias du nouveau projet. Inventorier les opérations
  depuis le point de bascule, vérifier leur portabilité sur une nouvelle
  copie Alpine et organiser, avec le propriétaire, le rejeu contrôlé ou
  la reprise métier. Maintenir le service en maintenance jusqu’au
  rapprochement. Un redémarrage immédiat sur l’ancien volume perdrait
  les écritures postérieures à la bascule.
- La migration d’extension n’efface rien au downgrade. Le changement
  d’image se renverse au niveau du projet et des volumes, avec preuves
  de restauration et d’intégrité. Conserver les deux ensembles et les
  sauvegardes selon la rétention convenue.
