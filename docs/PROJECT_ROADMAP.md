# Roadmap StockPilot AI

**8 décembre 2026.** Cette roadmap intègre la bascule PostgreSQL et pgvector ainsi que les expériences documentaires. Les numéros historiques
0–10 sont conservés et la phase 2 distingue les jalons 2A à 2D. Les jalons
suivent des critères de passage et la disponibilité des données. Les
estimations sont des ordres de grandeur pour une personne, hors attente
d’accès aux données, recette grossiste et calendrier de soutenance.

**10 décembre 2026.** Le pilote synthétique 2D est terminé. La politique logistique reste une référence de laboratoire. La recette attend une couverture et un risque compatibles avec ses critères de passage. [Rapport 2D](PHASE_2D_REPORT.md)

L’architecture C′ valide une séparation progressive entre métier, contrôle IA et inférence. La Phase 3A.0 a corrigé la détention de connexions SQL pendant les appels E5. AUD‑11 reste ouvert après la qualification des fondations 3A.1 en recette fictive. [Décision C′](PHASE_3_ARCHITECTURE_DECISION.md) · [Phase 3A.0](PHASE_3A0_REPORT.md) · [Phase 3A.1](PHASE_3A1_REPORT.md)

## Socle et points de départ

| Phase | Statut et preuve | Critère de clôture restant |
| --- | --- | --- |
| 0 · Fondations | Livrée. FastAPI, React, proxy, PostgreSQL, Compose et migrations. | Exercice de restauration coordonnée DB/médias avant exploitation terrain. |
| 1A · Identité/catalogue | Livrée, recette humaine rapportée. SKU, unités, codes, images et étiquettes. | Essai réel de l’imprimante et de la douchette avec références représentatives. |
| 1B · Partenaires/échanges | Livrée. Import/export, clients, fournisseurs et relations catalogue. | Valider pratiques d’import Excel, délégations et portefeuilles avec le grossiste. |
| 1C · Stocks | Livrée. Registre, inventaires, transferts, réservations et camion. | Recette terrain, décision sur archivage de produits ayant un solde et exploitation de l’historique. |
| Recette 1B/1C | 27 scénarios Chromium, 136 backend, 55 frontend lors de la dernière recette. | Maintenir la référence de test et ajouter des droits par objet selon nouveaux parcours. |
| 2.0 · Architecture | Audit, architecture, ADR, protocole et roadmap remis. | Valider le corpus autorisé et l’enveloppe de calcul du pilote. |
| 2.1 · Qualification | Laboratoire CPU/CUDA, restaurations PostgreSQL 17 et mesures pgvector exact sur copies. Fixtures et collecte préparées. | Autoriser le corpus et valider l’axe académique. |
| 2.2 · Répétition | Tri validé par le propriétaire, copies isolées, recette et retour arrière vérifiés. | Validation du corpus pour 2A. |
| 2.3 · Bascule | PostgreSQL 17 Debian, pgvector et pg_trgm sur la pile principale. Graphe Alembic consolidé. | Maintenir les sauvegardes et la procédure de reprise. |
| 2A.1 · Pipeline documentaire | Import, OCR CPU et lecture PDF native, file PostgreSQL, preuves, correction et validation. Recette Docker isolée et baseline synthétique mesurée. | Autoriser le corpus réel, éprouver la rétention et organiser la mesure du temps de correction. |

Référence de preuve [rapport E2E](PHASE_1B_1C_E2E_REPORT.md) et
[audit 2.0](PHASE_2_0_ARCHITECTURE_AUDIT.md), [qualification 2.1](PHASE_2_1_REPORT.md) et
[bascule 2.3](PHASE_2_3_REPORT.md).

## Module d’IA générative

