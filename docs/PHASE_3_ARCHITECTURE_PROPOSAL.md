# StockPilot AI · Proposition de frontière métier–IA

**Proposition pour arbitrage** · Option C. Ajouter, après validation, un service IA FastAPI privé et déployable indépendamment dans le monorepo. La première capacité est la réponse extractive sourcée sur un corpus synthétique ou explicitement approuvé. Les données de stock, prix, clients et fournisseurs continuent d’être servies par l’API métier et ses permissions. L’OCR, la revue catalogue, l’encodeur E5 et les scripts de recette existants conservent leurs interfaces. Le pilote 2D reste au laboratoire.

## Composants et dépôts

```mermaid
flowchart LR
    U["React · Flutter et B2B à terme"] --> B["API métier · identité et autorisation"]
    B --> P["Base métier · transactions et données de référence"]
    B -->|"Question et périmètre délégué"| A["FastAPI IA interne · récupération et citations"]
    A -->|"Extraits autorisés et projections"| D["Base IA · schéma rag"]
    H["Commande d’ingestion hors ligne"] -->|"Publication versionnée"| D
    A -->|"Réponse structurée et références"| B
    B -->|"Réponse après contrôle des sources"| U
```

| Répertoire | Propriété proposée |
| --- | --- |
| `frontend/` | Client de l’API métier. Affiche citations et états de disponibilité et utilise les routes métier pour ouvrir les preuves autorisées. |
| `backend/` | Business Service existant. Possède sessions, permissions, décisions métier, uploads, revue et validation humaine. Porte un adaptateur RAG et le contrôle de restitution si autorisés. |
| `services/ai/` | Application FastAPI IA proposée, image et verrou Python distincts. Porte schémas internes, indexation, récupération, citations et tests. Ses migrations concernent uniquement la base IA. |
| `ai_lab/` | Corpus, protocoles, benchmarks, poids et outils d’expérience selon leurs règles actuelles. Les profils Compose de recette documentent les versions et ressources du service. |

