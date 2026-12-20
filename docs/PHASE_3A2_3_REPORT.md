# StockPilot AI · Phase 3A.2.3 — RAG extractif fonctionnel

**GO fonctionnel en recette de développement fictive.** La bascule principale reste interdite et AUD‑11 ouvert. Sur décision du propriétaire, la qualification scientifique complète de 3A.2.2 et 3A.2.3 est reportée à la campagne Master 2 selon le [protocole préenregistré](PHASE_3A2_EVALUATION_PROTOCOL.md). Le corpus Draft-2, ses annotations préparées et le test final gardé par le propriétaire restent dans leurs périmètres respectifs.

## Pipeline livré

```mermaid
flowchart LR
    U["Question v2 · intention structurée"] --> B["Business · session, rôle, epoch"]
    B -->|"Grant outils + périmètre documentaire signé"| A["Service IA · extractif"]
    A -->|"Résolution puis offre"| T["Outils métier · snapshot SQL"]
    T --> A
    A --> R["Retrieval privé · ACL, version, autorité"]
    R --> P["Clauses intégrales et exceptions"]
    P --> A
    A --> E["Faits, citations, statuts par sujet"]
    E --> B
    B -->|"Contrôle signé des citations"| R
    B --> C["Revalidation des objets et de la session"]
    C --> U
```

- La route dédiée `POST /api/v2/ai/rag/answers` accepte le contrat public `Question` existant. Les sujets `packaging`, `stock`, `returns` dirigent le parcours métier, documentaire ou mixte. Le client fournit l'intention structurée et les discriminants éventuels. La classification libre en langage naturel reste hors de cette qualification.
- Le Business Service signe le périmètre documentaire dérivé de son rôle courant et d'une association explicite entre les deux UUID de produits fictifs et leurs familles. Il émet le grant d'outils. Le service IA résout le produit par l'outil métier, lit l'offre en snapshot et contrôle les identifiants demandés et les conversions en `Decimal`. Il ne se connecte pas à la base métier.
- Le moteur utilise le point de départ technique structurel, hybride, `k=60`, sans réservation, et un routage documentaire borné à la requête « retour ». Ce choix sert aux fixtures fonctionnelles. La sélection scientifique entre méthodes reste à réaliser.
- Seules les clauses intégrales de l'unique référence normative applicable alimentent la restitution de politique. Le moteur exige délai, preuve, état, canal et exceptions liées, ainsi que le constat de défaut s'il existe. Une clause fragmentée, manquante, non liée ou une annexe normative externe non couverte entraîne une abstention documentaire. Les FAQ et notices restent informatives. Deux politiques concurrentes autorisées entraînent l'abstention sur les retours.
- Les sous-réponses contiennent les extraits littéraux, identifiants de fragments, édition, révision, ancres et offsets canoniques. Les faits métier emportent snapshot, révision, unité et instant de lecture. Une conversion n'est émise que si le conditionnement et le stock sont tous deux autorisés et concordent numériquement. L'API vérifie les preuves avant composition et le Business Service redemande une vérification documentaire signée avant restitution, puis revalide session, epoch et objets visibles. Les refus de revalidation retirent toutes les preuves de cette réponse. Il subsiste un intervalle distribué entre la dernière vérification et la réception côté client.
- Les statuts partiels, de clarification, d'abstention et de dégradation sont explicites. La relance de clarification est liée au sujet, à la session, à l'epoch, aux paramètres initiaux et à l'expiration, avec consommation unique et nouvelle lecture métier. Les 128 tours maximum sont tenus en mémoire du Business Service de recette. Un redémarrage invalide les tours. Aucun modèle génératif n'est appelé.

L'activation exige `APP_ENV=test`, l'adaptateur HTTP, `AI_TOOLS_RECIPE_ENABLED=true`, `AI_RAG_RECIPE_ENABLED=true` côté métier et `SPO_AI_EXTRACTIVE_RECIPE_ENABLED=true` côté IA. Les deux nouvelles options sont désactivées par défaut. Les contrats v1 et la route v2 de sonde restent disponibles selon leurs propres paramètres existants.

## Résultats des contrôles ciblés

