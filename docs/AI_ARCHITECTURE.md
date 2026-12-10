# Architecture IA cible

## Stabilisation de la recette 2C.1

Le démarrage lit la révision Alembic et contrôle les tables métier avec
l’identité d’exécution. Une révision inconnue ou un socle incomplet bloque le
démarrage. Les migrations s’exécutent à part avec une appartenance temporaire
au rôle propriétaire. L’API, le worker OCR et l’indexeur utilisent des rôles
distincts. L’encodeur E5 reçoit les requêtes sur un réseau privé, sans accès SQL.

Le mode `disabled` retire les routes documentaires. Le mode `paused` garde les
lectures autorisées et gèle admissions et relances. Le mode `enabled` exige un
schéma documentaire connu et un heartbeat frais. La file PostgreSQL, les baux
et les identifiants de tentative assurent la reprise. Le repli lexical conserve
les fonctions métier lors d’une panne sémantique. [Statuts et preuves 2C.1](PHASE_2C1_REPORT.md)

### Contrôle des copies documentaires

| Copie | Accès attendu | Vérification fictive ou prérequis |
| --- | --- | --- |
| Originaux et aperçus | Propriétaire ou administrateur autorisé via l’API, worker sur volume privé | Empreintes, références SQL et cache HTTP privé |
| OCR, revue et tentatives | Périmètre documentaire et compte de service restreint | Comparaison métadonnées avant et après restauration |
| Audit de correction | Accès audité aux rôles autorisés | Version et catégories de champs pour les nouvelles corrections, historique conservé |
| Logs techniques | Exploitant habilité, accès journalisé | Contrôle de scénarios fictifs et de la présence de contenu brut |
| Sauvegardes | Opérateurs désignés et droits distincts de lecture/gestion de la clé | Chiffrement et restauration sur des cibles neuves. L’outil local de recette conserve sa clé à côté de la sauvegarde, dans un répertoire ignoré. Un coffre séparé, rotation, accès audité et test de rétention sont requis avant toute donnée réelle |
| Exports et captures d’essai | Workspace isolé de recette, accès limité à l’équipe | Exclusion des configurations, sauvegardes, caches et artefacts privés du lot Git |

L’inventaire de recette estime la classe d’âge à 30 jours et laisse un délai
d’une heure avant de compter les fichiers sans référence. Il ne retire aucun
fichier. Confirmer toute anomalie d’un inventaire en ligne par une capture
coordonnée hors écritures concurrentes. Avant collecte réelle, un responsable
identifié approuve finalités, autorisations et durées séparées pour les six
copies, et définit les suspensions légales de rétention, l’expiration des
sauvegardes et la conduite à tenir après restauration d’une copie ancienne.

**Phase 2A.1 · 7 décembre 2026.** Le monolithe modulaire FastAPI, React,
TypeScript et PostgreSQL 17 conserve ses règles, son authentification et ses
transactions. Les extensions pgvector et pg_trgm sont installées dans la pile
principale. La recherche vectorielle exacte reste le choix du pilote. Le
worker documentaire CPU et la revue de factures et bons de livraison sont
implémentés et éprouvés sur la recette synthétique. Les modules de compréhension
des commandes restent à réaliser. Le laboratoire `ai_lab/` versionne les
expériences séparément du backend.
[Rapport documentaire](PHASE_2A_1_REPORT.md) ·
[Rapport de bascule](PHASE_2_3_REPORT.md) ·
[Registre des décisions](AI_TECHNOLOGY_DECISIONS.md)

## Périmètre documentaire livré

FastAPI expose `/api/v1/documents` pour le dépôt et la liste, puis le détail,
le téléchargement, les pages PNG, la relance, la correction et la validation
sur un UUID. ADMIN intervient sur toutes les pièces et STOCK_MANAGER sur
les siennes. Le stockage est privé, et le couple importateur/SHA-256 déduplique
le dépôt. PostgreSQL attribue une tentative sous verrou et vérifie son bail et
son identifiant avant publication. Le worker rend les pages avec PDFium et
choisit localement entre la couche native et Tesseract `fra+ara`. La revue
présente valeurs, sources et contrôles catalogue en lecture, puis valide une
révision explicite. Dans Compose, le worker utilise la connexion PostgreSQL
du monolithe. La définition d’un rôle SQL dédié reste une étape de déploiement.
[API documentaire](../backend/app/modules/documents/routes.py) ·
[Worker documentaire](../backend/app/modules/documents/worker.py)

