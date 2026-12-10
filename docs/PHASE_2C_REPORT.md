# StockPilot AI · Phase 2C

**8 décembre 2026 · Décision d’intégration NO-GO.** Cinq entraînements E5 ont été exécutés localement. Le modèle sélectionné améliore le Top‑1 dense de 162 à 199 sur 215 lignes identifiables. En hybride, il passe de 207 à 209 et conserve les mêmes 46 triplets corrects sur 200 lignes complètes. Les règles d’extraction portent ce dernier résultat à 62 sur 200 avec l’un ou l’autre encodeur. E5 pré-entraîné reste la référence de recette.

[Comparaison JSON](phase_2c_results/comparaison.json) · [CSV par strate](phase_2c_results/comparaison.csv) · [Observations appariées](phase_2c_results/observations.json) · [Fiche du modèle](PHASE_2C_MODEL_CARD.md)

## 1. Diagnostic de la phase 2B

Sur 57 requêtes, 43 avaient un SKU cible. La même proposition erronée a été émise par les trois systèmes. Il s’agit d’une colle en stick de 21 g rapprochée du ruban `QA2B-TAPE` (`test-005`). L’erreur représente **1/15 propositions**, soit 6,67 %, et **1/57 requêtes**, soit 1,75 %. Les cinq inconnus n’ont reçu aucune proposition. Dans `test-014`, la référence désigne un cahier de 96 pages alors que le texte demande 48 pages. Le conditionnement demandé est aussi incompatible.

| Configuration | Cible hors Top‑5 | Cible de rang 2 à 5 | Cible en tête, proposition absente ou différente |
| --- | ---: | ---: | ---: |
| Lexical | 24 | 1 | 4 |
| E5 hybride | 3 | 13 | 13 |
| BGE-M3 hybride | 1 | 8 | 20 |

Pour E5, les 13 cibles en tête sans sélection se répartissent en quatre états inconnus, cinq ambiguïtés et quatre contradictions. Le Top‑1 lexical, E5 puis BGE atteint 5, 8 et 8 sur 12 en français, 2, 6 et 9 sur 11 en arabe, 2, 4 et 8 sur 10 en Darija et 9 sur 10 dans les trois modes mixtes. Le jeu OCR historique compte trois lignes absentes sur 40 et 17 écarts de quantité, 12 de désignation, quatre de conditionnement et deux de référence. Ces écarts peuvent coexister sur une ligne. [Diagnostic détaillé](phase_2c_results/diagnostic-phase2b.json) · [Phase 2B](PHASE_2B_REPORT.md)

## 2. Objectifs scientifiques

Mesurer séparément si l’extraction retrouve les valeurs présentes, si les candidats distinguent des variantes commerciales proches et si la décision produit le triplet attendu. Les comparaisons conservent les mêmes lignes, preuves et règles de décision. Les oracles injectent un champ exact ou un choix idéal à une seule étape pour mesurer la marge laissée par les autres.

## 3. Corpus synthétique versionné

Le catalogue contient 48 SKU fictifs en 12 familles. Les variantes combinent notamment cahiers 48/96 pages, formats A4/A5, carreaux, stylos bleus/noirs, marques, références proches, dimensions et conditionnements. Les textes couvrent le français, l’arabe, les deux écritures de la Darija et les mélanges linguistiques. Le générateur introduit des abréviations, des fautes, des confusions OCR et des chiffres arabes. Les annotations conservent les positions des quantités et unités.

| Partition | Lignes | SKU indexés | Répartition |
| --- | ---: | ---: | --- |
| Entraînement | 360 | 24 | Positifs avec variantes proches et négatifs faciles explicites |
| Validation | 110 | 16 | 12 SKU connus et quatre SKU réservés |
| Calibration future | 80 | 10 | Six SKU connus et quatre autres SKU réservés |
| Test final | 230 | 40 | 24 SKU connus et 16 SKU de quatre familles exclues de l’apprentissage |