Le contrat HTTP versionné est la seule dépendance d’exécution du backend vers le nouveau service. Les tests de contrat peuvent consommer son schéma OpenAPI ou des fixtures versionnées. La séparation n’exige ni partage de modèles ORM ni nouveau dépôt. L’image de base du service extractif peut démarrer sans runtime neuronal. Chaque comparateur dense ou génératif possède un verrou explicite de version, format, empreinte, licence, prétraitement et espace d’embedding. Les modèles vérifiés sont montés en lecture seule. Un premier comparateur dense peut réutiliser E5 après mesure de capacité, avec un index RAG distinct de celui du catalogue. Le choix d’un générateur et de son emplacement demeure un arbitrage ultérieur. [ADR sur le RAG](AI_TECHNOLOGY_DECISIONS.md#adr-08--llm-et-rag) · [Options comparées](PHASE_3_ARCHITECTURE_OPTIONS.md)

## Contrat interne proposé

| Interface | Entrée et comportement |
| --- | --- |
| `POST /internal/v1/rag/answers` | Une question bornée à 2 000 caractères au départ, langue facultative et identifiant de corrélation. Le service reçoit le périmètre de corpus et sa version dans le contexte signé. La première version est synchrone, sans streaming. |
| Réponse typée | État `answered`, `insufficient_evidence` ou `degraded`, texte ou extraits, références de sources réellement utilisées et citations. Chaque citation porte identifiant opaque, version, section ou page et ancre. Le service fournit version d’index et mode de réponse. La navigation vers la preuve passe par l’API métier. |
| Signalement | `401` pour identité invalide, `403` pour périmètre refusé, `422` pour schéma incorrect, `429` avec délai indicatif pour capacité saturée et `503` pour indisponibilité. Le backend transforme les incidents d’inférence en état utilisateur explicite, sans inhiber le reste de l’API. |
| `GET /health` et `GET /ready` internes | Vivacité du processus et état du mode activé, dont disponibilité de l’index. La disponibilité du métier demeure indépendante. |

Les rôles, identifiants de clients et collections transmis par le navigateur n’autorisent aucun périmètre. Le backend établit le périmètre après validation de la session et de la permission. Le service applique ce périmètre lors de la requête, **avant** la sélection Top‑K. À la restitution, le backend contrôle les sources effectivement utilisées et leur révision selon les droits courants. Si une source cesse d’être autorisée, il écarte la réponse complète qui en dépend et propose un état de preuve insuffisante. Une permission de catalogue public B2B et une permission de lecture interne sont deux politiques à définir côté métier. Le client Flutter réutilise les API métier selon son futur contrat de session et de synchronisation.

## Identité et données

- **Appel interservices.** Réseau Compose privé, port IA sans publication hôte. Émettre un jeton de service distinct du JWT web, signé par une clé privée dédiée du Business Service et validé avec la clé publique correspondante. Le jeton identifie le service appelant et le sujet délégué. L’audience cible le service IA, la portée borne la capacité et le corpus, la durée est courte et la requête est liée à un identifiant. Vérifier signature, format, émetteur, audience, expiration, portée et version du périmètre. Utiliser TLS dès qu’un appel quitte l’hôte de recette ou transporte des données non fictives. Les clés privées restent propres à l’émetteur. Ce mécanisme de délégation est proposé pour le premier contrat interne, sans introduire d’autorité d’identité supplémentaire.
- **Autorisations à chaque lecture.** Pour le premier corpus, l’API métier mappe une permission de recette explicite sur la collection et sa révision approuvées. Un corpus avec des objets soumis à des droits distincts nécessitera un résolveur d’accès côté métier, une décision fraîche et une invalidation vérifiable. Une future lecture métier déléguée utilisera une identité et une audience dédiées au sens IA → métier, un sujet vérifié et une capacité de lecture bornée. L’API métier réappliquera session, périmètre et contrôle d’objet, avec DTO de sortie minimal. Les routes opérationnelles peuvent initialement être appelées directement par le parcours métier, avec leurs schémas existants.
- **Propriété SQL.** Le service métier détient son schéma et son historique Alembic. La cible de recette propose une base IA distincte sur l’instance PostgreSQL de recette, avec un schéma `rag` et ses propres migrations. Distinguer propriétaire ou migrateur, lecteur de requêtes et rôle de publication de l’ingestion. Accorder `CONNECT` à la liste explicite des rôles de chaque base après retrait du droit hérité de `PUBLIC`. Refuser les accès croisés aux fichiers bruts, sauvegardes et clés d’authentification. Un moteur PostgreSQL séparé devient une option si les limites négociées du même serveur sont insuffisantes sous charge.
- **Données dérivées.** Les sources, leur version et les règles d’accès sont approuvées par le métier. Extraits, index, traces et citations copiées suivent les mêmes restrictions de conservation que leur source. Conserver une référence de version et de provenance par extrait, une liste bornée des documents utilisés et des traces techniques minimales. Les logs techniques gardent identifiant de corrélation, mode, durée, état, révision et motif de repli. Les questions, extraits, secrets et réponses sont exclus des logs par défaut. La révocation et l’effacement concernent aussi les copies dérivées, caches éventuels et sauvegardes selon leurs règles.

## Exécution bornée et reprise

Commencer par une ingestion manuelle contrôlée hors des créneaux de charge. La clé logique de publication associe source, révision, découpage et espace d’index. Préparer un lot, vérifier empreintes et règles d’accès, puis basculer la révision visible d’un seul mouvement. Un rejeu publie le même contenu ou le reconnaît comme déjà traité. Si l’usage exige des traitements asynchrones, utiliser une file PostgreSQL propriétaire du service IA, avec bail, tentative courante, reprise plafonnée, arrêt explicite et revalidation de l’accès. Reprendre le principe de la file OCR. Garder une éventuelle tâche et sa sortie dans le même domaine de données pour éviter un commit distribué. Un futur transfert OCR aura son propre contrat de brouillon et d’idempotence.

| Réglage pilote proposé | Point de départ à mesurer en recette |
| --- | --- |
| Processus et capacité | Un processus IA, une requête active et admission immédiate ou refus en saturation. Démarrer le mode extractif à 1 CPU et 1 Gio, plafond à ajuster avec le RSS et la marge mémoire du moteur Docker. |
| PostgreSQL | Deux connexions côté lecture IA, sans débordement, un rôle de publication à concurrence 1 pendant l’ingestion. Budgets distincts par rôle, requêtes bornées et transactions courtes. Le backend rend sa connexion métier avant l’appel réseau et reprend une transaction pour la vérification finale. |
| Budget HTTP | Proposer 2 s au service extractif et 2,5 s au client métier, avec sous-budget de récupération, limite de connexion et marge avant timeout proxy. Aucun rejeu automatique interactif après timeout. Un refus rapide libère la capacité. Vérifier l’arrêt ou le temps résiduel réel côté worker lors d’une annulation. |
| Dégradation | Si une voie dense ou générative optionnelle est indisponible, utiliser l’extractif local autorisé. Si l’index extractif ou l’autorisation est indisponible, indiquer que la réponse sourcée est indisponible. Les lectures métier habituelles restent accessibles. |

Les valeurs sont des réglages de départ, sans mesure nouvelle ni promesse de capacité. L’admission, les pools, le RSS, les E/S, la VRAM éventuelle et le p95 métier se mesurent ensemble. Une séparation de schémas ou de bases sur une même instance laisse des ressources communes. [Contraintes Docker](https://docs.docker.com/engine/containers/resource_constraints/) · [Qualification et retour arrière proposés](PHASE_3_ARCHITECTURE_MIGRATION_PLAN.md)

## Emplacement de LangGraph et MCP

Un éventuel graphe durable vivrait dans `services/ai/` avec état et checkpoints propres au service, après démonstration d’un workflow à embranchements qui doit reprendre. Une reprise réappliquerait droits, révision de source et limites de rejeu. Les approbations et effets métier resteraient la responsabilité du backend. Les checkpoints contiennent potentiellement du contexte sensible et suivent les règles de minimisation et de rétention. [Persistance LangGraph](https://docs.langchain.com/oss/python/langgraph/persistence)

Un éventuel adaptateur MCP s’appuierait sur les capacités de lecture déjà qualifiées. Le service IA peut héberger le client pour orchestrer des outils approuvés. Un serveur MCP destiné à un deuxième consommateur resterait une décision séparée et appellerait les mêmes contrats métier. Pour un transport HTTP protégé, vérifier audience et portée des jetons spécifiques à la ressource et appliquer l’autorisation métier par outil et par objet. L’adaptateur n’introduit aucun accès SQL ou d’écriture autonome. [Autorisation MCP](https://modelcontextprotocol.io/specification/2025-11-25/basic/authorization) · [ADR sur orchestration et protocoles](AI_TECHNOLOGY_DECISIONS.md#adr-09--agent-langgraph-et-mcp)
