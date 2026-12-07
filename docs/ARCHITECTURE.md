# Architecture technique

La version courante est **0.4.0, Phase 1C**. Le module `stocks` complète les
modules existants ; voir [son modèle et ses transactions](STOCK_MANAGEMENT.md).
Neuf tables `stock_*` sont ajoutées par `c3dd31a7f104` après `b2aa0cb28c92`.
Registre et audit sont atomiques avec les soldes. Les mouvements, opérations et
libérations validés sont immuables par trigger PostgreSQL. Les écritures passent
par des services réutilisables, sans accès direct d’une future IA aux soldes.
Les métriques logistiques sont calculées ; aucun service IA supplémentaire n’est lancé.

## Architecture effectivement implémentée

Un seul backend FastAPI et une seule base PostgreSQL : monolithe modulaire.
Le frontend est une SPA React/TypeScript. Les modules `auth` et `catalog` contiennent
routes, services, permissions, modèles, schémas et accès aux données. Les modules
`partners` et `transfers` réutilisent ces frontières en Phase 1B. Aucun
microservice, moteur d’agents ou modèle IA n’est installé. La Phase 0 est conservée.

```mermaid
flowchart TB
    UI[React · interface française] --> HTTP[Service HTTP · health / ready]
    HTTP --> Proxy[Proxy Vite local / Nginx Docker]
    Proxy --> Routes[FastAPI /api/v1]
    Routes --> Probe[Contrôle SQL SELECT 1]
    Probe --> Engine[SQLAlchemy 2 / Psycopg 3]
    Engine --> PG[(PostgreSQL 17 · pgvector · pg_trgm)]
    Settings[Pydantic Settings · environnement] --> Routes
    Settings --> Engine
    Alembic[Alembic · baseline] --> PG
```

| Couche | Emplacement | Responsabilité actuelle |
| --- | --- | --- |
| API | `backend/app/api/v1/` | Contrats health/ready, statuts HTTP |
| Configuration | `backend/app/core/` | Settings, CORS, logs et erreurs |
| Persistance | `backend/app/db/` | Engine, sessions et métadonnées |
| Migrations | `backend/alembic/` | Baseline et environnement de migration |
| Interface | `frontend/src/layouts`, `pages`, `components` | Navigation et présentation |
| État distant | `frontend/src/services`, `hooks`, `types` | Fetch réel, délai maximal et polling |
| Modules futurs | `backend/app/modules`, `ai` | Contrats d’extension documentés |

Les petits sous-dossiers Python sont des namespaces ; `app` dispose d’un
`__init__.py`. Les tables Phase 1A sont `users`, `auth_sessions`, `login_buckets`,
`audit_events`, `categories`, `brands`, `products`, `product_packagings` et
`barcodes`, en plus de `alembic_version`. Les extensions 1B et 1C sont décrites
plus bas. Aucune création automatique de schéma par SQLAlchemy. Migration additive `5c644a5165ac`, baseline
inchangée. Voir [le diagramme entité-relation](CATALOG.md).

## Santé et disponibilité

`GET /api/v1/health` confirme uniquement le processus API, sans accès SQL.
`GET /api/v1/ready` effectue `SELECT 1` via une vraie connexion PostgreSQL.
Une erreur SQLAlchemy donne 503 et `{"status":"not_ready","database":"down"}`,
sans URL de connexion ni détails sensibles. Une connexion réussie donne 200,
`ready/up`. Les délais de connexion et de requête SQL sont bornés à trois secondes.
La readiness n’affirme pas que MinIO, Qdrant ou les modules métier sont prêts.

Le frontend interroge les deux endpoints au chargement, toutes les 30 secondes
et à la demande. Délai réseau maximal de six secondes, annulation au démontage
et rejet des réponses JSON ne respectant pas le contrat. Un échec HTTP ou réseau
ne produit jamais un état positif. Les statuts API et base sont distincts.

## Infrastructure

```mermaid
flowchart LR
    Host[Hôte Windows · localhost] -->|5173 configurable| FE[Frontend Nginx]
    Host -->|8000 configurable| BE[Backend FastAPI]
    Host -->|5432 configurable| PG[(PostgreSQL 17 · pgvector)]
    FE -->|réseau web /api| BE
    BE -->|réseau interne| PG
    BE -.-> Q[Qdrant · profil ai]
    BE -.-> M[MinIO · profil ai]
    PG --- PV[(Volume PostgreSQL)]
    Q --- QV[(Volume Qdrant)]
    M --- MV[(Volume MinIO)]
```