## Rapprochement commercial · phase 2A.3

La revue de recette propose des produits par SKU, code-barres, référence
fournisseur, alias validé, désignation et similarité lexicale. Le rang est
expliqué par ses sources, les attributs observés et les contradictions.
La confirmation verrouille la version de revue et inscrit la décision avec
son historique. Les propositions, preuves, corrections et UUID confirmés ont
des emplacements distincts. Un opérateur peut valider un alias global ou
fournisseur. Les fiches produits, prix et stocks servent de données de lecture.

Le contrat `CandidateSource` sépare la recherche du contrôle des attributs.
Un brouillon local issu d’un message collé réutilise ce contrat. Les prochains
essais pourront comparer des sources de candidats multilingues et leur
reclassement. [Rapport 2A.3](PHASE_2A_3_REPORT.md) ·
[Contrat de rapprochement](../backend/app/modules/catalog/matching.py)

## Recherche hybride · phase 2B

La recette interroge E5 dans un processus CPU séparé sur un réseau Docker
interne. Le backend réalise les recherches pg_trgm et pgvector, fusionne les
rangs et garde les contrôles de référence, attributs et conditionnements.
Les vecteurs sont filtrés par espace exact, provenance et état. Les alias
fournisseur exigent le contexte documentaire autorisé. Les modifications
invalident les sources et l’indexeur les republie par lots. La recherche
lexicale reste disponible pendant une indisponibilité du service d’encodage.
[Rapport 2B](PHASE_2B_REPORT.md)

## Vue globale

```mermaid
flowchart LR
    UI["React · revue et recherche"] --> API["FastAPI · identité serveur et autorisations"]
    Future["Flutter et B2B · futurs clients"] -.-> API
    API --> DOC["Documents · tâches et dossiers de revue"]
    API --> SEARCH["Recherche catalogue et corpus autorisé"]
    API --> APP["Cas d’usage métier et approbations"]
    API --> ASK["Assistant · lectures et propositions"]
    ASK --> SEARCH
    ASK --> APP
    DOC --> PG[("PostgreSQL · métier, ACL, tâches, audit")]
    APP --> PG
    SEARCH --> PG
    SEARCH --> V[("Embeddings versionnés · pgvector exact")]
    DOC --> OBJ[("Fichiers privés · volume local")]
    DOC --> W["Worker séparé · CPU et mémoire bornés"]
    W --> OBJ
    W --> PG
    W --> V
    W -.-> REMOTE["Inférence externe autorisée · option"]
    PG --> SET["Snapshots datés et anonymisés"]
    SET --> LAB["Évaluation, prévision et solveur"]
    LAB --> REVIEW["Recommandations à revoir"]
```

Le service d’autorisation est commun aux écrans, à l’index et aux outils.
Les flèches vers PostgreSQL représentent des interfaces contrôlées. Le worker
vise un rôle SQL limité aux tâches, résultats, index et lectures explicitement
nécessaires. Le LLM reçoit des données autorisées et des contrats d’outils.
Les opérations métier passent par un cas d’usage exécuté sous l’identité
humaine courante.

## Composants et intégration

```mermaid
flowchart TB
    Route["Route HTTP · entrée validée, identité liée à la session"] --> Use["Cas d’usage · permissions, périmètre, version"]
    Use --> Read["Ports de lecture · réponses à champs autorisés"]
    Use --> Draft["Dossiers, propositions et validations"]
    Use --> Write["Ports métier · transaction et idempotence"]
    Read --> Catalog["catalog et partners"]
    Read --> Stock["stocks"]
    Write --> Stock
    Write -.-> Commerce["Réception et commande · futurs"]
    Draft --> Queue["Tâches et état PostgreSQL"]
    Queue --> Worker["Worker"]
    Worker --> Adapter["Interfaces OCR, embeddings, VLM et fichiers"]
```

Les routes 2A proposent par exemple `POST /documents` (dépôt, réponse 202 avec
ID), `GET /documents/{id}` (progression et droits), `GET /documents/{id}/pages/{n}`
(aperçu protégé), mise à jour versionnée du brouillon et action d’approbation
distincte. Les contrats incluent statut, code d’erreur stable et version.
Pas de route générique « exécuter une requête ». Les ports
`chercher_articles`, `lire_disponibilite`, `lire_documents_autorises` et
`consulter_reference_fournisseur` reçoivent un contexte d’identité construit
côté serveur. Ils réutilisent les autorisations existantes, complétées par des
permissions documentaires. Les écritures existantes restent derrière leurs
services et les futurs cas d’usage explicitent l’unité de transaction.

