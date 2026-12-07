# Plan d’expérimentation IA et innovation

**Phase 2.1 · 6 décembre 2026.** Les mesures matérielles et vectorielles
de la qualification figurent dans le rapport. Les comparaisons de modèles
et les seuils qui suivent constituent un protocole futur à valider avec le
grossiste et l’encadrement avant ouverture du jeu de test.
[Résultats techniques](PHASE_2_1_REPORT.md)

## 1. Question scientifique principale

**Compréhension multimodale et multilingue des commandes commerciales
avec automatisation à risque contrôlé.** À couverture égale, la fusion
de preuves et l’apprentissage contrôlé d’alias réduisent-ils les erreurs
de SKU, quantités et conditionnements par rapport à une recherche exacte
et lexicale des commandes en français, arabe, Darija Latin et mélange
de langues ? Quel gain apporte une clarification ciblée avec une seule
interaction humaine ?

- H1. Trigrammes et alias validés améliorent le rappel de variantes
  linguistiques par rapport aux références exactes. Tester séparément les
  alias, le texte dense, l’image et la fusion.
- H2. Une extraction contrainte et un seuil calibré à partir de signaux
  mesurables diminuent les erreurs critiques parmi les suggestions
  présentées. Le score déclaré par le LLM est une caractéristique
  éventuelle à évaluer sur calibration.
- H3. Une question ciblée sur SKU, quantité ou unité améliore la part
  de commandes correctement résolues pour un coût de revue acceptable.
  Comparer une règle de clarification déterministe à la sélection
  agentique seulement quand un gain est plausible et mesurable.

