# Guide de développement Windows

## Recette End-to-End des Phases 1B et 1C

Playwright local et Chromium headless, indépendants des fenêtres Chrome ouvertes.
L’environnement Python de développement et les services Docker principaux doivent
être disponibles. Le compte PostgreSQL local doit pouvoir créer une base dédiée.

```powershell
npm.cmd --prefix frontend ci --registry=https://registry.yarnpkg.com --cache .cache/npm
$env:PLAYWRIGHT_BROWSERS_PATH = Join-Path (Get-Location) '.cache/playwright'
node frontend/node_modules/@playwright/test/cli.js install chromium
.\backend\.venv\Scripts\python.exe scripts/run_e2e.py
```

Chaque exécution crée `stockpilot_e2e_*_test`, applique les migrations, prépare
quatre comptes fictifs à mots de passe aléatoires et exécute les 27 scénarios UI.
Les huit fichiers de `.cache/phase1c-fixtures/` sont réutilisés, ou générés s’ils
manquent. Les contrôles SQL, Code 128/PDF/exports et `reconcile-stock` sont inclus.
Les services de recette s’arrêtent et les comptes sont désactivés à la fin ;
aucune base n’est supprimée. Le répertoire de résultats est annoncé et référencé
par `.cache/e2e/last-run.json` ; sa configuration privée ne doit pas être publiée.

Commandes, résultats, captures et limites :
[PHASE_1B_1C_E2E_REPORT.md](PHASE_1B_1C_E2E_REPORT.md).
Audit relançable : `.\backend\.venv\Scripts\python.exe scripts/audit_git_secrets.py`.

## Phase 1C : logistique et tests isolés

```powershell
.\backend\.venv\Scripts\python.exe scripts/run_backend_tests.py -q
npm.cmd --prefix frontend test
npm.cmd --prefix frontend run build
docker compose config --quiet
docker compose exec backend alembic current
docker compose exec backend python -m app.cli reconcile-stock
.\backend\.venv\Scripts\python.exe scripts/generate_stock_fixtures.py
```

Les tests transactionnels utilisent `stockpilot_test` et annulent leurs données
fictives en fin de test. Les courses réelles utilisent deux connexions à
`stockpilot_stock_race_test` exclusivement, créée si absente avec migrations
additives. Les essais de course y gardent leurs lignes fictives distinctes ;
aucun DROP, TRUNCATE ou nettoyage des données préexistantes. L’utilisateur SQL
de test doit pouvoir créer cette base lors de la première exécution. Les scripts
refusent une base cible dont le nom ne finit pas par `_test`.

`test_stock_volume.py` crée 4 001 références, 8 002 conditionnements et trois
emplacements, mesure réellement les lectures, l’import initial et le transfert
de 100 produits, puis annule sa transaction. Résultats techniques dans `.cache/`
ignoré Git ; aucun fichier commercial ni mot de passe dans les fixtures.

Les fichiers de recette générés sont seulement des CSV/Excel FICTIFS : le
générateur ne charge rien dans PostgreSQL. Voir
[la recette combinée](PHASE_1B_1C_MANUAL_TESTS.md) et
[la gestion des stocks](STOCK_MANAGEMENT.md). La Phase 2 n’est pas démarrée.

Toutes les commandes partent de `C:\Users\HP\StockPilot-AI`, sauf indication.
Ne pas modifier la politique PowerShell pour ce projet. Utiliser `npm.cmd` plutôt
que `npm` si `npm.ps1` est bloqué ; utiliser directement le Python du venv sans
activation de script.

## Outils et configuration

Python 3.11 recommandé, Node >= 22.12 (Node 24 installé), npm, Git et Docker
Desktop avec moteur Linux. Vérification :

```powershell
py -0p
node --version
npm.cmd --version
git --version
docker --version
docker compose version
docker info
```

Sur la machine de préparation, les alias Windows `python` et `py` sont
inaccessibles. L’interpréteur existant fonctionne avec ce chemin :

