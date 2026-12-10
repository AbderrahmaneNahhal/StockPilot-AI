# Phase 2C.1 — Stabilisation, sécurité et validation technique

Campagne du 9 décembre 2026 sur données fictives. Les résultats portent sur la
recette isolée et sur le code local. La [matrice de validation](PHASE_2C1_VALIDATION_MATRIX.json)
associe les preuves, limites et critères de clôture aux 14 constats de l’audit.

## Résumé exécutif

Le backend corrigé accepte le schéma métier `a21e5173b804` et la révision IA
additive `d2c100000001` sans migration automatique. Les images API et worker
de recette chargent Pillow 13.0.0. Les identités SQL distinctes ont passé les
contrôles de droits, y compris après deux restaurations. La pile principale est
restée arrêtée et les empreintes des 164 fichiers gelés contrôlés concordent.

À quatre recherches simultanées avec OCR soumis, la preuve sémantique est
présente sur 300 appels sur 300. Le p95 atteint **438 ms** pour une cible de
**250 ms**. À huit simultanées, 31 appels sur 300 basculent en lexical pour
saturation. Aucun des 1 200 appels chauds ne retourne une erreur HTTP. Les
résultats de charge empêchent de considérer la recette IA prête au déploiement.
La latence p95 du stock passe aussi de 17,19 ms à 80,05 ms en charge combinée.
Le bilan des 14 constats comporte **11 résolus en recette, 2 partiels et 1 ouvert**.

## 1. État initial et périmètre

- Référence Git `b92e6bb`, 294 chemins en écart local avant cette exécution et
  index vide. Les résultats expérimentaux, captures et jeux gelés ont été
  mesurés avant et après. Les trois documents d’audit restent les références.
- Pile principale `stockpilot-ai-pgvector`, base `stockpilot`, volumes
  `postgres_data`, `document_storage` et `product_images` préfixés par le projet.
  PostgreSQL, API et interface sont restés arrêtés. Digests images vérifiés avant
  et après, PostgreSQL `b513c48566e4`, API `8bdb0073b283`, frontend `7c4e124cbda5`.
- Ancienne recette `stockpilot-documents-demo`, base `stockpilot_e2e_documents_demo_test`
  et port `55481`, préservée. Le worker historique était déjà actif.
- Recette dédiée `stockpilot-phase2c1`, PostgreSQL, API et frontend sur les ports
  locaux `55491`, `58091` et `55191`. Base IA `stockpilot_e2e_phase2c1_test` et
  volumes distincts `_postgres_data`, `_documents`, `_products`. Des bases
  supplémentaires isolent le schéma métier, la suite backend, un schéma refusé,
  les clones Chromium et les restaurations. Les comptes et clés générés restent
  dans `.cache/phase2c1/`. Digests d’exécution API `d6ccc8e785ea`, worker
  `fa2c0d05ed93`, frontend final `54a031ccdd2a`, encodeur E5 `d7eae34e693a`.

## 2. Corrections par lot et fichiers

| Lot | Correction | Fichiers principaux |
| --- | --- | --- |
| 0 | Projet, ports, connexions et volumes dédiés. Contrôle de cible dans les scripts d’administration. | `ai_lab/configs/phase_2c1/compose.yml`, `scripts/phase2c1_recipe.py`, `scripts/run_e2e.py` |
| 1 | Contrat de démarrage et admission par capacité, heartbeat SQL, décodage indépendant et verrou Pillow. | `backend/Dockerfile`, `docker-compose.yml`, `backend/app/db/schema.py`, `backend/app/api/v1/health.py`, `backend/app/modules/documents/availability.py`, `backend/app/modules/catalog/media_decode.py`, `backend/requirements*.lock`, frontend navigation et Documents |
| 2 | Propriétaire sans connexion et migrateur temporaire. Droits distincts des trois runtimes, projections worker et transitions d’index bornées par des fonctions à chemin SQL fixe. | `backend/alembic/versions/d2c100000001_worker_health.py`, `backend/alembic/env.py`, `scripts/phase2c1_recipe.py`, `backend/app/modules/documents/queue.py`, `backend/app/modules/documents/checks.py` |
| 3 | Repli typé, relance sur action humaine, indexation incrémentale, sauvegarde coordonnée, contrôle d’orphelins et minimisation de l’audit de correction. | `backend/app/modules/catalog/{intelligent_search,hybrid_rank,reindex,vector_search}.py`, `frontend/src/features/documents/CatalogMatch.tsx`, `scripts/phase2c1_{acceptance,backup}.py`, `backend/app/modules/documents/service.py` |
| 4 | Contrôle avant désérialisation, manifestes synthétiques anti-fuite, exclusions Git et statut produit actualisé. | `ai_lab/scripts/{checkpoint_trust,calibration_integrity}.py`, chargeurs PyTorch, `.gitignore`, `README.md`, `docs/{AI_ARCHITECTURE,AI_EXPERIMENTATION_PLAN,PROJECT_ROADMAP,ROADMAP}.md` |

