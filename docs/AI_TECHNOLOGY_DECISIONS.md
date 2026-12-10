# Registre des décisions IA

**5 décembre 2026.** « Retenu » engage la conception. « Provisoire » désigne
un candidat à soumettre au [protocole](AI_EXPERIMENTATION_PLAN.md).
« Différé » indique qu’un besoin ou des données manquent. Ces ADR ne déclenchent
aucun changement de l’application. Les documentations et cartes liées ont été
consultées à cette date. Les versions citées désignent les variantes comparées,
pas une prescription d’installer leur dernière release.

## Décision de phase 2B · 8 décembre 2026

Le pilote utilise pgvector exact et la fusion RRF. La recette retient E5 CPU
dans un service privé indépendant. BGE-M3 hybride gagne davantage de premiers
rangs sur le test synthétique, avec un modèle et un profil d’inférence plus
lourds. Le rangement par espace et révision assure la séparation des
représentations. La photographie reste qualifiée sur rendus synthétiques. Le
reranker reste différé selon le seuil de développement.
[Rapport 2B](PHASE_2B_REPORT.md)

## Décision opérationnelle de phase 2A.3 · 8 décembre 2026

La recette associe identifiants et références fournisseur aux noms,
alias validés, trigrammes et termes commerciaux. Le rapprochement exige un
choix humain. Les UUID du catalogue sont la référence de la confirmation et
les alias conservent leur portée fournisseur. La source de candidats possède
un contrat extensible. Les embeddings et le reranking pourront être comparés
à cette baseline en phase 2B. Le passage au terrain dépend encore de données
autorisées et d’une mesure avec des opérateurs. [Rapport 2A.3](PHASE_2A_3_REPORT.md)

## Décision expérimentale de phase 2A.2 · 8 décembre 2026

La comparaison E1b reste dans le laboratoire. Elle isole la reconstruction
bidirectionnelle et la lecture de cellules, PP-OCRv5 mobile, PaddleOCR-VL 1.6
et Qwen3-VL-2B. Les expériences GPU utilisent llama.cpp GGUF et CUDA 12.8
sur Pascal. La seconde analyse exige une preuve indépendante pour compléter
un champ absent et signale les conflits à la revue. Les trois variantes de
fusion restent sous le seuil de 53 % de lignes complètes et dépassent le
p95 de 15 s par page sur le test gelé. La recette conserve son pipeline
2A.1 et la revue humaine. Le déterministe amélioré devient la référence
du laboratoire pour la suite, à 50 % de lignes entièrement exactes.
[Décisions et résultats](PHASE_2A_2_REPORT.md)

## Décision opérationnelle de phase 2A.1 · 7 décembre 2026

Le premier pipeline documentaire associe un stockage privé local, un bail
PostgreSQL par tentative, un worker CPU et une revue React sous contrôle RBAC.
`pypdfium2` 5.15.2 et PDFium 159.0.8149.0 assurent extraction native, coordonnées
et rendu statique. `pypdf` a été examiné pour ses fonctions d’extraction.
Le worker installe Tesseract 5.5.0 avec les données `fra`, `ara` et `osd`.
Les tests synthétiques établissent une baseline en français, arabe et mixte.
Les moteurs de tableaux et les VLM restent à comparer sur le protocole gelé.
[Rapport et licences](PHASE_2A_1_REPORT.md) ·
[Résultats structurés](phase_2a_1_results/test.json)

## Décision opérationnelle de phase 2.3 · 7 décembre 2026

Le propriétaire a validé le tri du catalogue et autorisé la bascule.
PostgreSQL 17.12 avec pgvector 0.8.7 et pg_trgm 1.6 devient la pile
principale. La révision d’extension rejoint le graphe Alembic métier.
L’ADR-04 conserve la recherche exacte comme référence du pilote.
[Rapport de bascule](PHASE_2_3_REPORT.md)

## Révisions de la phase 2.1 · 6 décembre 2026