```powershell
$Python311 = "$env:LOCALAPPDATA\Python\pythoncore-3.11-64\python.exe"
& $Python311 --version
& $Python311 -m venv backend/.venv
```

Sur un autre poste : `py -3.11 -m venv backend/.venv`.
Ne pas installer d’outil global ni changer de paramètre système sans décision
explicite du développeur.

```powershell
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
```

La configuration backend lit `.env` à la racine, indépendamment du répertoire
courant. Les variables du processus priment. Vite charge aussi le `.env` racine ;
seules les variables `VITE_*` sont exposées au navigateur. Ne jamais placer de
secret dans une variable `VITE_*`.

Renseigner les champs obligatoires dans `.env` après la copie. Choisir des
identifiants propres à l’environnement lorsque la base est neuve. Une base
existante exige ses identifiants effectifs jusqu’à une rotation autorisée.
Conserver les valeurs privées dans `.env` ou les variables du processus.
Avant publication, contrôler `git diff --cached --name-only` et
`git check-ignore -v .env` ; `.env` ne doit jamais apparaître dans `git ls-files`.
Les exclusions Git ne retirent pas un fichier déjà indexé : vérifier le contenu
de l’index après toute modification des règles d’exclusion.

| Variable | Usage |
| --- | --- |
| `APP_ENV`, `LOG_LEVEL` | Environnement et niveau de logs backend |
| `DATABASE_URL` | URL PostgreSQL/Psycopg obligatoire en mode natif et fournie séparément dans les profils de recette autonomes |
| `POSTGRES_DB`, `POSTGRES_USER`, `POSTGRES_PASSWORD` | Paramètres obligatoires du service PostgreSQL et des clients internes du Compose principal |
| `POSTGRES_PORT`, `BACKEND_PORT`, `FRONTEND_PORT` | Ports de l’hôte |
| `CORS_ORIGINS` | Tableau JSON d’origines explicites, sans wildcard |
| `VITE_API_BASE_URL` | `/api/v1` par défaut, appels via proxy de même origine |
| `API_PROXY_TARGET` | Backend natif visé par Vite, défaut `http://127.0.0.1:8000` |
| `NPM_REGISTRY` | Registre de téléchargement pendant le build Docker frontend |
| `QDRANT_*` | Ports du service vectoriel expérimental |

Dans le Compose principal, l’API et le worker reçoivent les paramètres
PostgreSQL séparément. SQLAlchemy construit l’URL avec l’hôte interne `postgres`
et encode les caractères réservés des identifiants. Renseigner `DATABASE_URL`
en mode natif avec le port hôte et les identifiants encodés. Une configuration
incomplète bloque le chargement des services concernés.
Valider l’interpolation avec `docker compose config --quiet` pour garder les
valeurs résolues hors du terminal. La recette 2C.1 conserve une URL privée
distincte pour l’API, le worker et l’indexeur.
Si le port natif du backend change, adapter `API_PROXY_TARGET`. Si l’interface
appelle directement l’API sur une autre origine, adapter `CORS_ORIGINS`.

## Mode Docker complet

```powershell
docker desktop start
.\backend\.venv\Scripts\python.exe scripts/init_secrets.py
docker compose config --quiet
docker compose --profile ai config --quiet
docker compose build backend frontend
docker compose up -d --wait postgres
docker compose run --rm --no-deps backend alembic upgrade head
docker compose up -d --wait
docker compose ps
docker compose logs --tail 60 backend
```

L’étape Alembic prépare le schéma PostgreSQL 17 avec pgvector. Uvicorn démarre
après le contrôle de la révision. Sur une pile déjà migrée, `docker compose up -d`
suffit. Les volumes persistent après `docker compose stop`.
Ne pas supprimer les volumes sans intention explicite de perdre leurs données.
Modifier le mot de passe `.env` ne modifie pas celui d’un volume PostgreSQL déjà
initialisé : utiliser une procédure de rotation appropriée.