Le [dossier Git](PHASE_2C1_GIT_CHECKLIST.md) contient la liste exacte du lot
candidat, qui comprend les modifications locales antérieures et les livrables
2C.1. Les sept groupes de preuves qui suivent concernent les seuls travaux de
cette campagne.

## 3. Démarrage, activation et modes dégradés

| Base ou scénario | Observations |
| --- | --- |
| `a21e5173b804` | Révision stable avant et après, login réussi, `/ready`, catalogue, clients et stock à 200, Documents à 404 en profil métier. |
| `d2b000000002` | Même contrat métier sur la révision intermédiaire, avant et après. |
| `d2c100000001` | Même contrat métier et révision inchangée. Import et revue autorisés une fois le worker prêt. |
| `a21e5173b804` sans pgvector, dans une copie | `/ready` et routes métier à 200. Admission IA à `503`, `schema_unavailable` côté documentaire et repli `empty_index` côté catalogue. |
| `c3dd31a7f104` | Révision historique hors liste refusée explicitement et conservée. Aucun `stamp`. |
| Relance du migrateur | Les révisions de recette existantes restent inchangées. La base de transition est provisionnée explicitement, avec révocation de l’appartenance propriétaire à la fin. |
| Pause et heartbeat périmé | Tests API `503` à l’admission, zéro nouveau job et conservation des lectures autorisées. |
| Worker et encodeur réellement arrêtés | `503` à l’admission, `/ready` et revue à `200`, original intact. Le transport a atteint sa limite et rendu `timeout`. La preuve E5 est revenue après redémarrage. |

La panne du sidecar peut se matérialiser par une absence de réponse dans le
délai du transport. Les catégories du contrat décrivent le résultat observé
par l’appelant. La cause précise du repli de l’audit historique demeure inconnue.
Traces privées de recette `schema.json`, `degraded.json`, et sortie des tests.

## 4. Médias, techniques de sécurité et rôles SQL

