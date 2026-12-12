# StockPilot AI · Rapport du pilote Phase 2D

**10 décembre 2026. GO pour conserver la régression logistique avec contraintes au laboratoire comme référence expérimentale. NO-GO pour l’intégration en recette.** Au seuil gelé de 0,67, la politique couvre 39/176 commandes (22,2 %) et commet 3 erreurs critiques parmi les 39 acceptations (7,7 %). Elle n’accepte aucune des 60 commandes annotées comme non résolubles. Les trois erreurs acceptées portent sur le SKU.

| Niveau de décision | Verdict |
| --- | --- |
| Qualification technique | Pipeline et métriques exécutés en environnement éphémère avec le véritable backend de recherche, PostgreSQL et E5 CPU. Le contrôle du rôle d’inférence et des stocks a réussi |
| Résultat scientifique pilote | Calibration logistique informative sur ce corpus. Couverture et risque observés hors des critères d’intégration |
| Validation confirmatoire | À réaliser sur un échantillon représentatif et autorisé, après amélioration de la couverture et du risque |
| Autorisation de déploiement | Hors périmètre. Le prototype reste au laboratoire |

## Corpus et gel

| Partition | Groupes et commandes | Lignes | Multilignes | Non résolubles | Commandes par langue |
| --- | ---: | ---: | ---: | ---: | ---: |
| Développement | 112 | 128 | 16 | 44 | 28 |
| Calibration | 144 | 164 | 20 | 52 | 36 |
| Test final | 176 | 200 | 24 | 60 | 44 |
| **Total** | **432** | **492** | **60** | **156** | **108** |

Les messages fictifs couvrent français, arabe, Darija marocaine latine et langage mixte. Les groupes, sources et familles de formulation ont des partitions distinctes. Le corpus utilise un catalogue partagé de 64 SKU et 192 alias fictifs. Les libellés du test historique ont été exclus de la calibration. Les contrôles portent sur les empreintes, les groupes, les doublons normalisés, les quasi-doublons textuels entre partitions et les offsets. Les groupes restent conditionnés par un catalogue, un auteur de scénarios et un générateur communs. Les labels sont produits par le générateur, sans double annotation indépendante.

Le lanceur a monté uniquement développement et calibration pour l’ajustement et le choix du seuil. Le sceau a été produit à 22:22:11 UTC. L’ouverture du test a suivi à 22:22:34 UTC. Le vérificateur a comparé les empreintes de la politique, des partitions, du protocole et du code décisionnel avant de lire le fichier de test. Le test et la politique ont été conservés après évaluation. [Corpus, provenance et annotations](../ai_lab/datasets/synthetic/selective-orders-v1/README.md) · [Sceau de campagne](phase_2d_results/seal.json) · [Protocole](PHASE_2D_EXPERIMENT_PROTOCOL.md)

## Pipeline de référence

Le mode brut réutilise l’extracteur de messages collés, le rapprochement PostgreSQL, la recherche E5/pgvector et la fusion RRF. Le mode présegmenté reçoit uniquement les fragments textuels annotés. L’extraction de quantité et de conditionnement reste requise dans les deux modes. L’évaluation OCR est hors périmètre. L’alignement par recouvrement des preuves et la comparaison aux triplets sont réalisés après l’inférence.

| Baseline forcée | SKU exact | Quantité exacte | Conditionnement commercial exact | Triplet sur lignes résolubles | Commande correcte sur résolubles | Commande correcte sur toutes |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Texte brut, hybride E5 | 141/176 (80,1 %) | 169/184 (91,8 %) | 152/184 (82,6 %) | 114/140 (81,4 %) | 91/116 (78,4 %) | 91/176 (51,7 %) |
| Présegmenté, hybride E5 | 149/176 (84,7 %) | 169/184 (91,8 %) | 153/184 (83,2 %) | 121/140 (86,4 %) | 97/116 (83,6 %) | 97/176 (55,1 %) |
| Texte brut, lexical | 110/176 (62,5 %) | 169/184 (91,8 %) | 121/184 (65,8 %) | 87/140 (62,1 %) | 70/116 (60,3 %) | 70/176 (39,8 %) |
| Présegmenté, lexical | 131/176 (74,4 %) | 169/184 (91,8 %) | 131/184 (71,2 %) | 104/140 (74,3 %) | 86/116 (74,1 %) | 86/176 (48,9 %) |

