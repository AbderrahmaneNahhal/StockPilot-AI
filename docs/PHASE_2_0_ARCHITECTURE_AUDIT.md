# StockPilot AI — Audit architectural 2.0

**5 décembre 2026 · Référence auditée `47d3817` · Application 0.4.0**

Le monolithe actuel convient à la prochaine livraison. Sa valeur réside dans les
invariants de stock, la traçabilité et les contrôles d’accès déjà vérifiés.
La priorité IA est la lecture assistée de documents avec validation humaine.
L’investissement le plus urgent concerne le corpus, les autorisations et les
frontières d’exécution. Le choix des modèles vient après les baselines.

**Convention.** « Observé » désigne une lecture du dépôt, une preuve de recette
existante ou une mesure système nommée. « Proposé » désigne une cible. Les seuils
expérimentaux sont des critères à adopter avant mesure. Les quelque 4 000
références, deux dépôts, camion et archives papier décrivent le terrain selon le
brief. Ils ne décrivent ni le contenu de la base locale ni un dataset acquis.

## 1. Périmètre et preuves

- Au départ, `main` propre et divergence **0/0** avec la référence locale
  `origin/main`. Aucun fetch nécessaire à ce constat.
- Inventaire des 174 fichiers suivis. Lecture du README, du cahier des charges,
  de l’architecture, des règles, des rapports [0](PHASE_0_REPORT.md),
  [1A](PHASE_1A_REPORT.md), [1B](PHASE_1B_REPORT.md),
  [1C](PHASE_1C_REPORT.md) et [E2E](PHASE_1B_1C_E2E_REPORT.md).
  Les règles spécifiques sont détaillées dans [AUTHENTICATION.md](AUTHENTICATION.md),
  [CATALOG.md](CATALOG.md), [PARTNERS.md](PARTNERS.md),
  [IMPORT_EXPORT.md](IMPORT_EXPORT.md) et [STOCK_MANAGEMENT.md](STOCK_MANAGEMENT.md).
- OpenAPI de l’instance locale vérifié, **60 chemins, 81 opérations**. Les trois
  conteneurs de la stack standard sont sains et `docker compose config --quiet`
  passe. PostgreSQL **17.12**, 23 tables publiques, extensions `plpgsql` et
  `pg_trgm` 1.6. Révision Alembic courante `c3dd31a7f104`.
- Les preuves locales du 1er décembre indiquent **136 tests backend, 55 tests
  frontend et 27 scénarios Chromium headless réussis**. XML Pytest et JSON
  Playwright consultés. Cette phase documentaire ne rejoue pas les suites qui
  créent des bases, comptes ou artefacts de recette. Elle ne constitue ni un
  benchmark IA ni un nouveau test de charge ou d’intrusion.

## 2. Architecture réellement en service

