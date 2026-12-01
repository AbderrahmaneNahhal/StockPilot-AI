# Roadmap

État au 30 novembre 2026. Les phases sont ajustables selon le calendrier académique
et les retours terrain. Aucune date de soutenance n’a été fournie.

| Phase | Livrable et sortie attendue | Dépendances | État |
| --- | --- | --- | --- |
| 0 — Initialisation | API, interface, PostgreSQL, migrations, Compose, tests, documentation | Outils locaux et moteur Docker | Implémentation livrée ; validation d’exécution détaillée dans le rapport |
| 1A — Authentification et catalogue | JWT/RBAC, utilisateurs, produits/conditionnements/codes-barres, images, étiquettes et pagination | Phase 0 | Implémentée ; résultats dans PHASE_1A_REPORT.md |
| 1B — Partenaires et échanges | Clients, fournisseurs, associations, imports CSV/Excel confirmés et exports filtrés | Phase 1A, validation du grossiste | Implémentée ; résultats dans PHASE_1B_REPORT.md |
| 1C — Stocks | Emplacements, mouvements, camion, réservations, inventaires et idempotence | Phases 1A–1B, recette combinée et validation terrain | Implémentée ; recette utilisateur et matériel à valider |
| 2 — IA visuelle | OCR/VLM, extraction structurée de factures et écran de validation, candidats visuels | Catalogue minimal, documents annotés et anonymisés | Prévue, priorité académique |
| 3 — IA textuelle | LLM configurable, RAG sourcé, ingestion et outils de lecture métier | Phase 1, autorisations et corpus | Prévue, priorité académique |
| 4 — IA agentique | LangGraph/MCP, workflows de propositions et validations | Services métier fiables, phases 2–3 | Prévue, priorité académique |
| 5 — Soutenance IA générative | Démonstration intégrée, tests d’accès, évaluation textuelle/visuelle, rapport | Périmètre priorisé des phases 1–4 | Prévue |
| 6 — Commerce avancé | Achats, ventes, commandes, documents, prix, crédit, paiements et retours | Stock et identité fiables, fiscalité/arrondis validés | Prévue |
| 7 — Distribution mobile | Tournées, stock camion, Flutter, hors connexion et clôture | Phases 1 et 6, stratégie de conflits | Prévue |
| 8 — Espace B2B | Catalogue et prix par client, panier, commandes et suivi | Phases 1 et 6, tests d’isolation | Prévue |
| 9 — Décisionnel | BI, prévisions, réapprovisionnement, chargement et anomalies | Historiques suffisants et de qualité | Prévue, conditionnelle aux données |
| 10 — Terrain | Tests grossiste, sécurité, déploiement progressif, documentation finale | Modules retenus, sauvegardes et validation utilisateur | Prévue |

## Chemin académique prioritaire

Après le socle technique, limiter la Phase 1 au catalogue, aux accès et aux stocks
nécessaires à une démonstration fiable. Démontrer ensuite extraction d’une facture
avec validation humaine, recherche visuelle par candidats, questions RAG sourcées
et un workflow agentique de proposition. Les opérations de vente non implémentées
en Phase 6 resteront des brouillons ou des propositions non exécutables en Phase 4.
Les fonctionnalités commerciales complètes ne seront pas annoncées pour la
soutenance sans implémentation et tests correspondants.

## Points de passage

1. Phase 0 : vérifications réelles de la stack et levée des limites du rapport.
2. Phase 1 : tests de transactions concurrentes, idempotence et accès interclients.
3. Phases 2–4 : corpus anonymisé, jeu d’évaluation, mesures et validation humaine.
4. Phase 5 : démonstration reproductible, limites et données fictives identifiées.
5. Phase 9 : audit de qualité et de profondeur de l’historique avant tout entraînement.
6. Phase 10 : essais de restauration et protocole terrain avant mise en exploitation.

## Prochaine étape recommandée

Après revue de la Phase 1B, confirmer les classifications, portefeuilles clients,
unités/facteurs réels et règles de réservation pour la Phase 1C. Tester les modèles
d’import avec un extrait autorisé du catalogue réel. Aucun stock, mouvement ni
document commercial n’est ajouté automatiquement. La Phase 1C n’est pas commencée.
