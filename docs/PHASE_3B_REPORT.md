# Phase 3B — Orchestration agentique LangGraph

20 décembre 2026 · Qualification fonctionnelle en recette fictive isolée.

## Architecture

Le service FastAPI IA de C′ héberge un `StateGraph` LangGraph avec état typé. Le backend métier reste le point d'entrée authentifié. Il émet une délégation Ed25519 et un grant de lecture pour chaque invocation, y compris lors d'une reprise. Le graphe réutilise le retrieval hybride, E5, le RAG extractif et la composition générative contrôlée de 3A.3 avec Qwen2.5 1.5B.

| Composant | Responsabilité |
| --- | --- |
| React | Conversation successive, choix visibles, clarification libre, affichage des faits et citations |
| Business Service | Authentification web, droits, délégation, transactions de lecture et revalidation finale des objets et citations |
| AI Service | Routage déterministe, orchestration, checkpoints, retrieval autorisé, conversion vérifiée et composition facultative |
| PostgreSQL IA | Schéma dédié `ai_agent`, identité de migration distincte, registre des conversations et checkpointer natif |
| E5 et Qwen | Encodage et composition dans les conteneurs privés existants |

La recette ajoute `POST /api/v1/ai/agent/answers` et son équivalent interne `/internal/v4/agent/answers`. La requête publique contient un identifiant de requête, le texte, un identifiant de conversation optionnel et éventuellement l'identifiant d'un choix. Le service métier construit le périmètre documentaire et les droits. Le nouvel outil de lecture `product.context.read` recherche les conditionnements et emplacements visibles pour sélectionner les arguments de `product.offer.read`. Il utilise les requêtes et capacités métier existantes. Les contrats 3A restent disponibles.

## Graphe

```mermaid
flowchart TD
    S([Nouvelle demande]) --> A[Analyse]
    A --> I[Intentions déterministes]
    I --> R[Résolution produit]
    R --> D[Retrieval hybride et politique applicable]
    D --> T[Outils métier autorisés]
    T --> V[Contrôle de suffisance et validation des preuves]
    V -->|Précision possible| H[Clarification humaine]
    H -.->|interrupt| P[(Checkpoint PostgreSQL)]
    P -.->|Command resume et autorité fraîche| H
    H --> I
    V -->|Preuves disponibles ou abstention| G[Composition et vérification déterministe]
    G --> L[Restitution]
    L --> F([Réponse, citations ou abstention])
```

Le [diagramme natif exporté par LangGraph](phase_3b_results/graph.mmd) donne les nœuds et les branches compilés. `interrupt()` suspend le nœud de clarification et `Command(resume=...)` transmet la précision utilisateur après vérification du propriétaire. La reprise repasse par l'identification, la résolution et la lecture des preuves. `PostgresSaver` est configuré en autocommit, avec écritures de checkpoint synchrones. [Documentation des interruptions](https://docs.langchain.com/oss/python/langgraph/interrupts) · [Documentation de la persistance](https://docs.langchain.com/oss/python/langgraph/persistence).

L'état contient la demande originale, les intentions, les identifiants de produit, les sélections, les informations manquantes, les preuves, les résultats des outils et l'étape. La question de retour en Darija réutilise la référence et l'identité du produit précédemment résolu. Les choix sont reliés à leur UUID métier.

## Sécurité, fiabilité et ressources

- Le fil appartient au sujet authentifié. Une concession d'exécution durable de 60 s empêche les appels simultanés sur ce fil. Les identifiants de requête rejoués sont refusés.
- Chaque invocation reçoit sa propre autorité en contexte volatil. Les droits et le registre de révocation sont contrôlés à nouveau. Les checkpoints contiennent les données fictives et les preuves de la conversation.
- Les outils utilisent les contrôles Ed25519, la consommation de nonce et les transactions de lecture du métier. Le service IA accède uniquement à PostgreSQL IA. La conversion emploie le snapshot métier et les calculs décimaux exacts.
- Les documents suivent les contrôles d'audience, d'autorité, de version et de révocation existants. Qwen génère un plan à identifiants restreints. Le rendu des faits, des chiffres et des citations est déterministe. Le métier revérifie les objets et les citations après exécution.
- Les limites sont de 3 appels d'outils et 20 étapes par invocation, une limite de récursion LangGraph de 20, 3 reprises de clarification et 64 requêtes par conversation. Le budget IA est de 13 s, le transport métier de 14 s, la délégation de 20 s et le délai propre au LLM de 10 s. Les dépassements conduisent au repli, au refus ou à l'indisponibilité selon l'étape.

Le projet Docker `stockpilot-phase3b` dispose de son propre volume PostgreSQL, de ses identités et de son registre de révocation. Il réutilise les images et poids locaux qualifiés en 3A.3. Les limites sont de 1 CPU et 384 Mio pour l'IA, 1 CPU et 1 536 Mio pour E5, 3 CPU et 3 072 Mio pour Qwen, avec CUDA expérimental. Les traces externes LangSmith sont désactivées. AUD-11 reste ouvert.

## Qualification ciblée

Les scénarios exécutent les API, les outils et PostgreSQL réels de la recette. Les données proviennent de `ai_lab/phase_3b/setup_business.py` et `fixtures.py`. Les comptes fictifs comprennent un commercial avec son seul véhicule et un administrateur distinct.