Le test comprend 67 libellés catalogue, 67 textes OCR simulés et 96 messages. Il contient 200 lignes complètes, puis cinq cas de chacun des types suivants. Produit inconnu, identité ambiguë, contradiction, quantité absente, quantité ambiguë et unité absente. Les trois derniers types ont une identité cible. Le texte OCR historique provient d’un moteur appliqué à des documents fictifs. [Manifeste](../ai_lab/datasets/synthetic/catalog-adaptation-v1/manifest.json)

## 4. Prévention des fuites

Partage gelé à la graine `23187`. Le manifeste SHA‑256 `bd0f24afd57e5eb6d269a27123cffa5b9215c1675f07d68e9ac73e9c90bd99d0` vérifie le catalogue et chaque fichier JSONL. Les groupes de source et les gabarits sont propres à chaque partition. Le contrôle automatisé vérifie les identités de textes et désignations normalisés, la séparation des SKU réservés et l’absence de SKU de test dans les négatifs d’apprentissage. Sur les 120 lignes standard de SKU connus, la similarité de caractères maximale avec une désignation d’apprentissage du même SKU et de la même langue est 0,714, avec une médiane de 0,560. Les attributs d’un même SKU restent communs par construction.

L’entraînement et la sélection lisent les partitions d’apprentissage et de validation. Les négatifs difficiles du test sont définis par la famille au moment de la génération. La phase 2C laisse les 80 lignes de calibration réservées, hormis le contrôle d’intégrité des fichiers. Les anciennes campagnes servent de références historiques et de régression.

## 5. Modèles et méthodes

