# StockPilot AI · Architecture existante avant la Phase 3A

**Base examinée** · `1318f56a2a93e4e39a6e1d8a6b02c09aab4b96c9`, branche `main`. Étude sur les fichiers versionnés, les configurations et les résultats antérieurs. L’état instantané des conteneurs ne fait pas partie de l’observation. Le dernier profil principal qualifié dans le rapport de rotation sert de référence d’exploitation.

## Pile principale

```mermaid
flowchart LR
    U["Navigateur"] --> F
    subgraph MAIN["Compose principal stockpilot-ai-pgvector"]
        F["Frontend React servi par Nginx"] -->|"HTTP /api/v1 sur web"| B["FastAPI · monolithe modulaire"]
        B -->|"SQLAlchemy et psycopg sur internal"| PG["PostgreSQL · données métier"]
        B --> M["Volume images produits"]
        B --> D["Volume documents"]
        W["Worker OCR · profil documents optionnel"] -->|"File et résultats SQL sur internal"| PG
        W -->|"Originaux et aperçus"| D
        Q["Qdrant · profil ai optionnel sans client applicatif"]
    end
```

Nginx sert le bundle React et transmet le trafic API à `backend:8000`. Les ports du frontend, du backend et de PostgreSQL sont publiés sur loopback. PostgreSQL rejoint le réseau interne et le réseau d’accès hôte. Le frontend et le backend partagent le réseau web. Le profil principal qualifié exploite PostgreSQL, l’API et le frontend. Le worker documentaire est défini sous un profil optionnel. L’application ne monte les routes `/documents` que si `DOCUMENTS_MODE` diffère de `disabled`. La configuration par défaut désactive aussi le rapprochement documentaire et laisse vide l’URL d’encodeur. L’endpoint de recherche catalogue reste disponible sur la voie lexicale. Qdrant figure dans un profil optionnel, sans appel dans le parcours de recherche étudié. [Compose principal](../docker-compose.yml) · [Proxy Nginx](../frontend/nginx.conf) · [Démarrage FastAPI](../backend/app/main.py) · [Configuration](../backend/app/core/config.py) · [Dernière qualification principale](SECRET_ROTATION_REPORT.md#vérifications-après-reprise)

| Module | Responsabilité et dépendances observées |
| --- | --- |
| `auth` | Connexion, renouvellement, révocation, profil et comptes. Les routes protégées utilisent les dépendances d’identité et de permission partagées. |
| `catalog` | Produits, taxonomies, SKU, codes-barres, emballages, conversions, étiquettes et médias. Inclut rapprochement lexical, alias validés, recherche vectorielle et fusion. Le rapprochement joint les références de `partners`. |
| `partners` | Clients, fournisseurs et associations fournisseur–produit. Les associations réutilisent les modèles de produits et de conditionnements. |
| `stocks` | Emplacements, soldes, opérations, mouvements, réservations, inventaires et seuils. Utilise catalogue et partenaires dans les transactions et réutilise les formats de transfert. |
| `transfers` | Modèles, prévisualisation et confirmation d’import, lots et exports. Appelle les services catalogue et partenaires et délègue les imports de stock au module `stocks`. |
| `documents` | Admission, originaux, file durable, extraction, contrôles et revue. Réutilise les permissions de `auth` et les objets de `catalog` pour rapprochement et alias. |
| `app/ai` et `ai_lab` | `app/ai` porte un document de cadrage. `ai_lab` contient les campagnes, leurs artefacts et le serveur d’encodage de recette. Le pilote sélectif 2D est une référence de recherche avec NO-GO applicatif. |

Le découpage métier repose sur des appels Python, des modèles ORM et une chaîne Alembic communs. Par exemple, la confirmation documentaire relit le catalogue, contrôle les contradictions, peut enregistrer un alias avec `catalog.write`, incrémente la version de revue et écrit sa trace dans la même transaction. Cette frontière est plus coûteuse à distribuer qu’un appel d’encodage. [Routeur v1](../backend/app/api/v1/router.py) · [Service de stock](../backend/app/modules/stocks/service.py) · [Imports](../backend/app/modules/transfers/service.py) · [Revue catalogue](../backend/app/modules/documents/catalog_review.py) · [Rapport 2D](PHASE_2D_REPORT.md)

## Identité, données et exécution

- **Identité web.** React conserve le jeton d’accès en mémoire. Le backend signe un JWT HS256 limité à l’audience `stockpilot-web` puis vérifie en base l’utilisateur actif et la session non révoquée. Les mots de passe sont vérifiés avec Argon2id. Le cookie de renouvellement est HttpOnly et SameSite Strict. Le renouvellement et la déconnexion vérifient le jeton CSRF lié à la session. Les permissions sont décidées côté serveur. `CUSTOMER` a un ensemble de permissions vide. Sur Documents, un administrateur accède à l’ensemble du périmètre autorisé par son rôle et les autres gestionnaires à leurs propres pièces. [Client web](../frontend/src/services/client.ts) · [Sécurité des jetons](../backend/app/modules/auth/security.py) · [Permissions](../backend/app/modules/auth/permissions.py) · [Routes d’authentification](../backend/app/modules/auth/routes.py) · [Accès documentaire](../backend/app/modules/documents/service.py)
- **PostgreSQL.** Le moteur SQLAlchemy est partagé par processus, avec cinq connexions en pool, cinq connexions supplémentaires possibles et trois secondes pour l’attente du pool et le délai SQL. Le Compose principal fournit le même jeu de paramètres PostgreSQL à l’API et au worker optionnel. La séparation API, worker, indexeur et migrateur à privilèges bornés a été exercée en 2C.1. Le démarrage vérifie la révision et la disponibilité métier. La capacité documentaire possède son propre contrôle de schéma et de heartbeat. [Session SQL](../backend/app/db/session.py) · [Contrat de schéma](../backend/app/db/schema.py) · [Santé](../backend/app/api/v1/health.py) · [Provisionnement 2C.1](../scripts/phase2c1_recipe.py)
- **OCR.** L’API inspecte l’original dans un sous-processus borné, enregistre sa provenance et place la pièce dans la file PostgreSQL. Le worker réclame une pièce sous verrou avec `SKIP LOCKED`, traite texte PDF natif ou image rasterisée et appelle Tesseract au besoin. Il publie l’extraction et les aperçus sous contrôle du bail et de la tentative courante. Les droits du propriétaire sont vérifiés à la prise et à la publication. Une demande de traitement sans heartbeat récent reçoit `503`. Les revues existantes suivent les droits du module et son mode disponible. [Admission](../backend/app/modules/documents/routes.py) · [File](../backend/app/modules/documents/queue.py) · [Worker](../backend/app/modules/documents/worker.py) · [Décodage](../backend/app/modules/documents/decode.py) · [Disponibilité](../backend/app/modules/documents/availability.py)
- **Recherche.** `PostgresCandidates` exploite références, alias, désignations, trigrammes et termes. `intelligent_match` calcule d’abord la voie lexicale, saute l’encodage pour une référence exacte et ajoute, lorsqu’il est configuré, E5 et la fusion RRF. L’API garde la session SQL utilisée pour lire les candidats et les vecteurs pendant l’appel HTTP à l’encodeur. Une attente de 350 ms et quatre places par processus bornent le chemin interactif. Les cas d’index vide, saturation, indisponibilité et timeout peuvent conserver le résultat lexical. [Source lexicale](../backend/app/modules/catalog/match_repository.py) · [Client d’encodage et fusion](../backend/app/modules/catalog/intelligent_search.py) · [Recherche pgvector](../backend/app/modules/catalog/vector_search.py)

## Recettes et laboratoire

```mermaid
flowchart LR
    subgraph R["Recettes 2A.3, 2B et 2C.1 · périmètres isolés"]
        F["React et Nginx de recette"] --> A["API FastAPI · Documents et catalogue"]
        A -->|"Revue, lexical et pgvector"| P["PostgreSQL de recette avec pgvector"]
        A --> V["Volumes documentaires de recette"]
        W["Worker OCR"] --> P
        W --> V
        A -->|"HTTP /encode · 2B et 2C.1"| E["E5 CPU · réseau d’inférence privé"]
        I["Indexeur · profil index 2C.1"] --> P
        I -->|"HTTP /encode en lots"| E
    end
    subgraph L["Pilote 2D · réseau interne et services éphémères"]
        J["Processus de laboratoire · corpus synthétique"] -->|"Mesure en lecture seule après provisionnement"| T["PostgreSQL sur tmpfs"]
        J -->|"HTTP /encode"| K["E5 CPU"]
    end
```

La démo documentaire 2A.3 utilise la pile et les volumes isolés déclarés par son override. 2B ajoute l’encodeur CPU derrière un réseau privé. 2C.1 déclare une base distincte, des réseaux données et inférence, les trois identités SQL d’exécution et un profil d’indexation. L’encodeur reçoit des lots de textes par HTTP et retourne vecteurs et identité de modèle, sans base de données ni authentification utilisateur dans ce service. L’indexeur parcourt les produits, compare empreintes et espace E5, encode les sources modifiées puis publie sous verrou. Sa commande actuelle est explicitement bornée à la base de recette 2C.1. 2D réutilise des pièces techniques de cette recette dans un autre projet, avec un catalogue fictif, des partitions scellées et un rôle d’évaluation en lecture seule. [Démo documentaire](../ai_lab/configs/documents-demo.compose.yml) · [Override 2B](../ai_lab/configs/phase_2b/compose.yml) · [Compose 2C.1](../ai_lab/configs/phase_2c1/compose.yml) · [Serveur E5](../ai_lab/scripts/serve_retrieval_encoder.py) · [Indexeur](../backend/app/modules/catalog/reindex.py) · [Compose 2D](../ai_lab/configs/phase_2d/compose.yml)

| Environnement | Dépendances et frontières réutilisables |
| --- | --- |
| API et worker documentaire | Python 3.11, même verrou de dépendances FastAPI, SQLAlchemy, psycopg, Pillow et pypdfium2. Tesseract et ses langues français, arabe et orientation sont installés dans la cible worker. |
| Encodeur de recette | Image CPU séparée avec PyTorch, Transformers, NumPy, SentencePiece et sa propre version de Pillow. Chemin des modèles monté en lecture seule. L’interface HTTP est déjà un point d’isolation technique. |
| Expériences | Images PaddleOCR et llama.cpp CUDA, essais d’adaptation et poids locaux dans le laboratoire. |
| Interfaces Python | `CandidateSource` et `MatchInput` séparent recherche et décision. `TextEncoder`, `Space` et `Source` isolent encodage, identité de l’espace et contenu. `Extraction` et ses preuves structurent la publication documentaire. Ces interfaces restent internes au code, à l’exception de l’encodeur HTTP. |

[Image et dépendances backend](../backend/Dockerfile) · [Verrou backend](../backend/requirements.lock) · [Image E5 CPU](../ai_lab/configs/phase_2b/Dockerfile.cpu) · [Dépendances E5](../ai_lab/configs/phase_2b/requirements.txt) · [Contrat de rapprochement](../backend/app/modules/catalog/matching.py) · [Schémas documentaires](../backend/app/modules/documents/schemas.py)

## AUD-11 · Mesures et limites

| Mesure 2C.1 | Résultat | Seuil du dossier |
| --- | --- | --- |
| Recherche chaude, concurrence 4 | p95 **438 ms**, preuve sémantique sur **300/300** | p95 ≤ 250 ms et ≥ 95 % de preuves |
| Recherche chaude, concurrence 8 | p95 **485 ms**, **269/300** preuves et **31** replis de saturation | Profil de stress à suivre |
| Froid processus E5, 30 redémarrages | p95 **10,61 s** jusqu’à la première preuve, **517** sondes avec repli | Mesure distincte du nominal |
| `/stock/balances`, 120 mesures par configuration | p95 **17,19 → 80,05 ms**, soit **4,66 fois** la référence, sans erreur HTTP | p95 métier ≤ 110 % de référence |

La charge mixte combine OCR et quatre recherches simultanées. Le petit catalogue de recette, le recouvrement OCR variable et l’absence d’ablations empêchent d’attribuer la dégradation à une ressource ou à un composant précis. La durée de détention des connexions et des verrous, le pool, la CPU, la mémoire et les E/S restent des causes à mesurer. Les mesures du pilote 2D portent sur une autre expérience et un autre chemin d’appel. Le poste historiquement qualifié dispose d’un i7‑8850H, de 16 Gio de RAM et d’une Quadro P2000 de 4 Gio. Le moteur Docker disposait de 7,66 Gio visibles en 2.1. L’enveloppe disponible au prochain essai devra être relevée à ce moment. [Rapport 2C.1](PHASE_2C1_REPORT.md#6-mesures-et-index) · [Matrice AUD-11](PHASE_2C1_VALIDATION_MATRIX.json) · [Script de charge](../scripts/phase2c1_acceptance.py) · [Poste 2.1](PHASE_2_1_REPORT.md#3-configuration-matérielle-réelle)