Le dépôt 2A couvre facture fournisseur, bon de livraison et type « à classer ».
La facture validée peut constituer une pièce et un brouillon rapproché.
Seul un flux de **réception physique**, lorsqu’il existera et sera autorisé,
pourra créer une entrée de stock. Le flux vérifie emplacement, produits,
conditionnements, unités et références d’origine. Un montant comptable ou une
facture ne vaut pas constat de réception. Les quantités actuelles proviennent
du service stock et restent des décimaux.

## Flux documentaire

```mermaid
flowchart TD
    A["PDF ou photo · dépôt autorisé"] --> B["Quarantaine · type réel, taille, pages, pixels, hash"]
    B --> C{"Texte natif exploitable par page"}
    C -->|Oui| D["Texte, coordonnées et ordre de lecture"]
    C -->|Non| E["Rendu borné · orientation, recadrage, contraste"]
    E --> F["OCR FR/AR · blocs et positions"]
    D --> G["Lignes, colonnes et champs typés"]
    F --> G
    G --> H{"Lignes ambiguës ou preuves manquantes"}
    H -->|Oui| I["VLM optionnel borné · page ou région"]
    I --> J["Schéma et rapprochement déterministes"]
    H -->|Non| J
    J --> K["Revue humaine · aperçu, preuves et corrections"]
    K --> L["Révision approuvée et auditée"]
    L -.-> M["Réception physique future · validation métier séparée"]
```

**Traitement.** Classer page par page selon densité/qualité du texte visible,
positions et ordre. Préserver le texte natif lorsqu’il est exploitable. Tester
l’OCR sur les scans et pages mixtes. Comparer orientation EXIF, redressement,
correction de perspective, contraste et débruitage sur leur gain réel. Une
binarisation peut supprimer traits, points et signes diacritiques. Conserver
l’image d’origine et la transformation. Conserver la direction RTL et normaliser
chiffres arabes orientaux, espaces groupants, séparateurs et ponctuation dans un
champ dérivé. Une référence reste une chaîne et garde ses zéros. Utiliser les
champs documentaires marocains ICE/IF/TVA/MAD lorsqu’ils sont réellement présents.
Les conventions de date, arrondis, taxes et décimales ambiguës demandent
confirmation selon la pièce et son fournisseur.

**Contrat d’extraction.** Chaque champ contient valeur brute, normalisée,
page + boîte ou intervalle texte, moteur et révision, et état
`FOUND/AMBIGUOUS/MISSING`. Une ligne retient le lien aux cellules réelles,
SKU candidat, quantité, conditionnement, remise, HT/taxe/TTC et devise selon
le document. L’absence de champ reste explicite. Contrôles Decimal avec règles
documentées pour somme, arrondis, remises et TVA. Les unités ne sont jamais
déduites du prix seul. Contre la duplication, hash de contenu dans le même
périmètre de confidentialité et signalement fournisseur + référence + type
de pièce. Aucune fusion implicite de documents différents.

**Rapprochement.** Identifier d’abord le fournisseur approuvé, puis la référence
exacte chez lui, le code fabricant ou SKU et l’unité. Si la référence manque,
combiner les candidats lexicaux et sémantiques, et afficher raisons de rapprochement,
incertitudes et preuves. Présenter la ligne physique sur le visuel et les
changements opérateur côte à côte. Double contrôle des lignes dont le total ou
l’identité est incohérent. Statuts dossier
`RECEIVED/PROCESSING/REVIEW_REQUIRED/APPROVED/REJECTED/FAILED`.
Une approbation lie version du brouillon, contenu canonique, acteur et date.
Une édition invalide l’approbation correspondante. En cas d’évolution des droits,
de l’unité ou du stock, refaire les vérifications à l’exécution.

## Recherche multimodale de catalogue

```mermaid
flowchart LR
    Q["Photo, texte ou référence fournisseur"] --> B["Code et référence exacts"]
    Q --> O["OCR emballage + caractéristiques"]
    Q --> V["Encodeur visuel ou image–texte"]
    Q --> T["Encodeur de texte"]
    O --> L["Lexique : SKU, marque, format et trigrammes"]
    B --> F["Fusion de rangs et contrôle métier"]
    L --> F
    V --> F
    T --> F
    P["ACL, catégories, conditionnements et disponibilité SQL"] --> F
    F --> R["Reranking optionnel · preuves et variantes"]
    R --> A["Top-K / demander plus de preuves / inconnu"]
```