Créer le premier administrateur avec saisie masquée, après disponibilité des services :

```powershell
docker compose exec backend python -m app.cli bootstrap-admin
```

Le script de clé est standard Python, sans dépendance : si le venv n’existe pas,
utiliser `$Python311` défini plus haut ou `py -3.11`. La clé privée générée dans
`.secrets/jwt.key` n’est ni affichée ni remplacée si elle existe. `.env` est préservé.
Voir [AUTHENTICATION.md](AUTHENTICATION.md) pour les sessions, cookies et permissions.

En cas d’accès perdu à un compte existant, sans recréer le bootstrap ni la base :

```powershell
docker compose exec backend python -m app.cli reset-password --username admin@stockpilot.local
```

Deux saisies masquées dans un terminal interactif, sans `-T`, ni mot de passe
dans la commande. Le compte garde son rôle et son activation, ses sessions sont
révoquées et les limites de tentatives restent actives. Voir le
[diagnostic de connexion](AUTH_LOGIN_FIX.md) pour la procédure et les vérifications.

## Mode natif avec PostgreSQL Docker

```powershell
docker compose up -d postgres --wait
.\backend\.venv\Scripts\python.exe -m pip install -r backend/requirements-dev.lock
.\backend\.venv\Scripts\python.exe scripts/init_secrets.py
Set-Location backend
.\.venv\Scripts\python.exe -m alembic upgrade head
.\.venv\Scripts\python.exe -m alembic current
.\.venv\Scripts\python.exe -m app.cli bootstrap-admin
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

Dans un deuxième terminal, depuis la racine :

```powershell
Set-Location frontend
npm.cmd ci
npm.cmd run dev
```

Le serveur Vite utilise par défaut http://127.0.0.1:5173 et relaie `/api` vers
le backend. Swagger direct : http://127.0.0.1:8000/docs. Le lien Swagger du
dashboard est également relayé en Docker et en mode Vite.
Ne pas lancer le backend natif et le backend Docker simultanément sur le même port.

Si le registre npm principal est inaccessible, une installation via le miroir
public Yarn a été utilisée pendant la préparation, sans configuration globale :

```powershell
npm.cmd ci --registry=https://registry.yarnpkg.com
```

Pour Docker sur ce poste, définir aussi `NPM_REGISTRY=https://registry.yarnpkg.com`
dans `.env`. npm adapte les URL du registre canonique du lockfile au registre choisi ;
les archives sont vérifiées par leurs empreintes d’intégrité. Aucun identifiant
de registre n’est nécessaire.

## Tests

Tests complets depuis la racine, exclusivement dans une base dédiée :

```powershell
.\backend\.venv\Scripts\python.exe scripts/prepare_test_database.py
.\backend\.venv\Scripts\python.exe scripts/run_backend_tests.py
.\backend\.venv\Scripts\python.exe -m pip check
# Depuis backend, vérification SQL sans application de migration :
Set-Location backend
.\.venv\Scripts\python.exe -m alembic upgrade head --sql
```

`prepare_test_database.py` crée seulement `stockpilot_test` si elle manque, sans
modifier les tables de développement. Le compte PostgreSQL local doit pouvoir
créer une base ; sinon préparer cette base avec un compte autorisé et fournir
`TEST_DATABASE_URL` par environnement privé. Le runner impose un nom `*_test`,
applique les migrations dans cette base et utilise une clé JWT de test aléatoire.
Chaque test de données est isolé par transaction externe et savepoints, annulés
à la fin. Le jeu de 4 000 références est lui aussi annulé. Aucun reset ni
effacement de volume de développement. Un Pytest direct sans base dédiée ignore
les tests d’intégration ; cela ne constitue pas une validation complète.