| Décision | Statut et déclencheur |
| --- | --- |
| ADR-01 à 03 · Socle, tâches et fichiers | **Retenu pour la conception.** Monolithe modulaire, worker indépendant borné avec file PostgreSQL durable, stockage privé local. La restauration base/médias est **validée techniquement sur deux copies**. Qdrant reste expérimental. MinIO est retiré de la définition Compose active. |
| ADR-04 · Recherche | **pgvector 0.8.7 et pg_trgm 1.6 validés en environnement isolé.** Priorité à PostgreSQL 17 et au Top-K exact, avec lexique exact, trigrammes, alias, texte et vision. HNSW, IVFFlat et Qdrant attendent une contrainte mesurée. **La bascule de la pile principale requiert un accord du propriétaire.** |
| ADR-05 à 08 · Laboratoire et modèles | **PyTorch CPU et CUDA 12.6 qualifiés localement.** Le GPU reste facultatif. Poids, scripts, révisions, manifestes, résultats et licences par campagne hors runtime métier. Les moteurs OCR, encodeurs, VLM et LLM restent des candidats. |
| ADR-09 et 10 · Clarification, droits, preuves | **Retenu pour la conception.** Commencer avec un workflow borné et des outils typés sous identité serveur. LangGraph et MCP restent candidats pour un scénario agentique pertinent ou une exigence académique démontrée. Validation humaine obligatoire avant toute mutation métier. |
| ADR-11 · Axe de recherche | **Hypothèse scientifique à valider avec l’encadrement.** Compréhension multimodale et multilingue des commandes commerciales avec automatisation à risque contrôlé. Mesurer erreurs critiques, ambiguïtés, abstention, qualité d’une clarification et courbes risque-couverture. Adapter un petit modèle seulement après baseline et analyse des erreurs. |
| ADR-12 · Journal commercial | **Retenu pour la conception.** Collecter commandes, ventes, ruptures, retours et tournées avec date de disponibilité. La prévision, la détection d’anomalies et l’optimisation logistique attendent des séries suffisamment complètes. |

Les entrées datées de la phase 2.0 ci-dessous conservent la justification
des options. La section 2.1 fait foi pour l’ordre des travaux.
[Résultats](PHASE_2_1_REPORT.md) · [Runbook](PHASE_2_1_POSTGRES_RUNBOOK.md)

## ADR-01 — Monolithe métier et frontières

