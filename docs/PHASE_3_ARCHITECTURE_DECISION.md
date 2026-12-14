# StockPilot AI · Décision d’architecture C′

**Décision validée** · C′, évolution de l’option C à la suite de l’étude et de la contre-expertise indépendante. La Phase 3A.0 traite d’abord AUD‑11 dans une recette fictive. Cette décision donne une direction aux étapes ultérieures et chaque activation reste soumise à sa qualification.

## Les trois plans

```mermaid
flowchart LR
    U["Frontend React"] --> B["Business Service FastAPI · identité et transactions"]
    B --> M["PostgreSQL · stockpilot"]
    B -->|"Demande et périmètre autorisé"| A["AI Service FastAPI privé · services/ai"]
    A --> R["PostgreSQL · stockpilot_ai"]
    A -->|"Encodage ou génération bornée"| I["Plan d’inférence privé · moteurs sans état"]
    A -->|"Lectures métier déléguées"| B
    W["Workers OCR et indexeurs existants"] --> M
    L["ai_lab · expérimentation indépendante"]
```

Le **plan métier** appartient au monolithe modulaire FastAPI. Il détient les comptes, sessions, droits, transactions, modèles métier, autorisations par objet et décisions humaines. React reste client de cette façade. Le futur Flutter et le catalogue B2B utiliseront leurs contrats et permissions côté métier.

Le **plan de contrôle IA** sera un service FastAPI privé dans `services/ai/`, indépendant au déploiement. Il détiendra la récupération documentaire, les projections dérivées, la construction des réponses, les statuts d’exécution et, ultérieurement, l’état des graphes. En recette cible, `stockpilot` et `stockpilot_ai` sont deux bases distinctes sur une même instance. Les migrations et rôles de `stockpilot_ai` sont propres au service. L’IA obtient les données métier autorisées par contrat HTTP, avec des DTO minimaux. Le rôle SQL de l’IA ne peut se connecter à la base métier. La séparation logique n’isole pas CPU, RAM, connexions ou E/S du serveur PostgreSQL.

Le **plan d’inférence** hébergera progressivement les moteurs déjà qualifiés. Il reçoit des entrées bornées et retourne des vecteurs ou des sorties typées, avec identité et version du modèle. Il ne détient ni état applicatif, ni accès SQL, ni données métier persistées. Les limites d’exécution, la chauffe et les versions de poids sont indépendantes du cycle de livraison de l’API métier. La frontière est logique et déployable par moteur. Elle ne prescrit pas un orchestrateur supplémentaire ni un service unique chargé de tous les modèles.

`packages/contracts/` contiendra les schémas versionnés et tests de compatibilité. `packages/textnorm/` reste conditionnel à un besoin de réemploi démontré. Il convient aux fonctions pures, indépendantes des applications, d’un ORM et des poids. Le laboratoire `ai_lab/` conserve ses corpus, adaptations, benchmarks et résultats scellés. Les workers OCR, l’indexeur et l’encodeur de recette gardent leurs interfaces jusqu’à démonstration d’un bénéfice de migration.

## Différences avec les options étudiées

| Option | Arbitrage |
| --- | --- |
| A · Monolithe modulaire | Préserve les appels locaux et sert de témoin ou de retour. C′ sépare le déploiement du nouveau contrôle IA et celui des moteurs. |
| B · Séparation immédiate | Exigerait de redistribuer plusieurs flux et transactions éprouvés. C′ introduit le nouveau parcours par capacité, en laissant la revue et les projections existantes à leur propriétaire actuel. |
| C · Séparation progressive | C′ rend explicite un troisième périmètre sans état, distinct du contrôle IA. Elle prévoit deux bases, des contrats partagés et la génération asynchrone dès la spécification du port de réponse. |

[Étude de l’existant](PHASE_3_ARCHITECTURE_STUDY.md) · [Comparaison A/B/C](PHASE_3_ARCHITECTURE_OPTIONS.md) · [Proposition initiale C](PHASE_3_ARCHITECTURE_PROPOSAL.md) · [Plan comparé](PHASE_3_ARCHITECTURE_MIGRATION_PLAN.md)

## Premier usage et contrat

Le premier scénario combine le **conditionnement d’un produit**, son **stock disponible** lu par un service métier et les **conditions de retour** citées depuis le corpus. Une ambiguïté d’identification déclenche une question de clarification avant lecture du stock du produit concerné. Les chiffres, unités et disponibilités proviennent des services métier et restent distincts des passages documentaires utilisés pour les retours.

Le port `AnswerService` doit permettre des adaptateurs en processus et HTTP avec des tests de contrat communs. L’adaptateur local peut injecter la même logique d’application au point de composition, derrière le contrat neutre. Le backend et l’application IA n’importent pas leurs modules mutuellement. Le contrat prévoit réponses sourcées, abstention, clarification, mode dégradé et acceptation d’une génération asynchrone avec identifiant et état de suivi. La baseline extractive sert aussi de repli. Le livrable RAG vise ensuite une génération dont les affirmations sont rattachées aux preuves et dont les valeurs métier restent exactes.

## Frontières et progression

Le backend valide la session web et les droits au moment de la requête. Les appels entre services utilisent des identités, audiences, portées et durées de vie distinctes du JWT web. La délégation IA → métier est spécifique à ce sens, aux outils et au sujet autorisé. L’API métier vérifie la permission et le périmètre d’objet avant chaque lecture. Le contrôle IA filtre les sources avant recherche et le parcours revalide les preuves soumises à l’utilisateur. L’accès direct aux bases, fichiers bruts et secrets n’est pas une interface d’intégration. Les données du corpus, ses extraits, embeddings et traces suivent leurs règles d’accès et de rétention.

Après validation de la fondation du service et de ses contrats, qualifier la récupération et le scénario métier, puis comparer la génération à la baseline. La sélection LLM reste distincte et portera sur licence, enveloppe matérielle, langues et fidélité aux sources. LangGraph sera introduit dans le contrôle IA pour un graphe d’états déterministe avec interruption, clarification et reprise. Après cela, MCP exposera des outils métier en lecture seule via un adaptateur, avec le client côté IA. La réexécution contrôle les droits à nouveau. Toute validation humaine, présente ou future, reste sous le contrôle du métier.

Le retour arrière désactive le routage et l’admission du nouveau parcours, suspend ses jobs et arrête le service IA ou le moteur concerné. Le métier reste accessible par sa façade habituelle. Les projections peuvent revenir à une révision approuvée ou être reconstruites à partir de leur manifeste. Les épreuves de charge, ACL et repli conditionnent chaque montée de périmètre. [Qualification 3A.0](PHASE_3A0_REPORT.md)
