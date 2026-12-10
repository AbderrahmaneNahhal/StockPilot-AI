# Phase 2B · Recherche hybride et multimodale

**8 décembre 2026 · StockPilot AI · Recette isolée**

Sur 43 lignes identifiables du nouveau test gelé, le lexical place le bon
produit en tête 18 fois, E5 hybride 27 fois et BGE-M3 hybride 34 fois. Le
triplet produit, quantité et conditionnement reste exact sur 14 lignes dans
les trois modes. E5 CPU est retenu pour la recette. BGE-M3 reste le meilleur
comparateur de classement du lot. La recherche visuelle a été qualifiée sur
des rendus synthétiques, avec sélection humaine et sans identification certaine.
[Résultats JSON](phase_2b_results/comparaison.json) · [Agrégats CSV](phase_2b_results/comparaison.csv)

## 1. Baseline de référence

Le lexical 2A.3 réunit SKU, codes-barres, références fournisseur, alias
validés, désignations, pg_trgm et termes commerciaux. La régression conserve
21/21 au Top-1 sur les annotations de 2A.3. Sur les 40 entrées de son OCR réel,
dont 21 identifiables, les deux hybrides conservent le Top-1 à 19/21 et le
triplet à 11/21. Le moteur documentaire de recette et la décision sur les VLM
restent ceux des phases précédentes. [Rapport 2A.3](PHASE_2A_3_REPORT.md) · [Rapport 2A.2](PHASE_2A_2_REPORT.md)

## 2. Architecture implémentée

```mermaid
flowchart LR
    Q[Recherche ou ligne documentaire] --> Auth[FastAPI · autorisation]
    Auth --> L[Identifiants et recherche lexicale]
    Auth --> E[E5 CPU · service local privé]
    E --> V[pgvector · recherche exacte versionnée]
    L --> R[Contrôles métier et fusion RRF]
    V --> R
    R --> U[React · candidats et revue humaine]
    Job[Synchronisation par lots] --> V
```

L’encodeur privé reçoit une désignation par requête applicative et traite
jusqu’à huit entrées par appel. La séparation conserve PyTorch hors du
backend. Une saturation, un timeout, un encodeur absent ou un index vide
active le résultat lexical. Le catalogue global ne transmet aucun contexte
fournisseur. En revue documentaire, la portée provient du document autorisé
et du fournisseur actif résolu par le backend.
[Service de recherche](../backend/app/modules/catalog/intelligent_search.py) · [Configuration de recette](../ai_lab/configs/phase_2b/compose.yml)

## 3. Modèles, versions et licences

| Modèle | Licence | Dimension | Téléchargement vérifié | Entrée et représentation |
| --- | --- | ---: | ---: | --- |
| multilingual-e5-small | MIT | 384 | 487 725 595 octets | `query:` et `passage:`, moyenne masquée et normalisation L2 |
| BGE-M3 | MIT | 1 024 | 2 288 246 033 octets | Dense, vecteur CLS normalisé L2, sans préfixe de recherche ajouté |
| SigLIP 2 Base 224 | Apache-2.0 | 768 | 1 535 212 390 octets | Texte minuscule, padding fixe à 64 jetons, image RGB et prétraitement officiel, L2 |
| BGE-reranker-v2-m3 | Apache-2.0 | — | 2 288 173 057 octets prévus | Logits par paire requête–passage, sur cinq candidats au plus |