| Jalon | Priorité, dépendances et données | Sortie mesurable | Repli | Effort indicatif |
| --- | --- | --- | --- | --- |
| 2A.1 · Pipeline documentaire | Baseline implémentée. PDF/image, OCR CPU, file durable, revue, contrôles catalogue et validation de la pièce. | Recette Chromium et métriques E1 sur un corpus synthétique gelé. | Saisie et correction dans la revue. | Réalisé en recette |
| 2A.2 · Comparaison documentaire | Baselines, PP-OCRv5 et VLM évalués en laboratoire sur un nouveau jeu de maquettes gelé. | Les trois fusions dépassent 15 s au p95 par page et échouent au critère de gain sur les lignes complètes. Le temps de correction terrain reste à mesurer. | Pipeline 2A.1 et validation humaine en recette. | Campagne terminée. Intégration différée. |
| 2A.3 · Rapprochement commercial | Revue documentaire reliée au catalogue, alias validés et brouillon local de messages copiés, en français, arabe, Darija latine et mixte. | 40 lignes synthétiques gelées, mesures sur annotations et après extraction, absence de mutation commerciale vérifiée. L’essai opérateur reste soumis à autorisation. | Confirmation humaine et choix manuel. | Recette synthétique validée. [Rapport](PHASE_2A_3_REPORT.md) |
| 2B · Recherche hybride et multimodale | Textes multilingues, E5, BGE-M3, SigLIP 2, fusion RRF et pgvector exact jusqu’à 20 000 vecteurs. | Top-K, erreurs et ressources mesurés sur corpus synthétique gelé. E5 CPU en recette. Photos commerciales à qualifier. | Recherche lexicale, contrôles métier et validation humaine. | Recette isolée livrée. [Rapport](PHASE_2B_REPORT.md) |
| 2C · Adaptation supervisée | LoRA, dégel partiel, reranking et extraction évalués sur un test synthétique gelé, avec généralisation par familles. | Entraînements locaux et comparaisons livrés. Intégration du modèle spécialisé écartée après application des seuils. | E5 pré-entraîné en recette et confirmation humaine. | Campagne terminée. [Rapport](PHASE_2C_REPORT.md) |
| 2C.1 · Stabilisation | Remédiation et qualification sur une pile isolée. | Contrat de schéma, médias, ACL, activation, reprise et dossier qualité. | Revue des preuves et quatre décisions séparées. | [Campagne et limites](PHASE_2C1_REPORT.md). |
| 2D · Calibration et abstention | Pilote synthétique réalisé sur 432 groupes et trois partitions gelées. | Politique expérimentale avec 39/176 acceptations et 3/39 erreurs critiques au test. Résultats par langue, risques et incertitude documentés. | Revue et clarification humaine. | Laboratoire livré. NO-GO recette. Confirmatoire soumis à autorisation distincte. [Rapport](PHASE_2D_REPORT.md) |
| 3A.0 · Optimisation AUD‑11 | Recette fictive, mesures appariées et correction de la détention SQL autour d’E5. | Preuves, latence du catalogue et maintien des latences métier sous charge. | Référence existante et repli lexical. | [Rapport](PHASE_3A0_REPORT.md) |
| 3A.1 · Fondation du service IA et contrats | Contrats versionnés, deux adaptateurs AnswerService, service privé et bases séparées en recette fictive. | Contrats comparés, délégation à usage unique, isolation SQL, saturation et arrêt IA mesurés. | Adaptateur en processus et désactivation de la route. | GO fondations en recette. AUD‑11 ouvert. [Rapport](PHASE_3A1_REPORT.md) |
| 3A.2.1 · Contrats et outils métier | Contrats `answers.v2` et `tools.v1`, grant émis par le métier, preuve signée par l’IA et lecture composite. | Essais de sécurité et de cohérence en recette fictive. | Façade IA désactivée par défaut. | [Arbitrage RAG](PHASE_3A2_RAG_ARCHITECTURE_DECISION.md) |
| 3A.2.2 · Corpus et retrieval | Ingestion, ACL, quatre chunkings, récupération et fusion livrés sur fixtures. Draft-2 approuvé et jeux préparés. | Essais techniques réalisés. | Repli lexical testé. | Grille scientifique et annotations définitives reportées à la campagne Master 2. [Rapport](PHASE_3A2_2_REPORT.md) |
| 3A.2.3 · RAG extractif | Résolution, conditionnement, disponibilité, retours cités, relance de clarification et abstention sur fixtures isolées. | Cas fonctionnels ciblés réussis, y compris revalidation des preuves et des droits. | Extraits et lectures structurées, repli lexical. | GO fonctionnel en recette. Qualification scientifique reportée à Master 2. [Rapport](PHASE_3A2_3_REPORT.md) |
| 3A.3 · RAG génératif multilingue | Interface conversationnelle de recette, routage quatre registres, composition générative contrôlée et comparaison de deux modèles sur fixtures. | Exécution CPU/CUDA, tests fonctionnels, revalidation et arrêt réel du LLM réussis. Qwen expérimental, routage autonome sous seuil. | RAG extractif activé par défaut. | GO fonctionnel recette, NO-GO qualification LLM autonome et pile principale. AUD‑11 ouvert. [Rapport](PHASE_3A3_REPORT.md) |
| 3B · LangGraph | Graphe déterministe, mémoire PostgreSQL, clarification native et reprise, génération contrôlée sur fixtures. | Qualification fonctionnelle de la reprise, isolation, révocation, budgets, citations et arrêt réel du LLM. | RAG extractif et abstention. | GO fonctionnel recette isolée, AUD‑11 ouvert, qualification scientifique Master 2 et validation humaine avant MCP. [Rapport](PHASE_3B_REPORT.md) |
| 3C · MCP | Adaptateur métier en lecture seule avec client dans le service IA. | Outils bornés, authentification, refus et revalidation par objet. | Contrats internes typés. | Après validation humaine de 3B |
| 5 · Démonstration et évaluation | Préparer la soutenance du module génératif avec étapes 2A, 2B et 3 au niveau validé. | Scripts de mesure, récit action–preuve–correction humaine, métriques et limites, démo reproductible sans exposition de données réelles. | Mode hors ligne sur corpus fictif avec extraits, recherche et revue humaine. | 3–5 jours |