L’axe, les hypothèses et le périmètre restent soumis à validation
académique. La revue comparera notamment prédiction sélective,
compréhension documentaire, rapprochement catalogue, traitement de la
Darija et clarification. Ces références constituent des points de départ
pour la revue.
[Prédiction sélective](https://papers.neurips.cc/paper/2017/hash/4a8423d5e91fda00bb7e46540e2b0cf1-Abstract.html) ·
[Atlas-Chat, LoResLM 2025](https://aclanthology.org/2025.loreslm-1.2/)

### Axe chargement proposé en phase 2.0, différé

**À capacités identiques, un chargement qui tient compte de plusieurs scénarios
de demande intermittente améliore-t-il le service du camion tout en réduisant
les invendus, une fois les commandes confirmées couvertes ?**

Hypothèse historique pour un axe ultérieur. Définir une méthode de chargement à deux
étapes. La première décide du chargement par SKU et conditionnement avant
le départ. La seconde évalue ventes directes, ruptures et retours selon les
scénarios, sans supposer le futur connu au moment de charger. La contribution
évaluée est l’effet de la représentation de l’incertitude et du traitement de
la queue de pertes sous contraintes métier. Utiliser OR-Tools seul ne
constituerait pas une contribution. L’originalité académique doit être
confirmée par une revue de littérature et une comparaison avec les
approches de chargement/réapprovisionnement pertinentes.

**Hypothèses pré-enregistrées.** H1, scénarios + pénalité de risque réduisent
la perte opérationnelle moyenne et les jours de perte élevée par rapport
au même solveur à prévision ponctuelle. H2, le gain est surtout visible en
demande intermittente, poussée saisonnière ou capacité saturée. H3, des règles
simples suffisent en demande régulière avec capacité excédentaire. Publier
aussi les pertes de performance et les intervalles compatibles avec un
effet nul. L’axe IA générative évalue séparément lecture, recherche et réponses.

## 2. Données, annotations et reproductibilité

| Corpus | Collecte et annotation proposées | Découpage et contrôles |
| --- | --- | --- |
| Pièces papier, scans, photos et PDF natifs | Premier lot de 40–60 documents autorisés, stratifié type, fournisseur, FR/AR/mixte, photo nette/difficile, tableaux longs. Élargir vers 150–300 si accessible et justifié par la précision des intervalles. Annoter champs, valeurs brutes/normalisées, pages/boîtes, tables et correspondances SKU/unité. Deux relectures sur champs critiques et sous-échantillon, arbitrage et taux d’accord. | Grouper pages, copies quasi identiques et modèles d’un même fournisseur. Test de fournisseurs/gabarits non vus et test temporel séparé sur fournisseurs connus si volume suffisant. Stratifier la qualité. Réduire le nombre d’hypothèses si une strate manque. |
| Produits et requêtes | Démarrer avec familles divergentes et paires difficiles. Par exemple 150–300 SKU, plusieurs prises distinctes par SKU, références et requêtes réelles autorisées, inclure images d’articles absents. Annoter SKU, conditionnement, famille, exact/substitut et inconnus. Jeu élargi de 4 000 entrées pour l’échelle. | Séparer sources et séances photo. Dédoublonner hash et similarité perceptuelle avant split. Test références nouvelles mais indexées à l’inférence, et inconnues absentes de l’index. Produits proches et alias des mêmes fournisseurs groupés pour le fine-tuning. Les requêtes annotées du test restent gelées. |
| Documentation et RAG | Corpus versionné avec propriétaires, ACL, pages/sections. Préparer questions factuelles, règles voisines, questions sans réponse, accès refusés et documents contenant des instructions incongrues. Annotation des passages autorisés et réponse attendue. | Grouper sections très proches et variantes de questions. Évaluer séparément recherche, citations et génération. Tester l’isolement de chaque rôle et d’objets différents de même rôle après révocation et réindexation. |
| Séries de demande et tournées | Numériser par ordre chronologique, conserver source et confiance. Données nécessaires : date de demande et réalisation, SKU/unité, canal, quantités commandées/servies, ruptures et refus, stocks début/fin, mouvements, retours, prix/marge et délai connus à date. Pour camion : commandes confirmées, arrêts, ventes directes, résidus, capacité poids/volume et contraintes opérationnelles. | Scinder dans le temps. Préparer des périodes d’apprentissage/validation/test et une validation prospective en mode conseil. Ne jamais utiliser une marge ou un statut connu après départ. Isoler opérations fictives, corrections, transferts et données manquantes. |
| Simulation identifiée | Générer demande intermittente, vagues avant rentrée scolaire, hétérogénéité SKU, chocs, coûts et capacités plausibles sous paramètres explicites. Simuler distinctement demande souhaitée, ventes servies, invendus et rupture. | Graines publiques, paramètres enregistrés, épisodes appariés, régimes tenus à part. Inclure scénarios fortement différents du modèle supposé pour mesurer la robustesse. Les résultats synthétiques établissent des propriétés sous hypothèses. |

Utiliser des identifiants pseudonymisés stables, appliquer les autorisations
avant export et documenter consentement/droits de réutilisation, périmètre,
durée de rétention et transformations. Retirer coordonnées, noms, métadonnées
EXIF et éléments identifiants non nécessaires. Garder les preuves annotées
sous accès restreint, sans annexes réelles dans Git. L’anonymisation d’une image
inclut ses pixels, pas seulement les colonnes d’un tableau.

Manifeste versionné de chaque jeu (hash, source, règles, langues, splits,
version annotations et mesures). Geler entraînement, validation, calibration
et test. Choisir modèle, hyperparamètres et prompts sur validation. Apprendre
la transformation du risque et fixer la politique d’abstention sur calibration
avec validation interne ou sous-partitions si le volume le permet. Mesurer
le test final sans retouche et versionner toute nouvelle campagne. Répéter avec
au moins trois graines si entraînement et intervalles bootstrap appariés par
document, groupe de SKU, tournée ou blocs temporels selon tâche. Les métriques
par exemplaire ne sont pas des observations indépendantes lorsque la source
est commune. Figer révision des modèles, licences, quantification, versions
des librairies, CPU/GPU, contexte, résolution et paramètres de lancement.
[Format, collecte et contrôles](../ai_lab/datasets/README.md)

## 3. Expériences IA générative

| ID | Comparaison et facteurs contrôlés | Métriques et seuils proposés |
| --- | --- | --- |
| E1 · Document | Mesurer saisie manuelle, PDF natif, OCR Tesseract et règles, puis alternatives PaddleOCR et Docling. Facteurs isolés : relecture de la couche native, orientation/perspective, analyse de tableau, VLM ciblé. Même jeu et mêmes bornes de sortie, mesure opérateur en ordre alterné si disponible. | CER/WER sur transcriptions par langue, exactitude des champs bruts et normalisés, précision/rappel/F1 de lignes et champs, taux de facture entièrement correcte, erreurs critiques et temps de correction. Cible initiale ≥95 % de champs critiques exacts dans les brouillons sur pièces lisibles et ≥20 % de temps médian de correction gagné sur la saisie manuelle. Publier chaque strate, y compris les échecs. Aucun champ sans preuve accepté automatiquement. |
| E2 · Recherche catalogue | Exact + trigrammes, puis E5/BGE, image CLIP/OpenCLIP vs SigLIP2, OCR emballage, métadonnées, fusion et reranking. Ablations indépendantes et mélange avec photos difficiles. | Recall@1/5/10, MRR, nDCG@10, taux de confusion SKU/conditionnement, erreur sélective vs couverture, taux de faux rapprochement d’inconnus. Cible pilote Recall@5 ≥90 % sur SKU connus, faux rapprochements ≤5 % au seuil de suggestion publié. Cibles à vérifier aussi sur variantes et requêtes FR/AR. |
| E3 · Vectoriel | Pgvector exact comparé à une référence FP64 sur vecteurs synthétiques en 2.1. Rejouer sur catalogue autorisé avec filtres ACL et charge mixte. Ouvrir HNSW, IVFFlat ou Qdrant seulement si l’exact échoue au budget. | p50/p95, Recall@K, résultats manquants sous filtre, RAM/disque, rebuild, temps SQL et p95 métier. Cible pilote p95 SQL ≤100 ms pour 4 000 SKU sans encodage et hausse p95 métier ≤10 % en charge mixte. ANN conditionné à un gain p95 ≥25 % et Recall@10 ≥0,98 à tous filtres qualifiés. |
| E4 · RAG | Lexical, dense, fusion, reranking sur même corpus, puis extractif vs local quantifié vs distant si autorisé. Séparer routage vers stock/API des questions documentaires. | Recall de preuve, exactitude et complétude des citations, vérité des affirmations par vérification humaine, abstention, refus d’accès, valeurs et unités égales au service. Garde de sortie : zéro citation hors ACL, zéro outil interdit exécuté et 100 % des valeurs déterministes conformes dans les scénarios de sécurité et d’intégrité. Les critères concernent le jeu testé. |
| E5 · Orchestration | Workflow déterministe avec scénario linéaire, puis demande à lectures multiples, arrêt/reprise, job échoué, changement de droits et approbation périmée. Comparer Python à LangGraph seulement si la reprise à plusieurs branches apporte un besoin démontré. | Taux de tâches achevées, p95, ressources, coût, rejouabilité, doublons, nombre d’outils et erreurs d’autorisation. Exiger zéro mutation hors approbation et zéro effet métier doublé aux reprises testées. |
| E6 · Commandes et abstention | Saisie manuelle, règles structurées + correspondance exacte/trigrammes, récupération hybride + extraction contrainte, puis adaptation légère si justifiée. Évaluer le même texte issu du canal ou de l’OCR. Comparer clarification fixe et ciblée sur ambiguïtés appariées avec réponses convenues. | Exactitude de commande entière et de chaque champ, erreur critique parmi les propositions, risque-couverture, couverture au risque cible, erreur par langue/canal et temps de revue. Mesurer séparément inconnus, ambiguïtés, faux rapprochements et coût de clarification. |

### Candidats à verrouiller avant les expériences

| Voie | Baseline et comparateurs | Licence et compatibilité à confirmer au gel |
| --- | --- | --- |
| Documents | Texte natif local, OCR Tesseract puis PaddleOCR. Docling ou PP-Structure pour les tableaux. VLM uniquement sur un lot difficile si les erreurs le justifient. | pypdf BSD-3, Tesseract et PaddleOCR Apache-2.0, Docling MIT pour le code. Fixer versions, langues `fra`/`ara`, moteur de rendu et révision de chaque poids. Tester CPU en premier. [pypdf](https://github.com/py-pdf/pypdf/blob/main/pyproject.toml) · [Tesseract](https://github.com/tesseract-ocr/tesseract/blob/main/LICENSE) · [PaddleOCR](https://github.com/PaddlePaddle/PaddleOCR/) · [Docling](https://github.com/docling-project/docling/blob/main/LICENSE) |
| Texte | SKU, fournisseurs et alias validés puis pg_trgm. multilingual-e5-small 384, BGE-M3 dense 1 024 en comparateur, reranking de la liste courte si erreur résiduelle. | E5-small et BGE-M3 MIT. Figer la convention `query:/passage:`, la casse et les préfixes, tester les références brèves et le coût CPU. [E5](https://huggingface.co/intfloat/multilingual-e5-small) · [BGE-M3](https://huggingface.co/BAAI/bge-m3) |
| Vision | CLIP ViT-B/32 ou SigLIP2 base 224, OCR des emballages, puis fusion avec texte et filtres. Comparer DINOv2 et éventuellement DINOv3 sur des variantes proches. | CLIP MIT pour le dépôt, SigLIP2 Apache-2.0 et DINOv2 standard Apache-2.0 pour le dépôt. DINOv3 et certains dérivés ont des conditions propres. Fixer checkpoint, résolution, dimension mesurée et droit d’utilisation des poids. [CLIP](https://github.com/openai/CLIP/blob/main/LICENSE) · [SigLIP2](https://huggingface.co/google/siglip2-base-patch16-224) · [DINOv2](https://github.com/facebookresearch/dinov2/blob/main/LICENSE) · [DINOv3](https://github.com/facebookresearch/dinov3/blob/main/LICENSE.md) |
| Commandes | Règles sur JSON Schema puis LLM multilingue compact, par exemple Qwen3-1.7B. Atlas-Chat-2B sert de comparateur Darija dans le même protocole. | Qwen3 Apache-2.0, Atlas-Chat sous conditions Gemma. Vérifier révision, prompt, décodage contraint, quantification et budget mémoire du chemin réel. [Qwen3](https://huggingface.co/Qwen/Qwen3-1.7B) · [Atlas-Chat](https://huggingface.co/MBZUAI-Paris/Atlas-Chat-2B) |
| Adaptation | Encodeur/reranker léger, paires contrastives et négatifs difficiles de train. LoRA si les erreurs justifient de modifier le générateur ou le VLM. | Répéter sur ≥3 graines, comparer au modèle gelé et aux alias seuls. Vérifier licences des poids et du corpus, compatibilité et autorisations avant tout calcul externe. |

### Protocole de risque et de clarification

Une erreur sur SKU, quantité ou conditionnement rend la ligne critique.
Rapporter aussi le risque sur la commande entière. La couverture est la
fraction de propositions présentées au seuil, et le risque sélectif la
fraction de propositions critiques parmi elles. Définir le budget de
risque et la couverture minimale avant l’essai. Sur calibration, comparer
seuil heuristique, régression logistique ou isotone selon volume, avec
marge Top-K, preuves natives/OCR, conflits d’unités et signaux d’inconnu.
Publier la courbe risque-couverture du test gelé, ses intervalles par
bootstrap groupé, le score de Brier sur vérification de calibration et
les strates de langue, canal, type documentaire et rareté. Un intervalle
large ou un changement de distribution déclenche une collecte
supplémentaire ou une politique de revue plus prudente.

Pour la clarification, annoter le motif de l’ambiguïté et une réponse de
référence autorisée. Mesurer la résolution après une question, les
clarifications inutiles, la durée et les erreurs persistantes. Toute
suggestion retenue passe par validation humaine avant écriture métier.

### Mesures et contrôles

- OCR : CER et WER = distance d’édition / longueur de référence, par caractère
  et par mot. Fixer règles de normalisation et segmentation arabe, garder
  versions brute et normalisée. Les valeurs numériques se comparent en
  Decimal avec unités et tolérances métier documentées. Une ligne déplacée
  peut rester correcte. Un prix affecté au mauvais SKU est une erreur critique.
- Catalogue : classer au niveau SKU et conditionnement, fixer la vérité
  terrain pour substituts et variantes. Recall@K mesure la présence attendue,
  MRR le rang de la première bonne réponse, nDCG la qualité d’un classement
  avec degrés de pertinence. Le rappel ANN de l’exact et la qualité métier
  font l’objet de colonnes séparées.
- Test vectoriel : volumes **4k, 20k, 100k objets** dérivés fictifs ou anonymisés,
  plusieurs vues et extraits. Filtres sans restriction puis environ 10 % et 1 %
  de sélection. Comparer à froid et à chaud, charges 1 et 4 requêtes concurrentes,
  et rejouer des lectures/écritures stock sur instance isolée. Ajuster
  `ef_search` ou listes/probes uniquement sur validation. Mesurer le coût de
  conservation simultanée de deux générations d’index.
- Performance : figer l’hôte, limites Docker, nombre de threads, lots et
  résolution. Séparer latence chargement, OCR/encodage, recherche, reranking,
  génération et validation. Publier p50/p95, RSS de pointe, VRAM si applicable,
  taille des poids, taux d’échec et débit. Budget exploratoire d’un seul job
  CPU avec pic worker ≤2 Gio et p95 OCR baseline ≤15 s/page sur le corpus
  pilote. Si le poste ne peut tenir ce budget sans pénaliser la base, réduire
  la concurrence ou isoler le calcul. Ce sont des seuils à tester.
- Coût : par lot de pièces effectivement validées, comptabiliser pages/tokens,
  heures CPU/GPU, stockage, transfert, réessais et temps opérateur. Tarifs
  réels relevés à la date du devis ou de la campagne. Comparaison locale et
  distante sur les mêmes pièces autorisées, sans extrapoler d’un benchmark tiers.

Les benchmarks publics fournissent une référence de tâche et une piste
d’outillage. Ils ne mesurent ni la qualité locale ni les factures marocaines
du grossiste. [OmniDocBench, 2024](https://arxiv.org/abs/2412.07626) · [SigLIP2, 2025](https://arxiv.org/abs/2502.14786)

## 4. Adaptation des modèles

| Approche | Données utiles et budget | Expérience et arrêt |
| --- | --- | --- |
| Normalisation, synonymes, dictionnaire d’unités/fournisseurs | Petits ensembles annotés et règles métier. CPU, coût d’entretien limité si provenance et version. | Premier repli et première ablation. Arrêter d’ajouter des règles trop spécifiques qui échouent sur nouveaux fournisseurs. |
| Fine-tuning contrastif d’un E5 compact | Paires requête–SKU pertinentes, faux amis à nom identique et mauvais conditionnements. Quelques centaines pour pilote, une collecte plus large si progrès instable. GPU externe ponctuel et comparaison à encodage gelé. | Amélioration de Recall@5/MRR sur SKU et fournisseurs tenus à part avec intervalle et réindexation mesurée. |
| Adaptation d’un reranker | Exemples query/candidat, négatifs difficiles du moteur de rappel. Entraînement GPU et coût d’inférence par paire. | Donner priorité à un reranker appris si le bon SKU est déjà dans le top-K mais mal classé. Rejeter si qualité supplémentaire insuffisante au p95 imposé. |
| Transfer learning vision | Plusieurs vues réelles distinctes des mêmes familles/variantes, couverture des SKU difficiles. Embeddings gelés puis projection ou tête légère avec CPU possible pour la tête. Fine-tuning d’encodeur sur GPU si nécessaire. | Comparer image seule et hybride, mesurer nouveaux SKU/inconnus. Écarter une classification fermée à 4 000 classes comme base de production. |
| LoRA / QLoRA pour VLM ou LLM | Exemples corrigés et preuves, instructions/sorties structurées. QLoRA réduit la mémoire des poids d’entraînement mais requiert un backend compatible et un budget activations/vision. | Réserver aux erreurs récurrentes qui persistent après OCR, schéma et retrieval. Comparer même modèle gelé, mesurer exactitude et hallucinations, garder la meilleure variante sur test gelé. |

Les tailles d’échantillon sont des points de départ, à ajuster à la variance
observée par groupe. Privilégier la collecte active sur erreurs critiques.
Séparer entraînement, test sur fournisseurs inédits, et test d’inférence avec
nouveau catalogue. Les scripts d’entraînement, seeds, checkpoints, licences,
data cards et journaux d’expérimentation font partie de la reproductibilité.
[LoRA, 2021](https://arxiv.org/abs/2106.09685) · [QLoRA, 2023](https://arxiv.org/abs/2305.14314)

## 5. Prévision, anomalies et optimisation

### Prévision et qualité des données

Sans historique numérique qualifié, il est possible de concevoir le schéma,
mesurer la qualité des relevés et simuler. Pour la demande réelle, viser un
cycle saisonnier complet au minimum et idéalement plusieurs rentrées pour une
validation hors période. Lorsque seules quelques semaines sont disponibles,
utiliser règles opérationnelles et intervalles larges et décrire leur portée.
L’absence de vente pendant rupture est censurée, une donnée manquante reste
inconnue. Ne pas convertir les transferts et entrées de stock en demande.
Évaluer séparément agrégats famille/SKU, lieu et canal, surtout camion.

Baselines : dernière observation, naïf saisonnier et moyenne glissante, lissage
exponentiel/ETS si série dense, Croston/SBA/TSB pour intermittence et
obsolescence. Comparer un modèle global de boosting à variables datées
(`lag`, disponibilité, calendrier, promotions connues) et quantiles après
disponibilité suffisante de données. Un réseau profond attend une preuve
d’avantage sur ces modèles et une collecte compatible. Évaluer par fenêtres
glissantes à origine mobile, horizon égal à la tournée ou au délai de
réapprovisionnement. MAE, MASE si l’échelle de référence est non nulle, WAPE
sur total positif, biais signé, pinball loss et couverture des intervalles.
Publier résultats sur séries rares, saisonnières, censurées et nouveaux SKU.
[Validation temporelle](https://otexts.com/fpp3/tscv.html) · [Teunter, Syntetos et Babai, 2011](https://doi.org/10.1016/j.ejor.2011.05.018)

Pour les anomalies, commencer par rapprochement et règles explicables, écart
d’inventaire, répétition, variation hors seuil et cohérence états/réservations.
Comparer médiane/MAD glissante et Isolation Forest lorsque des fenêtres
valides existent. Utiliser dossiers revus et anomalies injectées identifiées
en simulation. Mesurer précision, rappel, F1, délai de détection et faux
positifs par semaine de travail. Un score d’anomalie déclenche une revue,
jamais un ajustement. Réapprovisionnement : min/max et seuil dynamique sur
délai/quantiles après mesure, contraintes fournisseurs (minimum, carton,
délai, budget) et comparaison sur niveau de service, ruptures et stock moyen.

### Expérience principale de chargement

À la date de départ, `x_i` compte les colis de chaque SKU à charger,
`c_i` représente la demande confirmée au même niveau d’unité normalisée,
et `d_i,s` la demande directe dans le scénario `s`. Les capacités poids,
volume et éventuels emplacements de chargement contraignent la somme des
colis. Les limites de disponibilité doivent distinguer la quantité réservée
aux commandes de ce camion, si le futur métier l’autorise, de la quantité
libre pour vente directe. Une réservation pour une autre portée reste
indisponible. Le prototype utilise une affectation fictive confirmée et
n’exécute aucune opération de transfert du réservé.

Si plusieurs conditionnements sont chargés, indexer les colis par couple
SKU/conditionnement et convertir avec leurs facteurs figés à la date du
départ. Utiliser une grille de quantités entières suffisamment fine pour
vérifier les contraintes du solveur et les contrôles métier.

Pour chaque scénario, limiter les ventes directes à la demande et à la
quantité chargée restant après les commandes. Compter manque et surplus.
Priorité lexicographique aux commandes confirmées. Si capacité ou stock
insuffisants, montrer le sous-ensemble à arbitrer et les contraintes en
conflit. Optimiser ensuite contribution nette attendue diminuée des coûts
de manque, retour/manutention et, si justifié, CVaR de la perte sur la queue
des scénarios. Comparer stockage restant, taux de service et marge nette,
sans double compter la perte de marge dans le coût du manque. Utiliser des
coefficients documentés, des unités entières et vérifier les arrondis et
capacités après résolution.

**Comparateurs.** Historique/heuristique opérateur, commandes seules +
remplissage glouton par rotation et marge, optimisation avec même contraintes
et prévision ponctuelle, scénarios sans terme de risque puis avec terme de
risque. Un oracle à demande réalisée donne une borne exploratoire. MILP pour
objectif/contraintes linéaires et borne de solution. CP-SAT pour décisions
entières et logiques de colis. Un modèle robuste au pire cas constitue un
comparateur sous forte incertitude. Un solveur d’itinéraires devient distinct
si adresses, distances et fenêtres horaires fiables sont disponibles.
[CP-SAT](https://developers.google.com/optimization/cp/cp_solver) · [OR-Tools Routing](https://developers.google.com/optimization/routing/routing_options)

**Mesures.** Remplissage des commandes, taux de service direct, volumes et
coûts des invendus, manque, profit simulé, CVaR des pertes, taux de plans
faisables, p95 temps solveur et écart à la borne lorsqu’elle existe. Comparer
par épisode apparié avec scénarios et temps limite fixés. Stress tests de
marge, capacités, ruptures, regroupements et dérive saisonnière. Propositions
de réussite : **100 % de plans émis faisables**, couverture des commandes
faisables égale à la baseline, **≥5 % de réduction de la perte pondérée
moyenne** et amélioration de la queue sans dégradation du service direct au-delà
de 2 points. Fixer coûts et seuils avant test et vérifier intervalles et
sensibilité. Le cas infaisable produit un diagnostic ou un plan partiel à
arbitrer, jamais une instruction d’exécution.

## 6. Ordre des campagnes et décision

1. **Après autorisation de 2A**, figer un corpus pilote FR/AR/Darija/mixte,
   chronométrer la saisie humaine, puis mesurer E1 CPU. E3 exact synthétique
   est documenté en 2.1. Compléter avec requêtes autorisées et charge mixte.
2. **Après annotation et collecte**, conduire E2 et E6, puis E4 et E5
   quand la qualité de récupération et les droits sont démontrés.
   Vérifier coûts, ressources et sécurité avant toute donnée réelle côté distant.
3. **Après digitalisation et socle commerce** : séries de demande réelles,
   validation temporelle et observation prospective des plans en mode conseil.
   Présenter séparément résultats réels et synthétiques.

Pour chaque expérience, publier la matrice configurations/jeux/seeds, preuves,
cas d’échec, limites de transfert et décision ADR. Conserver les baselines
lorsqu’une méthode plus coûteuse ne franchit pas le seuil prévu.