La régression Phase 0 reste couverte : health, readiness positive/négative,
erreurs sanitisées, CORS et OpenAPI. Les assertions de version suivent la release
0.2.0 et le head Alembic courant. Les nouveaux tests couvrent authentification,
permissions, révocation, CSRF, catalogue, conversions, images, décodage Code 128,
bootstrap et idempotence des données fictives. Voir le rapport pour les résultats.

Depuis `frontend/` :

```powershell
npm.cmd test
npm.cmd run typecheck
npm.cmd run build
```

Contrôle HTTP d’une stack active, depuis la racine :

```powershell
Invoke-RestMethod http://localhost:8000/api/v1/health
Invoke-RestMethod http://localhost:8000/api/v1/ready
Invoke-RestMethod http://localhost:5173/api/v1/health
Invoke-RestMethod http://localhost:5173/api/v1/ready
Invoke-WebRequest http://localhost:8000/docs -UseBasicParsing
```

Le script `scripts/verify-stack.ps1` automatise ces contrôles et vérifie l’HTML
frontend et OpenAPI. Si son exécution est bloquée, utiliser les commandes HTTP
ci-dessus sans changer la politique système. Une QA navigateur desktop/mobile
complète le build ; l’état réel est documenté dans le rapport.

## Services optionnels

```powershell
docker compose --profile ai up -d qdrant
Invoke-WebRequest http://localhost:6333/readyz -UseBasicParsing
```

Qdrant reste expérimental et indépendant des lectures documentaires. Les
documents et les images utilisent leurs volumes privés. Le retrait de MinIO
du Compose laisse les éventuels volumes hérités disponibles pour inventaire.

## Migrations et conventions

La Phase 1A ajoute `5c644a5165ac` après `0001_baseline`, sans modifier cette baseline.
Elle crée `pg_trgm`, les tables et les contraintes de catalogue/authentification.
Le rôle de migration doit pouvoir installer cette extension ou elle doit être
préparée par l’administrateur PostgreSQL. Ne pas utiliser `downgrade` sur des
données à conserver : le rollback de schéma supprime les tables Phase 1A.

## Données fictives et revue manuelle

```powershell
docker compose exec backend python -m app.cli seed-demo --confirm-fictitious
```

Commande facultative, réservée à `development`/`test`, 30 produits fictifs,
idempotente par SKU. Aucun utilisateur, stock, prix ni historique de vente créé.

1. Créer le premier administrateur avec la commande masquée, puis se connecter
   sur http://localhost:5173 ; vérifier Profil et Déconnexion.
2. Dans Utilisateurs, créer un gestionnaire et un commercial. Vérifier que le
   commercial ne dispose pas de boutons d’écriture et reçoit 403 sur les API
   d’administration ; désactiver son compte et vérifier que son token est refusé.
3. Créer catégorie et marque ; vérifier le refus d’un doublon de nom normalisé.
4. Créer un produit avec SKU unique, boîte de référence facteur 1 et carton
   facteur 20 explicitement saisi. Vérifier 3 cartons = 60 boîtes et
   2 cartons + 5 boîtes = 45 boîtes dans la fiche.
5. Ajouter un code fabricant en conservant les zéros initiaux, ou laisser vide
   pour obtenir un code SP-. Rechercher par douchette/Entrée et par recherche exacte.
6. Ouvrir l’aperçu d’étiquettes individuel puis groupé ; imprimer à 100 %,
   choisir A4, thermique 80 × 45 ou 100 × 50 mm et désactiver les en-têtes/pieds
   de page du navigateur. Vérifier les marges, le papier dans le pilote et tester
   une vraie douchette sur l’impression finale. Un code trop large doit être
   refusé sur un support thermique trop étroit, puis rester imprimable en A4.
7. Ajouter puis remplacer une image PNG/JPEG/WebP. Vérifier le refus d’un faux
   fichier image et d’un fichier >5 Mo, puis archiver le produit.
8. Tester mobile et tablette : menu, recherche, formulaire et tableau défilable.