## Master 2 et évolution métier

| Jalon | Priorité, dépendances et données | Sortie mesurable | Repli |
| --- | --- | --- | --- |
| M2.1 · Commandes et corpus | Valider le périmètre et la littérature avec l’encadrement. Couvrir WhatsApp, documents, photos et langues du commerce, avec groupes et splits indépendants. | Corpus autorisé, erreurs critiques définies, baselines de saisie et de rapprochement publiées. | Réduire le périmètre aux canaux et strates suffisamment représentés. |
| M2.2 · Risque et clarification | Comparer hybride, alias appris, adaptation légère, prédiction sélective et clarification. Fixer la politique sur calibration indépendante. | Courbes risque-couverture, erreurs critiques, coût de revue, incertitudes et comparaison par langue/canal. | Workflow de revue et clarification déterministe. |
| M2.RAG · Qualification scientifique | Finaliser les annotations H/G/S et la matrice A, conserver les groupes et le protocole 3A.2, geler la sélection retrieval et le candidat extractif avant test scellé. Qualifier séparément la compréhension et la génération multilingue. | Comparaison des chunkings et méthodes, mesures retrieval et pipeline, intervalles, qualité linguistique, charge et sécurité selon les protocoles préenregistrés. | Recette extractive fictive avec abstention et revue humaine. |
| 6 · Commerce avancé | Prioriser achats/réceptions et capture des commandes/ventes pour la collecte réelle. Prix, documents, paiements, créances et retours par sous-jalons. | Transactions idempotentes, unités et prix figés, retours réconciliés. Journal minimal des commandes, ventes, ruptures, retours et événements de tournée. | Digitalisation contrôlée minimale et exports datés, sans déployer les actes financiers incomplets. |
| 7 · Distribution mobile | Après services commerce et gouvernance du stock camion. Flutter, sync et conflits, tournée et clôture. | Tests hors connexion, reconnexion, doublons et révocation. Préparation/vente/retours alignés sur droits et contraintes réels. | Web responsive en ligne pour workflows déjà disponibles. |
| 8 · Catalogue client B2B | Après commandes et prix autorisés, rattachement compte–client et tests croisés. | Prix/commandes et documents strictement isolés, parcours panier, suivi et accès révoqué vérifiés. | Vue catalogue sans prix négociés, si elle est autorisée, ou profil actuel. |
| 9 · Décisionnel et évaluation réelle | Après historique suffisant de 6/7. Prévision de la demande, anomalies, réapprovisionnement et chargement du camion sous incertitude. | Validation glissante contre baselines puis observation prospective. Protocole et mesures de la phase 2.0 conservés pour le chargement. | Indicateurs déterministes et règles de seuil, simulations clairement identifiées. |
| 10 · Terrain | Candidats validés, contrat d’hébergement, droits, sécurité et démarche utilisateur. | Restauration répétée, sauvegarde, observabilité, validation matérielle et humaine, procédure de support et de bascule. | Déploiement local et pilote restreint sur données autorisées. |