| Zone | Implémentation et responsabilité | Évaluation |
| --- | --- | --- |
| `backend/app/core`, `db`, `api/v1` | Settings, limites HTTP, erreurs, audit, SQLAlchemy/Psycopg synchrones, session par requête, routage FastAPI et health/ready. | Frontières claires pour l’infrastructure. Le pool standard est de 5 + 5 connexions et le délai SQL de 3 s par instruction. Une inférence ne doit pas occuper une transaction ou une connexion du pool HTTP. |
| `modules/auth` | Utilisateurs, sessions, login buckets PostgreSQL, rôles et permissions. JWT court, session active vérifiée à chaque requête, renouvellement rotatif, cookies et CSRF. | La base porte la révocation. Les rôles ne couvrent pas les futures ACL documentaires ni l’isolement d’un compte B2B. |
| `modules/catalog` | Produits, catégories, marques, conditionnements, codes, recherche exacte et par nom/SKU, image principale privée et labels. | SKU distincts pour les variantes. `pg_trgm` utile pour la baseline lexicale. Une image principale et un champ de caractéristiques libre limitent l’identification fine. |
| `modules/partners` | Clients, fournisseurs, associations au SKU et au conditionnement, prix de référence, archivage et version de fiche. | Référence normalisée par fournisseur et FKs composites. Le prix d’achat de référence et les conditions client ne forment pas un historique de transactions. |
| `modules/transfers` | Échanges de **données** CSV/XLSX. Aperçu signé, lot privé, validation, confirmation et export. | Le nom prête à confusion avec le transfert physique de `stocks`. Service synchronisé avec catalogue et partenaires par verrouillage large et empreinte. Éviter de réutiliser ces transactions longues pour l’IA. |
| `modules/stocks` | Emplacements, soldes, registre, transferts physiques, réservations et libérations, inventaires, seuils, exports et rapprochement. | Règles métier solides et exercées en concurrence. Requêtes, exports et écritures ont encore des dépendances directes aux modèles d’autres modules. |
| `frontend/src` | SPA React/TypeScript. Navigation hash et contrôle d’affichage par rôle, client HTTP unique avec rafraîchissement, polling de santé, formulaires et listes paginées. | Conserver le client et les composants existants. `Stocks.tsx` (2 186 lignes) et `ImportExport.tsx` (864) concentrent plusieurs workflows. Créer des vues de revue et de tâches séparées. |
| `backend/alembic` | Baseline `0001_baseline`, auth/catalogue `5c644a5165ac`, partenaires/imports `b2aa0cb28c92`, stocks `c3dd31a7f104`. | Chaîne linéaire, contraintes et triggers. Le dernier downgrade refuse la suppression destructive. Une restauration doit être répétée avant toute migration de plateforme. |
| `backend/app/ai`, `mobile`, `data`, `infra` | Contrats documentaires et répertoires préparés. Compose propose Qdrant et MinIO sous le même profil `ai`. | Aucun composant IA installé ou branché. Aucun artefact de modèle, dataset annoté, scheduler ou application Flutter constaté dans le dépôt. |
| `backend/tests`, `frontend/src/**.test.tsx`, `frontend/e2e`, `scripts` | Pytest avec vrai PostgreSQL et bases isolées, Vitest/jsdom, recette navigateur, génération de fixtures, contrôle Git et rapprochement. | Bon socle de régression. La série E2E de 1 568 lignes partage un état et bloque les étapes dépendantes en cas d’échec. Ajouter de petites suites IA indépendantes par contrat. |

### Transactions et données

Les services de stock acquièrent des verrous sur les clés d’idempotence,
emplacements, produits et soldes, avec ordre déterministe. Écriture du registre,
projection de solde et audit dans la même transaction. Le physique est la somme
du commercialisable, de l’endommagé et de la quarantaine. Le disponible est le
commercialisable diminué du réservé. Les mouvements figent quantité, facteur et
version du conditionnement. Les triggers protègent l’historique validé. Les
inventaires comparent la version du solde avant d’ajuster. La lecture des
rapprochements complète les contraintes PostgreSQL.

La frontière transactionnelle demeure distribuée. Des services font
`commit` directement ou via `do_commit=False`. Certaines routes traitent elles-mêmes
l’archivage, les seuils ou le verrouillage. Le module d’import appelle les services
catalogue et partenaires et délègue le stock initial à `stocks.imports`, qui
réutilise les lots et signatures de `transfers`. `operate` et `reserve` ne
constituent pas des points d’entrée autonomes pour des acteurs arbitraires.
Leurs routes appliquent `Writer`. Pour l’IA, introduire des cas d’usage typés
avec autorisation explicite et propriétaire de transaction unique, par tranche
fonctionnelle. Éviter une refonte générale préalable.

