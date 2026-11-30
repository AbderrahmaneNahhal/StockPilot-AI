# StockPilot AI — Rapport de livraison Phase 1A

Validation locale du 30 novembre 2026. Version applicative : **0.2.0**.
Périmètre : authentification, utilisateurs et catalogue de fournitures scolaires
et bureautiques. La Phase 1B n’a pas été commencée.

Ce rapport inclut la revue de clôture et les tests manuels confirmés par le
propriétaire le 30 novembre 2026. Le [correctif de connexion](AUTH_LOGIN_FIX.md)
conserve le diagnostic historique du compte et de la récupération sécurisée.

## 1. Fonctionnalités réellement implémentées

- Connexion, profil, changement de mot de passe, renouvellement et déconnexion
  avec révocation serveur ; administration des utilisateurs et quatre rôles.
- Produits, catégories et marques : création, consultation, modification,
  archivage, recherche, filtres, tri et pagination serveur.
- SKU unique et stable ; variantes simples représentées par des SKU distincts.
- Conditionnements propres à chaque produit, référence unique, facteurs décimaux,
  calculs combinés et historique des changements. Aucun prix ni stock global.
- Codes fabricants conservés comme chaînes, validations de format et unicité ;
  codes internes Code 128 distincts, recherche exacte et étiquettes imprimables.
- Image principale protégée, validation réelle, remplacement, volume persistant
  et commande de contrôle des fichiers orphelins.
- Interfaces françaises intégrées à la charte existante : connexion, catalogue,
  fiches, formulaires, référentiels, utilisateurs, profil et navigation par rôle.

Les écrans des futurs modules restent explicitement « À venir ».

## 2. Architecture effectivement utilisée

Monolithe modulaire FastAPI / SQLAlchemy 2 / Pydantic / PostgreSQL, migrations
Alembic ; React 19 / TypeScript / Vite / Tailwind côté client. Les modules
`auth` et `catalog` séparent routes, schémas, modèles, services, permissions et
requêtes. Le socle de santé, les erreurs sanitisées et le proxy sont conservés.

JWT HS256 d’accès de 10 minutes en mémoire du navigateur ; session opaque
renouvelable jusqu’à 12 heures, cookie HttpOnly, rotation, protection CSRF.
Chaque accès privé contrôle utilisateur actif, rôle courant et session en base.
Argon2id pour les mots de passe. Détails : [AUTHENTICATION.md](AUTHENTICATION.md).

Nginx relaie les API en Docker ; Vite les relaie en développement natif.
Stockage des images local encapsulé, sans exposition statique publique.
MinIO, Qdrant et les composants IA ne sont pas activés.

## 3. Modèle relationnel et migration

Neuf tables ajoutées : `users`, `auth_sessions`, `login_buckets`, `audit_events`,
`categories`, `brands`, `products`, `product_packagings`, `barcodes`.
Les rôles sont des valeurs contrôlées par contrainte SQL, sans table superflue.

Relations, contraintes et diagramme Mermaid : [CATALOG.md](CATALOG.md).
Un produit appartient à une catégorie et éventuellement une marque, possède des
conditionnements, chacun portant ses codes-barres. Les sessions appartiennent
aux utilisateurs ; les événements d’audit conservent l’acteur et les changements.

Migration additive `5c644a5165ac`, après `0001_baseline`, avec clés étrangères,
unicité des SKU/codes/noms normalisés, facteurs positifs, référence unique par
index partiel et déclencheurs différés, index de recherche et extension `pg_trgm`.
La migration initiale est inchangée. Aucun reset de base ni retrait de volume.

```powershell
docker compose exec backend alembic upgrade head
docker compose exec backend alembic current
```

## 4. Fichiers créés et modifiés

Inventaire de clôture, hors fichiers locaux ignorés : **37 fichiers modifiés, 50 créés**.

Modifiés :