Les dénominateurs par champ comptent les lignes où ce champ est annotable. Le conditionnement commercial exige une correspondance du candidat au conditionnement demandé. Un conditionnement explicitement incompatible est compté comme un échec commercial. Le mode forcé tente une proposition pour chaque commande. Une absence de candidat ou une erreur d’extraction compte comme échec. La proposition existante du moteur, avec SKU sélectionné et champs complets, couvre 58/176 commandes (33,0 %) avec 10/58 erreurs critiques (17,2 %) et accepte 4/60 non résolubles (6,7 %). [Mesures de la baseline](phase_2d_results/baseline.json)

## Calibration et prédiction sélective

Les essais évaluent un score heuristique, une régression logistique régularisée et une isotone. Chaque méthode est comparée avec et sans contraintes. L’acceptation est simulée pour une proposition soumise à validation humaine. Le moteur fournit des motifs et des questions ciblées et conserve les preuves brutes.

| Méthode sur texte brut | Seuil gelé | Couverture test | Erreurs critiques parmi les acceptations | Non résolubles acceptées | Brier | ECE |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Hybride forcé | — | 176/176 (100 %) | 85/176 (48,3 %) | 60/60 (100 %) | — | — |
| Lexical forcé | — | 176/176 (100 %) | 106/176 (60,2 %) | 60/60 (100 %) | — | — |
| Proposition existante | — | 58/176 (33,0 %) | 10/58 (17,2 %) | 4/60 (6,7 %) | — | — |
| Heuristique | 0,74 | 48/176 (27,3 %) | 5/48 (10,4 %) | 0/60 (0 %) | 0,1729 | 0,1080 |
| Heuristique + contraintes | 0,74 | 48/176 (27,3 %) | 5/48 (10,4 %) | 0/60 (0 %) | 0,1729 | 0,1080 |
| Logistique | 0,67 | 41/176 (23,3 %) | 3/41 (7,3 %) | 0/60 (0 %) | 0,1410 | 0,0974 |
| **Logistique + contraintes** | **0,67** | **39/176 (22,2 %)** | **3/39 (7,7 %)** | **0/60 (0 %)** | **0,1410** | **0,0974** |
| Isotone | 0,52 | 48/176 (27,3 %) | 5/48 (10,4 %) | 0/60 (0 %) | 0,1666 | 0,1494 |
| Isotone + contraintes | 0,52 | 48/176 (27,3 %) | 5/48 (10,4 %) | 0/60 (0 %) | 0,1666 | 0,1494 |

Sur calibration, la politique logistique avec contraintes accepte 34/144 (23,6 %), avec 0/34 erreur et 0/52 non résoluble acceptée. Les variantes heuristique et isotone avec contraintes acceptent chacune 32/144 (22,2 %) et commettent 0/32 erreur sur cette partition. Le choix est fixé à ce stade. Le test donne 68/176 CLARIFY (38,6 %) et 69/176 ABSTAIN (39,2 %), soit 137/176 non-acceptations (77,8 %).

La logistique améliore le Brier de 0,0319 et l’ECE de 0,0106 par rapport à l’heuristique. À couverture complète, l’AURC vaut 0,2115 pour la logistique, 0,2272 pour l’heuristique et 0,2512 pour l’isotone. L’aire de 0,0149 de la logistique avec contraintes couvre seulement les 54/176 commandes éligibles après veto (30,7 %). La comparaison directe avec une aire complète serait trompeuse. Au seuil de 0,67, les contraintes retirent deux propositions correctes supplémentaires et n’interceptent aucune des trois erreurs restantes. [Comparaison et seuils](phase_2d_results/comparaison.csv) · [Courbes risque-couverture](phase_2d_results/risque-couverture.png) · [Diagrammes de fiabilité](phase_2d_results/fiabilite.png)

