# StockPilot AI · Rapport de qualification de la phase 2.1

**6 décembre 2026 · Casablanca**

## 1. Résumé exécutif

PyTorch 2.14.1 fonctionne en CPU et en CUDA 12.6 sur la Quadro P2000.
La restauration de PostgreSQL 17 et du volume média a réussi sur deux
copies, Alpine et Debian. pgvector 0.8.7 et pg_trgm 1.6 sont qualifiés dans
ce cadre. Le Top-10 exact a concordé avec la référence pour tous les
essais. Les suites métier passent sur Alpine et Debian. La pile
principale reste sur l’image Alpine et sa révision historique. La
phase 2.1 prépare le démarrage de 2A sur CPU avec un corpus autorisé.

## 2. État Git initial

`main` à `acdb52c`, alignée sur la référence locale `origin/main`.
L’archive `AUDIT_PHASE_2_0.zip` était déjà non suivie. Aucun changement
suivi ni indexé au départ. Aucun commit ou push pendant la qualification.
L’archive préexistante est conservée.

## 3. Configuration matérielle réelle

| Élément | Observation |
| --- | --- |
| Système | Windows 11 Professionnel, build 26300 |
| CPU | Intel Core i7-8850H, 6 cœurs, 12 threads |
| Mémoire | 16 Gio installés, 15,81 Gio visibles et 2,55 Gio libres à l’inventaire |
| GPU | NVIDIA Quadro P2000, Pascal, Compute Capability 6.1, 4 096 Mio signalés par NVIDIA, WDDM |
| Pilote | 573.71. `nvidia-smi` annonce CUDA 12.8 comme capacité du pilote |
| WSL | 2.6.3.0, moteur Linux 6.6.87.2, distribution `docker-desktop` en WSL2 |
| Docker | Desktop 4.97.0.244584, Engine 29.9.2, Compose 5.6.1, linux/amd64, 12 CPU et 7,66 Gio visibles côté moteur |
| Disque | 248,01 Gio libres sur C: avant installation, 242,48 Gio au contrôle suivant. Le disque virtuel Docker disposait d’environ 914 Gio logiques. |
| Python | CPython x64 3.11.9 et 3.14.3 présents. Le backend et le laboratoire utilisent 3.11.9. |

WSL2 et le moteur Docker Linux ont fonctionné. Les premiers appels
sandboxés à WSL, Docker et aux alias Python ont nécessité une exécution
avec accès hôte. Le calcul CUDA a été exécuté depuis Windows.

## 4. Qualification PyTorch CPU et GPU

Le profil CPU renvoie `torch.cuda.is_available() = False`. Le profil
`2.14.1+cu126` renvoie `True`, indique CUDA 12.6 et détecte la Quadro P2000
en 6.1. Le binaire annonce `sm_50 sm_60 sm_61 sm_70 sm_75 sm_80 sm_86 sm_90`.
Le test a exécuté **30 produits matriciels 1 024 × 1 024 suivis de ReLU**
en FP32, après trois chauffes, sur chaque profil. Les sorties satisfont
la tolérance `atol=5e-5`, `rtol=2e-4` vis-à-vis de la référence CPU FP64.
La mesure GPU synchronise avant de lire le résultat et exclut les
transferts. PyTorch a rapporté 8 Mio alloués pour les entrées sur GPU,
24,13 Mio au pic d’allocation et 40 Mio au pic de réservation.

| Exécution | Médiane | p95 | Erreur absolue max. |
| --- | ---: | ---: | ---: |
| Profil CPU, 4 threads | 13,56 ms | 14,95 ms | 5,96 × 10⁻⁸ |
| CPU dans le profil CUDA, 4 threads | 11,22 ms | 14,16 ms | 5,96 × 10⁻⁸ |
| CUDA Quadro P2000 | 1,49 ms | 1,57 ms | 2,09 × 10⁻⁷ |

## 5. Versions et compatibilité