- `.env.example`
- `.gitignore`
- `README.md`
- `backend/.dockerignore`
- `backend/Dockerfile`
- `backend/alembic.ini`
- `backend/alembic/env.py`
- `backend/app/api/v1/health.py`
- `backend/app/api/v1/router.py`
- `backend/app/core/config.py`
- `backend/app/core/errors.py`
- `backend/app/main.py`
- `backend/app/modules/README.md`
- `backend/requirements-dev.lock`
- `backend/requirements-dev.txt`
- `backend/requirements.lock`
- `backend/requirements.txt`
- `backend/tests/test_database_integration.py`
- `backend/tests/test_health.py`
- `docker-compose.yml`
- `docs/ARCHITECTURE.md`
- `docs/BUSINESS_RULES.md`
- `docs/CAHIER_DES_CHARGES.md`
- `docs/DEVELOPMENT.md`
- `docs/ROADMAP.md`
- `frontend/nginx.conf`
- `frontend/package-lock.json`
- `frontend/package.json`
- `frontend/src/App.test.tsx`
- `frontend/src/App.tsx`
- `frontend/src/features/navigation.ts`
- `frontend/src/layouts/AppLayout.tsx`
- `frontend/src/main.tsx`
- `frontend/src/pages/Dashboard.tsx`
- `frontend/src/services/api.test.ts`
- `frontend/src/test/setup.ts`
- `frontend/vite.config.ts`

Créés :

- `backend/alembic/versions/5c644a5165ac_phase_1a_auth_catalog.py`
- `backend/app/cli.py`
- `backend/app/core/domain.py`
- `backend/app/core/middleware.py`
- `backend/app/core/models.py`
- `backend/app/modules/auth/models.py`
- `backend/app/modules/auth/permissions.py`
- `backend/app/modules/auth/repository.py`
- `backend/app/modules/auth/routes.py`
- `backend/app/modules/auth/schemas.py`
- `backend/app/modules/auth/security.py`
- `backend/app/modules/auth/service.py`
- `backend/app/modules/catalog/images.py`
- `backend/app/modules/catalog/labels.py`
- `backend/app/modules/catalog/models.py`
- `backend/app/modules/catalog/repository.py`
- `backend/app/modules/catalog/routes.py`
- `backend/app/modules/catalog/schemas.py`
- `backend/app/modules/catalog/service.py`
- `backend/tests/conftest.py`
- `backend/tests/test_auth.py`
- `backend/tests/test_catalog.py`
- `backend/tests/test_cli.py`
- `docs/AUTHENTICATION.md`
- `docs/AUTH_LOGIN_FIX.md`
- `docs/CATALOG.md`
- `docs/PHASE_1A_REPORT.md`
- `frontend/src/catalog.css`
- `frontend/src/components/ProductImage.tsx`
- `frontend/src/components/feedback.tsx`
- `frontend/src/features/auth/SessionContext.tsx`
- `frontend/src/features/auth/auth.test.tsx`
- `frontend/src/features/catalog/LabelPreview.tsx`
- `frontend/src/features/catalog/ProductDetail.tsx`
- `frontend/src/features/catalog/ProductForm.tsx`
- `frontend/src/features/catalog/catalog.test.tsx`
- `frontend/src/features/catalog/labels.test.tsx`
- `frontend/src/features/catalog/sku-cases.json`
- `frontend/src/features/catalog/validation.ts`
- `frontend/src/hooks/usePage.ts`
- `frontend/src/pages/Login.tsx`
- `frontend/src/pages/Products.tsx`
- `frontend/src/pages/Profile.tsx`
- `frontend/src/pages/Taxonomies.tsx`
- `frontend/src/pages/Users.tsx`
- `frontend/src/services/client.ts`
- `frontend/src/types/catalog.ts`
- `scripts/init_secrets.py`
- `scripts/prepare_test_database.py`
- `scripts/run_backend_tests.py`

Les fichiers `.env`, secrets, environnements, images, caches et artefacts de build sont exclus.

## 5. Endpoints disponibles

Préfixe `/api/v1` ; **22 chemins, 33 opérations HTTP**, documentés dans Swagger.