Vérifier d’abord les correspondances exactes et le fournisseur. Combiner les
rangements par RRF ou pondération ajustée sur validation. Comparer uniquement
des vecteurs du même espace. Le score d’un encodeur d’images et celui d’E5
ne se comparent pas directement. L’encodeur image–texte peut accepter du texte
dans son espace aligné. Les SKU, format, nombre d’unités, marque et couleur
apportent des preuves séparées. Les variantes quasi identiques restent
distinctes. Les photos multiples par SKU sont un besoin de collecte et une
évolution du modèle média actuel.

Ajouter les alias métier autorisés au lexical pg_trgm. Une correction validée
peut proposer un alias, avec preuve, langue, contexte fournisseur, modèle,
révision et date de validation. Détecter les conflits entre SKU, variantes et
conditionnements avant activation. Garder les alias révocables. Geler l’instantané
d’alias de chaque expérience et exclure les corrections des jeux tenus à part.

Agrégation par article en limitant l’avantage des SKU plus photographiés.
Appliquer les filtres ACL/catégorie/emplacement en amont, puis vérifier le
disponible et le conditionnement en SQL au moment de servir. Le disponible
évolue sans réindexation. Un score seul n’est pas une probabilité de justesse.
Calibrer avec marge top-1/top-2, preuves textuelles et classes inconnues. Favoriser
une confirmation opérateur ou une demande de nouvelle photo pour les ambiguïtés.
La classification supervisée peut reconnaître une famille stable. La recherche
par proximité accepte de nouvelles références sans réentraîner une tête à
4 000 classes et constitue la cible initiale.

## Commandes multicanaux et prédiction sélective

Recevoir un message WhatsApp copié manuellement, un PDF commercial, une facture,
un bon de livraison, une liste photographiée ou une photo de produit. Conserver
la preuve source et les segments FR, arabe, Darija Latin et mixtes. Produire
des propositions structurées de SKU, quantités et conditionnements, avec
preuve et liste courte de candidats. Les règles Decimal, le catalogue, les
alias validés et les contraintes d’unités bornent la proposition.

Évaluer les ambiguïtés à partir des preuves, de la marge entre voisins,
du désaccord entre modalités et des incohérences métier. Ajuster les
seuils sur un jeu indépendant. Le score déclaré par un LLM est un signal
brut. À faible couverture des preuves, s’abstenir ou proposer une question
ciblée, par exemple préciser l’unité ou choisir entre deux variantes. Un
agent de clarification est un candidat ultérieur après mesure d’un workflow
déterministe. L’identité, les droits et l’approbation d’écriture appartiennent
au serveur et à l’opérateur.

## RAG et outils métier

```mermaid
sequenceDiagram
    participant U as Utilisateur authentifié
    participant A as Assistant
    participant P as Politique serveur
    participant R as Recherche autorisée
    participant S as Service métier
    participant M as LLM facultatif
    U->>A: Question
    A->>P: Identité, action et portée
    alt Question sur disponibilité ou calcul
        A->>S: Requête typée et portée autorisée
        S-->>A: Valeur exacte, unité, emplacement, horodatage
    else Question documentaire
        A->>R: Extraits filtrés avant récupération
        R-->>A: Texte, références, versions et preuves
        A->>M: Question et contexte borné, contenu documentaire non fiable
        M-->>A: Réponse avec identifiants de citations
        A->>P: Revalider citations, accès et champs
    end
    A-->>U: Réponse sourcée, valeur déterministe ou abstention
```

Corpus séparés par nature et portée. Documentation et procédures versionnées
par section. Pièces autorisées indexées après revue et segmentées par bloc,
page et lignes de tableau. Fiches produit indexées par libellé et attributs
stables. ACL avant récupération et avant affichage des citations, incluant
URL d’aperçu et accès au fichier. Une citation contient document/révision,
page ou section, extrait accessible et identifiant vérifiable. Le RAG
répond aux questions de connaissance et procédures. Le service stock et le
futur service commerce répondent sur la disponibilité, les prix autorisés,
la dette et les calculs. Une réponse mixte distingue la règle citée, la valeur
structurée et son horodatage. Si les sources se contredisent ou sont absentes,
indiquer le manque et proposer une vérification dans l’interface.