```mermaid
flowchart LR
    S["Socle 0 → 1C et recette"] --> A["2.0 · audit"]
    A --> A1["2.1 · qualification isolée"]
    A1 --> A2["2.2 · répétition et tri"]
    A2 --> A3["2.3 · bascule PostgreSQL et pgvector"]
    A3 --> D["2A · pièces, commandes et revue"]
    A1 --> C["M2.1 · corpus des commandes"]
    D --> V["2B · recherche multimodale"]
    D --> R["3A · AUD-11, fondation, RAG"]
    R --> G["3B · LangGraph"]
    G --> MCP["3C · MCP en lecture seule"]
    D --> E["5 · soutenance générative"]
    V --> E
    G -.-> E
    C --> M["M2.2 · risque et clarification"]
    V --> TUNE["2C · adaptation supervisée"]
    TUNE --> CAL["2D · calibration et abstention"]
    CAL --> M
    S --> B["6 · commerce et collecte numérique"]
    B --> F["7 · Flutter et distribution"]
    B --> W["8 · B2B"]
    B --> L["9 · évaluation décisionnelle réelle"]
    M --> E
    F -.-> L
    L --> T["10 · pilote terrain"]
```

### Décisions de passage

- Si l’accès au papier est retardé, avancer sur interfaces, droits et
  simulations. Les mesures terrain attendent les pièces et séries autorisées.
- Si l’OCR CPU marque un gain, livrer la revue avant le VLM. Si le GPU local
  ou distant est inadapté, garder le service CPU et réserver le VLM à la comparaison.
- En cas de latence vectorielle conforme, garder la recherche exacte. À la
  première contrainte réelle d’ANN ou de multi-hôte, rouvrir l’ADR concerné.
- Si la démonstration doit être raccourcie, garder le parcours de pièce
  sourcée, la recherche à candidats et le RAG sur documentation. Les agents
  multiples, MCP et le commerce avancé restent optionnels pour cette démo.
- Pour le Master 2, valider l’axe avec l’encadrement et figer l’hypothèse,
  les baselines, le coût des erreurs et les groupes de calibration et de
  test. Les résultats de simulation logistique restent documentés à part.

**Prochaine étape.** Dans la fenêtre approuvée pour 2A, constituer un lot
autorisé de pièces et commandes FR/arabe/Darija Latin/mixtes, puis
chronométrer la saisie de référence et comparer extraction native et OCR
CPU. Cadrer la collecte du journal commercial avec le grossiste.
[Critères de l’expérience E1](AI_EXPERIMENTATION_PLAN.md#3-expériences-ia-générative)