| Méthodes | Chemin après le préfixe | Usage |
| --- | --- | --- |
| GET | `/health`, `/ready` | Santé et disponibilité, publics |
| POST | `/auth/login` | Connexion limitée en fréquence |
| POST | `/auth/refresh` | Rotation de session avec CSRF |
| POST | `/auth/logout` | Révocation avec CSRF |
| GET, PATCH | `/auth/me` | Profil courant |
| POST | `/auth/password` | Changement et révocation des sessions |
| GET, POST | `/users` | Liste paginée et création administrative |
| GET, PATCH | `/users/{user_id}` | Consultation, rôle, activation et mot de passe |
| GET, POST | `/products` | Catalogue paginé et création |
| GET, PUT | `/products/{product_id}` | Fiche et modification agrégée des conditionnements |
| POST | `/products/{product_id}/archive` | Archivage |
| POST | `/products/{product_id}/convert` | Calcul et instantané des facteurs/versions |
| POST | `/products/{product_id}/packagings/{packaging_id}/barcodes` | Code fabricant |
| POST | `/products/{product_id}/packagings/{packaging_id}/barcodes/internal` | Code interne |
| GET | `/barcodes/lookup?value=...` | Produit et conditionnement exacts |
| POST | `/labels` | HTML et images Code 128, lot de 100 étiquettes maximum |
| GET, POST, DELETE | `/products/{product_id}/image` | Lecture privée, ajout/remplacement, retrait |
| GET, POST | `/categories` | Liste paginée, recherche et création |
| GET, PUT | `/categories/{item_id}` | Lecture, modification et statut actif/archivé |
| GET, POST | `/brands` | Liste paginée, recherche et création |
| GET, PUT | `/brands/{item_id}` | Lecture, modification et statut actif/archivé |

Swagger : <http://localhost:8000/docs>, aussi accessible par le proxy frontend.
Les autres routes sont privées ; 401/403 sont traités selon identité et droits.

## 6. Matrice des rôles et permissions

| Opération | ADMIN | STOCK_MANAGER | SALES_AGENT | CUSTOMER |
| --- | --- | --- | --- | --- |
| Session et profil personnel | Oui | Oui | Oui | Oui |
| Catalogue et référentiels actifs | Oui | Oui | Lecture | Non |
| Archives | Oui | Oui | Non | Non |
| Créer, modifier, archiver catalogue/référentiels | Oui | Oui | Non | Non |
| Ajouter des codes et écrire les images | Oui | Oui | Non | Non |
| Lire images, calculer conversions, imprimer | Oui | Oui | Actifs seulement | Non |
| Administrer comptes, rôles et activation | Oui | Non | Non | Non |
| Espace B2B commercial | Prévu | Prévu | Prévu | Prévu |

Les permissions sont appliquées côté backend et dans la navigation. Le dernier
administrateur actif ne peut pas être désactivé ni déclassé. La désactivation,
le changement de rôle ou de mot de passe invalident les sessions concernées.
Matrice détaillée : [AUTHENTICATION.md](AUTHENTICATION.md).

## 7. Démarrage exact sous Windows

Depuis PowerShell, Docker Desktop démarré :

```powershell
Set-Location C:\Users\HP\StockPilot-AI
# Interpréteur déjà présent sur ce poste ; ailleurs, py -3.11 convient.
$Python311 = "$env:LOCALAPPDATA\Python\pythoncore-3.11-64\python.exe"
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
& $Python311 scripts/init_secrets.py
docker compose config --quiet
docker compose up --build -d --wait
docker compose ps
```

Le générateur crée la clé privée uniquement si elle manque, sans l’afficher.
Il ne remplace pas `.env`. Frontend : <http://localhost:5173>.
Backend : <http://localhost:8000/api/v1/health>.
Mode natif et résolution du registre npm : [DEVELOPMENT.md](DEVELOPMENT.md).

## 8. Premier administrateur

```powershell
docker compose exec backend python -m app.cli bootstrap-admin
```

Saisir identifiant, nom affiché, mot de passe masqué de 12 caractères minimum
et confirmation. Aucun identifiant administrateur réel n’est livré ou prérempli.
La commande refuse de créer un second administrateur initial si un administrateur
actif existe. Une variable privée de processus `STOCKPILOT_ADMIN_PASSWORD` est
possible pour l’automatisation, jamais un argument en clair.

Le propriétaire a créé son administrateur et confirmé sa connexion dans les tests
manuels. Ne pas relancer le bootstrap pour ce compte existant. Les autres comptes
se créent dans Utilisateurs ; la récupération locale utilise `reset-password`
avec double saisie masquée, selon [AUTHENTICATION.md](AUTHENTICATION.md).

## 9. Données fictives et jeu volumineux

Commande facultative, uniquement en environnement `development` ou `test` :

```powershell
docker compose exec backend python -m app.cli seed-demo --confirm-fictitious
```