La revue automatisée utilise exclusivement des comptes et documents fictifs.
Les résultats effectivement observés, distincts des procédures proposées, sont
dans [PHASE_1A_REPORT.md](PHASE_1A_REPORT.md).

## Conventions de développement

Importer les futurs modèles dans `alembic/env.py`, puis :

```powershell
# Depuis backend, avec PostgreSQL disponible
.\.venv\Scripts\python.exe -m alembic revision --autogenerate -m 'add product catalog'
# Examiner upgrade/downgrade avant toute application
.\.venv\Scripts\python.exe -m alembic upgrade head
```

Interface et documentation en français ; variables, fonctions et classes en
anglais. Schémas typés, validation aux frontières, règles métier dans les services,
requêtes dans les accès aux données. Ne pas mettre de logique métier dans un
composant React ou un prompt d’agent. Les montants futurs utilisent `Decimal`.
Chaque nouveau comportement métier sensible exigera des tests utiles, notamment
concurrence, autorisations et idempotence.

Évolution des dépendances : modifier les contraintes, résoudre dans un venv propre,
regénérer les verrous runtime/test sans inclure des outils inutiles au runtime,
et exécuter les vérifications avant livraison. Docker installe le verrou runtime
et `npm ci` installe le lockfile. Aucun commit ou push automatique.

## Phase 1B : partenaires et échanges

Migration additive `b2aa0cb28c92` après `5c644a5165ac`, sans changement des migrations
historiques ni des données existantes. Les nouvelles dépendances runtime sont
openpyxl, et-xmlfile et defusedxml, figées dans les verrous. Installer le nouveau
verrou dans le venv avant les tests natifs ; Docker le fait au build.

```powershell
# Depuis la racine ; .env est conservé, aucun down -v ni reset
.\backend\.venv\Scripts\python.exe -m pip install -r backend/requirements-dev.lock
docker compose config --quiet
docker compose up --build -d --wait
docker compose exec backend alembic current
.\backend\.venv\Scripts\python.exe scripts/run_backend_tests.py
.\backend\.venv\Scripts\python.exe scripts/generate_import_fixtures.py --volume
Set-Location frontend
npm.cmd test
npm.cmd run typecheck
npm.cmd run build
```

Les clients et fournisseurs de démonstration sont facultatifs et explicitement fictifs :

```powershell
docker compose exec backend python -m app.cli seed-partners --confirm-fictitious
docker compose exec backend python -m app.cli cleanup-imports
```

La seconde commande simule le nettoyage de contenu temporaire expiré ; `--apply`
est une action opérateur distincte et conserve l’historique. Aucun fichier brut
d’import n’est stocké. `IMPORT_MAX_BYTES`, `IMPORT_MAX_ROWS` et
`IMPORT_EXPIRY_MINUTES` sont transmis par Compose avec des valeurs locales bornées.

Parcours manuel proposé : créer un client sans compte, associer explicitement
un CUSTOMER, créer deux fournisseurs, associer au même produit deux références
et un prix de référence avec unité. Vérifier archivage/réactivation, refus du
commercial sur fournisseurs/prix et absence des notes clients dans sa réponse API.
Télécharger le modèle, analyser le CSV valide-30, corriger les référentiels puis
confirmer ; vérifier le résultat et l’historique. Relancer en CREATE pour vérifier
les références ignorées, puis en UPDATE avec le seul nom coché. Contrôler que
codes internes, images, statut et unités restent inchangés. Tester erreur de fichier,
formule Excel, lot périmé et double confirmation, puis les exports filtrés.

Les tests ont une horloge d’authentification déterministe pour rester fiables
lors des pauses du poste ; les protections et durées de production ne changent pas.
La volumétrie utilise la base dédiée et annule les 4 001 produits après l’essai.
Résultats et limites : [PHASE_1B_REPORT.md](PHASE_1B_REPORT.md).
