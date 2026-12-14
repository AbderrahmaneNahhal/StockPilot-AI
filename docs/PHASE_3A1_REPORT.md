# StockPilot AI · Qualification des fondations 3A.1

**GO pour les fondations 3A.1 en recette fictive. NO-GO pour l’activation sur la pile principale.** Le service de contrôle démarre sans le backend métier. Le scénario fictif a été exécuté par les deux adaptateurs sur la même recette Docker, puis l’arrêt effectif de l’IA a laissé les fonctions métier testées disponibles. AUD‑11 reste ouvert.

## Architecture exécutée

```mermaid
flowchart LR
    subgraph Lab["Projet Compose stockpilot-phase3a1 · aucun port hôte"]
        Probe["Harnais de qualification"]
        Business["Business FastAPI · adaptateur HTTP"]
        Local["Business FastAPI · adaptateur en processus"]
        AI["AI FastAPI · contrôle et fixture"]
        subgraph PG["PostgreSQL 17 · instance isolée"]
            BDB[("stockpilot")]
            ADB[("stockpilot_ai")]
            Provision[("stockpilot_phase3a1_control")]
        end
        Jobs["Provisionnement et migrations"]
        Probe -->|"HTTP et JWT web"| Business
        Probe -->|"HTTP et JWT web"| Local
        Probe -->|"Sondes de contrat"| AI
        Business -->|"Réseau control · HTTP et délégation Ed25519"| AI
        Business -->|"Réseau business_data"| BDB
        Local -->|"Réseau business_data"| BDB
        AI -->|"Réseau ai_data · registre de rejeu"| ADB
        Jobs --> Provision
        Jobs --> BDB
        Jobs --> ADB
    end
```

- `services/ai/` contient l’application FastAPI, la configuration, l’API privée, le stockage de rejeu, la migration et les tests. Les ports de récupération, d’outils métier et d’inférence restent des interfaces. La recette exécute la fixture `FICTIF-01` sans corpus indexé, moteur E5, LLM, LangGraph ni MCP.
- `packages/contracts/` expose les modèles Pydantic et le port `AnswerService`. `packages/answer_service/` contient le noyau fictif commun et son adaptateur HTTP. `packages/interservice/` porte les deux profils de délégation. Les applications n’importent ni le code ni l’ORM de l’autre.
- Le Business Service détient les droits utilisateur et construit le périmètre de la requête. Il restitue sa connexion PostgreSQL avant l’appel privé, puis revérifie la session et les autorisations. Par défaut, `AI_ANSWER_MODE=disabled` et la façade est absente. Les modes `http` et `in_process` exigent `APP_ENV=test`.
- Le processus IA utilise CPython 3.11 et son propre environnement virtuel, avec FastAPI, Uvicorn, Pydantic, psycopg et les bibliothèques PyJWT et cryptography. Les dépendances directes et transitives sont épinglées et `pip check` a réussi. L’image ne contient ni PyTorch, ni CUDA, ni poids de modèles. Le Business de recette réutilise l’image locale qualifiée de 2C.1 et les sources du workspace montées en lecture seule.

[Contrats et paramètres](PHASE_3A1_SERVICE_CONTRACTS.md) · [Délégation et ACL PostgreSQL](PHASE_3A1_SECURITY.md) · [Composition exécutée](../ai_lab/configs/phase_3a1/compose.yml) · [Dépendances verrouillées](../services/ai/requirements.lock)

```mermaid
sequenceDiagram
    participant C as Client de recette
    participant B as Business Service
    participant D as PostgreSQL stockpilot
    participant A as AI Service
    participant R as PostgreSQL stockpilot_ai
    C->>B: Question et JWT web
    B->>D: Session active et permissions de lecture
    B->>D: Fin de transaction de lecture et retour au pool
    B->>A: Contrat v1 et délégation signée
    A->>R: Consommation atomique de jti
    R-->>A: Première utilisation
    A-->>B: Réponse fictive structurée
    B->>D: Nouvelle vérification de session et de permissions
    B-->>C: Réponse ou refus selon les droits courants
```

## Résultats de qualification

| Contrôle | Observation |
| --- | --- |
| Démarrage autonome | AI Service prêt avec son PostgreSQL, son schéma et sa clé publique. Le Business Service peut démarrer en l’absence de l’IA. |
| Contrats et HTTP réel | Les mêmes quatre cas passent avec les deux adaptateurs. Réponse avec faits et citation, clarification, abstention et génération indisponible. La façade web renvoie la même réponse fictive dans les deux modes. |
| Identité et autorisation | La façade refuse les requêtes sans JWT web ou sans les droits requis. La révocation est vérifiée sur le chemin aller-retour et dans le validateur des futurs outils. |
| Délégation et rejeu | Refus des variantes invalides d’expiration, signature, algorithme, type, émetteur, audience, finalité, portée et sujet. Refus si la question ou l’UUID a changé. Le double envoi simultané donne `200` et `409`, avec une seule ligne en base. |
| Isolation SQL | Les trois connexions croisées sont refusées. Le rôle IA ne peut créer de table, modifier ou effacer un nonce, lire son expiration ni utiliser le schéma `public`. Les empreintes et effectifs des huit tables commerciales contrôlées concordent avant, après et pendant la panne. |
| Borne et saturation | Le test du client confirme le délai et la conservation de la place jusqu’à la fin du travail transport. À deux admissions occupées, l’IA répond `429` à la troisième demande et le stock répond `200`. Les deux demandes admises terminent à `200`. |
| Panne et arrêt | Après arrêt réel de l’IA, la façade répond `degraded/service_unavailable`, la disponibilité et le stock métier répondent `200`, et l’adaptateur en processus répond `answered`. Les journaux Uvicorn confirment la séquence de fermeture. |
| Frontières | Imports absents dans l’image IA pour `app`, `torch`, `transformers`, `numpy`, `tensorflow`, `langgraph` et `mcp`. Le code métier n’importe pas `ai_service`. |
| Régressions ciblées | 56 tests backend réussis sur la base PostgreSQL de test isolée, 68 tests existants du laboratoire réussis, et 4 tests unitaires de contrôle réussis. |