Elle génère 30 références `DEMO-*`, noms `[FICTIF]`, catégories/marques « Démo »,
codes fabricants et internes, plusieurs conditionnements et facteurs de carton
différents, produits actifs et archivés. Aucun compte, prix, stock ni historique
commercial. Une seconde exécution n’ajoute aucun doublon.

L’idempotence a été exécutée en test et dans la base de revue isolée.
Lors de la livraison initiale, la base principale était vide ; le propriétaire
a depuis créé ses propres produits de test. Ces données existantes sont conservées.
Le test volumineux crée **4 000 références synthétiques dans `stockpilot_test`**,
vérifie recherche et pagination puis annule la transaction ; aucune donnée de
performance n’est mélangée à la base principale.

## 10. Test manuel du catalogue et des codes-barres

Procédure reproductible complète dans [DEVELOPMENT.md](DEVELOPMENT.md).
Après connexion administrative :

1. Créer catégorie, marque et produit avec SKU unique, boîte de référence et
   carton dont le facteur est explicitement renseigné ; vérifier le refus des doublons.
2. Pour un carton de 20 boîtes, vérifier 3 cartons = 60 boîtes et
   2 cartons + 5 boîtes = 45 boîtes ; aucun mouvement commercial n’est enregistré.
3. Saisir un code fabricant avec zéros initiaux ou laisser vide pour un code SP-.
   Rechercher par nom, SKU, douchette clavier/Entrée et recherche exacte.
4. Prévisualiser les étiquettes seules et groupées ; imprimer à 100 %, sans
   ajustement, puis contrôler sur une vraie douchette et le papier retenu.
5. Ajouter/remplacer une image, contrôler les rôles, archiver et retrouver via filtre.

**Observations réellement effectuées :** parcours HTTP complet via proxy avec
compte fictif dans `stockpilot_review_test` : connexion/profil, liste de 30,
page de 20, création référentiels/produit, recherche exacte du bon conditionnement,
conversion de 45 boîtes, image privée, étiquette HTML/PNG, archivage, refresh,
logout et refus de l’ancien JWT. Tous ces contrôles ont réussi.

Chrome, après autorisation : connexion, catalogue, fiche et formulaire, calcul
de **2 cartons de 25 = 50 boîtes**, aperçu réel Code 128 et déconnexion observés.
La page de connexion a aussi été inspectée dans une fenêtre étroite. La revue
visuelle desktop est terminée ; aucun appareil mobile physique ni impression
papier/douchette réelle n’a été testé. Les PNG sont décodés par logiciel dans les tests.

Serveurs temporaires 8001/5174 arrêtés, compte QA fictif désactivé et sessions
révoquées dans la seule base de revue, conservée sans suppression à l’issue de
la revue initiale. Le service principal reste accessible sur 5173.

### Validation manuelle confirmée par le propriétaire

Les parcours suivants ont été testés avec succès dans l’interface avant cette
revue de clôture : connexion administrateur, création de catégories, marques et
produits, persistance PostgreSQL, boîte/carton, génération des codes internes,
recherche exacte, export PDF des étiquettes, images, modification, archivage et
restrictions visibles du rôle SALES_AGENT. Ce sont des résultats **rapportés par
le propriétaire**, distincts des essais automatisés de l’agent.

### Corrections et vérifications de clôture

- **SKU :** `STY-BIC-001`, `STY_BIC_001` et `STYBIC001` sont acceptés.
  Identique côté formulaire et API : 2–64 caractères, premier alphanumérique,
  lettres/chiffres/tiret ASCII/underscore ; majuscules et nettoyage des extrémités.
  Chaîne JS explicite pour le pattern HTML, contrôle avant envoi et tests communs
  sur le champ HTML rendu et les requêtes HTTP, y compris bornes et doublons.
  Aucune modification des SKU déjà enregistrés.
- **Diagnostic du refus initial :** les expressions précédentes, le backend et
  le bundle réellement servi acceptaient déjà le tiret ASCII dans la valeur
  exacte `STY-BIC-001`. Le refus signalé n’a donc pas été reproduit et ne peut pas
  être attribué avec certitude à un échappement incorrect. Des écarts de
  normalisation étaient présents : le frontend passait en majuscules alors que
  l’API refusait les minuscules, et le formulaire ne nettoyait pas les espaces
  au moment de la saisie. Ils sont corrigés. Sans la requête ou le message natif
  de l’incident initial, sa cause historique exacte reste indéterminée.
