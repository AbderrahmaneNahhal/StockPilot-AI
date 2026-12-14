# StockPilot AI · Arbitrage RAG 3A.2

L’architecture C′ conserve trois plans. Le Business Service décide des droits et détient les données métier. Le service IA reçoit les périmètres et assemble des preuves autorisées. L’inférence est une dépendance privée et bornée. La recette demeure fictive et AUD‑11 reste ouvert. [Décision C′](PHASE_3_ARCHITECTURE_DECISION.md)

| Étape | Périmètre |
| --- | --- |
| 3A.2.1 | Contrats, grant d’outils, preuve par appel et lectures métier. Qualification sur quelques fournitures fictives et préenregistrement scientifique. |
| 3A.2.2 | Corpus fictif approuvé, ACL des sources, ingestion, chunking et retrieval. Exécuter la grille après gel du protocole. |
| 3A.2.3 | Pipeline extractif, citations, clarification, interface et qualification de bout en bout. |
| 3A.3 | Évaluer la génération asynchrone et des modèles légers, avec budgets fixés après mesure. La sélection finale reste ouverte. |

```mermaid
flowchart LR
    U["Client"] --> B["Business Service · session et droits"]
    B -->|"Délégation IA et grant signé Business"| A["Contrôle IA"]
    A -->|"Grant et preuve signée IA par appel"| T["Outils métier · epoch, objets, nonce et budget"]
    T --> S[("PostgreSQL métier · snapshot")]
    S --> T
    T --> F["FactEvidence"]
    A -.-> R["3A.2.2 · filtrer ACL, récupérer puis revalider"]
    R -.-> P["PassageEvidence"]
    F --> E["Evidence Bundle"]
    P -.-> E
    E -.-> X["3A.2.3 · réponse extractive et vérification"]
    E -.-> G["3A.3 · génération asynchrone bornée"]
    G -.-> X
    X -.-> B
```

Le Business Service émet exclusivement les grants. L’IA prouve par appel qu’elle détient sa propre clé. Le grant borne la durée, les capacités et le nombre d’appels, et le métier contrôle la session, l’epoch et chaque objet. Le conditionnement et le stock sont lus dans un snapshot PostgreSQL cohérent. Les permissions associées restent distinctes.

`answers.v1` reste compatible avec les clients stricts de 3A.1. `answers.v2` représente les réponses partielles, les statuts par sous-question, les tours et les preuves. `answered` exige une preuve pour chaque sous-question demandée. `tools.v1` stabilise les lectures métier indépendamment des futures interfaces. Le marqueur `fixture` est conservé en recette. La reprise de clarification exigera la liaison au sujet, à la session et à l’expiration du tour, puis une revérification des options et droits.

Le pipeline sera composé d’étapes testables indépendamment, depuis le routage jusqu’à la restitution, pour permettre un futur passage à LangGraph. E5-small reste le témoin dense. La comparaison de chunking et de fusion est bornée et préréglée sur validation. La réservation 2+2 n’est pas systématique. Un reranker ne passe le jalon qu’après démonstration d’un bénéfice apparié sous le budget. Le dossier de preuves rassemble des faits métier et passages autorisés, versionnés et revalidés. L’extractif sert de référence et de repli. La génération asynchrone exige un seuil d’intérêt par rapport à ce témoin et un budget mesuré pour les délais, la mémoire, la file et la concurrence. [Protocole scientifique](PHASE_3A2_EVALUATION_PROTOCOL.md)
