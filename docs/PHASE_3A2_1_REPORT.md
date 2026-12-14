# StockPilot AI · Qualification 3A.2.1

**GO pour les contrats, la délégation et les lectures dans la recette fictive.** L’ouverture de 3A.2.2 dépend de la validation et du gel manuel du protocole et de l’autorisation du corpus. AUD‑11 reste ouvert. Aucun déploiement principal n’a été effectué.

## Ce qui fonctionne

- `answers.v1` conserve son schéma strict et ses endpoints. La même suite compare quatre cas sur les adaptateurs existants. `answers.v2` introduit `partial`, les statuts par sous-question, les contrats de clarification, `FactEvidence`, `PassageEvidence` et `EvidenceBundle`. Les routes v2 de recette reçoivent une intention structurée pour exercer les interfaces. Un cas mixte avec demande de retours rend la partie commerciale et indique que la partie documentaire est indisponible.
- `tools.v1` fournit `catalog.resolve.read` et `product.offer.read` sur `POST /internal/v1/tools/read`. La résolution réutilise le rapprochement lexical existant, sans la politique 2D. Le métier calcule les quantités dans l’unité de référence, les conditionnements entiers et le reste. Une lecture sans droit au conditionnement renvoie uniquement la quantité de base autorisée.
- Le Business Service délivre le grant et le service IA signe une preuve par appel. Le Business Service vérifie la session, l’epoch, les capacités et les objets, consomme le nonce et applique le budget. Le service IA conserve sa base de contrôle. Le registre technique métier est provisionné uniquement par la recette. La façade v2 et les outils sont désactivés par défaut dans le backend métier.
- Les tours ont des contrats de liaison, d’option et d’expiration. La clarification précède toute lecture stock quand le produit ou le dépôt reste ambigu. La reprise, le retrieval documentaire, la génération et l’interface de conversation relèvent des phases suivantes. [Arbitrage RAG](PHASE_3A2_RAG_ARCHITECTURE_DECISION.md) · [Garanties de sécurité](PHASE_3A2_1_SECURITY.md)

## Résultats observés

| Contrôle | Résultat |
| --- | --- |
| Parité de contrats | 4 cas v1 et 5 cas v2 exécutés avec les deux adaptateurs. Les statuts, faits et options visibles concordent. UUID des preuves et instants d’observation propres à chaque appel. |
| Substitution et autorisation | Grant valide accepté. Les variantes de falsification, audience, clé, corps, destination, session, identité, portée et epoch modifiés sont refusées selon leur catégorie. |
| Rejeu et budget | Envoi simultané d’un nonce donne `200` puis `409`. Sur les appels concurrents qui suivent, un seul second succès pour un grant artificiellement plafonné à deux. Le même nonce reste refusé après le redémarrage réel du Business Service, même signé dans une nouvelle fenêtre de preuve. |
| Objets et conversion | Les produits archivés ou inconnus sont indisponibles. Les dépôts hors périmètre sont filtrés. Le stock nul vaut zéro. 25 unités vendables disponibles donnent 2 cartons de 12 et 1 unité. |
| Cohérence concurrente | Après lecture du conditionnement, un second client modifie simultanément le facteur et le stock de la fixture. Le premier snapshot reste à 12 / 25 et le suivant observe 10 / 35. Le harnais restaure les valeurs fictives. |
| Isolation et écritures | Trois connexions interbases sont refusées. Les empreintes des tables commerciales concordent avant et après les appels métier. Seul le registre technique est écrit par les outils. |
| Panne IA | Après arrêt réel de l’IA, la façade HTTP renvoie `degraded`, l’adaptateur en processus répond et le stock métier reste à `200`. |
| Régressions | 56 tests backend PostgreSQL, 68 tests du laboratoire et 4 tests unitaires de contrôle réussis. Le runner backend signale un avertissement de dépréciation Starlette/httpx. |

[Preuves et reproduction](phase_3a2_1_results/README.md)

## Coûts et ressources

Sur 30 appels séquentiels de résolution, la médiane mesurée est **33,71 ms** et le p95 **34,93 ms**. Le trajet inclut la création du grant, la preuve, le réseau, la validation, le registre et la lecture. Le contrôle cryptographique seul, exercé 40 fois dans le conteneur de qualification, mesure **0,55 ms** à la médiane et **0,65 ms** au p95. Les mesures caractérisent ces parcours ciblés. Elles ne permettent pas d’estimer un delta sous charge mixte.

Le moteur Docker disposait de 12 vCPU et environ 7,66 Gio. Un instantané de recette relève **53,89 Mio** pour l’IA sur 256 Mio, **85,84 Mio** pour le métier HTTP sur 384 Mio, **97,55 Mio** pour le comparateur local sur 384 Mio et **104,20 Mio** pour PostgreSQL sur 768 Mio. Les plafonds respectifs sont 1, 1, 1 et 2 vCPU. Les réseaux sont privés et les configurations d’exposition hôte sont vides. [Relevé brut](phase_3a2_1_results/resources.json)

## Fichiers et suite

| Chemins | Modification |
| --- | --- |
| `packages/contracts/{answers_v2,tools_v1}.py`, `packages/interservice/tools.py` | Contrats stricts, grant et preuve. |
| `packages/answer_service/{http,tools_probe}.py` | Admission réseau commune et parcours de qualification partagé entre adaptateurs. |
| `backend/app/modules/ai_gateway/{tool_authorization,tools_routes,tool_reads}.py`, `backend/app/modules/stocks/queries.py` | Contrôles, quotas durables, lectures et réemploi de la disponibilité métier. |
| `backend/app/core/config.py`, `backend/app/main.py`, `backend/tests/test_ai_gateway.py` | Activation conditionnelle de recette et couverture de la séparation des profils. |
| `services/ai/ai_service/{config,main,tools}.py` | Réception privée du contrat v2 et preuve de possession lors d’un appel outil. |
| `ai_lab/configs/phase_3a2_1/`, `ai_lab/phase_3a2_1/` | Recette réseau et SQL, fournitures fictives, harnais et régressions isolées. |
| `docs/PHASE_3A2*.md`, `docs/phase_3a2_1_results/`, `docs/PROJECT_ROADMAP.md` | Décision, protocole, qualification et feuille de route. |

Le passage à 3A.2.2 exige la validation humaine des partitions, des dénominateurs et seuils, du corpus fictif et des règles de visibilité et révocation. Le protocole prévoit quatre registres linguistiques et une grille bornée de chunking et fusion. Aucun jeu d’évaluation et aucun résultat de cette grille n’ont été produits. [Protocole à geler](PHASE_3A2_EVALUATION_PROTOCOL.md)