- **Impression :** choix A4, thermique 80 × 45 et 100 × 50 mm ; pagination A4
  explicite, une étiquette par page thermique, dimensions physiques préservées,
  zones de silence 3 mm et marge intérieure 3 mm. Refus 422 d’un code trop large,
  sans réduction ni troncature. Le bouton attend le nouveau document et refuse
  l’impression d’un ancien aperçu après une erreur de format.
- **SALES_AGENT côté API :** POST produit, PUT produit et POST archivage refusés
  en 403 ; liste, création, consultation et modification des utilisateurs,
  désactivation d’un administrateur et auto-attribution du rôle ADMIN également
  refusées en 403. Les tests contrôlent l’absence de modification des données.
- **Déconnexion :** session révoquée en PostgreSQL, cookies supprimés ; anciens
  JWT, y compris avant rotation, refusés en 401 sur profil et catalogue. Un
  rejeu du refresh avec son CSRF sauvegardé est également refusé en 401.

La revue visuelle supplémentaire dans Chrome n’a pas pu être achevée, la fenêtre
ayant été minimisée pendant l’essai ; aucun résultat d’aperçu papier n’est revendiqué.
Le serveur statique temporaire de documents fictifs a été arrêté.
Réglages d’impression et validation matérielle : [CATALOG.md](CATALOG.md).

## 11. Résultats réels des tests

| Vérification exécutée | Résultat |
| --- | --- |
| Backend complet, PostgreSQL dédié | **75 tests réussis** |
| Frontend Vitest, cinq fichiers | **34 tests réussis** |
| TypeScript et build Vite final | Réussis en natif et dans Docker |
| `pip check` | Aucune dépendance cassée |
| `npm audit` via registre Yarn | 0 vulnérabilité signalée |
| Régression Phase 0 | Santé, readiness, erreurs, CORS, OpenAPI et socle UI conservés |
| `git diff --check` | Aucun défaut d’espacement |

Backend : authentification, tokens invalides/expirés, révocation, désactivation,
RBAC, CSRF/rotation, cookies de production, limitation des tentatives, protection
du dernier administrateur et absence de secrets dans les réponses ; catalogue,
contraintes SQL, références/conversions, doublons/validations de codes,
recherche volumineuse, images, étiquettes décodées par ZXing, bootstrap et seed.
Frontend : connexion/session, gardes de routes, rôles, erreurs, formulaires,
conditionnements, catalogue, recherche et pagination.

Un avertissement de dépréciation HTTPX/Starlette TestClient subsiste dans la suite
backend ; il n’est pas un échec. Les assertions Phase 0 suivent désormais la
version 0.2.0 et le head Alembic courant. Les premiers lancements natifs ont
nécessité les permissions de lecture usuelles d’esbuild et `npm.cmd` à cause de
la politique PowerShell ; les relances autorisées ont réussi sans changement système.

Reproduction depuis la racine :

```powershell
.\backend\.venv\Scripts\python.exe scripts/prepare_test_database.py
.\backend\.venv\Scripts\python.exe scripts/run_backend_tests.py
Set-Location frontend
npm.cmd test
npm.cmd run typecheck
npm.cmd run build
```

## 12. Docker et PostgreSQL

`docker compose config --quiet` et validation du profil optionnel réussis.
Build final et `docker compose up -d --build --wait` réussis ; backend, frontend
et PostgreSQL **healthy**, ports publiés uniquement sur `127.0.0.1`.
Volumes PostgreSQL conservés ; volume `product_images` persistant, écriture par
l’utilisateur applicatif non root et lecture du secret monté vérifiées.

Migrations appliquées sur PostgreSQL réel, développement et tests au head
`5c644a5165ac`. Aucune migration de clôture nécessaire ; la baseline historique
est inchangée. Les tests écrivent uniquement dans la base dédiée et annulent
leurs transactions. Les comptes, produits et volumes de développement existants
n’ont été ni supprimés ni réinitialisés.

HTTP 200 réellement reçus sur `/api/v1/health`, `/api/v1/ready`, `/docs` et
`/openapi.json`, directement sur 8000 et à travers Nginx sur 5173.
Catalogue sans authentification : 401 vérifié. Aucun service IA activé.

## 13. Audit de sécurité final