## Erreurs et strates

| Langue | Exactitude brute forcée | Couverture de la politique | Risque critique observé | Non résolubles acceptées |
| --- | ---: | ---: | ---: | ---: |
| Français | 26/44 (59,1 %) | 15/44 (34,1 %) | 0/15 (0 %) | 0/15 (0 %) |
| Arabe | 20/44 (45,5 %) | 11/44 (25,0 %) | 2/11 (18,2 %) | 0/15 (0 %) |
| Darija latine | 19/44 (43,2 %) | 7/44 (15,9 %) | 1/7 (14,3 %) | 0/16 (0 %) |
| Mixte | 26/44 (59,1 %) | 6/44 (13,6 %) | 0/6 (0 %) | 0/14 (0 %) |

Deux désignations arabes orientent la proposition vers un cahier pointillé au lieu du bloc de sténographie. La voie lexicale retient un voisin partageant le terme « دفتر » et le nombre de pages. La troisième erreur concerne « daftar 120 saf7a » en Darija latine. Le générateur visait un carnet aquarelle, mais l’abréviation a supprimé l’attribut distinctif. Cette annotation mériterait une adjudication de type « ambiguë ». Elle est conservée telle quelle et l’acceptation reste une erreur critique. Pour ces trois cas, E5 classe le SKU attendu premier dans la voie dense. Le voisin passe devant après fusion avec le classement lexical. Les quantités et les conditionnements sont corrects.

Le pipeline aligne sans ambiguïté 157/176 commandes (89,2 %). Les 8 commandes saisissant la quantité en fin de désignation échouent au triplet. La politique accepte 22/44 cas faciles (50,0 %), 15/44 cas moyens (34,1 %) et 2/88 cas difficiles (2,3 %). Elle écarte 55 commandes dont la proposition forcée était exacte. Aucun des 8 inconnus, 8 cas d’ambiguïté de famille, 8 références partielles et 8 conflits annotés de quantité ou de conditionnement n’est accepté. Elle accepte 0/16 commandes dont au moins un conditionnement est manquant ou contradictoire, ce qui rend le risque parmi les acceptations non estimable pour cette strate. Les résultats par conditionnement et type d’ambiguïté sont livrés en CSV et JSON. [Strates](phase_2d_results/strates.csv) · [Erreurs](phase_2d_results/analyse-erreurs.json) · [Résultats détaillés](phase_2d_results/test-final.jsonl)

## Incertitude et latence

Sur 4 000 rééchantillonnages de commandes au sein des sources synthétiques, l’intervalle percentile exploratoire à 95 % va de **16,5 à 28,4 %** pour la couverture et de **0 à 16,3 %** pour le risque critique. Les lignes corrélées restent groupées dans chaque commande. Les intervalles supposent les sources et le catalogue fixés. Ils ne capturent ni l’incertitude entre sources ni le passage à des données réelles. Le zéro à la borne basse du risque reflète notamment le petit nombre d’erreurs observées. Les comparaisons par langue et conditionnement restent descriptives. [Intervalles](phase_2d_results/intervalles.json)

Les 176 commandes du mode brut donnent 36,35 ms en médiane et 69,47 ms au p95 pour la politique logistique. Le mode lexical forcé prend 6,97 ms et 13,80 ms. L’hybride présegmenté prend 34,25 ms et 67,47 ms. La mesure inclut le traitement de texte, PostgreSQL, E5 selon la requête, la fusion et le coût du seuil lorsqu’il s’applique. Elle exclut le démarrage et les interfaces. Aucun repli d’encodeur n’a été observé sur les 219 fragments produits en mode brut. [Environnement et contrôles](phase_2d_results/execution.json)

## Validation technique et recette

