# StockPilot AI · Phase 2.2

**7 décembre 2026 · Casablanca**

La répétition isolée qualifie la restauration PostgreSQL 17, l’activation de
pgvector et le retour vers Alpine avant ouverture des écritures. Le catalogue
utilise un ordre commun sur Alpine et Debian. La pile principale reste sur
Alpine et sur la révision `c3dd31a7f104`.

## 1. État initial

- `main` à `acdb52c`, alignée sur la référence locale `origin/main`.
  Les modifications de la phase 2.1 et les deux archives d’audit non suivies
  ont été préservées.
- Pile principale PostgreSQL, backend et frontend saine. PostgreSQL 17.12
  sur `postgres:17-alpine`, digest
  `sha256:f9cf3e1f0066f0eb0c48707d864f0ac5941e9ff454a072077d97a4d278d07d73`.
  Volumes historiques `stockpilot-ai_postgres_data` et
  `stockpilot-ai_product_images`. Alembic `c3dd31a7f104`.
- La sauvegarde 2.1 et ses deux certificats de restauration étaient
  disponibles. Au départ, **241,77 Gio** libres sur C:, environ **3,51 Gio**
  de mémoire Windows libre, Docker Linux avec 12 CPU logiques et 7,66 Gio
  visibles.

## 2. Analyse de la collation