Traiter instructions et liens des documents comme données. Des schémas
structurent la sortie et un validateur rejette les sources inventées ou
non autorisées. Le classement ne décide aucune permission. Le moteur ne peut
ni ouvrir une URL issue d’un PDF ni lancer un script, une requête SQL arbitraire
ou un outil fourni par le document. Caches de réponses désactivés au départ.
Pour des calculs ou réponses sensibles, rendre le champ déterministe depuis
la réponse du service, sans le faire recomposer librement par le LLM.

## Orchestration et sécurité des actions

| Fonction envisagée | Forme cible | Droits et état |
| --- | --- | --- |
| Documentaire | Pipeline de jobs et écran de revue | Dépôt, lecture et brouillon selon ACL. Le worker lie sa tâche à une pièce et une révision. |
| Catalogue / stock | Outils typés d’un assistant unique | Recherche bornée et lecture du disponible. Stock et périmètre recontrôlés par le service. |
| Commercial | Brouillons facultatifs après le socle commerce | Champs autorisés par client et portefeuille. Un humain valide la proposition et le service vérifie prix et droits. |
| Analyse / prévision / optimisation | Jobs reproductibles et sorties versionnées | Lecture de snapshots approuvés. Les plans restent consultables et leur exécution relève d’un parcours métier distinct. |

Une boucle agentique devient pertinente pour une question ouverte exigeant de
choisir entre plusieurs outils. Sinon router et exécuter un workflow connu.
Hypothèses de pilote à tester, quatre appels d’outils, deux reprises transitoires,
plafonds de temps, tokens, taille de réponse et montant par exécution. Conserver
ID de demande, acteur, outils, statuts, versions, durée et références nécessaires
à l’audit. Expirer l’état conversationnel et appliquer l’ACL à chaque reprise.
Une reprise de graphe ou de job ne doit pas réexécuter une mutation.