| Scénario | Résultat observé (OK) |
| --- | --- |
| Stock direct et demande avec plusieurs outils | 75 pièces disponibles, 20 par carton, 3 × 20 = 60 pièces |
| Clarification produit | Deux références fictives visibles, interruption native |
| Reprise après redémarrage IA et expiration du grant initial | Conversation conservée dans PostgreSQL, référence bleue et nouvelles preuves |
| Question de retour avec mémoire produit | 5 citations avec source, révision et section |
| Accès par le second utilisateur | HTTP 403 |
| Révocation de droits pendant l'interruption | HTTP 403 |
| Référence réaffectée pendant l'interruption | Abstention |
| Politiques contradictoires et produit absent | Abstention |
| Rejeux et budget de clarification | HTTP 409 pour un identifiant rejoué, abstention après 3 reprises infructueuses |
| Arrêt réel de Qwen | Mode extractif structuré et documentaire |
| État commercial et checkpoints | Données métier de référence identiques, aucun motif de jeton dans les checkpoints examinés |

La conversation demandée est disponible dans les captures authentiques de la recette.

1. [Clarification BIC](phase_3b_results/01-clarification.png).
2. [Reprise « Les stylos bleus »](phase_3b_results/02-reprise.png) avec ECOLE-STY-1, 75 pièces, 3 cartons complets et 15 pièces restantes. La demande de trois cartons représente 60 pièces.
3. [Retour avec citations](phase_3b_results/03-retour-citations.png). La politique fictive prévoit 8 jours, un justificatif et l'admission du carton extérieur ouvert si les lots restent scellés. Un sachet vendu en lot ouvert est exclu.

Les fichiers [initial.json](phase_3b_results/initial.json), [resumed.json](phase_3b_results/resumed.json) et [outage.json](phase_3b_results/outage.json) contiennent les réponses et timings de recette sur les données fictives.

**Résultat final.** Les 20 échanges HTTP ciblés ont satisfait leurs attentes, dont 3 refus attendus (deux HTTP 403 et un HTTP 409). La reprise après expiration du grant et redémarrage a pris environ 2,93 s, avec Qwen en mode génératif contrôlé. Après arrêt du conteneur LLM, les deux réponses extractives ont pris environ 0,33 s et 0,40 s, la seconde avec cinq citations. Les appels d'outils ont varié de 1 à 3 et les étapes de 7 à 8 par réponse réussie ou interrompue. Ces durées décrivent les scénarios exécutés. L'examen des 346 checkpoints accumulés dans les 25 conversations de développement n'a trouvé aucun motif de jeton ni de clé privée. Les comparaisons de catalogue, stocks, conditionnements et compteurs commerciaux avant et après les scénarios sont identiques. Le build React et les trois captures navigateur ont réussi.

## Reproduction

Prérequis locaux de la recette 3A.3, images de base, encodeur E5, image llama.cpp CUDA et poids Qwen verrouillés dans le [model-lock 3A.3](../ai_lab/configs/phase_3a3/model-lock.json). La recette ajoute LangGraph **1.0.10**, langgraph-checkpoint-postgres **3.0.4** et leurs dépendances résolues, verrouillées par SHA-256 dans [requirements.lock](../ai_lab/configs/phase_3b/requirements.lock). Le build utilise le verrou et `pip check`.

Depuis la racine, pour une première campagne sur la recette 3B.

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File ai_lab/phase_3b/recipe.ps1 prepare
powershell -NoProfile -ExecutionPolicy Bypass -File ai_lab/phase_3b/recipe.ps1 initial
powershell -NoProfile -ExecutionPolicy Bypass -File ai_lab/phase_3b/recipe.ps1 resume
powershell -NoProfile -ExecutionPolicy Bypass -File ai_lab/phase_3b/recipe.ps1 demo
powershell -NoProfile -ExecutionPolicy Bypass -File ai_lab/phase_3b/recipe.ps1 outage
powershell -NoProfile -ExecutionPolicy Bypass -File ai_lab/phase_3b/recipe.ps1 stop
```

Le script crée des identités privées propres à 3B, active explicitement Qwen pour la qualification et attend l'expiration du grant initial avant le redémarrage IA. L'interface est disponible sur `http://127.0.0.1:8034/#assistant`. Le compte fictif `phase3a1.fixtureoperator` utilise le mot de passe du fichier privé `.cache/phase3b/credentials/fixture_user`. Les captures utilisent Playwright.

La limite de connexion métier reste active. Des répétitions rapprochées épuisent sa fenêtre de 15 minutes. Pendant le développement, seules les fenêtres de connexion dans la base fictive 3B ont été expirées pour les répétitions nécessaires.

## Limites et décision

**GO fonctionnel pour la recette 3B. NO-GO pour l'activation sur la pile principale, la qualification scientifique confirmatoire et le routage LLM autonome.**

La compréhension des corrections libres est conservatrice, avec reconnaissance de références, libellés et couleurs explicites. Une reprise après interruption est prise en charge après redémarrage. Un arrêt au milieu d'un nœud demande une nouvelle conversation si le checkpoint ne correspond plus à une interruption attendue, afin d'éviter un rejeu silencieux.

La rétention des checkpoints, les conversations longues, les corrections linguistiques générales, les erreurs sous charge concurrente et les politiques commerciales réelles nécessitent une qualification ultérieure. Le protocole, les corpus et les jeux préparés de 3A.2.2 sont préservés. La qualification scientifique complète reste planifiée au Master 2. Le test final reste scellé. La pile principale demeure interdite à l'IA et la phase MCP attend la validation humaine de 3B.

Le manifeste Draft-2 correspond à l'empreinte de fichier historique `c2e78e1627165a51c2231a7b0108b47930cf469f12c1de5209dd75625405eea3`. Les 14 empreintes des fichiers préparés de sélection concordent et le registre de préparation indique zéro question finale générée. La recette a été arrêtée après les tests, son volume conservé.
