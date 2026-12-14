# StockPilot AI · Contrats du service IA 3A.1

La Phase 3A.1 exécute un scénario fictif déterministe. Le contrat représente la future réponse métier et documentaire sans entraîner de modèle, indexer de documents ni appeler un moteur d’inférence.

## Interfaces

| Interface | Usage |
| --- | --- |
| `POST /api/v1/ai/answers` | Façade du Business Service. Reçoit `AnswerQuestion`, valide la session web et les permissions de lecture du catalogue et du stock, puis construit un périmètre de fixture côté serveur. Route désactivée par défaut et réservée à `APP_ENV=test`. |
| `POST /internal/v1/rag/answers` | Reçoit `AnswerRequest` et une délégation signée. Vérifie le périmètre, l’identité émettrice, la liaison à la requête et l’unicité d’usage. Retourne `AnswerResponse`. |
| `GET /health` et `GET /ready` sur le service IA | Vérifient respectivement le processus et la disponibilité de sa base, de la révision SQL et des accès au registre des délégations. |
| `AnswerService.answer(request)` | Port Python typé. `FixtureAnswerService` s’exécute en processus et est aussi utilisé derrière l’adaptateur HTTP lors de la recette. Le contrat exécutable est commun aux deux adaptateurs. |

Le client web fournit un UUID de requête, la version `v1`, une question de 1 à 2 000 caractères et un mode `auto`, `extractive` ou `generative`. Le modèle interne ajoute le périmètre autorisé avec collection, version et capacités. Les champs supplémentaires sont rejetés. La façade réserve à l’émetteur métier la construction du périmètre.

## États et preuves

| État | Données attendues |
| --- | --- |
| `answered` | Réponse, mode utilisé et au moins une citation ou un fait structuré. Une citation référence une source et sa révision avec ancre et extrait. |
| `needs_clarification` | Question de clarification et champ concerné. |
| `insufficient_evidence` | Motif, dont absence de preuve ou périmètre indisponible. |
| `degraded` | Motif, dont génération indisponible, timeout, admission saturée ou réponse invalide. |
| `pending` | UUID du job et étape active. Un pourcentage borné peut accompagner l’état. |
| `failed` | Motif d’échec. Un état de job terminal peut accompagner le motif. |

La réponse réplique l’identifiant de requête et la version du contrat. Les faits métier portent une catégorie, une référence, un montant décimal exact, une unité et une origine. Le mode et les faits d’une réponse fictive sont identifiés par `fixture`. Le cas de recette utilise **FICTIF-01**, des boîtes de douze pièces, huit boîtes disponibles et une règle fictive de retour sous dix jours. Une formulation sans référence demande une clarification. Le mode génératif de la fixture renvoie `degraded/generation_unavailable`. `pending` et `failed` sont des formes validables du contrat. La gestion durable de jobs attend son propre cas d’usage.

Pour le protocole HTTP interne, les erreurs de délégation ou de périmètre donnent `401` ou `403`, un jeton déjà consommé donne `409`, un corps mal formé `422`, une admission saturée `429` et une dépendance indisponible `503`. La façade transforme les incidents du transport privé en réponse métier typée `degraded` après revalidation de la session. Elle n’expose pas l’URL interne ni la cause technique brute.

Les interfaces typées de récupération, d’outils de lecture et d’inférence se trouvent dans le service IA. Les paramètres `SPO_AI_E5_URL`, `SPO_AI_LLM_URL` et `SPO_AI_RERANKER_URL` réservent la future configuration des moteurs. La fixture n’ouvre aucune de ces connexions. Le contrat repose sur Pydantic, sans dépendance FastAPI, SQLAlchemy ou neuronale.

[Modèles et port Python](../packages/contracts/v1.py) · [Schéma de requête](phase_3a1_results/schema-request.json) · [Schéma de réponse](phase_3a1_results/schema-response.json) · [Adaptateurs](../packages/answer_service) · [Sondes de contrat](../services/ai/tests/contract_cases.py) · [Ports IA](../services/ai/ai_service/ports.py)