| Cas de développement | Résultat observé |
| --- | --- |
| Question mixte | Produit fictif résolu, 12 pièces par carton, 25 pièces disponibles, conversion 2 cartons et 1 pièce, cinq citations exactes. |
| Parcours documentaire et structuré | Deux routages exercés indépendamment. Une consigne hostile issue d'une FAQ ou de la question ne remplace pas la politique de retour. |
| Clarification | Produit ambigu, dépôt et conditionnement manquants, relances réussies. Autre session et réutilisation du tour refusées. Deux tests unitaires d'expiration et de liaison epoch/sujets réussis. |
| Accès | Produit inconnu ou archivé, profil client, dépôt hors périmètre, politiques réservées et conflit testés. Stock nul correctement représenté. |
| Citations | Extrait altéré, portée signée modifiée, mauvais profil de délégation, exception absente ou non liée, révocation de source et session refusées. |
| Exactitude et repli | Conversion volontairement erronée rejetée, génération indisponible signalée, repli lexical utilisable avec les mêmes exigences de preuves. Deux tests unitaires de panne documentaire réussis, avec dégradation du cas documentaire et maintien du fait autorisé dans le cas mixte partiel. |
| Intégrité | Lignes produit, conditionnement et stock de la recette concordantes avant/après le parcours. Route v2 de sonde compatible. |

[Preuve fonctionnelle](phase_3a2_3_results/functional.json) · [Contrôles additionnels](phase_3a2_3_results/guards.json)

Les tests mesurent des comportements attendus sur une petite fixture. Ils ne produisent aucune estimation de Recall, MRR, exactitude scientifique, fidélité, risque, intervalles ou latence sous charge. La grille 3A.2.2, les jeux H/G/S/A, l'évaluation de bout en bout à 1 000 demandes et l'ouverture du test final relèvent de la campagne Master 2. Les empreintes du protocole, du plan, du manifeste Draft-2 original et des 14 fichiers préparés de sélection concordaient après le développement. Les questions finales sont restées hors de la recette.

## Reproduction isolée

La recette `stockpilot-phase3a23` possède son propre volume PostgreSQL, ses identités fictives et son registre de révocation. Elle utilise les images locales déjà qualifiées en 3A.2.2, avec le code actuel monté en lecture seule et E5 épinglé. Aucune ressource principale ni corpus d'évaluation ne doit être monté.

```powershell
$env:COMPOSE_DISABLE_ENV_FILE = '1'
$root = (Get-Location).Path
$lab = @('compose','-p','stockpilot-phase3a23',
  '-f','ai_lab/configs/phase_3a1/compose.yml',
  '-f','ai_lab/configs/phase_3a2_2/compose.yml',
  '-f','ai_lab/configs/phase_3a2_3/compose.yml')
New-Item -ItemType Directory -Force .cache/phase3a23/credentials,.cache/phase3a23/ledger,.cache/phase3a23/evidence | Out-Null
docker run --rm --pull never --network none --mount "type=bind,source=$root/ai_lab/phase_3a1,target=/recipe,readonly" --mount "type=bind,source=$root/ai_lab/phase_3a2_2,target=/retrieval-recipe,readonly" --mount "type=bind,source=$root/ai_lab/phase_3a2_3,target=/rag-recipe,readonly" --mount "type=bind,source=$root/.cache/phase3a23/credentials,target=/credentials" --mount "type=bind,source=$root/.cache/phase3a23/ledger,target=/ledger" stockpilot-phase3a22-control:local python /rag-recipe/bootstrap.py
docker @lab up -d --wait --pull never postgres encoder
foreach ($service in @('provision','extension-init','ai-migrate','business-init')) {
  docker @lab run --rm --no-deps $service
  if ($LASTEXITCODE) { throw "Échec $service" }
}
docker @lab up -d --wait --pull never ai business
docker @lab run --rm --no-deps qualify
docker @lab run --rm --no-deps qualify python /rag-recipe/qualify.py --guards
docker @lab run --rm --no-deps -v "${root}/ai_lab/phase_3a2_3:/rag-recipe:ro" business python /rag-recipe/test_turns.py
docker @lab stop ai business encoder postgres
docker run --rm --pull never --network none --read-only --cap-drop ALL --security-opt no-new-privileges --mount "type=bind,source=$root/services/ai/ai_service,target=/srv/control/ai_service,readonly" --mount "type=bind,source=$root/packages,target=/srv/packages,readonly" --mount "type=bind,source=$root/ai_lab/phase_3a2_3,target=/rag-recipe,readonly" stockpilot-phase3a22-control:local python /rag-recipe/test_pipeline_errors.py
```

Les exécutions de contrôle créent des éditions techniques distinctes et des preuves datées dans `.cache/phase3a23/evidence/`. Le volume isolé et le registre sont conservés. Le script `--guards` termine volontairement avec une édition dont l'exception n'est pas liée, afin de vérifier l'abstention. Pour un nouveau parcours mixte complet, relancer le scénario fonctionnel, qui publie une nouvelle édition technique.