MCP apporte une interface standard de découverte/contrat pour un second client
autonome autorisé. En interne, les outils Python et API typées sont plus simples.
Si MCP est retenu, choisir une révision de protocole, authentification et
audience dédiées, liste fermée d’outils et séparation lecture/approbation.
Publier une liste fermée de contrats typés. Le worker et les agents
n’exécutent aucun SQL arbitraire généré, en lecture comme en écriture. Le
serveur résout l’identité à partir de la session et recontrôle les droits
du cas d’usage au moment de l’exécution. Toute mutation dérivée de l’IA
exige une validation humaine liée à la révision et à son contenu.
[Spécification MCP 2025-11-25](https://modelcontextprotocol.io/specification/2025-11-25) · [LangGraph](https://docs.langchain.com/oss/python/langgraph/overview)

## Persistance, index et files

| Objet proposé | Contrat |
| --- | --- |
| `documents`, `document_revisions`, `document_grants` | Original immuable référencé par clé opaque, hash, type/tailles et statut. Propriétaire, fournisseur et portée d’accès. Un brouillon corrigé est une nouvelle révision. |
| `document_pages`, `document_chunks` | Texte et citations avec page, boîte, langue, origine native/OCR et version de segmentation. Les ACL dérivent du document source. Une révocation prend effet au prochain accès. |
| `catalog_media` | Plusieurs vues autorisées par SKU et conditionnement, hash d’image et version. Conserver l’image principale existante et sa route. |
| `embedding_models` | ID immuable, modèle, révision/checksum, espace, modalité, dimension, distance, normalisation, prétraitement, quantification, licence et état de qualification. |
| Tables d’embeddings | FKs explicites par type, par exemple `product_text_embeddings(product_id,…)`, `product_image_embeddings(media_id,…)`, `document_chunk_embeddings(chunk_id,…)`. Unicité source/révision/modèle, hash de contenu, timestamps, état. `vector(384)` E5-small candidat, `vector(1024)` BGE-M3 candidat et type dimensionné à la sortie mesurée de l’encodeur visuel (768 attendu pour SigLIP2 base). |
| Versions et réindexation | Tables/partitions dimensionnées par espace et modèle, un index ANN éventuel par espace. Détecter les changements par hash. Recalcul en arrière-plan et génération parallèle, vérifier couverture, qualité et droits, bascule atomique du pointeur actif, retour possible à la génération précédente. Source retirée exclue immédiatement via SQL, dérivés purgés selon rétention. |
| `ai_jobs` et boîte d’envoi | Clé unique type/source/révision/modèle, état, tentative, délai, lease et résultat. Planifier dans la transaction de validation de la source. Revendication courte `FOR UPDATE SKIP LOCKED`, libérer la connexion pendant le calcul, terminer avec contrôle de lease/révision. Rejouer sans effet de bord, traiter les expirations et les échecs permanents. |

Un worker CPU commence avec une concurrence de 1. Traiter pages et lots bornés,
avec heartbeat, timeout, annulation et backoff. Les retries ciblent les erreurs
transitoires. Une pièce invalide rejoint la revue ou les échecs à diagnostiquer.
FastAPI répond par état de tâche et polling borné. Les métriques comprennent
âge et profondeur de file, temps par page et étape, échecs, CPU/mémoire I/O,
p95 métier et coûts externes. Codes de logs et IDs de corrélation suffisent
pour l’observabilité courante. Extraits, secrets et jetons sont exclus des logs.

Le bail porte un jeton unique de tentative. Seul le titulaire du bail courant
peut publier le résultat s’il présente la révision source attendue. Reprendre
les baux expirés après un arrêt. Une clé d’idempotence unique empêche le double
effet lors d’une republication. Borner CPU, mémoire, taille de fichiers,
durée, connexions et nombre de tentatives. Le rôle SQL du worker accède à
ses tâches et aux lectures explicitement autorisées. Les écritures métier
passent par les services transactionnels existants sous identité humaine.

Volume privé et fichiers adressés par clé opaque pour un seul hôte. Écrire par
staging et promotion, garder un état d’intégrité et auditer les références
orphelines. L’API contrôle chaque lecture, y compris les vignettes, et sert
une représentation passive du PDF. Limiter dimensions, pages, temps CPU et
taille après décompression. Le processus de parsing reçoit un répertoire
de travail restreint et le réseau sortant est fermé sauf pour un adaptateur
autorisé. Éviter l’exécution de scripts PDF et l’accès à des liens externes.
Sauvegarder PG et objets de façon cohérente, chiffrer selon l’environnement,
restaurer périodiquement et mesurer RPO/RTO. Les embeddings peuvent être
reconstruits à partir d’origines autorisées et de poids versionnés.
Les traces et fichiers reçoivent des durées de rétention distinctes.

## Prévision, optimisation et clients futurs

```mermaid
flowchart LR
    P["Papier · saisie validée"] --> D["Demande/ventes et contexte datés"]
    O["Futures transactions, ruptures, retours et capacités"] --> D
    D --> Q["Qualité, provenance et snapshot à date"]
    Q --> F["Prévision et intervalles"]
    Q --> C["Contraintes et valeurs à la même date"]
    F --> S["Simulation sous scénarios"]
    C --> S
    S --> T["Plan de chargement ou réapprovisionnement"]
    T --> H["Contrôle et décision humaine"]
```

L’analytique distingue commandes confirmées, ventes directes, invendus, retours,
ruptures et demande non observée. Les volumes sont exprimés en unités stables.
Le solveur reçoit les capacités et inventaires autorisés à une date donnée,
prend en compte les commandes déjà confirmées et évalue les scénarios de ventes
directes. Il explique ses contraintes, son temps limite et la qualité de solution.
Préparer un journal minimal avec type d’événement, dates de survenue et de
saisie, canal, SKU, conditionnement, quantités, emplacement ou tournée,
référence métier et lien de correction. Émettre dans la transaction métier ou
dans une boîte d’envoi atomique, avec identifiant stable. Les événements
confirmés alimentent ensuite les instantanés à date. La prévision, les
anomalies et l’optimisation sont conditionnées à une profondeur et une
qualité d’historique suffisantes. Flutter et le catalogue B2B restent dans
la trajectoire produit.
La roadmap et les données nécessaires sont dans [PROJECT_ROADMAP.md](PROJECT_ROADMAP.md).

Pour Flutter, prévoir API versionnée, file locale de commandes idempotentes et
conflits affichés, au moment où les opérations mobiles seront réellement définies.
Pour B2B, ajouter portée client explicite sur les objets métier, tarifs et documents,
et tests d’accès croisé avant exposition. Le profil CUSTOMER actuel ne suffit
pas à cette extension. Pour un déploiement distant, préférer d’abord un hôte
applicatif, un worker et le même PostgreSQL sauvegardé. Extraire un service d’inférence
si un GPU ou un SLA indépendant le justifie, avec contrat de données minimales.