Les requêtes produits, catégories, marques et contacts utilisaient
implicitement la collation de PostgreSQL sur `name_key` ou `sku`.
Le SKU des listes fournisseur, des stocks et des exports suivait le même
défaut. Les filtres textuels quotidiens combinaient la clé normalisée,
`ILIKE` et une égalité de code-barres. Les dates et UUID étaient déjà
indépendants des règles linguistiques. Une différence d’ordre suffit à
déplacer une ligne à une autre page ou à modifier l’ordre d’un export.
[Collations PostgreSQL 17](https://www.postgresql.org/docs/17/collation.html)

## 3. Stratégie de tri

Les libellés humanisés gardent leur forme d’origine. La comparaison utilise
la clé existante `name_key`, calculée en Python par repli de casse,
décomposition Unicode NFKD, suppression des signes combinants et
normalisation des espaces. La collation `C` fixe l’ordre de cette clé
et groupe donc `Équerre` avec `equerre`. Une collation binaire sur le
libellé brut séparerait les variantes françaises. `fr-x-icu` donne un
ordre naturel dans le mini-lot mais les deux images embarquent des versions
différentes. Le choix évite une nouvelle extension, réécriture ou colonne.

Le SKU suit l’ordre lexical ASCII, où `-` précède `_` et
`REC-02` précède `REC-10`. L’UUID départage en dernier. Le
décroissant inverse la clé et l’UUID. Le tri récent garde la date
décroissante et l’UUID en dernier. Le catalogue expose les deux sens
par nom et SKU. Les listes de catégories, marques et contacts acceptent
`name_desc` via l’API. Les exports produits, contacts et codes réutilisent
les mêmes requêtes et offrent un tri explicite. Leurs valeurs par défaut
restent SKU pour les produits et nom pour les contacts.

La recherche de nom conserve la correspondance partielle sur clé normalisée.
Les SKU et codes techniques utilisent une comparaison ASCII stable, les
filtres insensibles à la casse sur ville et classification utilisent
`pg_c_utf8` (fournisseur intégré PostgreSQL 17). Les caractères `%`,
`_` et `\` saisis comme texte sont traités littéralement.

## 4. Tests de tri, recherche et pagination

13 références représentatives couvrent doublons de nom, variantes proches,
accents, casse, arabe, Darija Latin, mélange de langues, ponctuation et SKU.
Le catalogue visuel ajoute dix références fictives pour franchir une page
de vingt entrées. Les tests vérifient l’ordre attendu, le départage par UUID,
les pages de taille 3 et 4, la page vide terminale, les filtres combinés et
la concordance des exports CSV, Excel et codes. Des tests distincts couvrent
catégories, marques, clients et fournisseurs. Aucun doublon ni omission sur
les jeux stables. Le SKU dupliqué et le libellé de taxonomie déjà normalisé
sont refusés par les contraintes existantes.

La recherche couvre le scan exact, les fragments de SKU, la recherche par
nom et la ponctuation littérale. À titre de qualification SQL, pg_trgm
reconnaît la proximité d’une faute simulée. Le parcours produit conserve
ses correspondances actuelles et la recherche floue par score reste à la
roadmap. [pg_trgm PostgreSQL 17](https://www.postgresql.org/docs/17/pgtrgm.html)

## 5. Comparaison Alpine et Debian

| Approche | Résultat observé |
| --- | --- |
| Libellé brut, défaut PostgreSQL | Alpine place `CAHIER` avant `cafe`. Debian place `cafe`, puis `café`, puis `cahier` avant `CAHIER`. |
| Libellé brut, `C` | Même ordre sur les deux images, avec les majuscules françaises avant les minuscules et sans regroupement linguistique. |
| Libellé brut, `fr-x-icu` | Même ordre sur les huit exemples. Version de collation 153.136 sur Alpine et 153.120 sur Debian. |
| Clé métier normalisée, `C` | Même ordre sur les deux images. Les clés équivalentes sont départagées par UUID dans l’application. |
| Filtres `pg_c_utf8` et pg_trgm | `pg_c_utf8` version 1 sur les deux images. Similarités identiques sur les entrées testées, environ 0,273 pour `cahier/caiher` et 0,625 pour `دفتر/دفتر A4`. |

L’ordre retenu est lexical et déterministe avec les clés métier. Il ne
reproduit pas tous les usages d’un dictionnaire arabe ni un tri numérique
naturel. À nom normalisé égal, l’ordre ne privilégie ni la casse ni l’accent.
Une requête SQL ad hoc utilisant la collation par défaut peut conserver un
ordre différent. La pagination par offset est stable sur un jeu inchangé.

## 6. Sauvegarde et restauration

Nouvelle capture dans le dossier local protégé
`data/backups/phase21-20261207t154109z-414a/`. Le préfixe `phase21-`
vient de l’outil réutilisé. Dump logique de **83 346 octets** et TAR de
**81 920 octets**. SHA-256 validés à la restauration puis revérifiés.
Le dossier Windows a deux entrées d’ACL et aucune règle héritée.
Le snapshot PostgreSQL est en lecture seule. Les deux lectures média
sont identiques et toutes les images référencées sont restaurées.

La source dispose d’un seul rôle applicatif local `stockpilot`, propriétaire
de la base et des tables, autorisé à se connecter, administrateur PostgreSQL
avec `CREATEDB` et `CREATEROLE`. Aucun ACL explicite d’objet ni ACL par
défaut personnalisé dans l’inventaire. Les copies remappent ce rôle à
`stockpilot_qual` avec mot de passe aléatoire. Les privilèges réels des
copies, la propriété des 23 tables, la connexion, les droits de schéma
et les quatre permissions de catalogue SELECT, INSERT, UPDATE, DELETE
ont été vérifiés. Pour la future bascule, rapprocher à nouveau rôles,
propriétaires, grants, héritages, tablespaces et configurations de base.
Restaurer avec les propriétaires et ACL attendus. Les secrets de connexion
restent dans leur stockage local existant.
[Sauvegarde et restauration](PHASE_2_1_POSTGRES_RUNBOOK.md)

## 7. Migration pgvector isolée

Le projet de répétition Debian utilise PostgreSQL **17.12** sur Debian
12, image `pgvector/pgvector@sha256:b513c48566e4777cd3370451400000c78eda6a08131d68f4c31d4a76f27bd8fd`.
Contrôles d’intégrité au niveau `c3dd31a7f104`, puis application de
`a21e5173b804`. Extensions **pgvector 0.8.7** et **pg_trgm 1.6**.
Ports PostgreSQL de répétition **55441** (Alpine) et **55442** (Debian),
sur boucle locale. Les volumes PostgreSQL et médias sont propres à chaque
projet. Le serveur Debian n’a reçu aucun volume historique.

## 8. Données, médias et index

**23 tables**, **37 clés étrangères**, empreintes et nombres de lignes
identiques sur les copies. Après activation, seule la valeur de la
révision Alembic change dans l’inventaire de lignes. Le TAR contient
une image restaurée à l’identique. Réindexation réussie sur Debian,
**84 index B-tree** contrôlés avec `amcheck`, zéro anomalie de table
et zéro index invalide. UTF-8 et `en_US.utf8` des deux côtés, version
libc absente sur Alpine et **2.36** sur Debian. Le rapprochement de
la base restaurée retourne zéro écart sur zéro solde. Les écritures
de recette et les soldes non vides utilisent des bases fictives.
Le rapprochement des jeux Chromium contrôle cinq soldes sans écart
sur chaque image.

## 9. Résultats automatisés

| Contrôle | Observation |
| --- | --- |
| Backend | 141 réussis sur Alpine et 141 sur Debian, dont cinq cas ajoutés de tri/exports |
| Frontend | 55 tests, compilation TypeScript et build Vite réussis |
| Laboratoire | 9 tests réussis |
| Chromium | 27 scénarios réussis sur Alpine et 27 sur Debian, avec catalogue, rôles, codes, images, partenaires, import/export, logistique et persistance |
| Compose et Alembic | Configurations valides. Garde de révision contrôlée sur le clone Debian. |

Une première exécution a détecté une colonne de départage absente des
lignes d’inventaire. L’ordre utilise désormais le véritable identifiant
produit. Le test de l’export XLSX lit l’onglet métier `Données`.

## 10. Captures et accès à la recette

L’environnement Debian sert le catalogue fictif à
[http://127.0.0.1:55172/#products](http://127.0.0.1:55172/#products).
L’API directe est sur `127.0.0.1:58022`. Utiliser l’identifiant
`recette_phase22` et le mot de passe du fichier local protégé
`data/backups/phase21-20261207t154109z-414a/phase22-vector-access.json`.
Le compte a le rôle applicatif de lecture du catalogue `SALES_AGENT`.
Les images de cette recette et son compte appartiennent à
`stockpilot_recipe_test` et au volume média fictif. Les sauvegardes
restaurées ont été contrôlées par l’application complète en lecture seule,
avec le frontend compilé et les images d’exécution existantes.

- [Nom A–Z, page 1](phase_2_2_captures/01-nom-asc-page-1.png)
- [Nom A–Z, page 2](phase_2_2_captures/02-nom-asc-page-2.png)
- [Nom Z–A](phase_2_2_captures/03-nom-desc.png)
- [SKU décroissant](phase_2_2_captures/04-sku-desc.png)

Les pages 1 et 2 montrent le groupe `Cahier/CAHIER` et le passage
de la Darija Latin aux libellés arabes et mixtes. Le tri décroissant
repart de ces références, et le tri SKU place `REC_A5` en tête.

## 11. Configuration cible

Projet Compose `stockpilot-ai-pgvector`, volumes permanents
`stockpilot-ai-pgvector_postgres_data` et
`stockpilot-ai-pgvector_product_images`. L’overlay épingle l’image,
monte les fichiers Alembic en lecture seule et impose
`current --check-heads` au démarrage backend. La maintenance applique
ses migrations dans un conteneur de commande explicite. Les ports
principaux restent ceux de la configuration locale et sont libérés
uniquement pendant une fenêtre approuvée. Démarrer avec `up -d --wait`
et arrêter avec `stop`, en précisant le projet et les deux fichiers.
[Configuration cible](../ai_lab/configs/postgres-cutover.compose.yml)

## 12. Stratégie Alembic

Deux configurations lisent le même historique métier. La configuration
opt-in ajoute une seule révision `a21e5173b804` qui descend directement
de `c3dd31a7f104`. Après validation de la bascule et décision de
standardiser pgvector, déplacer **le fichier de révision à l’identique**
vers `backend/alembic/versions/`. Vérifier la résolution de
`a21e5173b804` et le chemin depuis une base neuve dans le Compose cible.
Basculer le démarrage et les commandes de maintenance vers `alembic.ini`
dans le même changement. L’ancienne pile de retour arrière reste
conservable avec son image applicative et sa configuration historiques.
Aucune révision appliquée n’a besoin d’être réécrite ou estampillée.

## 13. Bascule définitive sur autorisation

1. Faire approuver l’ordre des références, la fenêtre, le responsable
   de la décision et le point de retour. Préconstruire l’application
   cible avec `docker compose @Cutover build backend frontend`.
2. Suspendre toutes les écritures, y compris imports, connexions
   applicatives et accès SQL parallèles. Garder le backend source
   disponible pour la lecture du volume. Produire une sauvegarde
   finale et valider son empreinte et sa restauration. Vérifier son
   inventaire des rôles. Conserver les deux volumes historiques.
3. Pendant la fenêtre, arrêter le projet historique avec
   `docker compose -p stockpilot-ai stop frontend backend postgres`.
   Démarrer uniquement PostgreSQL cible. Inspecter son projet, son
   digest, son volume et sa base vide. Vérifier le rôle propriétaire
   avant restauration. Les grants et rôles supplémentaires, s’il y
   en a, sont créés et vérifiés avant le chargement.
4. Restaurer le dump dans la base vide avec `pg_restore
   --single-transaction --exit-on-error` et ses propriétaires et ACL.
   Restaurer le TAR dans le volume neuf en tant qu’utilisateur du
   backend. Utiliser un flux binaire direct ou un fichier dans le
   conteneur. Les pipes Windows PowerShell 5.1 réencodent les octets.
5. Comparer catalogue, médias, empreintes, nombres, clés étrangères,
   privilèges, collations et rapprochement avant migration. Appliquer
   la migration opt-in et vérifier extensions, index, révision et
   disponibilité de l’API et du frontal. Maintenir le gel jusqu’à
   décision du propriétaire. La première authentification applicative
   crée une session et compte comme une écriture.

```powershell
$Cutover = @('-p','stockpilot-ai-pgvector','-f','docker-compose.yml','-f','ai_lab/configs/postgres-cutover.compose.yml')
docker compose @Cutover config --quiet
# Pendant la fenêtre approuvée, après le dump final et l’arrêt de la source :
# docker compose @Cutover up -d --wait postgres
# Après restauration et contrôles :
# docker compose @Cutover run --rm --no-deps backend alembic -c /app/alembic_phase21.ini upgrade head
# docker compose @Cutover run --rm --no-deps backend alembic -c /app/alembic_phase21.ini current --check-heads
# docker compose @Cutover up -d --wait backend frontend
# Après bascule déclarée, sauvegarde régulière :
# py -3.11 scripts/qualify_postgres.py backup --source pgvector
```

Pour transférer les archives dans cette fenêtre, depuis la racine,
utiliser le dossier final déjà validé et le projet cible explicite.
La commande PostgreSQL préserve propriétaires et privilèges. Le
conteneur de maintenance média utilise les mêmes droits que le backend.

```powershell
$Final = 'data/backups/phase21-REMPLACER'
@'
import json
from pathlib import Path
import sys
from scripts.qualify_postgres import (
    BACKUPS, checksum, docker_object, execute, media_hashes, mounted_volume,
    output, query, read_json, run,
)

folder = Path(sys.argv[1]).resolve(strict=True)
if folder.parent != BACKUPS.resolve() or any(
    not (folder / f"{target}-verified.json").is_file() for target in ("alpine", "vector")
):
    raise SystemExit("Sauvegarde finale et restaurations de contrôle requises")
manifest = read_json(folder / "manifest.json")
dump = folder / "postgres.dump"
media = folder / "product-images.tar"
if any(checksum(p) != manifest["files"][p.name] for p in (dump, media)):
    raise SystemExit("Empreinte différente du manifeste")
with media.open("rb") as stream:
    media_hashes(stream)

project = "stockpilot-ai-pgvector"
compose = ("docker", "compose", "-p", project, "-f", "docker-compose.yml",
           "-f", "ai_lab/configs/postgres-cutover.compose.yml")
config = json.loads(output(*compose, "config", "--format", "json"))
if config["volumes"]["product_images"]["name"] != project + "_product_images":
    raise SystemExit("Volume cible média inattendu")
container = output(*compose, "ps", "--status", "running", "-q", "postgres").decode().strip()
state = docker_object("container", container)
digest = ("pgvector/pgvector@sha256:"
          "b513c48566e4777cd3370451400000c78eda6a08131d68f4c31d4a76f27bd8fd")
if (state["Config"]["Labels"]["com.docker.compose.project"] != project
        or state["Config"]["Image"] != digest
        or mounted_volume(state, "/var/lib/postgresql/data") != project + "_postgres_data"
        or query(container, "SELECT count(*) FROM pg_tables WHERE schemaname='public';") != ["0"]):
    raise SystemExit("Le serveur cible doit correspondre au projet et sa base doit être vide")
media_job = (*compose, "run", "--rm", "--no-deps", "-T", "backend", "sh", "-ec")
empty_media = 'test -z "$(ls -A /app/storage/products)"'
run(*media_job, empty_media)
# Vérifier au préalable que le rôle de connexion de maintenance est le propriétaire attendu.
with dump.open("rb") as stream:
    run(*execute(container, "pg_restore", "--single-transaction", "--exit-on-error"), stdin=stream)
with media.open("rb") as stream:
    run(*media_job, empty_media + " && exec tar -C /app/storage/products -xf -", stdin=stream)
'@ | py -3.11 - $Final
```

## 14. Retour arrière

**Avant écriture.** La répétition a servi Debian en lecture seule sur
55172/58022, arrêté ses seuls conteneurs web, puis démarré Alpine sur
les mêmes ports avec sa propre base restaurée, son frontal, son API et
sa révision historique. La dernière répétition a duré **42,7 secondes**.
Cette durée mesure le changement de service entre copies déjà restaurées.
Après décision en production, arrêter le projet cible et redémarrer
le projet historique sur son image et ses volumes d’origine. Vérifier
les services et les données avant réouverture. Avec les conteneurs
historiques conservés, `docker compose -p stockpilot-ai start`
évite de reconstruire ou de recréer le chemin de retour.

**Après écriture.** Geler les deux chemins, faire une nouvelle sauvegarde
du projet pgvector et conserver les journaux et médias. Identifier les
opérations depuis le point de reprise, vérifier leur portabilité et
préparer un rejeu idempotent sur une copie Alpine. Comparer inventaires,
comptages et empreintes, puis faire valider l’arbitrage métier. Le
redémarrage direct d’Alpine ferait perdre des opérations et est exclu.

## 15. Sécurité

Tous les ports de recette sont liés à 127.0.0.1. La sauvegarde et les
fichiers d’accès restent sous ACL privées et hors Git. Les essais
restaurés ont utilisé une clé JWT de recette et une connexion PostgreSQL
en lecture seule. Les sessions de la recette automatisée sont révoquées.
Le compte de consultation visible reste actif pour le propriétaire et le
catalogue qu’il ouvre est entièrement fictif. Les volumes ont été
conservés. La comparaison finale ne remonte aucune modification des
23 tables, de l’image ni de la révision principale.

Le schéma `public` conserve son ACL standard, avec propriétaire
`pg_database_owner`. La base source a son ACL par défaut et le rôle
applicatif ne fait partie d’aucun groupe supplémentaire.
L’audit des 179 fichiers indexés et 216 chemins du répertoire de
travail, ainsi que des sept documents contenus dans les deux archives
d’audit, donne zéro signalement. Le mot de passe fictif de recette
est absent des fichiers versionnables.

## 16. Limites restantes

Le lot est fictif et réduit. Il qualifie les cas demandés et un ordre
commun du pilote. La recette métier doit confirmer si le regroupement
des variantes, la ponctuation et l’ordre du catalogue correspondent aux
attentes. Mesurer les tris sous une charge de catalogue réaliste avant
d’ajouter des index d’expression. Les résultats PyTorch et de recherche
vectorielle exacte de la phase 2.1 n’ont pas été rejoués. La validation
humaine et la bascule principale restent à venir.

## 17. Fichiers créés et modifiés

- Tri, filtres et exports dans `backend/app/core/domain.py` et les
  modules `catalog`, `partners`, `stocks`, `transfers`. Sélecteurs dans
  `frontend/src/pages/Products.tsx`, `frontend/src/pages/ImportExport.tsx`
  et options de catalogue dans `frontend/src/types/catalog.ts`.
- Fixtures et tests dans `backend/tests/fixtures/catalog_phase22.json`
  et `backend/tests/test_catalog_order.py`.
- Exercices et captures dans `scripts/rehearse_postgres.py`,
  `scripts/seed_phase22.py`, `frontend/e2e/capture-phase22.mjs`,
  `ai_lab/benchmarks/phase22_collation.sql` et `docs/phase_2_2_captures/`.
- Configurations `ai_lab/configs/postgres-rehearsal.compose.yml` et
  `ai_lab/configs/postgres-cutover.compose.yml`, outil
  `scripts/qualify_postgres.py` et runbook 2.1 actualisés.

## 18. Critères GO et NO-GO

- **GO technique pour une fenêtre de migration.** Aucun écart entre
  sauvegarde et restauration, deux suites compatibles, révision cible
  et extensions attendues, aucun index invalide, reprise Alpine
  confirmée à ports identiques.
- **NO-GO opérationnel avant validation.** Pas de bascule ni de reprise
  des écritures avant approbation du propriétaire, contrôle visuel de
  l’ordre, nouvelle sauvegarde validée en fenêtre, droits et volumes
  vérifiés, et capacité de retour confirmée. Toute divergence de
  données, privilèges, médias, révision ou tests suspend la décision.

## 19. Reproduction

Depuis la racine en PowerShell, vérifier les ports et utiliser le dossier
imprimé par la nouvelle sauvegarde. Les commandes ci-dessous ciblent
uniquement des copies de qualification.

```powershell
$Img = 'pgvector/pgvector@sha256:b513c48566e4777cd3370451400000c78eda6a08131d68f4c31d4a76f27bd8fd'
py -3.11 scripts/qualify_postgres.py backup --source alpine
$Backup = 'data/backups/phase21-REMPLACER'
py -3.11 scripts/qualify_postgres.py restore $Backup --target alpine --port 55441
py -3.11 scripts/qualify_postgres.py restore $Backup --target vector --port 55442 --vector-image $Img
$Vector = Get-Content -Raw "$Backup/vector-connection.json" | ConvertFrom-Json
$env:DATABASE_URL = 'postgresql+psycopg://stockpilot_qual:{0}@127.0.0.1:{1}/stockpilot_restore' -f $Vector.password,$Vector.port
& backend/.venv/Scripts/alembic.exe -c backend/alembic_phase21.ini upgrade head
Remove-Item Env:DATABASE_URL

$OutputEncoding=[System.Text.UTF8Encoding]::new($false)
foreach ($Target in 'alpine','vector') {
    $Clone = Get-Content -Raw "$Backup/$Target-connection.json" | ConvertFrom-Json
    Get-Content -Raw -Encoding UTF8 ai_lab/benchmarks/phase22_collation.sql |
        docker exec -i $Clone.container psql -X -U stockpilot_qual -d stockpilot_restore
    py -3.11 scripts/rehearse_postgres.py verify $Backup --target $Target
    docker exec $Clone.container createdb -U stockpilot_qual stockpilot_phase22_test
    $env:TEST_DATABASE_URL = 'postgresql+psycopg://stockpilot_qual:{0}@127.0.0.1:{1}/stockpilot_phase22_test' -f $Clone.password,$Clone.port
    & backend/.venv/Scripts/python.exe scripts/run_backend_tests.py -q
    Remove-Item Env:TEST_DATABASE_URL
    $env:DATABASE_URL = 'postgresql+psycopg://stockpilot_qual:{0}@127.0.0.1:{1}/stockpilot_restore' -f $Clone.password,$Clone.port
    & backend/.venv/Scripts/python.exe scripts/run_e2e.py
    Remove-Item Env:DATABASE_URL
}
Get-Content -Raw -Encoding UTF8 ai_lab/benchmarks/check_restored_indexes.sql |
    docker exec -i $Vector.container psql -X -U stockpilot_qual -d stockpilot_restore
npm.cmd --prefix frontend test
npm.cmd --prefix frontend run build

py -3.11 scripts/rehearse_postgres.py start $Backup --target vector --mode restored
py -3.11 scripts/rehearse_postgres.py stop $Backup --target vector
py -3.11 scripts/rehearse_postgres.py start $Backup --target alpine --mode restored
py -3.11 scripts/rehearse_postgres.py stop $Backup --target alpine
py -3.11 scripts/rehearse_postgres.py start $Backup --target vector --mode fixtures
$env:PLAYWRIGHT_BROWSERS_PATH = (Resolve-Path .cache/playwright).Path
node frontend/e2e/capture-phase22.mjs "$Backup/phase22-vector-access.json" docs/phase_2_2_captures
py -3.11 scripts/qualify_postgres.py check-source $Backup
```

Les sorties de recette restent sous `.cache/phase22/` et
`.cache/e2e/`. Le script `rehearse_postgres.py stop` arrête uniquement
le frontend et le backend du clone sélectionné, en conservant ses bases
et ses médias. Pour l’arrêt complet du PostgreSQL de qualification,
vérifier son label de projet avant d’arrêter l’identifiant enregistré.
À la clôture, le serveur Alpine de répétition a été arrêté avec ses
volumes conservés. La pile Debian fictive reste disponible pour la revue.