Le verrou donne les révisions et empreintes officielles. BGE-M3 est chargé
avec `weights_only=True` depuis le fichier PyTorch officiel. E5 et SigLIP
utilisent Safetensors. Les charges textuelles sont bornées à 192 jetons pour
E5 et BGE-M3. La comparaison de BGE-M3 concerne son vecteur dense.
[E5](https://huggingface.co/intfloat/multilingual-e5-small) · [BGE-M3](https://huggingface.co/BAAI/bge-m3) · [SigLIP 2](https://huggingface.co/google/siglip2-base-patch16-224) · [Reranker](https://huggingface.co/BAAI/bge-reranker-v2-m3) · [Verrou](../ai_lab/configs/phase_2b/models.json)

## 4. Qualification CPU et GPU

Windows, i7-8850H, RAM de 16 Gio et Quadro P2000 de 4 Gio, pilote 573.71,
Pascal SM 6.1. Les campagnes locales emploient PyTorch 2.14.1, CUDA 12.6,
Transformers 4.57.6 et FP32, un encodeur à la fois. Les bibliothèques Python
ont été installées dans un répertoire expérimental indépendant des venv déjà
qualifiés. La recette installe son propre PyTorch 2.8.0 CPU dans Docker.

| Modèle | Charge CPU / CUDA | Texte unitaire CPU / CUDA | Débit batch 8 CPU / CUDA | Pic RSS CPU | Pic réservé CUDA |
| --- | ---: | ---: | ---: | ---: | ---: |
| E5 | 1,68 / 2,48 s | 21,87 / 13,27 ms | 187,1 / 574,8 entrées/s | 647 Mio | 484 Mio |
| BGE-M3 | 1,73 / 4,45 s | 171,95 / 30,73 ms | 17,7 / 126,2 entrées/s | 1 726 Mio | 2 190 Mio |
| SigLIP 2 | 2,26 / 2,74 s | 95,80 / 17,04 ms | 12,0 / 110,5 entrées/s | 1 079 Mio | 1 558 Mio |

Sur l’image de développement, SigLIP encode une vue en 340,58 ms CPU et
42,16 ms CUDA en médiane. Les mesures de VRAM reportent la mémoire réservée
par PyTorch. Le modèle de reranking est resté hors campagne. Les deux profils
hybrides ont déjà retrouvé 8/8 produits identifiables au premier rang en
développement, ce qui laisse zéro cas à gagner entre les rangs 1 et 3, face
au minimum prévu de deux cas. [Mesures et seuils](phase_2b_results/comparaison.json) · [Protocole machine](../ai_lab/configs/phase_2b/protocol.json)

## 5. Représentation des produits

Le benchmark compare la désignation, une représentation enrichie avec les
champs réels, des vecteurs d’alias séparés et une représentation combinée.
La version enrichie utilise SKU, catégorie, marque, description, attributs
renseignés et conditionnements actifs. La version combinée peut ajouter les
alias globaux validés sans ambiguïté de propriétaire. Les alias fournisseur
gardent leur vecteur et leur portée. Les images constituent des sources
indépendantes et leur empreinte couvre les octets de référence.
[Construction des représentations](../backend/app/modules/catalog/vector_sources.py)

## 6. Stockage vectoriel et synchronisation

`product_embeddings` porte l’UUID produit, la source et son éventuel
fournisseur, la modalité, la révision du modèle, la dimension, le
prétraitement, le SHA-256 du contenu, la date de calcul et l’état. Le filtre
d’espace est appliqué avant la distance cosinus `<=>`. Les données en état
`STALE` sont exclues. Le SQL vérifie également la dimension, la présence
d’un vecteur valide, le produit actif et la visibilité des alias.

Une modification du catalogue ou de l’alias rend les vecteurs concernés
obsolètes. Le fichier image de la fiche est lié à sa clé et son contenu.
L’indexeur relit sous verrou l’état de la source avant publication, publie
par lots et réutilise l’empreinte en cas de relance. Une collision d’alias
global invalide les combinaisons des produits concernés. La synchronisation
de recette s’exécute via un script par lots. Le stockage est exact, avec un
index de métadonnées et sans index ANN.
[Stockage et recherche](../backend/app/modules/catalog/vector_search.py) · [Migrations](../backend/alembic/versions/d2b000000001_catalog_embeddings.py) · [Invalidation des alias](../backend/alembic/versions/d2b000000002_alias_group_invalidation.py)

## 7. Protocole expérimental

Le corpus contient 24 produits fictifs, six alias de catalogue indépendants et
81 entrées, avec 12 entrées de développement, 6 de validation réservée, 6 de
calibration future et 57 de test. Le test comporte 43 produits identifiables,
5 inconnus, 5 ambiguïtés et 4 contradictions. Il sépare 6 produits déjà vus
en développement, 4 nouveaux produits de familles vues et 33 lignes de
familles absentes du développement, mais indexées pour la recherche. Les
textes normalisés des splits et les alias du test ont été contrôlés pour
éviter les recouvrements. Le manifeste SHA-256 est
`d900345f4590a7893041ed0d8a558128c84a0649985a2bbcf866d7ed54a6318f`.

La fusion RRF utilise `k=60` et huit résultats par source. Une référence
exacte conserve la priorité. Les candidats présentant des contradictions
restent visibles avec des alertes. Le classement peut aider une revue
marquée `UNKNOWN`, `AMBIGUOUS` ou `CONTRADICTORY`. La proposition métier
et son conditionnement demeurent ceux du contrôle lexical. Les scores
individuels et les rangs sont publiés séparément.

Le filtre d’intégration gelé exige +5 points de Top-1, stabilité du triplet
et des détections, aucun nouveau faux rapprochement, contrôle par langue et
p95 ≤300 ms. Les budgets sont de 2 048 Mio RSS CPU et 3 584 Mio réservés CUDA.
Les intervalles de Wilson quantifient l’incertitude d’échantillonnage. Ils
ne constituent pas une garantie de contrôle du risque.
[Manifeste](../ai_lab/datasets/synthetic/catalog-retrieval-v1/manifest.json) · [Filtre d’intégration](../ai_lab/configs/phase_2b/protocol.json)

## 8. Résultats par langue et modalité

| Langue | Identifiables | Top-1 lexical | Top-1 E5 hybride | Top-1 BGE-M3 hybride |
| --- | ---: | ---: | ---: | ---: |
| Français | 12 | 41,67 % | 66,67 % | 66,67 % |
| Arabe | 11 | 18,18 % | 54,55 % | 81,82 % |
| Darija latine | 10 | 20,00 % | 40,00 % | 80,00 % |
| Mixte | 10 | 90,00 % | 90,00 % | 90,00 % |

Les deux hybrides atteignent 2/3 au Top-1 sur cinq messages fictifs de test.
BGE-M3 retrouve le troisième bon produit au rang 3. Le triplet est exact
sur une ligne identifiable sur trois dans les trois modes. La faute OCR
simulée est réussie dans les trois modes. Les résultats sur OCR réel sont
issus de la régression 2A.3 et figurent au §1.

| SigLIP 2 CUDA | Requêtes | Top-1 | Recall@3 | Recall@5 |
| --- | ---: | ---: | ---: | ---: |
| Image vers image | 28 | 82,14 % | 100,00 % | 100,00 % |
| Image vers texte | 28 | 28,57 % | 50,00 % | 60,71 % |
| Texte vers image | 39 | 56,41 % | 76,92 % | 89,74 % |
| Lexical et image | 26 | 88,46 % | 96,15 % | 96,15 % |
| Fusion lexicale, textuelle et visuelle | 26 | 88,46 % | 96,15 % | 96,15 % |

Les 24 références et leurs vues de requête distinctes sont des rendus
synthétiques. Les requêtes varient en rotation, distance, fond et luminosité.
Les cinq erreurs Top-1 image vers image motivent une revue commerciale avant
toute intégration. [Registre visuel](../ai_lab/datasets/synthetic/catalog-retrieval-v1/visual.json)

## 9. Comparaison des approches

| Configuration | Top-1 | Recall@3 | Recall@5 | MRR | Triplet | p95 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Lexical | 41,86 % | 44,19 % | 44,19 % | 0,4302 | 32,56 % | 18,28 ms |
| E5 désignation seule CUDA | 83,72 % | 90,70 % | 90,70 % | 0,8721 | 32,56 % | 43,23 ms |
| E5 enrichi CUDA | 88,37 % | 93,02 % | 93,02 % | 0,9070 | 32,56 % | 42,79 ms |
| E5 hybride CPU | 62,79 % | 74,42 % | 93,02 % | 0,7171 | 32,56 % | 52,69 ms |
| BGE-M3 enrichi CUDA | 90,70 % | 95,35 % | 97,67 % | 0,9360 | 32,56 % | 65,42 ms |
| BGE-M3 hybride CUDA | 79,07 % | 95,35 % | 97,67 % | 0,8702 | 32,56 % | 64,26 ms |

Sur les 33 lignes de familles absentes du développement, les Top-1 sont
10/33 en lexical, 18/33 en E5 hybride et 25/33 en BGE-M3 hybride. Sur le
test apparié, E5 hybride gagne 9 cas et BGE-M3 hybride 16, sans perte d’un
Top-1 lexical. E5 enrichi atteint un Top-1 supérieur à l’hybride. L’hybride
évalué utilise la stratégie avec alias distincts retenue sur développement
et divulgue les sources lexicales utiles à la revue. Les ablations montrent
que les alias séparés peuvent repousser le bon produit dans E5. La préférence
de recette pour E5 privilégie le profil CPU effectivement évalué et sa moindre
empreinte. [Ablations et résultats](phase_2b_results/comparaison.csv)

Sur 43 lignes, les intervalles de Wilson à 95 % du Top-1 sont de
28,38–56,67 % pour le lexical, 47,86–75,62 % pour E5 hybride et
64,79–88,58 % pour BGE-M3 hybride.

## 10. Analyse des erreurs

- Une traduction ou paraphrase peut retrouver le bon objet mais confondre le
  format, la couleur ou le conditionnement. Un terme générique comme `قلم`
  peut aussi orienter le contrôle lexical vers la famille des stylos alors
  que la phrase décrit une gomme qui efface le crayon.
- Les alias séparés peuvent être très proches d’une requête hors contexte.
  Plusieurs représentations d’un même produit sont ramenées à la meilleure
  entrée de sa source avant fusion. Un alias fournisseur d’un autre contexte
  reste invisible.
- La majorité des lignes difficiles en Darija de translittération libre
  reste mieux couverte par BGE-M3. Les requêtes en scripts mixtes bénéficient
  déjà du lexique dans ce corpus. Les mesures sont peu précises par strate.
- Les écarts d’OCR de la phase 2A.3 sont encore visibles. L’embedding n’infère
  ni quantité ni facteur de conversion. Le classement amélioré laisse le
  triplet au niveau de la baseline et ne vaut pas validation d’une ligne.

## 11. Produits inconnus, ambigus et contradictoires

Pour les trois modes texte principaux, les cinq inconnus, les cinq
ambiguïtés et les quatre contradictions sont détectés. Chaque mode hérite
d’une proposition erronée du lexical parmi 15 propositions, soit 6,67 %.
Sur la ligne `test-005` (« Adhésif sec scolaire en stick 21 g »), cette
proposition est un ruban adhésif transparent. Les propositions portent
le même produit dans les trois profils. Les
comparaisons visuelles seules présentent des candidats à examiner. Dans la
fusion textuelle et visuelle, les calculs de proposition et de triplet
reprennent le contrôle textuel avec les mêmes limites.

## 12. Passage à l’échelle PostgreSQL

Les mesures utilisent des vecteurs gaussiens synthétiques, un Top-10 exact
et un filtre famille qui conserve environ 10 % du jeu. Les workers lisent
la même table isolée. Le p95 concerne l’exécution de requêtes PostgreSQL
paramétrées et exclut l’encodage. Le Top-10 de contrôle correspond au cosinus
FP64. Les dimensions 384, 768 et 1 024 ont été testées.

| Produits, 384 dimensions | p95 seul | p95 à 4 | p95 seul filtré | p95 à 4 filtré | Taille relation |
| --- | ---: | ---: | ---: | ---: | ---: |
| 100 | 2,03 ms | 3,61 ms | 2,14 ms | 2,85 ms | 0,27 Mio |
| 1 000 | 2,48 ms | 3,59 ms | 2,21 ms | 3,15 ms | 2,02 Mio |
| 4 000 | 3,46 ms | 5,51 ms | 2,71 ms | 4,25 ms | 6,52 Mio |
| 10 000 | 6,05 ms | 9,21 ms | 6,30 ms | 5,31 ms | 16,02 Mio |
| 20 000 | 13,78 ms | 15,07 ms | 5,83 ms | 10,20 ms | 31,52 Mio |

À 20 000 produits et quatre clients, les p95 sans filtre sont de 98,15 ms
en 768 dimensions et 106,17 ms en 1 024. La table de 1 024 dimensions pèse
106,48 Mio avec son stockage auxiliaire. L’API métier principale a répondu
200 aux 15 sondes pendant ce calcul. Ces résultats soutiennent le scan exact
pour la recette. [Résultats de passage à l’échelle](phase_2b_results/passage_echelle.csv)

## 13. Consommation et génération

Pour 24 produits et 78 sources textuelles, l’encodage E5 a pris 2,14 s CPU
et 0,57 s CUDA. Le contenu vectoriel représente 120 432 octets, hors lignes
et index de métadonnées. Après modification d’un produit, deux sources ont
été réencodées en 54,31 ms CPU, pour 81,37 ms de synchronisation. Une relance
à contenu identique recalcule zéro vecteur. Dans les mêmes conditions
synthétiques, BGE-M3 CUDA a encodé 78 sources en 2,77 s. La campagne E5 CPU
a atteint 722 Mio de RSS, E5 CUDA a réservé 510 Mio et BGE-M3 CUDA 2 248 Mio.

## 14. Intégration applicative

**GO pour E5 CPU en recette isolée.** L’écran Produits affiche les candidats
et leurs explications. La revue documentaire utilise la même recherche, garde
les alertes et demande une confirmation humaine sous révision. La recherche
exacte par code demeure disponible. Les fusions visuelles restent des
expériences techniques. Le prototype de message copié reste un brouillon de
laboratoire après les mesures du §8, faute de couverture suffisante du triplet.
[Catalogue de recette](phase_2b_captures/2b-catalogue-multilingue.png) · [Revue avec preuves](phase_2b_captures/2b-revue-documentaire.png)

L’index de recette a traité 36 produits et publié 121 représentations.
L’API authentifiée sur Docker a mesuré 49,83 ms en médiane et 68,55 ms au
p95 sur 20 requêtes après deux préchauffages. L’encodeur consommait 534 Mio
au repos sous un plafond de 2 Gio. Après arrêt de l’encodeur, les trois
appels de contrôle ont utilisé le lexical, l’API est restée disponible et
le SKU exact a été reconnu. Le service a ensuite redémarré et les six
parcours de recette ont réussi. [Mesures d’API en recette](phase_2b_results/recette.json)

## 15. Tests et sécurité

Les tests couvrent les espaces vectoriels incompatibles, la dimension, la
portée fournisseur, les modifications produit, les images obsolètes, la
reprise, la fusion, les contradictions, l’absence du modèle, les timeouts,
le repli lexical, la permission et la conservation du stock. Les données
d’inférence sont locales. Les migrations ont été réservées aux bases de
test. Les poids, caches et sorties brutes sont ignorés par Git.

L’arrêt du conteneur a révélé un délai DNS supérieur au timeout de socket.
Le backend borne maintenant l’appel complet à 350 ms par une échéance
indépendante et limite l’encodeur à un appel en vol côté client. Une requête
concurrente pendant un blocage reçoit immédiatement le repli lexical.

| Suite | Résultat |
| --- | --- |
| Backend PostgreSQL | 164 tests réussis |
| Frontend | 60 tests réussis, TypeScript et build validés |
| Laboratoire | 40 tests réussis |
| Chromium métier | 27 scénarios réussis à la relance après un délai au scénario de transfert |
| Chromium documentaire et catalogue | 6 scénarios réussis sur la version finale |

La base principale est à la révision `a21e5173b804`, sans table de vecteurs
2B. Les migrations `d2b000000001` et `d2b000000002` sont présentes dans les
bases de test. Les contrôles de recette sur les images métier, la configuration
et les sessions éphémères ont réussi.

## 16. Limites scientifiques

Les 57 lignes de texte ne représentent aucun trafic commercial. Les vues
visuelles partagent des géométries d’objets générées et quelques repères
imprimés. Les variations de surface, d’emballage réel, de marques et de
capture smartphone restent à valider avec des images autorisées. Les
scores de distance et de fusion ne sont pas des probabilités métier.
Sur le catalogue de recette élargi à 36 produits, une paraphrase arabe de
« chemise à élastiques A4 » a aussi quitté les huit candidats E5. Ce cas
illustre l’effet du catalogue et de ses alias sur le classement.

## 17. Préparation des données pour un futur fine-tuning

Conserver des paires requête–UUID et les cas ambigus ou refusés, avec
preuve, langue, famille, source, fournisseur et version de catalogue.
Geler les familles fournisseurs et produits entre développement et test.
Collecter des négatifs proches qui diffèrent sur attributs commerciaux ou
conditionnement, ainsi que des corrections humaines arbitrées. Les données
de calibration restent réservées. Aucun entraînement ni calibration du
risque n’a été exécuté.

## 18. Recommandation pour la phase 2C

**GO pour préparer les expériences de la phase 2C.** Conserver le lexical
et E5 hybride comme comparateurs reproductibles. BGE-M3 est le comparateur
de rappel sur familles inédites. Les premiers travaux 2C peuvent partir
des négatifs proches et des erreurs d’extraction identifiées, sous accord
sur les données. L’élargissement de la recette à la photo et au brouillon
commercial nécessite un lot autorisé et une évaluation dédiée.

## Reproduction locale

Depuis PowerShell à la racine, réutiliser PostgreSQL de la recette 2A.3 et
les deux environnements PyTorch qualifiés. La suite backend applique les
migrations à la seule base sœur de test. Les poids sont téléchargés dans
l’ordre présenté et vérifiés avant mesure.

```powershell
$Py = '.\backend\.venv\Scripts\python.exe'
$Cpu = '.\ai_lab\.venv\Scripts\python.exe'
$Gpu = '.\ai_lab\.venv-gpu\Scripts\python.exe'
$env:TEST_DATABASE_URL = 'postgresql+psycopg://documents_demo:documents_local_fixture_only@127.0.0.1:55481/stockpilot_documents_regression_test'
& $Py scripts/run_backend_tests.py -q tests/test_catalog_vectors.py
& $Py ai_lab/scripts/fetch_retrieval_models.py e5 bge siglip
& $Cpu -m pip install --target ai_lab/.cache/phase2b/site -r ai_lab/configs/phase_2b/requirements.txt
$env:PYTHONPATH = (Resolve-Path ai_lab/.cache/phase2b/site).Path + ';' + (Resolve-Path backend/.venv/Lib/site-packages).Path
$env:PYTHONUTF8 = '1'
& $Py ai_lab/scripts/generate_retrieval_corpus.py
$Out = 'ai_lab/results/phase_2b'
foreach ($Model in @('e5','bge','siglip')) {
  $Image = if ($Model -eq 'siglip') { @('--image','ai_lab/datasets/synthetic/catalog-retrieval-v1/images/n96g-1.jpg') } else { @() }
  & $Cpu ai_lab/scripts/retrieval_encoders.py $Model cpu "$Out/$Model-cpu-smoke.json" @Image
  & $Gpu ai_lab/scripts/retrieval_encoders.py $Model cuda "$Out/$Model-cuda-smoke.json" @Image
}
& $Py ai_lab/scripts/benchmark_retrieval.py lexical --split train --output "$Out/lexical-train.json"
& $Py ai_lab/scripts/benchmark_retrieval.py lexical --split test --with-regression --output "$Out/lexical-test.json"
foreach ($Model in @('e5','bge','siglip')) {
  & $Gpu ai_lab/scripts/benchmark_retrieval.py $Model --split train --output "$Out/$Model-train.json"
  & $Gpu ai_lab/scripts/benchmark_retrieval.py $Model --split test --with-regression --output "$Out/$Model-test.json"
}
& $Cpu ai_lab/scripts/benchmark_retrieval.py e5 --device cpu --split test --with-regression --output "$Out/e5-test-cpu.json"
& $Cpu ai_lab/scripts/benchmark_retrieval_scale.py --output "$Out/scale.json"
& $Py ai_lab/scripts/export_retrieval.py --output docs/phase_2b_results
```

Pour la recette, créer la clé fictive locale, vérifier le nom de la base
avant migration et démarrer le projet isolé. Relancer la synchronisation
sans `--seed-demo` après des modifications de produits. L’écran de recette
s’ouvre sur `http://127.0.0.1:55181/#products`.

```powershell
$env:DOCUMENT_MATCHING_ENABLED = 'true'
$Recipe = @('--project-name','stockpilot-documents-demo','--env-file','ai_lab/configs/documents-demo.env',
  '-f','docker-compose.yml','-f','ai_lab/configs/documents-demo.compose.yml','-f','ai_lab/configs/phase_2b/compose.yml','--profile','documents')
& $Py scripts/prepare_document_demo.py
docker compose @Recipe up -d --wait postgres
docker compose @Recipe build backend frontend document-worker catalog-encoder
docker compose @Recipe run --rm --no-deps backend python -c "import subprocess; from sqlalchemy import create_engine,text; from app.core.config import get_settings; e=create_engine(get_settings().database_url.get_secret_value(),hide_parameters=True); c=e.connect(); assert c.scalar(text('select current_database()'))=='stockpilot_e2e_documents_demo_test'; c.close(); subprocess.run(['alembic','upgrade','head'],check=True)"
& $Cpu ai_lab/scripts/sync_retrieval_index.py --seed-demo --output "$Out/recipe-index.json"
docker compose @Recipe up --no-build -d --wait backend frontend document-worker catalog-encoder
& $Py scripts/prepare_document_demo.py --test-run --catalog-matching --catalog-retrieval --capture-dir .cache/phase2b/chromium-captures
& $Py -m pytest -q ai_lab/tests
$env:STOCKPILOT_E2E_CONFIG = (Resolve-Path .cache/documents-demo/playwright.run.json).Path
$env:PLAYWRIGHT_BROWSERS_PATH = (Resolve-Path .cache/playwright).Path
Push-Location frontend
npm.cmd exec -- playwright test --config=playwright.config.mjs
Pop-Location
```