**Statut retenu.** Conserver FastAPI/SQLAlchemy 2/PostgreSQL 17 et React/TypeScript.
Un seul domaine logistique et une base transactionnelle, pour un seul poste
principal aujourd’hui. Comparer monolithe à API + services métier séparés.
Le premier conserve migrations, transactions et tests simples. Le second
impliquerait réseaux, contrats, distribution des sagas et double observabilité.
Isoler le calcul IA dans un processus à exécution et quotas séparés, dans le
même projet. Exposer des cas d’usage typés par domaine, autorisations serveur
et propriété explicite de la transaction. Réviser si équipe et SLA indépendants
ou calcul GPU exigent déploiement autonome. Référence de départ et dette décrites
dans [l’audit local](PHASE_2_0_ARCHITECTURE_AUDIT.md#2-architecture-réellement-en-service).

## ADR-02 — Jobs asynchrones

**Statut retenu pour la cible initiale.** Le HTTP répond vite et doit supporter
reprise, progression et annulation. FastAPI BackgroundTasks est simple pour
des effets non critiques, mais son état est lié au processus. Une table SQL
transactionnelle et un worker isolé satisfont la reprise avec peu de charge
pour le volume attendu. Redis/Celery ajoutent dépendances et supervision, Kafka
sert plutôt la distribution de flux à plusieurs consommateurs. Choisir la file
SQL avec leases, clés de déduplication et état terminal, traitement idempotent
et limites. Un composant Python PostgreSQL existant pourra être comparé à ce
petit cœur si les règles de reprise deviennent complexes. La file aura ses
propres connexions et métriques. Réviser si le retard p95 dépasse le budget
avec plusieurs workers ou si le polling/maintenance impacte les requêtes stock.
[PostgreSQL 17, SELECT et SKIP LOCKED](https://www.postgresql.org/docs/17/sql-select.html)

## ADR-03 — Dépôt des fichiers et sauvegarde

**Statut retenu.** Volume privé local, métadonnées et ACL SQL, interface
étroite de stockage, sauvegarde coordonnée avec la base. Le coût est l’espace
disque et une procédure de restauration à tester. Les fichiers dans PostgreSQL
simplifient une sauvegarde mais grossissent la base et le WAL. Le MinIO historique
impose un build source d’un upstream archivé et un service à maintenir.
Un stockage S3 pris en charge peut apporter versionnement, disponibilité
multi-hôtes et rétention, avec frais de stockage/egress et revue de confidentialité.
Garder une abstraction limitée à dépôt, ouverture et suppression conforme à la
rétention. Réviser au premier besoin validé de partage multi-hôtes ou de
durabilité hors machine. [MinIO, état du dépôt](https://github.com/minio/minio)

## ADR-04 — Recherche vectorielle et schéma

**Statut provisoire pour pgvector, retenu pour les droits et la baseline exacte.**
Besoin de joindre article, catégorie, localisation et stock. Pour 4 000
références, évaluer scan exact et corpus de plusieurs images/extraits. Les
vecteurs métier restent des projections rebuildables. pgvector 0.8.x intègre
types, distance et index à PostgreSQL. Une image PostgreSQL compatible et une
migration répétée sur clone sont nécessaires. HNSW a un coût en RAM et écriture,
IVFFlat un coût en réglage et rappel. Qdrant 1.17.x apporte filtres indexés
et croissance indépendante, mais impose synchronisation, second contrôle SQL
et restauration coordonnée. Le comparateur mémoire permet une référence exacte.
Retenir l’exact s’il respecte le budget. N’introduire ANN ou Qdrant que pour
un avantage quantifié en charge mixte avec ACL sélectives. Voir
[schéma et cycle de réindexation](AI_ARCHITECTURE.md#persistance-index-et-files)
et [plan de migration](PHASE_2_0_ARCHITECTURE_AUDIT.md#migration-dimage-éventuelle-à-examiner-après-mesure).
[pgvector](https://github.com/pgvector/pgvector) · [Qdrant](https://qdrant.tech/documentation/concepts/indexing/)

## ADR-05 — Extraction PDF, OCR et tableaux

**Statut retenu pour le pipeline, provisoire pour les moteurs.** Besoin de
reproduire chiffres, lignes et références, y compris sur des factures
FR/AR et des photos de qualité hétérogène. Exécuter en priorité sur CPU.

| Candidat | Avantage / coût / risque | Rôle proposé |
| --- | --- | --- |
| pypdf + pypdfium2 | Extraction native et rendu séparés, licences permissives des projets, vérification des licences binaires PDFium. Le texte natif peut être désordonné ou absent. | Départ CPU. Tester l’extraction native et le rendu par page. [pypdf](https://pypdf.readthedocs.io/en/stable/user/extract-text.html) · [pypdfium2](https://github.com/pypdfium2-team/pypdfium2) |
| PyMuPDF | Texte, blocs et rendu dans un paquet. AGPL ou licence commerciale selon distribution et usage à examiner. | Comparateur si la licence convient. [Licence et capacités](https://pymupdf.readthedocs.io/en/latest/about.html) |
| Pillow / OpenCV 4.x | Pillow est déjà présent. OpenCV ajoute correction d’angle et de perspective, traitements fins, binaires et coût CPU. | Pillow en baseline, OpenCV conditionné au gain CER/champs. [Licence OpenCV](https://opencv.org/license/) |
| Tesseract 5 / tessdata_fast | CPU et packs FR/AR, Apache 2.0. Sensibilité aux photos inclinées et aux tableaux denses. | Baseline OCR, comparer packs et segmentation sur le corpus. [Packs officiels](https://github.com/tesseract-ocr/tessdata_fast) |
| PaddleOCR 3.x / PP-StructureV3 | Détection, reconnaissance, orientation et tableaux. Configurations CPU documentées, profils léger et lourd. Runtime et poids plus volumineux. Vérifier packs FR/AR propres à la version. | Comparateur sur pages difficiles et tableaux multi-lignes. [OCR](https://www.paddleocr.ai/latest/en/version3.x/pipeline_usage/OCR.html) · [Structure](https://www.paddleocr.ai/main/en/version3.x/algorithm/PP-StructureV3/PP-StructureV3.html) |
| Docling | Pipeline unifié, OCR configurable et reconstruction des tableaux. Coût de chargement de modèles et SDK supplémentaire. | Alternative à PP-Structure, sélectionner un pipeline par besoin. Vérifier licences de chaque modèle. [Options de pipeline](https://docling-project.github.io/docling/reference/pipeline_options/) |

Tester par page et par langue, en séparant erreur OCR, erreur de structure,
erreur de champ et erreur de rapprochement. Le repli est un formulaire de
revue avec preuves natives ou OCR. Réviser le choix sur exactitude critique,
temps opérateur et p95 CPU, selon E1.

## ADR-06 — VLM documentaire et exécution

**Statut provisoire.** Évaluer un VLM pour les régions ambiguës. L’OCR ou les
preuves natives contrôlent les champs. La sortie générative est systématiquement
validée contre schéma, preuve et règles Decimal.

| Checkpoint | Licence indiquée | Atout, risque et coût |
| --- | --- | --- |
| Qwen3-VL-2B-Instruct | Apache 2.0 | Comparateur généraliste compact, OCR/compréhension et extraction structurée à tester. Quantifié CPU, mesurer projecteur vision, contexte et génération. [Carte officielle](https://huggingface.co/Qwen/Qwen3-VL-2B-Instruct) |
| Qwen2.5-VL-3B-Instruct | Qwen Research License | Comparateur de recherche selon conditions de licence. Contraintes différentes à vérifier pour un pilote grossiste. [Licence exacte](https://huggingface.co/Qwen/Qwen2.5-VL-3B-Instruct/blob/main/LICENSE) |
| Florence-2-base-ft | MIT | Localisation et OCR par tâches. Petit comparateur pour régions, capacités FR/AR et tableaux à mesurer. Utiliser une intégration native ou auditer le code du checkpoint avant exécution. [Carte Microsoft](https://huggingface.co/microsoft/Florence-2-base-ft) |
| SmolVLM2-500M-Video-Instruct | Apache 2.0 | Baseline légère image/texte. La carte généraliste ne valide pas les petits chiffres et tableaux multilingues. [Carte HuggingFaceTB](https://huggingface.co/HuggingFaceTB/SmolVLM2-500M-Video-Instruct) |
| PaddleOCR-VL 0,9B | Apache 2.0 | Spécialisé parsing multilingue et éléments de page. Mesurer les tableaux commerciaux, dépendances et capacité de servir des champs métier fiables. [Carte PaddlePaddle](https://huggingface.co/PaddlePaddle/PaddleOCR-VL) |

Comparer d’abord PaddleOCR-VL et Qwen3-VL-2B à l’OCR structuré. Garder le meilleur
seulement si un gain sur les cas difficiles paie coût, mémoire et corrections.
Un modèle 2 milliards de paramètres en 4 bits représente environ 1 Go décimal
de poids principaux au minimum théorique, avant vision, cache, activations,
runtime et empaquetage. Mesurer RAM/VRAM du chemin complet et les erreurs des
versions quantifiées. Aucun résultat de compatibilité CUDA de ce poste n’est
présumé. Un GPU loué ou universitaire peut servir des essais sur données
autorisées, anonymisées si possible, et avec budget et rétention convenus.
Les services distants se comparent sur coût par page ou token validé, latence,
réessais, quota, disponibilité, région et conditions du prestataire.

## ADR-07 — Embeddings texte et images

**Statut provisoire.** Catalogue évolutif, langues française et arabe,
références exactes, contraintes CPU. Baseline lexicale et règles métier
retenues. Ordre proposé d’évaluation :

- **Multilingual E5-small**, MIT, 384 dimensions, budget mémoire réduit.
  Respecter les conventions `query:` / `passage:` de la carte et mesurer les
  références courtes et translittérations. **BGE-M3**, MIT, 1 024 dimensions,
  propose des voies dense/sparse/multi-vecteur. Mesurer d’abord le dense et
  activer les autres voies uniquement en cas de gain. **BGE-reranker-v2-m3**
  teste un gain sur une shortlist de 10–20 candidats, au prix d’un calcul par
  paire. [E5-small](https://huggingface.co/intfloat/multilingual-e5-small) ·
  [BGE-M3](https://huggingface.co/BAAI/bge-m3) · [BGE reranker](https://huggingface.co/BAAI/bge-reranker-v2-m3)
- **CLIP ViT-B/32** comme référence image–texte compacte. **OpenCLIP** donne
  accès à plusieurs poids et méthodes d’entraînement, avec licences et
  performances variables selon le checkpoint. **SigLIP2 base patch16 224**
  est un candidat multilingue, Apache 2.0. Sa résolution peut manquer de détails
  pour distinguer la taille ou l’écriture fine, d’où OCR et plusieurs vues.
  [CLIP, publication](https://arxiv.org/abs/2103.00020) · [OpenCLIP](https://github.com/mlfoundations/open_clip) ·
  [SigLIP2, publication](https://arxiv.org/abs/2502.14786) · [Carte SigLIP2](https://huggingface.co/google/siglip2-base-patch16-224)

Réviser sur Recall@K, nDCG, erreur de variante, inconnus, p95 et mémoire.
Vérifier la licence des poids autant que celle du code. L’adaptation de
modèle attend l’analyse des erreurs et un split sans fuites.

## ADR-08 — LLM et RAG

**Statut retenu pour l’autorité des sources, provisoire pour la génération.**
La réponse extractive avec citations et les lectures déterministes servent de
baselines. Sur ce poste, évaluer un modèle local de texte de taille modeste,
par exemple Qwen2.5-1.5B-Instruct (Apache 2.0) avec llama.cpp en GGUF quantifié.
Local limite le transfert mais peut être lent et faible en arabe ou en
raisonnement. Ollama simplifie l’administration du runtime local, au prix d’un
service supplémentaire. Un endpoint distant de modèles peut améliorer la
qualité et libérer la RAM locale, avec coûts variables et dépendance réseau.
Comparer un seul endpoint autorisé, sur corpus compatible avec les droits
d’usage et contrat du fournisseur. Tester un modèle après avoir prouvé la
qualité de récupération. Fixer révision, température, contexte, sorties, temps
limite et plafonds de coûts. Le repli affiche extraits et réponses structurées.
[Qwen 1.5B](https://huggingface.co/Qwen/Qwen2.5-1.5B-Instruct) · [llama.cpp](https://github.com/ggml-org/llama.cpp)

Pipeline Python léger avec Pydantic au départ. LangChain fournit briques de
chargement, intégrations et chaînes. LlamaIndex peut accélérer certaines
ingestions structurées et requêtes sur corpus. Les deux imposent un cycle de
mises à jour et une revue de traçabilité et ACL. Réviser si la duplication
observée entre plusieurs pipelines et fournisseurs dépasse le coût de
l’abstraction. [LangChain](https://docs.langchain.com/oss/python/langchain/overview) · [LlamaIndex](https://docs.llamaindex.ai/en/stable/)

## ADR-09 — Agent, LangGraph et MCP

**Statut différé pour les frameworks et le protocole.** Les documents suivent
une machine d’états. Stock, catalogue, prévision et solveur ont des interfaces
déterministes. Un assistant peut choisir des outils de lecture dans une boucle
bornée pour des questions mixtes. LangGraph apporte reprise et interruption à
un workflow durable, au prix d’un stockage d’état et de règles de rejeu.
Adopter si une tâche réelle exige plusieurs embranchements et reprises avec
validation différée. MCP apporte interopérabilité entre un client externe
autorisé et des outils publiés, au prix d’une surface d’authentification et
de support supplémentaire. Adopter seulement si un deuxième consommateur en
a besoin. Chaque outil applique l’identité serveur et ses droits.
[LangGraph](https://docs.langchain.com/oss/python/langgraph/overview) · [MCP, spécification 2025-11-25](https://modelcontextprotocol.io/specification/2025-11-25)

## ADR-10 — Confidentialité, révisions et approbation

**Statut retenu.** ACL avant récupération et recontrôle à chaque lecture,
citations et preuves vérifiables, aucune écriture IA directe, validation
humaine liée à un état précis, vérification métier au commit. Comparer
stockage de tous les prompts sortis à une trace de métadonnées. Retenir la trace
minimale avec dossier de revue autorisé, version, provenance et rétention.
Une externalisation est conditionnée à une revue du contrat, de la destination,
du traitement des données et des obligations applicables. Prompts/chunks,
embeddings, sorties et sauvegardes restent gouvernés au même titre que la pièce.
Réviser politique de rétention et délégation avec le grossiste avant ouverture
B2B ou partage fournisseur.

## ADR-11 — Contribution, apprentissage et optimisation

**Statut retenu pour le protocole, provisoire pour la méthode finale.**
Étudier le chargement robuste du camion sous demande intermittente et capacité
fixe, avec priorité aux commandes confirmées. Séparer simulation et validation
réelle. Baselines statistiques et heuristiques obligatoires, CP-SAT/MILP si
les contraintes sont chiffrées. Les données réelles de demande, marges,
coûts, capacité et retours conditionnent toute estimation de gain terrain.
Le fine-tuning est une expérience, déclenchée par une erreur mesurée et un
corpus suffisant. Préférer petits encodeurs, reranker ou tête visuelle avant
LoRA/QLoRA d’un gros générateur. Documenter chaque essai et garder un repli
simple. Réviser si la collecte ne donne pas les minima requis ou si les modèles
élaborés ne gagnent pas sur les baselines. [CP-SAT et contraintes entières](https://developers.google.com/optimization/cp/cp_solver) · [LoRA](https://arxiv.org/abs/2106.09685) · [QLoRA](https://arxiv.org/abs/2305.14314)

## ADR-12 — Adaptation E5 et décision commerciale

**Statut retenu en phase 2C.** Conserver E5 pré-entraîné et le repli lexical
en recette. Les essais LoRA et dégel partiel restent reproductibles en
laboratoire. La décision d’intégration exige un gain conjoint avec extraction
et règles métier comparables, ainsi que le respect des critères sur variantes
proches, inconnus, langues et ressources.

Un espace candidat embarque l’empreinte du checkpoint et la version du
prétraitement. Une future bascule indexera le catalogue séparément et
conservera l’index précédent pour un retour arrière. Le reranking garde la
priorité des références explicites, les veto métier et les preuves de la revue.
[Décision et ablations](PHASE_2C_REPORT.md) · [Fiche interne](PHASE_2C_MODEL_CARD.md)