La campagne utilise le projet Docker `stockpilot-phase2d` sur un réseau interne sans port publié. Le stockage PostgreSQL est en mémoire. Les poids E5 et les sources sont montés en lecture seule, avec vérification des poids sur les empreintes locales déjà qualifiées. Les 384 vecteurs de l’index ont conservé la même empreinte. Le rôle d’inférence ne détient aucun droit d’écriture sur les tables contrôlées. Les soldes, mouvements, opérations et réservations restent à zéro avant et après la mesure. Le pilote a vérifié les **164/164 empreintes historiques**. La recette applicative et ses captures sont sans objet pour cette campagne.

La suite du laboratoire a réussi 68 tests, dont 15 sur la Phase 2D. Elle couvre la calibration, les seuils, l’alignement, les preuves, la validation humaine obligatoire, les ambiguïtés, les produits inconnus et les données absentes ou contradictoires. [Suite Phase 2D](../ai_lab/tests/test_phase_2d.py)

La suite backend ciblée a réussi 32 tests dans une seconde base éphémère `stockpilot_phase2d_regression_test`. Elle exerce `test_catalog_matching.py`, `test_catalog_vectors.py`, `test_catalog_order.py`, `test_phase2c1.py` et `test_stock_integrity.py`. Le client de test Starlette a émis un avertissement de dépréciation pour `httpx`.

Les deux services éphémères et leur réseau ont été retirés en fin de campagne. Les résultats et les empreintes sont conservés dans l’arbre de travail.

## Décision de passage

**GO comme référence de recherche en laboratoire. NO-GO pour retenir cette politique en recette applicative ou la porter en qualification confirmatoire en l’état.** La couverture est sous 50 % sur les deux partitions. Le test final contient trois erreurs critiques. Pour un nouveau pilote indépendant, les points à vérifier sont la conservation des attributs en arabe et en Darija, la distinction entre familles proches, l’extraction des quantités finales et l’adjudication des abréviations. Le résultat du présent test reste la référence de cette campagne.

Une campagne confirmatoire exige une autorisation écrite, une population et des exclusions définies avant recrutement, environ 600 groupes de calibration indépendants, double annotation et adjudication, un catalogue temporel et un protocole scellés, puis au moins 1 000 acceptations indépendantes. Le passage exige une borne exacte supérieure unilatérale de risque ≤ 1 % et une borne exacte inférieure unilatérale de couverture ≥ 50 %, toutes deux à 95 %. Le dimensionnement doit tenir compte de l’éligibilité et de la couverture plausibles après amélioration. Une décision de déploiement réel reste distincte. [AUD-10 et conditions d’ouverture](AI_EXPERIMENTATION_PLAN.md#protocole-préparé-en-phase-2c1-pour-une-future-calibration-indépendante)

## Reproduction

Depuis la racine du dépôt sous PowerShell, avec les images déjà qualifiées listées dans le protocole et les poids E5 locaux. Utiliser un dossier de résultats vierge pour chaque répétition.

```powershell
& backend/.venv/Scripts/python.exe -m ai_lab.phase_2d.corpus
& ai_lab/scripts/run_phase2d.ps1 -Stage init -RunName phase2d-replay
& ai_lab/scripts/run_phase2d.ps1 -Stage calibrate -RunName phase2d-replay
& ai_lab/scripts/run_phase2d.ps1 -Stage evaluate -RunName phase2d-replay
& ai_lab/scripts/run_phase2d.ps1 -Stage down -RunName phase2d-replay
python ai_lab/scripts/export_phase2d.py --repository . --work .cache/phase2d-replay --output .cache/phase2d-replay/exports
$env:PYTHONPATH = "$PWD\backend;$PWD"
& backend/.venv/Scripts/python.exe -m pytest -q ai_lab/tests
```

L’export des figures utilise Matplotlib 3.10.5. Au rejeu, les latences et les heures de gel restent propres à l’exécution. Les sorties publiées documentent la campagne initiale. [Index des livrables](phase_2d_results/README.md)