Contrôle des sources suivies et nouvelles non ignorées, des configurations,
de la documentation et du build frontend : aucun secret réel détecté.
À la clôture : **61 fichiers de l’index et 111 fichiers du répertoire de travail**
examinés, sans résultat suspect. Aucun changement n’a été ajouté à l’index.
Recherche de signatures de tokens fournisseurs, clés privées, JWT littéraux,
URLs avec identifiants et fichiers sensibles ; recherche exacte de la clé JWT
locale et des éventuelles valeurs privées locales dans les sources et le build.

- `.env` réel ignoré, absent des fichiers suivis, empreinte identique à celle
  relevée avant l’audit Phase 0 : son contenu n’a pas été remplacé.
- `.secrets/jwt.key` ignoré et absent des sources ; aucune clé JWT publique de secours.
- `.env.example`, secours Compose et configuration backend : exemples publics
  fictifs de développement explicitement identifiés. Les mots de passe de tests
  sont des données synthétiques, pas des comptes utilisables dans la base principale.
- Aucune donnée commerciale réelle, clé API ni credential administrateur livré.
- Vite refuse les chemins `.env` et clé locale (403 observés) ; restrictions
  explicites supplémentaires sur fichiers privés.
- Argon2id, JWT vérifiés, révocation immédiate, accès images authentifié,
  validation du contenu et taille, CSRF et limites des requêtes en place.

**Conclusion pour Git : les sources examinées peuvent être commit/push du point
de vue des secrets détectés.** L’index ne contient actuellement aucun changement
préparé : contrôler le diff indexé après votre propre `git add`. L’audit par
signatures et comparaison locale ne constitue pas une garantie absolue contre
toute vulnérabilité. Aucun commit ni push n’a été effectué.

## 14. Limites, décisions et hypothèses

- Impression physique et scan matériel à valider avec les étiquettes et la douchette
  du grossiste ; Code 128 interne explicitement non GS1. A4 : 80 × 45 mm ou
  190 × 45 mm pour les codes longs ; thermique : 80 × 45 / 100 × 50 mm.
  Désactiver les en-têtes/pieds de page et vérifier le pilote à 100 % ; le PDF
  réussi ne constitue pas une preuve de qualité d’impression ni de scan physique.
- Catégories plates pour cette phase ; hiérarchie à confirmer sur le catalogue réel.
- Boîte de référence par défaut ; autres unités configurables sauf vente à la pièce.
  La référence et l’unité d’un conditionnement existant restent stables pour
  préserver les futures quantités historiques. Facteurs/version audités ; les
  transactions futures devront persister les instantanés retournés.
- Validation sur 4 000 références et pagination, sans promesse de temps de réponse
  ni essai de charge représentatif d’une exploitation multi-utilisateur.
- MFA, remise sécurisée des mots de passe et politique organisationnelle de
  récupération d’administrateur à définir. La récupération locale par CLI masquée
  est disponible ; aucun compte administrateur par défaut.
- La limite IP agrège les connexions derrière le proxy local ; les rotations de
  refresh entre onglets peuvent nécessiter une reconnexion. Détails documentés.
- Configuration Docker réservée au développement localhost ; un déploiement public
  devra définir HTTPS, secrets, sauvegardes et exploitation adaptés.
- Stocks, prix clients, achats/ventes, partenaires, B2B, Flutter, OCR, RAG et agents
  restent hors périmètre. Aucun faux module commercial ou IA n’a été ajouté.

## 15. État Git

Branche `main`, dernier commit inchangé :
`007b935 feat: initialize StockPilot AI architecture and infrastructure`.
Les changements Phase 1A sont locaux, non indexés. Aucun commit, push,
changement de branche ou publication n’a été effectué. `.env` et les secrets
locaux restent exclus ; le rapport Phase 0 est conservé comme historique.

## 16. Recommandations pour la Phase 1B

Préparer les entités clients et fournisseurs avec identifiants stables, validation
et archivage, droits backend, migration additive et tests isolés. Confirmer avec
le grossiste les informations utiles, doublons, contacts et règles d’accès.
Remplacer ensuite la référence fournisseur provisoire par une relation dédiée,
sans casser les SKU, conditionnements ou codes existants. Garder tarification,
transactions et stocks dans leurs phases prévues. **Aucune implémentation Phase 1B
n’a été engagée.**