Pillow 13.0.0 a été importé dans les deux images isolées et la suite backend
utilise la même version. La recherche OSV sur Pillow 13.0.0 ne retourne aucun
avis et les deux avis ciblés déclarent cette version corrigée. Les essais
incluent orientation EXIF et retrait des métadonnées, photos et miniatures,
formats et incohérences, limites de taille et de pixels, dépassement de temps
du worker, rendu PDF et vérification de droits. OCR Tesseract réel sur scan
français de deux pages et scan arabe d’une page, avec aperçu PNG et SHA-256
des originaux intact. Dans l’image Linux, une allocation de contrôle de 450 Mio
échoue avec la limite de 400 Mio installée par le décodeur, et l’API répond à
`/ready` avec 200. Les tests Linux ont aussi accepté JPEG, PNG et WebP, et rejeté
TIFF, JPEG tronqué et image au-delà du nombre de pixels permis. L’allocation,
le dépassement de délai et l’occupation des deux places ont été injectés.
[Avis PNG/EXIF](https://github.com/advisories/GHSA-g4qv-2jxx-769h) ·
[Avis mémoire EXIF](https://github.com/advisories/GHSA-wqgw-9xfh-qf2g) ·
[Distribution Pillow](https://pypi.org/project/pillow/13.0.0/)

Les douze contrôles SQL ont réussi sur la recette active puis sur les deux
cibles restaurées. API, worker et indexeur sont dépourvus de privilège de
superutilisateur, création de base ou rôle, réplication et contournement RLS.
Aucun de ces rôles ne peut rejoindre le propriétaire ni créer d’objet dans
`public`. Le worker ne peut lire `users.password_hash` ni apporter de
modification aux stocks, produits ou clients. L’API ne peut exécuter de DDL ni
forcer un embedding `READY`. L’indexeur ne peut écrire dans le catalogue ou le
stock. Le migrateur perd automatiquement son appartenance propriétaire.
L’OCR et les écritures de revue ont été exercés sous les identités restreintes.
L’encodeur n’a ni identifiant PostgreSQL ni accès au réseau de données.

Les chargeurs de checkpoints refusent une provenance absente ou une empreinte
incorrecte avant le premier appel au désérialiseur. Le profil historique reste
sur PyTorch 2.14.1, concerné selon l’avis éditeur, y compris lorsque OSV ne le
remonte pas. Le correctif éditeur 2.15.0 n’a pas été qualifié pour les variantes
CPU/CUDA et l’état optimiseur. Préserver le profil historique dans son espace
isolé avec les seuls artefacts approuvés. Aucun entraînement n’a été relancé.
[Avis officiel PyTorch](https://github.com/pytorch/pytorch/security/advisories/GHSA-v32g-mr63-3j83)

## 5. Restauration, cohérence et rétention

Deux exercices complets ont suivi deux premières restaurations techniques.
Chaque capture coordonnée a suspendu les écritures de la recette. Pour
chacune, un dump PostgreSQL et un TAR du volume privé ont été chiffrés avec
AES-256-GCM, relus puis vérifiés par SHA-256. Chaque paire a été restaurée sur
une base et un volume distincts. Les métadonnées documentaires et les
tentatives, les empreintes des originaux et des aperçus, et les ACL ont concordé.

| Essai | Documents / tentatives au point de capture | Fichiers comparés | RPO simulé | RTO de restauration mesuré |
| --- | ---: | ---: | ---: | ---: |
| File au repos | 37 / 38 | 153 | 5,85 s | 8,48 s |
| Bail en cours | 39 / 40 | 158 | 5,80 s | 15,53 s |

Zéro original invalide, référence manquante ou fichier orphelin à chaque
comparaison. Le travail actif restauré a produit exactement `INTERRUPTED`,
puis `SUCCEEDED`. Délais mesurés entre la capture et la déclaration d’incident
simulée puis pour les opérations de restauration et de reprise. Le RTO cumule
le temps des vérifications, de la reprise du bail et du démarrage d’une API
restaurée en pause. L’API de destination a passé le login, la readiness, la
lecture de la revue, du PNG privé et de l’original avec SHA‑256 exact. Le
basculement d’un frontend, les délais de coordination et le volume de production
restent à mesurer. La clé d’exercice est sur le même hôte. Preuve locale
`restore.json`.

Une interruption injectée après écriture de l’original et avant commit laisse
un original intact sans ligne SQL. L’inventaire sans écriture signale les
références pendantes et les orphelins hors délai de grâce. Il a constaté zéro
anomalie dans la recette active. Deux imports concurrents de la même pièce ont
répondu `200` et `202` avec un seul identifiant publié. La simulation d’un
original manquant est détectée. Un orphelin simulé n’est compté qu’après son délai
de grâce. Deux lectures du volume et des métadonnées concordent. L’audit des
nouvelles corrections conserve la version
et les catégories de champs. La revue et l’extraction gardent la valeur métier
utile, avec accès contrôlé. Aucun des cinq marqueurs fictifs recherchés dans les
3 000 lignes API et 30 lignes worker prélevées n’apparaît dans les logs. Les copies
historiques n’ont fait l’objet d’aucune suppression. Sur une restauration de
153 fichiers, une date de contrôle fictive avancée de 31 jours a classé les
153 fichiers comme éligibles à une revue de rétention à 30 jours, sans changer
les métadonnées réelles ni les empreintes. Le seuil est un paramètre d’exercice.
[Classement des copies et politique d’accès](AI_ARCHITECTURE.md#contrôle-des-copies-documentaires)

## 6. Mesures et index

| Concurrence chaude | Requêtes | p95 | Preuves sémantiques | Replis | Erreurs HTTP |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | 300 | 78 ms | 300 | 0 | 0 |
| 2 | 300 | 360 ms | 300 | 0 | 0 |
| 4 | 300 | 438 ms | 300 | 0 | 0 |
| 8 | 300 | 485 ms | 269 | 31, saturation | 0 |

Un document OCR arabe a été soumis pour chaque profil et est parvenu en revue.
La durée de recouvrement OCR et recherches n’est pas uniforme. Les traces
par appel sont dans `.cache/phase2c1/load.json`. Les mesures à froid redémarrent
le processus E5 et interrogent l’API jusqu’à sa première preuve, en conservant
les statuts et motifs intermédiaires dans `cold.json`. Les volumes et caches de
l’hôte restent en place pendant cette mesure de froid processus.
Sur 30 redémarrages, le délai médian est de **7,77 s**, le p95 de **10,61 s** et
la plage de **7,35 à 11,14 s**. Les sondes ont retourné 517 replis
`encoder_unavailable`, 30 réponses avec preuve et zéro erreur HTTP.

L’endpoint métier `/stock/balances` a été mesuré 120 fois par configuration
dans la même recette. Le p95 passe de **17,19 à 80,05 ms**, soit **466 %** de
la référence pour un plafond de **110 %**, avec zéro erreur HTTP. La charge
combinée utilise quatre recherches simultanées et des pièces OCR soumises.
Les mesures portent sur le petit jeu de stocks de recette. Le protocole
observe une contention commune, sans isoler l’effet propre de l’OCR et de
l’inférence. Preuve locale `load-business.json`.

L’indexeur restreint a traité 24 SKU et 78 encodages. Le deuxième passage a
traité zéro encodage. L’ajout du catalogue fictif 2A.3 a conservé les 24 SKU
stables et publié les 12 nouveaux avec 42 encodages. Un cycle Docker distinct a
prouvé la création sous le rôle API, l’invalidation de trois vecteurs sur
édition indexeur arrêté, leur retour à `READY` en 2,70 s, puis zéro travail
au rejeu et zéro vecteur `READY` après archivage. La publication compare
l’empreinte courante sous verrou et les recherches filtrent les vecteurs `READY`
de l’espace attendu. Les tests SQL couvrent invalidation, mutation concurrente,
archivage et collisions d’alias. Les performances sur un catalogue
représentatif restent à vérifier avant déploiement.

## 7. Non-régression et écarts de campagne

| Suite | Résultat |
| --- | --- |
| Backend PostgreSQL | **168 réussis**, 4 ajouts sur profil métier, pause/heartbeat, orientation EXIF et interruption SQL. |
| Frontend | **61 réussis**, dont le motif de repli du catalogue et la conservation de la requête. TypeScript et build Vite réussis. |
| Laboratoire | **53 réussis**, 6 ajouts sur provenance et étanchéité des partitions. |
| Chromium métier | **27/27**, référence de recette inchangée et comptes de test désactivés et sessions révoquées sur le clone. |
| Chromium documentaire | **6/6** sur le frontend reconstruit final, PDF natif, scans/photo et hybride, conflits de version, droits, rapprochement et recherche arabe. |
| Chromium ciblé | **2/2**. Dix cycles par motif et dix retours nominaux avec E5 réel. Contrôle des états admission suspendue, worker ou schéma indisponible, profil métier et retour en nominal. Les dégradations sont injectées aux frontières HTTP pour vérifier l’interface de façon déterministe. |

La première recette documentaire a révélé une absence des produits 2A.3
attendus. Elle est passée après ajout des fixtures 2A.3 dans la seule base
isolée. Le premier passage Chromium métier a réussi les 27 interactions mais
échoué à la comparaison de référence, une sonde de schéma y ayant créé des
connexions en parallèle. La relance suivante a échoué sur un délai du scénario
des quatre rôles. Le passage complet suivant a réussi, préservation incluse.
La première suite backend finale a détecté une assertion obsolète du format
d’audit. Elle a été alignée sur le contrat de minimisation et sa relance a réussi.
Le scénario de repli a nécessité le binaire de recette du workspace, des
comptes fictifs neufs après des `429`, et l’enregistrement de la correction avant
le rapprochement, conformément à la protection des brouillons de l’interface.

## 8. Retours validés et frontières opérationnelles

- Retour métier vérifié sur les révisions autorisées en mode `disabled`. La
  pause d’admission conserve la revue en test. Seul un binaire qualifié pour la
  révision effective est candidat à un retour applicatif.
- Retour lexical démontré par l’arrêt du sidecar isolé, suivi de la reprise
  sémantique. En cas d’échec média, suspendre l’admission concernée avec le
  binaire corrigé et garder les originaux collectés accessibles selon les droits.
- Retour documentaire par restauration de la paire scellée sur une autre
  base et un autre volume, vérification des ACL, des fichiers et des baux avant
  ouverture. Garder la base initiale et les copies. Aucun downgrade destructif
  n’a été exécuté.
- Le rollback de la pile principale et l’application de durées de rétention
  approuvées sont des points d’acceptation distincts. Les mécanismes et délais
  observés sur le volume fictif n’engagent pas la production.

## 9. Quatorze constats et protocole scientifique

La [matrice](PHASE_2C1_VALIDATION_MATRIX.json) conserve les six P1, sept P2 et
un P3, et précise le statut justifié et les conditions de sortie pour chacun.
La Phase 2A.2 conserve le rejet des VLM évalués. E5 pré-entraîné reste la
référence en recette, les variantes 2C restent au laboratoire et les règles
d’extraction expérimentales demeurent dans le périmètre de leurs expériences.
La [définition des 113/393](AI_EXPERIMENTATION_PLAN.md#e1b--comparaison-documentaire-multimodale)
précise le calcul sans modifier les résultats historiques.

Le futur protocole prévoit trois partitions de provenance distincte et une
seule politique gelée avant un test confirmatoire indépendant. Les deux
bornes unilatérales exactes à 95 % portent sur un risque critique ≤ 1 % et une
couverture ≥ 50 %. À 1 000 acceptations indépendantes, quatre erreurs donnent
0,913 % en borne haute. Avec 90 % d’éligibilité et 60 % de couverture, 1 900
recrutements donnent 88,87 % de chance d’atteindre 1 000 acceptations. La
sensibilité couvre des scénarios jusqu’à 2 309 recrutements et explicite les
dépendances entre observations. Les outils ont été éprouvés sur fixtures.
[Protocole, adjudication, arrêt et dimensionnement](AI_EXPERIMENTATION_PLAN.md#protocole-préparé-en-phase-2c1-pour-une-future-calibration-indépendante)

### Reproduction en recette

Avec Python 3.11 et les dépendances backend verrouillées, exécuter
`scripts/phase2c1_recipe.py init` pour préparer les configurations ignorées.
Toutes les commandes Compose de recette utilisent `-p stockpilot-phase2c1`,
`--env-file .cache/phase2c1/recipe.env` et `-f ai_lab/configs/phase_2c1/compose.yml`.
Démarrer PostgreSQL de recette, appliquer `phase2c1_recipe.py provision`, puis
vérifier les restrictions avec `verify`. `provision-without-vector` prépare une
fois la copie de contrôle. L’encodeur nécessite l’image locale et les poids E5
déjà qualifiés, montés en lecture seule. Après le démarrage de la recette,
`phase2c1_acceptance.py seed` installe les fixtures de catalogue. Le service
`indexer` du profil `index` peuple l’index sans écrire dans le catalogue.

Les autres commandes de `phase2c1_acceptance.py` sont `schema`, `ocr`,
`reconciliation`, `degraded`, `load`, `cold` et `business-load`.
`phase2c1_backup.py` répète les restaurations sur de nouvelles cibles et
`--inventory` contrôle uniquement la cohérence des objets. Les scénarios
Chromium métier utilisent `scripts/run_e2e.py --phase2c1`. Les scénarios
documentaires utilisent le fichier de configuration privé créé par `seed` et
le Chromium de `.cache/playwright`. Préparer des identités fictives distinctes
pour chaque lot afin de conserver les limites d’authentification de l’application.

## 10. Recommandations indépendantes

| Décision | Verdict | Conditions de changement |
| --- | --- | --- |
| Publication GitHub du lot candidat | **NO-GO avant approbation du lot** | Les portes techniques AUD-01, AUD-02 et AUD-12 sont franchies et les suites ont réussi. Faire approuver les 320 chemins proposés avant publication. |
| Démarrage de la Phase 2D | **NO-GO** | Préenregistrer l’échantillonnage et la politique, désigner les responsables et l’environnement, et obtenir une décision explicite sur le corpus indépendant et le test confirmatoire. |
| Déploiement IA sur la pile principale | **NO-GO** | Atteindre les cibles sémantiques et métier, qualifier l’index et le binaire de retour sur le schéma cible, exercer l’API sur une restauration représentative et obtenir une autorisation séparée. |
| Données commerciales réelles | **NO-GO** | Approbations écrites, périmètre et finalité validés, isolation et accès démontrés, inventaire des copies, coffre et rotation des clés, durées approuvées et preuve de rétention/restauration. |

Ces verdicts constituent des recommandations. Le [dossier Git](PHASE_2C1_GIT_CHECKLIST.md)
donne la liste et les commandes d’ajout sélectif proposées, ainsi que le message
de commit. Aucun ajout à l’index, commit ou push n’a été exécuté. La Phase 2D
reste fermée.
