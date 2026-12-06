# Plan d’expérimentation IA et innovation

**Phase 2.0 · 5 décembre 2026.** Il s’agit d’un protocole à exécuter
ultérieurement. Les seuils sont des propositions à figer avec le grossiste
et l’encadrement avant ouverture des jeux de test.

## 1. Question scientifique principale

**À capacités identiques, un chargement qui tient compte de plusieurs scénarios
de demande intermittente améliore-t-il le service du camion tout en réduisant
les invendus, une fois les commandes confirmées couvertes ?**

Contribution Master 2 proposée. Définir une méthode de chargement à deux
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
version annotations et mesures). Geler train/validation/test. Sélectionner
hyperparamètres, seuils de confiance et prompts sur validation. Mesurer le
test final sans retouche et versionner toute nouvelle campagne. Répéter avec
au moins trois graines si entraînement et intervalles bootstrap appariés par
document, groupe de SKU, tournée ou blocs temporels selon tâche. Les métriques
par exemplaire ne sont pas des observations indépendantes lorsque la source
est commune. Figer révision des modèles, licences, quantification, versions
des librairies, CPU/GPU, contexte, résolution et paramètres de lancement.

## 3. Expériences IA générative

| ID | Comparaison et facteurs contrôlés | Métriques et seuils proposés |
| --- | --- | --- |
| E1 · Document | Mesurer saisie manuelle, PDF natif, OCR Tesseract et règles, puis alternatives PaddleOCR et Docling. Facteurs isolés : relecture de la couche native, orientation/perspective, analyse de tableau, VLM ciblé. Même jeu et mêmes bornes de sortie, mesure opérateur en ordre alterné si disponible. | CER/WER sur transcriptions par langue, exactitude des champs bruts et normalisés, précision/rappel/F1 de lignes et champs, taux de facture entièrement correcte, erreurs critiques et temps de correction. Cible initiale ≥95 % de champs critiques exacts dans les brouillons sur pièces lisibles et ≥20 % de temps médian de correction gagné sur la saisie manuelle. Publier chaque strate, y compris les échecs. Aucun champ sans preuve accepté automatiquement. |
| E2 · Recherche catalogue | Exact + trigrammes, puis E5/BGE, image CLIP/OpenCLIP vs SigLIP2, OCR emballage, métadonnées, fusion et reranking. Ablations indépendantes et mélange avec photos difficiles. | Recall@1/5/10, MRR, nDCG@10, taux de confusion SKU/conditionnement, erreur sélective vs couverture, taux de faux rapprochement d’inconnus. Cible pilote Recall@5 ≥90 % sur SKU connus, faux rapprochements ≤5 % au seuil de suggestion publié. Cibles à vérifier aussi sur variantes et requêtes FR/AR. |
| E3 · Vectoriel | Référence exact float32 sur le même sous-ensemble ACL. Comparer pgvector exact, HNSW, IVFFlat, Qdrant exact/HNSW, avec mêmes vecteurs et métrique. Figer politiques de filtre et nombre demandé. | p50/p95, Recall@K par rapport à l’exact, résultats manquants sous filtre, RAM/disque, coût de build/rebuild, temps de relecture SQL, retard de synchronisation et p95 métier. Cible pilote p95 SQL de récupération ≤100 ms pour 4 000 SKU, sans encodage, et baisse p95 métier ≤10 % sous coactivité visée. ANN conditionné à un gain p95 ≥25 % et Recall@10 ≥0,98 à tous filtres qualifiés. |
| E4 · RAG | Lexical, dense, fusion, reranking sur même corpus, puis extractif vs local quantifié vs distant si autorisé. Séparer routage vers stock/API des questions documentaires. | Recall de preuve, exactitude et complétude des citations, vérité des affirmations par vérification humaine, abstention, refus d’accès, valeurs et unités égales au service. Garde de sortie : zéro citation hors ACL, zéro outil interdit exécuté et 100 % des valeurs déterministes conformes dans les scénarios de sécurité et d’intégrité. Les critères concernent le jeu testé. |
| E5 · Orchestration | Workflow déterministe avec scénario linéaire, puis demande à lectures multiples, arrêt/reprise, job échoué, changement de droits et approbation périmée. Comparer Python à LangGraph seulement si la reprise à plusieurs branches apporte un besoin démontré. | Taux de tâches achevées, p95, ressources, coût, rejouabilité, doublons, nombre d’outils et erreurs d’autorisation. Exiger zéro mutation hors approbation et zéro effet métier doublé aux reprises testées. |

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

1. **Immédiat après autorisation de 2A** : corpus pilote et benchmark E1 CPU.
   Réaliser E3 exact hors ligne sur profils synthétiques sans migration.
   Construire la simulation du chargement et les tests de faisabilité.
2. **Après annotation et collecte** : E2, E4 et choix des sites de calcul.
   Vérifier coûts, ressources et sécurité avant toute donnée réelle côté distant.
3. **Après digitalisation et socle commerce** : séries de demande réelles,
   validation temporelle et observation prospective des plans en mode conseil.
   Présenter séparément résultats réels et synthétiques.

Pour chaque expérience, publier la matrice configurations/jeux/seeds, preuves,
cas d’échec, limites de transfert et décision ADR. Conserver les baselines
lorsqu’une méthode plus coûteuse ne franchit pas le seuil prévu.