Les ports hôtes sont limités à `127.0.0.1`. Le réseau `internal` est isolé et
le frontend ne rejoint que `web`. Un réseau bridge `host_access` permet aux services
de stockage de publier leurs ports sur localhost, y compris sous Docker Desktop,
sans connecter le frontend à la base. Le backend rejoint `internal` et `web` ; il pourra
plus tard joindre une API IA externe. MinIO et Qdrant sont optionnels sous le profil
`ai`, avec volumes persistants. L’application actuelle n’appelle aucun des deux.
Le healthcheck Qdrant n’est pas défini ici : son image minimale ne garantit pas
un client HTTP embarqué ; tester `/readyz` depuis l’hôte lors de son activation.
MinIO utilise son endpoint live et PostgreSQL `pg_isready`. Le backend contrôle
la readiness SQL et Nginx son endpoint `/healthz`.

MinIO est préparé par `infra/minio/Dockerfile`, avec compilation de la release
source `RELEASE.2025-10-15T17-29-55Z`, après échec des images historiques.
La [release officielle](https://github.com/minio/minio/releases/tag/RELEASE.2025-10-15T17-29-55Z)
prescrit la compilation depuis les sources. Le [dépôt communautaire](https://github.com/minio/minio)
est archivé depuis le 25 avril 2026 : réévaluer le support du stockage S3 avant
activation sur le terrain. Ce build optionnel n’a pas été exécuté en Phase 0 ;
il n’ajoute aucune dépendance ni compilation au démarrage standard.

Le projet Compose `stockpilot-ai-pgvector` utilise PostgreSQL 17.12 Debian,
avec pgvector 0.8.7 et pg_trgm 1.6. Son image est épinglée par digest et
ses volumes PostgreSQL et médias portent le nom du nouveau projet.
L’ancien projet Alpine reste arrêté avec ses propres volumes.

Les migrations s’appliquent explicitement via `alembic upgrade head`.
Compose attend la santé PostgreSQL, vérifie le schéma avec
`alembic current --check-heads` et lance Uvicorn. Le frontend attend
la readiness backend. `backend/alembic/versions/` porte un seul graphe
incluant `a21e5173b804`. Le backend s’exécute avec un utilisateur non root.
Nginx sert le build et relaie les API et Swagger.
[Bascule et volumes](PHASE_2_3_REPORT.md)

## Choix techniques

- Python 3.11 et pile synchrone SQLAlchemy/Psycopg : support CPU, simplicité,
  endpoints synchrones exécutés par FastAPI hors boucle événementielle.
- Pydantic Settings : `.env` racine, priorité aux variables de processus,
  validation et `SecretStr` pour limiter les divulgations accidentelles.
- SQLAlchemy 2.0 maintenu et Alembic : API typée et migrations révisables.
- React/Vite/Tailwind : interface modulaire, compilation TypeScript stricte.
  Navigation hash suffisante pour les écrans de Phase 0, sans routeur additionnel.
- Proxy de même origine : pas d’URL Docker interne exposée au navigateur ;
  les ports hôtes peuvent changer sans recompiler l’interface Docker.
- Verrous de versions : `requirements.lock` pour le runtime, `requirements-dev.lock`
  pour les tests et `package-lock.json` pour npm. Contraintes de versions dans les
  fichiers sources ; rafraîchissement volontaire suivi des tests.
- PostgreSQL 17 retenu pour un volume de données au chemin explicite et connu.
  Les services IA ne sont pas installés comme dépendances Python en Phase 0.

## Sécurité actuelle et cible

CORS local sans wildcard, origines explicites, cookies autorisés pour le
renouvellement de session, méthodes REST et header CSRF explicitement autorisés.
Les logs incluent
méthode, chemin sans query string, statut, durée et identifiant de requête ; pas
de corps, headers d’authentification ou paramètres SQL. Les erreurs inattendues
renvoient un message générique et un identifiant. Ce journal technique ne remplace
pas le futur journal d’audit métier.

JWT/RBAC est **implémenté en Phase 1A** : contrôle de l’utilisateur actif et de la
session en base à chaque requête, permissions côté serveur et limitation du client
à son propre profil. [Stratégie et matrice](AUTHENTICATION.md). Le futur espace B2B
exigera aussi des tests de non accès croisé aux commandes/prix/créances. TLS et
sauvegarde/restauration restent nécessaires avant tout déploiement terrain.
Les mots de passe d’exemple servent exclusivement au développement local.
Un mot de passe inclus dans une URL doit être encodé ; la composition automatique
Compose suppose des identifiants de développement sans caractères réservés.

## Extensions métier et IA prévues

```mermaid
flowchart LR
    Actors[Web / Flutter / B2B / outils IA] --> API[API authentifiée]
    API --> Auth[Identité + permissions + périmètre client]
    Auth --> Services[Services métier transactionnels]
    Services --> Repo[Accès aux données]
    Repo --> PG[(PostgreSQL)]
    AI[LLM / LangGraph / MCP] --> Tools[Outils dédiés et autorisés]
    Tools --> Auth
    AI --> Review[Propositions à valider]
    Review --> Human[Validation humaine]
    Human --> API
```

Les routes valideront les schémas, les services porteront les invariants et
transactions, les repositories exécuteront les requêtes. Pour les stocks,
verrouillage transactionnel, réservations, idempotence et audit seront traités
ensemble dès la Phase 1. Les outils IA ne contourneront aucun service métier.
RAG filtré par autorisation avant récupération, sources visibles et contenu
documentaire traité comme non fiable face aux instructions injectées.
Factures/OCR resteront des propositions jusqu’à confirmation humaine.
LangChain, LangGraph, MCP, OCR/VLM, embeddings, Recharts, Flutter et scikit-learn
seront ajoutés au premier cas d’usage utile, avec fournisseurs configurables.

## Références techniques

Versions et compatibilités consultées le 30 novembre 2026 :
[FastAPI, notes de version](https://fastapi.tiangolo.com/release-notes/),
[SQLAlchemy, versions maintenues](https://www.sqlalchemy.org/download.html),
[dialecte PostgreSQL/Psycopg](https://docs.sqlalchemy.org/en/20/dialects/postgresql.html).
Les versions réellement résolues sont celles des fichiers de verrouillage.

## Extensions effectivement livrées en Phase 1A

- JWT HS256 avec clé aléatoire privée, Argon2id, sessions/limitation de connexion
  PostgreSQL, refresh rotatif HttpOnly et contrôle CSRF. Aucun Redis nécessaire.
- Transactions métier dans les services ; collisions SQL renvoyées en 409, pas
  de détails de base retournés au client. Erreurs 422 sans copie des entrées secrètes.
- Conditionnements versionnés et audit avant/après. Index partiel unique et
  triggers différés PostgreSQL imposant exactement une référence par produit.
- Index GIN `pg_trgm` pour les noms, index uniques SKU/code et clés étrangères.
  Recherche, tri et pagination au serveur, taille de page bornée à 100.
- Images privées validées par Pillow, transcodées sans métadonnées, fichiers
  nommés par UUID ; aucune publication statique des fichiers. Volume `product_images`.
- Corps HTTP borné à 6 Mo avant parsing, image bornée à 5 Mo. Nginx dispose de la
  même limite globale et d’une résolution DNS permettant de recréer le backend.
- Clé JWT montée via secret Compose ; aucun secret embarqué dans une image.
  Les tests d’intégration utilisent une base dédiée `*_test` et des rollbacks.

## Extension effective Phase 1B

Migration additive `b2aa0cb28c92`, quatre tables supplémentaires : `customers`,
`suppliers`, `product_suppliers`, `import_batches`. Les migrations Phase 0/1A
restent inchangées. Une unicité composite ajoutée à `product_packagings` permet
de garantir qu’un conditionnement fournisseur/prix appartient au bon produit.

```mermaid
erDiagram
    USERS o|--o| CUSTOMERS : "compte CUSTOMER facultatif"
    USERS ||--o{ IMPORT_BATCHES : "lots privés"
    PRODUCTS ||--o{ PRODUCT_SUPPLIERS : "références"
    SUPPLIERS ||--o{ PRODUCT_SUPPLIERS : "fournit"
    PRODUCT_PACKAGINGS o|--o{ PRODUCT_SUPPLIERS : "unité fournisseur et prix"
    CUSTOMERS {
        uuid id PK
        string code UK
        uuid user_id FK,UK
        string classification
        decimal credit_limit
        boolean is_active
        int version
    }
    SUPPLIERS {
        uuid id PK
        string code UK
        string country
        boolean is_active
        int version
    }
    PRODUCT_SUPPLIERS {
        uuid id PK
        uuid product_id FK
        uuid supplier_id FK
        string reference
        uuid packaging_id FK
        decimal last_purchase_price
        uuid price_packaging_id FK
        boolean is_preferred
    }
    IMPORT_BATCHES {
        uuid id PK
        uuid user_id FK
        string status
        string integrity
        datetime expires_at
        json payload
        json report
        json result
    }
```

Les contacts et montants ne sont pas copiés dans les logs applicatifs. Les réponses
SALES_AGENT sont projetées côté backend ; les conditions fournisseurs sont dans
des routes séparées protégées. Des triggers empêchent le changement de rôle
incompatible d’un compte associé à un client.

Le module `transfers` lit CSV/XLSX en mémoire, construit un lot signé sans écriture
métier, puis applique les services du catalogue sous transaction après confirmation.
L’empreinte des tables détecte les changements depuis l’aperçu. Les écritures
concurrentes sont verrouillées pendant l’exécution, les codes internes restent
protégés par l’unicité PostgreSQL ; un registre local sous ce verrou et des flush
par groupes de 200 évitent les lectures/flush répétés à chaque allocation.

Les fichiers bruts ne persistent pas. Les lignes temporaires sont effacées après
succès/échec transactionnel et les lots périmés ont une commande de nettoyage.
L’historique conserve compteurs et résultats privés. Pas de Celery, Kafka, LLM,
stock, MinIO ou Qdrant activé. Les délais proxy/HTTP sont bornés mais adaptés aux
imports synchrones (15 minutes) et exports (5 minutes).