Le test de volume de référence du rapport Phase 1C a traité **4 001 références**, 8 002
conditionnements et trois emplacements sur PostgreSQL local. Les lectures
paginées, par code et globales ont donné 18,34 ms, 26,80 ms et 40,47 ms
sur ce passage, l’import initial 11,07 s. Des passages antérieurs ont eu des
variations importantes liées aux plans et au JIT. Ce résultat justifie une
baseline de charge mixte. Il ne permet pas de prédire la latence d’un index
vectoriel ou d’un worker OCR. [Mesures de Phase 1C](PHASE_1C_REPORT.md#17-tests-de-volumétrie)

### État fonctionnel

| Domaine | État réel |
| --- | --- |
| Authentification, référentiels, conditionnements et codes | Livrés. Validation utilisateur Phase 1A rapportée. Étiquettes, PDF et décodage logiciel vérifiés. Matériel réel à qualifier. |
| Partenaires, catalogue, échanges | Livrés. Import officiel CSV/XLSX avec champs JSON pour certaines colonnes, confirmation et exports. Revue métier et saisie dans Excel natif à compléter. |
| Stocks et camion | Livrés. Transfert interne, chargement/déchargement, inventaire, dommages et réservations. Expiration contrôlée, sans ordonnanceur. Pas de transfert du réservé ni de livraison commerciale comptabilisée. |
| Commerce | Partiel pour les référentiels. Commandes, factures, achats, ventes, prix négociés, paiement, dette et retours financiers absents. |
| Documents et IA | Écrans futurs et architecture préparée. Aucune ingestion de facture, OCR, VLM, similarité, base vectorielle active, RAG ou agent dans la stack constatée. |
| B2B, Flutter, prévision | Prévus. Le rôle CUSTOMER donne accès au profil. Les mouvements de stock ne fournissent pas une série de demande. |

## 3. Machine et dépendances

| Mesure du 5 décembre | Valeur et conséquence |
| --- | --- |
| Hôte | Windows 11 Pro, build 26300. Intel i7-8850H à 2,60 GHz, 6 cœurs physiques / 12 threads. |
| Mémoire hôte | 15,81 Gio et 3,66 Gio libres au relevé. Limiter initialement à une tâche IA active, plafonner les threads et mesurer la mémoire du processus complet. |
| GPU | Intel UHD 630 et Quadro P2000 détectées. `nvidia-smi` confirme 4 096 Mio de VRAM et pilote 573.71. Cela précise le brief CPU. Capacité d’un runtime CUDA, exposition Docker/WSL et capacité d’entraînement non testées. La cible reste indépendante de ce GPU. |
| Disque | C: 243,53 Gio libres sur 475,72 Gio. Les copies de corpus, poids et sauvegardes doivent être budgétées séparément. |
| Docker | Linux x86-64, 12 CPU visibles, plafond global 7,659 Gio. Instantané mémoire des services standard : Nginx 10,68 Mio, API 96,69 Mio, PostgreSQL 55,9 Mio. Ces chiffres représentent le repos. |
| Espace Docker | Rapport global de l’hôte, tous projets confondus : 15,26 Go images, 24,97 Go conteneurs, 1,953 Go volumes, 5,052 Go cache de build. Ces catégories ne sont pas un calcul de la consommation propre à StockPilot. |
| Pile locale | Python 3.11.9, Node 24.15.0, FastAPI 0.165.0, SQLAlchemy 2.0.58, Psycopg 3.3.9, Alembic 1.20.1, Pydantic 2.14.4, Pillow 12.3.0, openpyxl 3.1.5. `pip check` sans incompatibilité. |
| Interface/test | React 19, Vite 7, TypeScript 5.9, Tailwind 4. Pytest 9.2, Vitest 5.1 et Playwright 1.65.1 dans les verrous. Pas de runtime ML requis pour les tests métier. |

Qdrant est épinglé à **1.17.0** dans Compose. MinIO compile une release 2025
depuis la source. Le dépôt communautaire est archivé depuis avril 2026.
Ces deux services optionnels n’apportent aujourd’hui aucune fonction à l’API.
Les outils OCR, bibliothèques d’apprentissage, modèles et outils d’agents sont
des candidats d’architecture. Revoir la compatibilité des versions au moment
de verrouiller un environnement IA séparé. [Dépôt MinIO](https://github.com/minio/minio)

## 4. Risques et dette priorisée

| Priorité | Constat et preuve | Effet possible | Action proposée et vérification |
| --- | --- | --- | --- |
| P0 avant IA avec données réelles | Autorisations principalement dans les routes et projections par rôle. `stocks/queries.py` sérialise les colonnes avec liste d’exclusion et `stocks/routes.py` retire explicitement certains champs. | Couplage au schéma persistant et exposition involontaire de nouveaux champs dans un outil IA. Pas de preuve de fuite actuelle. | Ports métier avec champs autorisés, identité issue du serveur, tests de refus par rôle et objet. ACL pour document, extrait, citation et fichier. |
| P0 avant pilote documentaire | Nginx et l’API bornent le corps HTTP à environ 6 Mio. Pillow protège les images produit, les imports protègent les fichiers tableurs. Le parcours PDF est absent. | Saturation, accès non prévu à des fichiers et données commerciales intégrées involontairement au corpus. | Définir quotas par route, pages/pixels décompressés, aperçu passif, processus d’analyse isolé et rétention. Préparer des données autorisées avant les essais externes. |
| P0 avant changement d’image ou ouverture réseau | Compose local combine migration automatique au démarrage et identifiants d’exemple de développement. API, PG et proxy publiés sur loopback. Pas de preuve d’exercice de restauration PG + médias dans la recette. | Dépendance à une seule installation et démarrage difficile à répliquer. | Restaurer dans une installation séparée, documenter RPO/RTO et rollback, prévoir rôle migrateur distinct et TLS avant usage distant. |
| P1 | `transfers.service.execute` verrouille huit tables en SHARE ROW EXCLUSIVE et refait une empreinte du référentiel. `stocks.imports.analyze` charge les produits et soldes. Le rapprochement HTTP prend des verrous de table. | Contention et croissance des scans avec les volumes ou la coactivité. | Mesurer p95 des écritures sous charge mixte. Réduire le périmètre des lectures et empreintes par lot si mesures défavorables. Exécuter le rapprochement de fond avec snapshot cohérent. |
| P1 | `stock_page` produit les couples articles × emplacements actifs, trie sur SKU et fait un COUNT séparé. `dashboard` remonte une collection de soldes en Python. | À grande échelle, amplification des lectures et stabilité de pagination à vérifier pour un SKU multi-sites. | Trier sur SKU + identifiant d’emplacement, mesurer les plans avec données représentatives. Calculer les agrégats utiles en SQL. N’indexer dans le vecteur aucun solde dynamique. |
| P1 | `archive_product` désactive le produit sans vérification de solde visible dans cette route. Des chemins de stock exigent un produit actif. | Risque de stock résiduel difficile à traiter après archivage. La règle exacte est à confirmer avec le grossiste. | Écrire le scénario stock/réservé + archive, décider refus ou circuit de liquidation, puis intégrer le même test dans le futur port métier. |
| P1 | `catalog/images.py` écrit un fichier puis engage la transaction SQL, avec nettoyage compensatoire. Import, lots et secrets de recette persistent en cache ignoré. | Fenêtre entre écriture de fichier et référence SQL, accumulation de baselines et artefacts locaux. | Stockage privé avec état de dépôt, hash et procédure de récupération. Restreindre la rétention des artefacts de recette et des identifiants fictifs. |
| P2 | De gros écrans et plusieurs recettes de référence. `ROADMAP.md` annonce encore en fin de document une Phase 1C non commencée. Le README propose le profil double Qdrant/MinIO. | Ambiguïté de statut et démarrage inutile de services. | Adopter la nouvelle roadmap comme référence. Scinder les nouveaux écrans par parcours et retirer les options inutilisées lors d’une phase autorisée. |

Les garde-fous présents sont à conserver. Argon2id, contrôle d’origine sur
l’authentification, JWT avec audience/émetteur vérifiés, révocation, empreintes
de lots, accès images privé, projection commerciale, contrôles serveur et audit.
Les scans de secrets antérieurs sont une preuve ciblée de contenu. Ils ne
couvrent pas la confidentialité documentaire, le transit externe ni les dépendances
de futurs parseurs. Aucune valeur privée n’est reproduite ici.
Avant une exposition distante, vérifier l’origine réseau réellement présentée
au limiteur de connexion derrière le proxy et la confiance accordée à ses
en-têtes. Séparer aussi la durée des requêtes de celle des jobs documentaires.
Les délais prolongés configurés pour les imports ne s’appliquent pas à la
route générale de l’API.

## 5. Comparatif vectoriel

| Critère | PostgreSQL + pgvector | Qdrant | Comparateur minimal |
| --- | --- | --- | --- |
| Exact et approximatif | Scan exact par défaut. HNSW ou IVFFlat facultatifs. HNSW sans entraînement de centroïdes, construction et mémoire plus coûteuses. IVFFlat exige un corpus représentatif, réglage listes/probes et suivi de dérive. | Recherche exacte disponible et HNSW. Index de payload et stratégies de parcours filtré. IVFFlat absent du choix étudié en service. | Matrice float32 en RAM avec distances exactes et mêmes identifiants. Utile comme contrôle, gestion de snapshots et d’accès à coder si utilisé en service. |
| Hybride | `pg_trgm`, FTS, exact et dense fusionnés par le service. Le classement natif PostgreSQL FTS n’est pas BM25. Tester la tokenisation, arabe compris. | Dense et sparse, fusion de rangs et filtres de payload. Maintenance d’une représentation de termes et métadonnées dupliquées. | Recherche actuelle + fusion Python comme baseline avant ajout de l’extension. |
| Multimodal | Espaces distincts en tables ou partitions avec types dimensionnés. SQL applique droits et jointures. | Vecteurs nommés, collections et payloads. Même discipline de modèle/unité et jointure métier dans le service. | Validation hors ligne par espace et par modèle, sans serveur. |
| Filtrage et cohérence | Les filtres SQL lisent les droits et soldes courants dans la base. Les index ANN peuvent rendre moins de résultats après filtrage. Mesurer scans itératifs et repli exact par sous-ensemble. | Paramétrer des index payload et suréchantillonner. La disponibilité et les ACL autoritaires sont relues côté PostgreSQL. Une projection en retard peut perdre des candidats, jamais accorder un accès. | Préfiltrage par identifiants autorisés et contrôle final SQL. |
| Exploitation | Même sauvegarde logique que la base, extension compatible nécessaire à la restauration. Concurrence CPU/RAM/I/O avec OLTP. Intégration `pgvector-python`/SQLAlchemy et DDL explicite Alembic. | Service séparé, capacité indépendante, sauvegarde Qdrant et reconstruction par outbox. Alembic versionne les tables métier, le schéma de collection a son cycle propre. | Peu de ressources et simple à rejouer, limite dès qu’il faut partager le cache et gérer des mises à jour concurrentes. |

Calcul d’ordre de grandeur pour **4 000 vecteurs float32**. À 384 dimensions,
5,86 Mio de valeurs brutes et 1,54 million de composantes à comparer par
requête. À 768 dimensions, 11,72 Mio. À 1 024 dimensions, 15,63 Mio.
Multiplier par le nombre de vues, d’extraits et de générations de modèles.
Ces valeurs excluent métadonnées, WAL, index, caches et processus d’encodage.

**Recommandation provisoire.** Benchmark exact d’abord, avec pgvector comme
premier candidat de persistance. Comparer la recherche actuelle, l’exact en
mémoire, pgvector exact, HNSW/IVFFlat et Qdrant lorsque la charge simulée les
départage. Qdrant a du sens si l’isolation des ressources ou les filtres/volumes
annexes donnent un bénéfice démontré malgré le coût du second service. Le
protocole et les seuils sont définis dans le plan expérimental. [pgvector 0.8.x](https://github.com/pgvector/pgvector) · [SQLAlchemy](https://github.com/pgvector/pgvector-python) · [Index Qdrant](https://qdrant.tech/documentation/concepts/indexing/) · [Hybride Qdrant](https://qdrant.tech/documentation/concepts/hybrid-queries/) · [Snapshots Qdrant](https://qdrant.tech/documentation/concepts/snapshots/)

### Migration d’image éventuelle, à examiner après mesure

1. Comparer une image officielle pgvector **PG 17** épinglée par digest et un
   dérivé de la base Alpine existante avec extension compilée et testée. La
   première simplifie la maintenance de l’extension. La seconde ajoute une
   chaîne de build. Vérifier ABI, architecture, libc, locales, collation/version,
   UID, `PGDATA`, `pg_trgm`, maintenabilité des correctifs et versions exactes.
2. Tester le **dump/restauration logique dans un volume neuf**, avec rôles
   nécessaires, schéma, données, médias et contrôle des collations et index.
   Éviter le simple remontage d’un volume Alpine dans une image Debian.
   Un changement de majeure est un chantier séparé avec `pg_upgrade --check`
   ou restauration logique. Un changement d’image ne justifie pas à lui seul
   une nouvelle majeure.
3. Sur clone, comparer comptages, empreintes privées, contraintes/index,
   Alembic, rapprochement, images et tests d’intégration. Mesurer durée de
   restauration et espace disque. Provisionner `vector` via un rôle dédié,
   puis ajouter le DDL explicite Alembic. Inspecter l’autogénération. Planifier
   la construction d’index volumineux séparément. Définir la procédure de
   fermeture des écritures, sauvegarde finale, bascule et critères de retour.
4. Conserver l’ancienne installation. Avant réouverture des écritures, la
   bascule inverse peut reprendre la source précédente. Après réouverture,
   prévoir reprise des écritures ou restauration au point convenu. Le
   redémarrage de l’ancien conteneur seul perdrait les nouvelles transactions.

[PostgreSQL 17, sauvegarde logique](https://www.postgresql.org/docs/17/backup-dump.html) · [PostgreSQL 17, pg_upgrade](https://www.postgresql.org/docs/17/pgupgrade.html) · [Images pgvector](https://github.com/pgvector/pgvector#docker)

## 6. Comparatifs IA et décisions

| Besoin | Baseline | Alternative et coût dominant | Recommandation et déclencheur |
| --- | --- | --- | --- |
| Lire PDF natifs et scans FR/AR | Texte natif page par page, rendu PDFium pour les scans, Tesseract 5 avec `fra/ara`, Pillow. | PyMuPDF regroupe extraction et rendu, AGPL/commercial. pdfplumber utile pour tableaux natifs à lignes. OpenCV améliore certaines images au prix de prétraitements et copies. | Comparer `pypdf` + `pypdfium2` à PyMuPDF si licence approuvée. N’ajouter OpenCV que pour un gain par strate. |
| Mise en page/tableaux complexes | Analyse des coordonnées, règles des formats fournisseurs et validation arithmétique. | PaddleOCR léger, PP-StructureV3 ou Docling avec OCR + structure de tableau. CPU possible selon configuration, dépendances et mémoire supplémentaires. | Tester sur les mêmes pages après mesure d’erreurs de structure, de liaison ligne–prix et de temps de correction. |
| Compréhension de photos ou tableaux ambigus | OCR + schéma typé, champs absents explicites. | Qwen3-VL 2B pour structure/instructions, PaddleOCR-VL pour parsing documentaire, Florence-2 base-ft pour localisation/OCR ciblé, SmolVLM2 500M pour référence légère. La génération peut inventer un chiffre ou fusionner des lignes. | Tester un candidat spécialisé et un candidat généraliste sur les seules pages difficiles. Le modèle léger constitue un comparateur de coût. Quantification et support arabe à vérifier par checkpoint. |
| Recherche produit | Code exact → fournisseur/référence → lexique → métadonnées. | E5/BGE pour bruit textuel. CLIP/OpenCLIP ou SigLIP2 pour l’image. Reranker supérieur seulement si les bons articles figurent déjà dans les candidats. | Comparer apport marginal image, OCR emballage et texte. Indexer par SKU + vue, comparer par conditionnement. Repli sur interrogation ou saisie manuelle. |
| RAG et LLM | Recherche/historique avec citations et réponse extractive, outils métier JSON. | LLM local GGUF sur CPU, ou service distant autorisé et mesuré. LangChain raccourcit certaines intégrations mais augmente les dépendances et la surface à tracer. | Orchestration Python typée et un adaptateur par runtime retenu. Réviser si plusieurs chaînes/providers maintenus justifient la standardisation. |
| Orchestration | Workflow déterministe, état en base, validation explicite. | LangGraph apporte checkpoint/reprise pour branchements et interruptions. MCP standardise découverte et appels d’outils entre clients distincts, ajoute identité, versions et exploitation. | Un assistant à outils de lecture bornés au besoin. Poursuivre LangGraph/MCP seulement sur preuve de complexité/orchestration ou d’un second consommateur indépendant. |
| Prévision et optimisation | Saisonnier naïf, lissage et Croston/SBA/TSB, heuristique opérateur. | Boosting global et solveur CP-SAT/MILP. Prévision exige historiques et vérité terrain, solveur exige coûts/capacités vérifiés. | Tester le chargement avec incertitude sur données synthétiques identifiées. Toute valeur métier réelle attend les historiques numériques et l’évaluation prospective. |

Les licences, modèles précis, coûts et conditions de révision sont consignés dans
[AI_TECHNOLOGY_DECISIONS.md](AI_TECHNOLOGY_DECISIONS.md). Les plans d’essai figurent
dans [AI_EXPERIMENTATION_PLAN.md](AI_EXPERIMENTATION_PLAN.md).

## 7. Priorités et limites de l’audit

1. Qualifier un jeu pilote documentaire FR/AR et les droits d’usage. Définir les
   champs critiques et le coût de correction avant toute comparaison de modèles.
2. Définir l’état de revue et les ports métier. Tester les refus d’accès et
   l’isolation CPU/RAM avant d’introduire un worker sur les données réelles.
3. Mesurer les baselines documentaires, lexicales et exactes. N’adopter extension,
   index ANN, VLM ou couche agentique qu’après une décision documentée.
4. Préparer le schéma de collecte commerciale et la simulation Master 2. La
   fiabilité du futur historique prime sur le nombre de modèles.

Sources techniques primaires consultées le **5 décembre 2026**, précisées dans
les ADR. Les versions de code chargées sont distinguées des versions candidates.
Les tests terrain, la disponibilité d’un corpus, la conformité des licences
selon le mode de diffusion, les coûts fournisseurs et les métriques IA restent
à qualifier. Aucun modèle téléchargé, aucune migration ou modification
applicative réalisée pendant cet audit. Les documents existants servent de
preuves historiques et les cinq nouveaux documents décrivent la cible.