[Qualification et mesures brutes](phase_3a1_results/qualification.json) · [Preuve de panne](phase_3a1_results/outage.json) · [Exécution et vérifications](phase_3a1_results/validation.json)

## Coût de la frontière HTTP

Douze paires d’échauffement, puis 120 paires séquentielles alternant l’ordre des adaptateurs. Les 120 réponses appariées concordent. Le trajet HTTP comprend la signature, la sérialisation, le réseau Docker, le service de contrôle et la réservation PostgreSQL. La mesure est prise au port `AnswerService`. Elle exclut l’authentification web, la récupération documentaire et l’inférence.

| Millisecondes | p50 | p95 | p99 |
| --- | ---: | ---: | ---: |
| En processus | 0,041 | 0,095 | 0,131 |
| HTTP | 18,201 | 22,943 | 56,392 |
| Surcoût apparié HTTP − en processus | 18,162 | 22,877 | 56,372 |

Le surcoût est calculé par paire avant de prendre les percentiles. La recette mesure la frontière de cette fixture. La contention CPU, RAM et PostgreSQL sous charge mixte relève de la qualification AUD‑11.

## Ressources Docker

Le moteur Linux de Docker disposait de 12 vCPU et de 7,66 Gio de RAM. Les plafonds des quatre services totalisent 5 vCPU et 1,75 Gio. Les chiffres ci-dessous proviennent d’un relevé ponctuel `docker stats --no-stream` après la qualification. Les pointes et la consommation d’une future charge RAG restent à mesurer.

| Service | Plafond vCPU / Mio | CPU observé | Mémoire observée |
| --- | ---: | ---: | ---: |
| Contrôle IA | 1 / 256 | 0,18 % | 50,77 Mio |
| Métier HTTP | 1 / 384 | 8,07 % | 116,60 Mio |
| Métier en processus | 1 / 384 | 17,80 % | 98,93 Mio |
| PostgreSQL | 2 / 768 | 7,20 % | 108,80 Mio |

L’image IA représente environ 280 Mio selon `docker image inspect`. Les trois réseaux et le volume `stockpilot-phase3a1_postgres_data` appartiennent à la recette. Les quatre services ont été arrêtés et le volume conservé. [Relevé brut des ressources](phase_3a1_results/resources.json) · [Procédure de lancement et d’arrêt](phase_3a1_results/README.md)

## Périmètre des fichiers

| Chemins | Rôle |
| --- | --- |
| `services/ai/Dockerfile`, `Dockerfile.dockerignore`, `requirements.lock`, `services/ai/ai_service/` et `services/ai/tests/` | Image, application de contrôle, migration, ports et tests. |
| `packages/contracts/v1.py`, `packages/answer_service/{fixture,http}.py`, `packages/interservice/delegation.py` | Contrat, adaptateurs et délégation. |
| `backend/app/core/config.py`, `backend/app/main.py`, `backend/app/modules/auth/permissions.py`, `backend/app/modules/ai_gateway/`, `backend/tests/test_ai_gateway.py` | Façade de recette, contrôle de session et tests de frontières. |
| `ai_lab/configs/phase_3a1/compose.yml`, `ai_lab/phase_3a1/{recipe,qualify}.py` | Composition, identités fictives, provisionnement et mesures. |
| `docs/PHASE_3A1_*.md`, `docs/phase_3a1_results/`, `docs/PROJECT_ROADMAP.md` | Documentation, preuves et jalon de recette. |

L’inventaire de départ distingue les quatre études, la décision d’architecture et les autres changements préexistants de 3A.0. Dix-neuf chemins préexistants concordent octet par octet. La roadmap reçoit les statuts 3A.1 et 3A.2. Les 164 empreintes historiques et les artefacts gelés de 2D concordent. Le sceau des 35 sources 2D a été contrôlé sur le commit publié, avec les fins de ligne Windows pour `backend/app/core/config.py`. Trois de ces sources ont ensuite évolué dans le workspace pour les phases 3A.0 et 3A.1. [Inventaire de départ](phase_3a1_results/starting-inventory.json) · [Contrôles finaux](phase_3a1_results/validation.json)

## Conditions de passage à 3A.2

1. Autoriser séparément une recette 3A.2 et son corpus. Fixer la provenance, les versions et les ACL des sources. Figer les cas de référence pour conditionnement, disponibilité, retours, clarification et abstention.
2. Définir les lectures métier typées et les tests de refus par objet, révocation comprise. Le Business Service garde la décision d’accès et restitue les valeurs métier. Le profil retour doit consommer les délégations dans un registre durable avant d’ouvrir une route d’outil.
3. Fixer les seuils de citation, d’exactitude des valeurs et de latence. Qualifier les nouvelles dépendances et le repli sur données fictives. La reprise d’AUD‑11 reste une décision de qualification séparée avant activation.

Le GO porte sur les fondations et permet de soumettre ce périmètre 3A.2 à validation. Une ouverture au-delà de la recette demandera une qualification du transport privé, de la rotation des clés, de la durée de vie du registre et des capacités sous charge.