Les roues officielles Windows x64 CPython 3.11 ont été épinglées à
`2.14.1+cpu` (123 978 347 octets) et `2.14.1+cu126`
(2 602 753 280 octets), avec SHA-256 correspondant aux index officiels.
L’annonce de CUDA 12.8 par le pilote ne prouve pas la présence de Pascal
dans une roue. La matrice PyTorch conserve les architectures anciennes
sur CUDA 12.6 en version 2.14. La roue testée contient `sm_61` et a passé
le calcul synchronisé. Les profils sont verrouillés avec les dépendances
transitives Windows. Le profil PostgreSQL du laboratoire ajoute
psycopg 3.3.9. L’application reste sur SQLAlchemy 2.0.58 et Alembic 1.20.1.
[Roues CPU](https://download.pytorch.org/whl/cpu/torch/) ·
[Roues CUDA 12.6](https://download.pytorch.org/whl/cu126/torch/) ·
[Matrice PyTorch](https://github.com/pytorch/pytorch/blob/main/RELEASE.md) ·
[Fin du profil CUDA 12.6 dans PyTorch 2.15](https://dev-discuss.pytorch.org/t/notice-cuda-12-6-wheels-will-no-longer-be-published-from-pytorch-2-15-drops-maxwell-pascal-volta/3432) ·
[Compatibilité du pilote NVIDIA](https://docs.nvidia.com/cuda/archive/12.6.3/pdf/CUDA_Toolkit_Release_Notes.pdf)

## 6. Architecture du laboratoire

`ai_lab/.venv` et `ai_lab/.venv-gpu` isolent les profils. Les verrous,
scripts, benchmarks, fixtures, tests et la révision de qualification sont
versionnables. Les caches, sauvegardes, modèles, poids et jeux privés sont
ignorés. Le contrôle dans `backend/.venv` confirme l’absence de PyTorch.
[Laboratoire IA](../ai_lab/README.md)

## 7. Benchmark vectoriel

Mesure aller-retour sur PostgreSQL local conteneurisé avec 2 CPU et
768 Mio de limite pour le serveur. Vecteurs synthétiques à graine 2101,
Top-10 par distance cosinus, une connexion, parcours séquentiel et tables
temporaires. Huit requêtes par cas, deux chauffes et cinq mesures par
requête donnent 40 observations par cellule. Le filtre conserve 10 %
des candidats. Les 672 comparaisons de listes (chauffes comprises)
concordent avec le calcul indépendant CPU FP64. L’écart absolu maximal
sur les distances est de 3,81 × 10⁻⁸.

| Vecteurs | Dimension | p50 sans filtre | p95 sans filtre | p50 filtré | p95 filtré |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 4 000 | 384 | 2,60 ms | 3,21 ms | 1,68 ms | 2,39 ms |
| 4 000 | 768 | 14,78 ms | 16,80 ms | 2,65 ms | 3,71 ms |
| 4 000 | 1 024 | 18,17 ms | 21,63 ms | 2,84 ms | 3,21 ms |
| 20 000 | 384 | 11,83 ms | 13,74 ms | 9,12 ms | 12,23 ms |
| 20 000 | 768 | 67,42 ms | 74,92 ms | 12,36 ms | 14,49 ms |
| 20 000 | 1 024 | 81,79 ms | 97,10 ms | 14,98 ms | 20,01 ms |

Le budget provisoire de 100 ms à 4 000 références est respecté sur ce
jeu synthétique. Conserver l’exact et mesurer de nouveau avec les
embeddings, les filtres et la concurrence du pilote avant de décider
d’un index approximatif.

## 8. Sauvegarde et restauration

Source `postgres:17-alpine`, PostgreSQL 17.12 sur Alpine 3.24.4,
linux/amd64, digest `sha256:f9cf3e1f0066f0eb0c48707d864f0ac5941e9ff454a072077d97a4d278d07d73`.
Volumes `stockpilot-ai_postgres_data` et `stockpilot-ai_product_images`.
La clé JWT est un montage distinct et ne fait pas partie de la sauvegarde.
Dump logique de 83 346 octets, TAR média de 81 920 octets, manifeste avec
SHA-256 et ACL non héritées limitées à deux entrées (opérateur et SYSTEM).
Le dump et l’inventaire des tables ont partagé un snapshot en lecture seule.
Les deux lectures du média et les deux restaurations concordent.
[Procédure](PHASE_2_1_POSTGRES_RUNBOOK.md)

## 9. Qualification de pgvector et pg_trgm

Image candidate `0.8.7-pg17-bookworm`, linux/amd64, digest
`sha256:b513c48566e4777cd3370451400000c78eda6a08131d68f4c31d4a76f27bd8fd`.
Debian 12, PostgreSQL 17.12 (`17.12-1.pgdg12+1`), glibc 2.36.
Les deux bases utilisent UTF-8, fournisseur libc et `en_US.utf8` pour
`LC_COLLATE` et `LC_CTYPE`. Alpine/musl ne signale pas de version de
collation, Debian signale 2.36 pour la version enregistrée et effective.
Les cinq paires synthétiques ont produit les mêmes trigrammes et
similarités sur les deux copies (français accentué, arabe, Darija
Latin, mixte et SKU). Le tri par défaut diffère sur les accents et
la casse. Par exemple, `CAHIER` précède `cafe` sur Alpine et suit
`cahier` sur Debian. Valider l’ordre du catalogue, sa pagination
et les contraintes d’unicité sur un jeu représentatif avant bascule.
`REINDEX SCHEMA public` a réussi sur Debian.
`amcheck` a vérifié 84 index B-tree et relevé zéro anomalie de table.
Aucun index invalide. Une requête paramétrée via SQLAlchemy a
confirmé l’opérateur de distance cosinus sur la copie Debian.
[Image pgvector](https://hub.docker.com/r/pgvector/pgvector/tags) ·
[pg_trgm](https://www.postgresql.org/docs/17/pgtrgm.html) ·
[Collations PostgreSQL](https://www.postgresql.org/docs/17/collation.html)

## 10. État de la migration PostgreSQL

`backend/alembic.ini` garde la tête `c3dd31a7f104`. La configuration
opt-in ajoute `a21e5173b804`, qui active `vector` sans table IA.
Montée, retour de révision puis réapplication réussis sur la copie
Debian. `pg_trgm` 1.6 était déjà présent sur la source et a été restauré.
Le Compose de bascule se valide statiquement et cible deux volumes
neufs explicitement nommés. La bascule attend l’accord du propriétaire.
[Compose proposé](../ai_lab/configs/postgres-cutover.compose.yml)

## 11. Stratégie de rollback

Avant reprise des écritures, arrêter le projet nouveau et réactiver
l’historique sur ses propres volumes. Après reprise, geler les écritures,
sauvegarder le nouveau projet et réconcilier les opérations depuis la
bascule sur une copie avant tout retour. La révision Alembic permet de
revenir au marqueur précédent en conservant l’extension et ses éventuels
objets. Les index sont reconstruits à la restauration logique.
[Procédure de retour arrière](PHASE_2_1_POSTGRES_RUNBOOK.md#4-retour-arrière)

## 12. Préparation des datasets

Huit exemples fictifs valident les formats de document, commande,
produit et historique. Les quatre splits sont présents et les commandes
couvrent les quatre cas linguistiques. Les manifestes portent les
empreintes, la provenance, les droits et le statut réel ou synthétique.
Le validateur teste notamment les fuites par groupe, texte, fichier
ou date de disponibilité. Le guide décrit collecte, pseudonymisation,
annotations et rejets. La collecte réelle attend des autorisations.
[Guide de collecte](../ai_lab/datasets/README.md)

## 13. Nouvelles décisions architecturales

Monolithe modulaire, PostgreSQL/pgvector exact en priorité, recherche
hybride texte/image/alias, fichiers privés locaux et worker séparé avec
file durable. Propositions multicanaux et multilingues sous validation
humaine. LangGraph et MCP restent candidats. Le journal commercial
prépare de futures analyses de demande, d’anomalies et de chargement.
Le nouvel axe académique, la calibration et l’adaptation des modèles
restent à valider. Flutter et le catalogue B2B restent prévus.
[Architecture](AI_ARCHITECTURE.md) · [ADR](AI_TECHNOLOGY_DECISIONS.md) ·
[Protocoles](AI_EXPERIMENTATION_PLAN.md) · [Roadmap](PROJECT_ROADMAP.md)

## 14. Résultats des tests

| Contrôle | Résultat |
| --- | --- |
| Backend Python, bases fictives sur Alpine et Debian | 136 réussis sur chaque image |
| Frontend, Vitest 5.1.2 | 55 réussis |
| Build frontend, Vite 7.3.8 | TypeScript et build de production réussis |
| Playwright Chromium, bases fictives sur Alpine et Debian | 27 scénarios réussis sur chaque image |
| Tests du laboratoire et validateurs | 9 tests réussis, huit fixtures valides, `pip check` CPU/GPU réussi |
| Compose et Alembic | Configurations vérifiées, deux révisions attendues, upgrade/downgrade opt-in vérifiés sur Debian |

## 15. Intégrité des données

23 tables, 37 clés étrangères validées, compteurs et empreintes des
lignes identiques à la source pour chaque restauration. Les fichiers
référencés sont présents et leurs octets concordent. Le rapprochement
principal et celui des deux copies restaurées ont mesuré zéro écart
sur zéro solde. Les bases E2E fictives ont exercé les opérations de
stock et le rapprochement sur cinq soldes. Le dernier contrôle source
retrouve l’image, les volumes, la révision, les extensions, les
empreintes de tables et le média de départ.
Les deux conteneurs de qualification ont été arrêtés après les essais.
Les volumes de données et de médias sont conservés.

## 16. Sécurité

Sauvegarde et identifiants de recette sur le poste, hors Git, avec
ACL privées pour le dossier de restauration. Les projets de
qualification utilisent des volumes distincts et des ports de
bouclage. Les rôles et comptes fictifs sont propres aux tests,
les comptes E2E ont été désactivés et leurs sessions révoquées.
Les contrôles E2E ont retrouvé les mêmes empreintes de `.env` et
de la clé JWT. Les futures intégrations devront déduire l’identité
de la session serveur, appliquer des droits au cas d’usage,
valider et isoler les fichiers, borner le worker et refuser toute
exécution de SQL généré. Les prochains changements applicatifs
nécessaires sont une frontière de dépôt privé, une file avec bail
et clé d’idempotence, ainsi que des services de lecture typés et une
approbation versionnée avant transaction métier.

L’audit Git de 179 fichiers indexés et 203 chemins du répertoire
de travail n’a produit aucun signalement. Le contrôle complémentaire
des cinq documents Markdown dans l’archive préexistante a donné le
même résultat. `git check-ignore` confirme l’exclusion des secrets,
du dump, du TAR, des deux venv, des modèles et des jeux privés.

## 17. Fichiers créés et modifiés

- `ai_lab/` contient les profils, la documentation du laboratoire,
  les benchmarks, la migration opt-in et les fixtures/tests de dataset.
- `scripts/qualify_postgres.py` orchestre l’exercice de restauration.
  `backend/alembic_phase21.ini` rend la révision d’extension explicite.
- `.gitignore` et `.gitattributes` protègent les artefacts locaux et
  stabilisent les empreintes des fixtures UTF-8.
- Les quatre documents IA et roadmap sont actualisés avec historique.
  Le [runbook PostgreSQL](PHASE_2_1_POSTGRES_RUNBOOK.md) accompagne ce rapport.

## 18. Problèmes rencontrés et solutions

Les permissions de la session sandbox bloquaient le moteur Docker,
WSL, des alias Python et la résolution du fichier Vite par esbuild.
Les contrôles ont été relancés avec accès hôte. La ligne du CLI de
rapprochement est un résultat textuel, enregistré avec un contrôle de
son code de retour. PyTorch signale l’absence de NumPy sur les profils
minimaux et réalise le calcul. Starlette émet un avertissement
`TestClient/httpx`, sans échec des suites.

Les tris utilisés par le catalogue peuvent se comporter différemment
avec glibc. La restauration logique et la réindexation construisent
des index cohérents avec Debian. La décision sur l’ordre attendu
appartient à la recette du propriétaire.

## 19. Limites et décisions restant à valider

La restauration couvre une petite base de développement, avec un
produit, une image et aucun solde historique. Les performances
vectorielles couvrent des données aléatoires et une seule connexion.
Les mesures CUDA couvrent un noyau FP32 de taille fixée, le budget
réel des futurs modèles reste à établir. Le corpus réel, la stratégie
de rétention, la recette de bascule avec les rôles réels et l’axe
académique attendent validation. L’originalité et l’efficacité du
traitement multimodal restent des hypothèses.

## 20. Commandes reproductibles

```powershell
py -3.11 scripts/qualify_postgres.py backup
py -3.11 scripts/qualify_postgres.py check-source 'data/backups/phase21-REMPLACER'
& ai_lab/.venv/Scripts/python.exe ai_lab/scripts/qualify_torch.py --profile cpu
& ai_lab/.venv-gpu/Scripts/python.exe ai_lab/scripts/qualify_torch.py --profile gpu
& ai_lab/.venv/Scripts/python.exe -m unittest discover -s ai_lab/tests -v
& ai_lab/.venv/Scripts/python.exe ai_lab/scripts/validate_dataset.py ai_lab/datasets/synthetic/manifest.json
docker compose config --quiet
npm.cmd --prefix frontend test
npm.cmd --prefix frontend run build
& backend/.venv/Scripts/python.exe scripts/audit_git_secrets.py
```

Le [runbook](PHASE_2_1_POSTGRES_RUNBOOK.md) détaille la restauration et
les mesures SQL. Les sorties brutes locales sont dans `.cache/phase21/`.
Pour le backend, créer une base `*_test` sur un clone et définir
`TEST_DATABASE_URL` avant `scripts/run_backend_tests.py -q`.
Pour Chromium, utiliser le même clone comme `DATABASE_URL` de
`scripts/run_e2e.py`, qui crée sa propre base fictive. La [recette
1B/1C](DEVELOPMENT.md) documente les prérequis de cette suite.

## 21. Recommandation de passage à 2A

Autoriser 2A après validation du périmètre de collecte et du responsable
de revue. Commencer par la saisie de référence, les règles de SKU et de
conditionnement et un pilote documentaire CPU. Conserver l’exact pour
la première campagne de recherche. Décider séparément de la mise en
service de pgvector après répétition opérationnelle autorisée.