- **Encodeur.** E5 réutilise `query:` et `passage:`, la moyenne masquée et la normalisation L2. L’entropie croisée compare le cosinus du positif à deux négatifs explicites par requête. Ce calcul évite de transformer une autre formulation du même SKU dans le batch en faux négatif. [Carte E5](https://huggingface.co/intfloat/multilingual-e5-small) · [Entropie croisée PyTorch](https://docs.pytorch.org/docs/2.15/generated/torch.nn.CrossEntropyLoss.html)
- **Reranker.** Une projection linéaire de dix caractéristiques estime l’ordre de préférence par paire. Elle utilise cosinus, chevauchement lexical, attributs concordants ou incompatibles, marque, référence et conditionnement. La fusion conserve la priorité des identifiants explicites et applique le score aux cinq premiers candidats éligibles. Les contradictions restent exclues du classement compatible.
- **Extraction.** La baseline `parse_message` est comparée à des règles multilingues et à un classifieur binaire de huit caractéristiques plus biais. Le classifieur filtre des segments numériques présents. Les règles traitent unité, ambiguïté et attributs. Chaque quantité et unité extraite par ce composant a une position source. La revue conserve les preuves OCR.

## 6. Qualification matérielle

Intel Core i7‑8850H, 16 Gio de RAM, Quadro P2000 Pascal `sm_61` avec 4 Gio, pilote 573.71 et PyTorch `2.14.1+cu126`. Le smoke test LoRA a réalisé deux pas avec 588 Mio de VRAM réservée, 570 Mio alloués au pic et 1 432 Mio de RAM au pic. Le profil de dégel complet a réalisé deux pas à batch 2, accumulation 1, avec 3 054 Mio réservés et 2 552 Mio alloués. Le pilote CUDA a été exercé en FP32. Les essais utilisent l’attention standard et l’accumulation de gradient. La mémoire du poste et le checkpoint de reprise du dégel complet, 1,41 Go, ont motivé une qualification courte de ce profil.

## 7. Hyperparamètres gelés

Quatre époques maximum, 45 pas par époque, batch 4, accumulation 2, limite 96 tokens, température 0,05, AdamW et écrêtage de la norme du gradient à 1. Le LoRA de rang 8 et alpha 16 cible Q/V sur les quatre dernières couches au taux `3e-4`. Le dégel des quatre dernières couches utilise `3e-5`. Le dégel complet de qualification utilise `1e-5`. Les meilleurs poids sont choisis selon le MRR de validation puis le nombre de pas, avec une patience de deux évaluations sans amélioration. Les requêtes et passages du test comptent au maximum 33 et 70 tokens avec leurs préfixes. [Protocole gelé](../ai_lab/configs/phase_2c/protocol.json) · [Publication LoRA](https://arxiv.org/abs/2106.09685)

## 8. Résultats d’entraînement

La validation dense porte sur 95 lignes identifiables. E5 initial atteint 84/95 en Top‑1 et 0,9307 de MRR. Les checkpoints retenus ont été gelés avant l’évaluation finale.

| Entraînement | Pas retenu / réalisé | Top‑1 validation | MRR validation | Temps |
| --- | ---: | ---: | ---: | ---: |
| LoRA, difficiles, graine 17 | 135/180 | 91/95 | 0,9789 | 28,27 s |
| LoRA, difficiles, graine 41 | 180/180 | 91/95 | 0,9772 | 28,12 s |
| LoRA, difficiles, graine 73 | 90/180 | 89/95 | 0,9667 | 28,29 s |
| **LoRA, faciles, graine 17** | **90/180** | **92/95** | **0,9842** | **39,02 s** |
| Dégel partiel, difficiles, graine 17 | 135/180 | 92/95 | 0,9825 | 38,30 s |

Le reranker a appris sur 1 440 paires et atteint 270/270 sur les paires de validation au checkpoint retenu. Le classifieur d’extraction a appris sur 552 segments numériques. Sur 163 segments de validation issus de 110 lignes, la politique retenue à 0,65 restitue la quantité exacte ou l’absence attendue sur les 110 lignes. Les deux apprentissages compacts ont pris 15,29 s au total, encodage E5 des paires inclus. [Traces](phase_2c_results/entrainement.json) · [Loss CSV](phase_2c_results/loss.csv) · [Validation CSV](phase_2c_results/validation.csv)

![Loss d’apprentissage et MRR de validation des cinq entraînements](phase_2c_results/loss-validation.png)

## 9. Signes de surapprentissage

En LoRA avec négatifs faciles, la loss moyenne par époque évolue de 0,4002 à 0,0149, 0,0083 puis 0,0035, tandis que le MRR plafonne après le pas 90. Pour la graine 17 avec négatifs difficiles, le MRR baisse de 0,9789 à 0,9667 après son maximum. La sélection avant test préserve les poids de ce maximum. La tête de quantité passe de 110/110 en validation à 172/230 en test. Cet écart et l’écart entre les graines montrent que la structure des formulations du corpus influence fortement la généralisation.

## 10. Comparaison avant et après fine-tuning

| Configuration | Top‑1 sur 215 | Recall@3 | Recall@5 | MRR | Triplets exacts sur 200 |
| --- | ---: | ---: | ---: | ---: | ---: |
| Lexical | 197 | 95,35 % | 95,35 % | 0,9341 | 46 |
| E5 dense | 162 | 91,63 % | 94,88 % | 0,8335 | 46 |
| E5 hybride | 207 | 99,53 % | 100 % | 0,9787 | 46 |
| BGE-M3 hybride | 204 | 99,53 % | 99,53 % | 0,9729 | 46 |
| E5 spécialisé dense | 199 | 100 % | 100 % | 0,9612 | 46 |
| E5 spécialisé hybride | 209 | 100 % | 100 % | 0,9860 | 46 |
| E5 hybride et reranker | 213 | 100 % | 100 % | 0,9953 | 46 |
| E5 hybride et règles d’extraction | 212 | 100 % | 100 % | 0,9930 | 62 |
| E5 spécialisé hybride et règles d’extraction | 214 | 100 % | 100 % | 0,9977 | 62 |

Les lignes denses évaluent uniquement le classement vectoriel et reprennent la décision lexicale pour le triplet. Les variantes hybrides évaluent les candidats compatibles après fusion RRF. Le gain Top‑1 apparié du spécialisé vaut **+17,21 points en dense** (43 gains, six pertes, intervalle exploratoire à 95 % de +9,30 à +24,78 points) et **+0,93 point en hybride** (trois gains, une perte, intervalle de −0,93 à +3,00). Les intervalles sont calculés par 2 000 rééchantillonnages de groupes SKU. BGE-M3, meilleur classement de 2B sur son corpus, compte trois Top‑1 de moins qu’E5 hybride sur le nouveau test. [Comparaisons appariées et intervalles par strate](phase_2c_results/comparaison.json)

## 11. Langues et généralisation

| Langue | Top‑1 E5 hybride /43 | Top‑1 spécialisé hybride /43 | Top‑1 BGE hybride /43 | Triplets E5 hybride /40 |
| --- | ---: | ---: | ---: | ---: |
| Français | 42 | 43 | 43 | 13 |
| Arabe | 43 | 43 | 42 | 11 |
| Darija latine | 39 | 40 | 37 | 12 |
| Darija arabe | 40 | 40 | 39 | 2 |
| Mixte | 43 | 43 | 43 | 8 |

Les 135 lignes identifiables de produits connus passent de 129 à 131 Top‑1. Les 80 lignes de familles nouvelles restent à 78. La Darija arabe combine 40 candidats corrects en tête et deux triplets exacts, ce qui justifie de suivre décision et extraction à côté du classement. [Détail des strates](phase_2c_results/comparaison.csv)

## 12. Négatifs difficiles

Un succès signifie que le positif précède tous les négatifs de sa famille. En hybride, une cible absente des candidats compatibles compte comme échec et les négatifs déjà filtrés ne peuvent la devancer. Les 215 lignes identifiables ont toutes au moins un négatif difficile annoté.

| Apprentissage | Top‑1 dense | Négatifs difficiles dense | Négatifs difficiles hybride |
| --- | ---: | ---: | ---: |
| E5 pré-entraîné | 162/215 | 198/215 | 211/215 |
| LoRA faciles, graine 17 | 199/215 | 203/215 | 210/215 |
| LoRA difficiles, graine 17 | 198/215 | 207/215 | 210/215 |
| LoRA difficiles, graine 41 | 197/215 | 207/215 | 210/215 |
| LoRA difficiles, graine 73 | 200/215 | 208/215 | 209/215 |
| Dégel partiel, difficiles, graine 17 | 197/215 | 212/215 | 213/215 |

À graine égale, les négatifs difficiles améliorent de 1,86 point la discrimination dense par rapport aux négatifs faciles (intervalle exploratoire de −2,50 à +7,00). Le dégel partiel atteint 210/215 en Top‑1 hybride et conserve 46/200 triplets exacts. La validation avait retenu le LoRA à négatifs faciles pour le filtre d’intégration.

En dense, E5 pré-entraîné place un cahier de 48 pages devant le modèle de 96 pages dans deux formulations arabes (`test-0002`, `test-0004`). Pour le stylo noir `test-0022`, le modèle spécialisé ramène la cible du rang 20 au rang 3, avec le stylo bleu en tête. Il classe aussi le papier A4 blanc devant le jaune demandé dans `test-0057` et `test-0058`. [Lignes détaillées](phase_2c_results/observations.json)

## 13. Quantités, conditionnements et attributs

| Source | n | Quantité baseline | Règles | Classifieur et règles | Unité baseline | Unité règles |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Catalogue | 67 | 63 | 61 | 49 | 63 | 67 |
| OCR simulé | 67 | 42 | 61 | 48 | 42 | 67 |
| Message | 96 | 82 | 95 | 75 | 87 | 96 |
| Total | 230 | 187 | 217 | 172 | 192 | 230 |

Les règles reconnaissent 445/445 valeurs d’attributs discriminants annotées, contre 353/445 pour la baseline. Les quinze cas d’unité ou quantité manquante ou ambiguë restent inclus. Les règles seules perdent deux quantités nettes sur les libellés catalogue et en gagnent 19 sur les textes OCR simulés. Le classifieur perd en rappel hors gabarits de validation. Sur l’OCR historique figé, les trois hybrides obtiennent 19/21 Top‑1 et 11/21 triplets parmi les lignes identifiables. Les quantités et unités observées sont exactes sur 23/40 et 36/40. Les trois lignes perdues restent comptées comme absentes.

## 14. Exactitude commerciale complète

Un triplet exige le bon produit proposé, une quantité exacte et le bon conditionnement commercial. Les 200 lignes entièrement annotées servent de dénominateur principal. La baseline et l’adapté hybride donnent 46/200, soit 46/215 sur l’ensemble identifiable. Les règles portent le score à 62/200 ou 62/215 selon le dénominateur. Le gain apparié sur les 200 lignes est de **+8 points**, avec 19 corrections et trois nouvelles erreurs de triplet (intervalle exploratoire de +3,0 à +13,5 points). Les propositions de SKU demeurent exactes sur 71/71 pour les deux hybrides et 80/80 avec les règles. Aucune proposition n’est faite pour les cinq inconnus. Trois des cinq ambiguïtés et les cinq contradictions sont détectées dans ces configurations.

## 15. Ablations et oracles

| Intervention | Top‑1 /215 | Triplets /200 | Interprétation |
| --- | ---: | ---: | --- |
| E5 hybride + normalisation des attributs | 213 | 52 | Effet des attributs dans la désignation et la voie lexicale |
| E5 hybride + règles de quantité et d’unité | 208 | 54 | Effet des champs de commande, attributs lexicaux figés |
| E5 hybride + extraction par règles | 212 | 62 | Deux interventions réunies |
| E5 hybride + extraction supervisée | 212 | 48 | Filtre appris de segments numériques |
| E5 hybride + reranker appris | 213 | 46 | Reclassement, décision lexicale conservée |
| E5 spécialisé dense, nom seul | 199 | 46 | 201/215 négatifs difficiles, contre 203 avec passage enrichi |
| Oracle quantité et unité, classement lexical | 201 | 57 | Effet maximal de ces deux champs avec la décision lexicale |
| Oracle attributs sur Top‑5 E5 hybride | 213 | 46 | Reclassement par attributs annotés, décision figée |
| Oracle décision dans le Top‑5 E5 hybride | 207 | 168 | Choix idéal parmi les candidats compatibles, extraction figée |
| Oracle classement et décision, extraction par règles | 215 | 188 | Effet résiduel des quantités et unités extraites |
| Oracle complet | 215 | 200 | Borne avec les annotations disponibles |

Les oracles sont des estimations conditionnelles et ne représentent pas des configurations déployables. L’oracle de décision montre une marge plus importante que le seul reclassement. En OCR historique, l’oracle quantité et unité atteint 18/21 triplets, avec les désignations extraites inchangées. [Métriques par mode](phase_2c_results/comparaison.csv)

## 16. Coût informatique

| Configuration hybride | Encodage médian | Latence médiane | p95 | Pic RSS | VRAM réservée au pic |
| --- | ---: | ---: | ---: | ---: | ---: |
| E5 CPU | 26,21 ms | 67,39 ms | 106,50 ms | 725 Mio | — |
| E5 spécialisé CPU | 21,24 ms | 56,90 ms | 89,38 ms | 719 Mio | — |
| BGE-M3 CUDA | 33,87 ms | 71,41 ms | 96,71 ms | 3 140 Mio | 2 228 Mio |

Mesures locales en processus de laboratoire sur 230 lignes. La latence inclut le rapprochement lexical, l’encodage, pgvector et la fusion. Les appareils et créneaux différents limitent les comparaisons de vitesse. Le p95 API de 68,55 ms publié en 2B provient d’un autre protocole sur 20 requêtes. L’entraînement LoRA réserve 612 Mio de VRAM et atteint 1 438 Mio de RAM au pic, avec une médiane de 149 à 180 ms par pas. Le dégel partiel entraîne 7 097 856 paramètres, réserve 746 Mio et atteint 1 469 Mio de RAM. L’adaptateur de 202 483 octets s’ajoute au parent de 470 641 600 octets. Le checkpoint du dégel partiel pèse 28 412 195 octets.

## 17. Intégration en recette

Le filtre gelé exigeait au minimum +3 points de Top‑1 hybride, +3 points sur les négatifs difficiles et +2 points de triplets. Résultat du checkpoint sélectionné **+0,93, −0,47 et 0 point**. Les critères portant sur les langues, les inconnus, les erreurs de proposition, les contradictions, les ambiguïtés, le p95 de 300 ms et la RAM CPU de 2 048 Mio sont respectés sur cette campagne. L’extraction par règles améliore les deux encodeurs de manière identique sur les triplets. **NO-GO pour l’intégration du modèle spécialisé.**

Le benchmark utilise un nouvel espace pgvector par empreinte de checkpoint. Il indexe 40 vecteurs enrichis par modèle et 40 vecteurs supplémentaires pour l’ablation nom seul du meilleur modèle. Chaque rejeu réencode zéro vecteur. La bascule de recette reste sur l’E5 2B, avec fusion, index et repli lexical existants. Une future bascule pourra générer des vecteurs dans un espace distinct, vérifier l’index puis changer la configuration, avec retour à l’espace E5 précédent. Les mises à jour catalogue déclenchent l’invalidation via les règles déjà couvertes par la recette 2B. Les captures de cette recette de non-régression restent dans `.cache/phase2c/chromium-captures`. [Filtre par critère](phase_2c_results/comparaison.json)

## 18. Tests et sécurité

164 tests backend, 60 frontend avec vérification TypeScript et build, 47 laboratoire et 33 scénarios Chromium réussis. Le premier passage Documents a échoué à afficher une preuve sémantique. Le rejeu de l’index a réencodé zéro vecteur et la relance a validé les six scénarios Documents et Catalogue. Les 27 scénarios métier ont réussi dans leur exécution isolée. Le smoke test CPU interrompu après un pas reproduit à l’identique les poids, l’optimiseur et la loss des deux pas du témoin.

Les tests couvrent l’intégrité du corpus, les offsets, l’ambiguïté, la dimension et l’isolation des espaces, l’invalidation, le repli et l’absence de mutation commerciale. Le benchmark écrit ses fixtures dans une transaction PostgreSQL annulée à sa fermeture. Le contrôle final a trouvé zéro SKU et zéro embedding E3 persistés dans la base de régression. La recette garde les preuves, les alias validés, les corrections humaines et les veto métier. La pile principale et sa base sont restées hors des opérations de la phase 2C.

## 19. Limites scientifiques

Le catalogue final de 40 SKU est limité, et les formulations restent synthétiques. Les cinq inconnus et cinq contradictions constituent des tests fonctionnels à faible effectif. Les intervalles sont descriptifs et groupés par SKU pour les écarts appariés. Les répétitions à trois graines portent sur LoRA avec négatifs difficiles. Le dégel complet a fait l’objet d’une qualification sur deux pas, sans comparaison finale de qualité. L’extracteur couvre les segments présents et conserve les absences. L’OCR sur documents commerciaux, les photos produits et les mesures opérateur attendent des données autorisées. Les résultats s’appliquent au protocole de laboratoire.

## 20. Recommandation pour la phase 2D

**GO pour cadrer la phase 2D autour d’E5 pré-entraîné et de la décision d’abstention.** Pour une mesure exploitable du risque commercial, constituer des partitions indépendantes et suffisamment fournies en erreurs critiques, langues et canaux, avec données autorisées. Le lot synthétique réservé peut servir à vérifier le protocole. La campagne 2C se clôt avec le filtre d’intégration NO-GO pour le modèle spécialisé. La calibration 2D et les travaux RAG, LangGraph et MCP restent hors de cette livraison.

## Reproduction locale

Depuis la racine, utiliser les environnements CPU et CUDA qualifiés et les checkpoints E5 et BGE-M3 vérifiés de la phase 2B. La procédure 2B prépare les dépendances du dossier `ai_lab/.cache/phase2b/site` et la base de régression PostgreSQL sur le port local 55481. Le benchmark vérifie le nom de la base. [Installation et recette 2B](PHASE_2B_REPORT.md#reproduction-locale)

```powershell
$env:PYTHONUTF8 = '1'
$env:PYTHONPATH = ((Resolve-Path ai_lab/.cache/phase2b/site).Path + ';' +
  (Resolve-Path backend/.venv/Lib/site-packages).Path + ';' + (Resolve-Path backend).Path)
$Cpu = 'ai_lab/.venv/Scripts/python.exe'
$Gpu = 'ai_lab/.venv-gpu/Scripts/python.exe'
$Out = '.cache/phase2c/reproduction-runs'
$Train = 'ai_lab/scripts/train_catalog_encoder.py'
$Eval = 'ai_lab/scripts/evaluate_catalog_adaptation.py'
$Publish = 'ai_lab/scripts/export_adaptation.py'

& $Cpu ai_lab/scripts/analyze_adaptation_baseline.py --output "$Out/diagnostic-phase2b.json"
& $Cpu ai_lab/scripts/generate_adaptation_corpus.py --output .cache/phase2c/corpus-repro
& $Gpu $Train --runs $Out --run smoke-cuda-reference --smoke
& $Gpu $Train --runs $Out --run smoke-full-cuda --strategy full --smoke --batch 2 --accumulation 1
& $Cpu $Train --runs $Out --run smoke-cpu --smoke --device cpu
& $Cpu $Train --runs $Out --run smoke-cpu-interrupted --smoke --device cpu --until-step 1
& $Cpu $Train --runs $Out --run smoke-cpu-interrupted --smoke --device cpu --resume --until-step 2
& $Cpu ai_lab/scripts/check_adaptation_resume.py --runs $Out
foreach ($Seed in 17, 41, 73) { & $Gpu $Train --runs $Out --run "lora-hard-$Seed" --seed $Seed }
& $Gpu $Train --runs $Out --run lora-easy-17 --negative easy
& $Gpu $Train --runs $Out --run partial-hard-17 --strategy partial
& $Cpu ai_lab/scripts/train_catalog_heads.py --output "$Out/heads.json"
& $Cpu $Publish --runs $Out --select
$Selected = (Get-Content -Raw "$Out/selection.json" | ConvertFrom-Json).selected

& $Cpu $Eval --model lexical --label lexical --device cpu --heads "$Out/heads.json" --output "$Out/eval-lexical.json"
& $Cpu $Eval --model e5 --label e5 --device cpu --heads "$Out/heads.json" --with-ablation --output "$Out/eval-e5.json"
& $Gpu $Eval --model bge --label bge --output "$Out/eval-bge.json"
& $Cpu $Eval --model adapted --label adapted --device cpu --checkpoint "$Out/$Selected/best.pt" --heads "$Out/heads.json" --with-ablation --output "$Out/eval-adapted.json"
foreach ($Run in 'lora-hard-17', 'lora-hard-41', 'lora-hard-73', 'lora-easy-17', 'partial-hard-17') {
  if ($Run -ne $Selected) {
    & $Gpu $Eval --model adapted --label $Run --checkpoint "$Out/$Run/best.pt" --output "$Out/eval-$Run.json"
  }
}
foreach ($Model in 'lexical', 'e5', 'bge', 'adapted') {
  $Python = if ($Model -eq 'bge') { $Gpu } else { $Cpu }
  $Device = if ($Model -eq 'bge') { 'cuda' } else { 'cpu' }
  $Extra = if ($Model -eq 'adapted') { @('--checkpoint', "$Out/$Selected/best.pt") } else { @() }
  & $Python $Eval --model $Model --label $Model --device $Device --ocr-regression --output "$Out/ocr-$Model.json" @Extra
}
& $Cpu $Publish --runs $Out --output .cache/phase2c/reproduction
& backend/.venv/Scripts/python.exe -m pytest -q ai_lab/tests
```

Le calcul local a suffi à la campagne. Les checkpoints et résultats bruts sont ignorés par Git. Pour une répétition, utiliser un nouveau dossier d’exécution ou reproduire sur une copie du dépôt afin de conserver la sélection gelée et les traces précédentes.
