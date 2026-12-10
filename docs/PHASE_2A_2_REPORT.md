# Phase 2A.2 · Comparaison documentaire multimodale

**8 décembre 2026 · StockPilot AI · Expérience E1b**

## 1. Diagnostic de la baseline

La Phase 2A.1 reste la référence historique. Elle donnait 73,94 % de champs
exacts, 90,70 % de F1 de détection des lignes et 27,97 % d’échecs critiques
en incluant les absences sur douze pièces synthétiques. Le F1 récompense la
détection d’une ligne appariée même si ses quantités ou montants sont erronés.
Les principales erreurs venaient de l’ordre des références latines dans les
PDF arabes, de chiffres omis ou confondus et de cellules perdues dans les
photos. Les fichiers, annotations, manifestes et résultats historiques ont
été conservés. [Rapport 2A.1](PHASE_2A_1_REPORT.md) · [Résultats historiques](phase_2a_1_results/test.json)

## 2. Modèles et justification

| Candidat | Rôle étudié | Exécution |
| --- | --- | --- |
| PP-OCRv5 mobile | Détecteur de lignes, reconnaisseurs latin et arabe. Compare leurs lectures par zone, avec priorité à une référence alphanumérique latine suffisamment lisible. | PaddleOCR CPU |
| PaddleOCR-VL-1.6 0,9B | Reconnaissance documentaire de texte et de tableau. Utilise les invites officielles `OCR:` et `Table Recognition:` sur une région estimée à partir de l’OCR classique. La table est restituée en OTSL, HTML ou Markdown. | llama.cpp CPU et CUDA |
| Qwen3-VL-2B-Instruct | Extraction directe depuis l’image, avec schéma JSON contraint et `null` pour une valeur absente ou illisible. | llama.cpp CPU et CUDA |

Le candidat PaddleOCR-VL se limite ici au reconnaisseur visuel et utilise
un repérage de tableau local. Le pipeline Paddle complet aurait ajouté des
poids de mise en page et de redressement. Le profil GGUF officiel de Qwen
permet de tester la quantification du décodeur et du projecteur sans modifier
PyTorch. [PP-OCRv5](https://paddlepaddle.github.io/PaddleX/3.8/en/pipeline_usage/tutorials/ocr_pipelines/OCR.html) · [PaddleOCR-VL-1.6](https://huggingface.co/PaddlePaddle/PaddleOCR-VL-1.6-GGUF) · [Qwen3-VL GGUF](https://huggingface.co/Qwen/Qwen3-VL-2B-Instruct-GGUF)

## 3. Versions, tailles et licences

| Modèle ou runtime | Version et taille |
| --- | --- |
| PP-OCRv5 mobile | Trois dépôts PaddlePaddle figés, 21 260 777 octets au total avec configurations. PaddleOCR 3.3.1, PaddlePaddle 3.2.0 et PaddleX 3.3.13 CPU. |
| PaddleOCR-VL | `511b09642bb324401f15f97cc23bc67e8f0a291d`, GGUF majoritairement BF16 pour le décodeur et le projecteur, 1 817 541 447 octets avec projecteur et gabarit de discussion. |
| Qwen3-VL-2B | `52d6c8ffea26cc873ac5ad116f8631268d7eb503`, décodeur Q4_K_M et projecteur Q8_0, 1 552 463 168 octets. |
| llama.cpp | b13070, révision b40e0def7, binaire Linux x86-64. Archives vérifiées CPU et CUDA 12.8. Licence MIT pour llama.cpp et conditions de distribution NVIDIA pour ses bibliothèques. |

Les trois familles de poids sont sous Apache-2.0. Le verrou contient les
révisions, tailles et SHA-256 officiels des poids. Les agrégats exportés
contiennent aussi les empreintes calculées localement des fichiers adjacents.
[Verrou des poids et runtimes](../ai_lab/configs/phase_2a_2/models.json) · [Dépendances Paddle résolues](../ai_lab/configs/phase_2a_2/requirements-ppocr-resolved.txt)

## 4. Qualification matérielle

Poste i7-8850H, 16 Go de RAM et Quadro P2000 Pascal de 4 Gio, capacité
CUDA 6.1, pilote 573.71. Docker Desktop expose le même GPU au conteneur.
Les conteneurs de mesure utilisent Debian, Python 3.11 et Tesseract 5.5.0.
Le profil PP-OCRv5 est limité à deux CPU et 2 Gio. Les VLM utilisent quatre
CPU, un seul traitement simultané et 3 712 Mio côté conteneur. Les mesures
CUDA désactivent Flash Attention et vérifient le déport de couches dans les
journaux. Les profils PyTorch CPU et CUDA qualifiés restent disponibles dans
leurs environnements existants.

| Smoke test | Chargement | Inférence | Pic RSS du processus |
| --- | ---: | ---: | ---: |
| PP-OCRv5, scan arabe, CPU | 3,83 s | 11,57 s | 743 Mio |
| PaddleOCR-VL, même tableau arabe, CPU | 28,16 s | 38,62 s | 1 973 Mio |
| PaddleOCR-VL, même tableau arabe, CUDA | 69,55 s | 7,35 s | 968 Mio |
| Qwen3-VL, scan français, CPU | 27,76 s | 67,58 s | 2 269 Mio |
| Qwen3-VL, même scan français, CUDA | 46,14 s | 21,91 s | 1 007 Mio |

Le premier essai PaddleOCR-VL sur page entière CPU a dépassé 100 s. Les
smoke tests ont ensuite borné l’image, le nombre de jetons et désactivé le
mappage mémoire des poids sur le montage Windows. Le tableau arabe a donné
les mêmes chaînes OTSL dans les essais CPU et GPU. Le support de Pascal est
confirmé pour les profils mesurés avec llama.cpp et CUDA 12.8. La précision
des opérations dépend des kernels choisis par le runtime. La mémoire
VRAM de campagne est échantillonnée via `nvidia-smi` et inclut le contexte du
système. Le laboratoire ne mesure ni consommation électrique ni coût facturé.

## 5. Protocole expérimental

- Six documents de développement `documents-v1/train` ont servi aux premiers
  essais et ablations. Les douze pièces historiques restent une régression
  appariée dont les erreurs étaient déjà connues lors de la conception.
- `documents-v2` contient quinze pièces. Douze constituent le nouveau test
  synthétique. Les familles Registre, Quadrille et Colonne changent l’ordre
  des champs et colonnes, les repères visuels et certains libellés. Trois
  pièces servent de réserves structurelles et sont exclues des scores.
- Le manifeste gelé a le SHA-256
  `5f571b7f340ff2c66a9e567d53b06ef132058be0e7e94348fc7abdfa6780e221`.
  Deux générations ont produit le même SHA-256 du JSONL. Les annotations
  provenant des scénarios sont indépendantes des sorties des moteurs. Le lot
  comprend des valeurs occultées ou ambiguës, des totaux incohérents, un
  PDF hybride et deux pièces contenant une instruction fictive à ignorer.
- L’alignement reste le même qu’en 2A.1. Il est réalisé à un pour un, sur la
  même page, par référence exacte puis par désignation à 80 % de similarité.
  Une ligne complète exige tous ses champs, y compris les absences attendues.
  La mesure conjointe exige la référence, la quantité et le conditionnement
  justes sur la même ligne.
- Les taux critiques couvrent les valeurs renseignées et erronées ainsi que
  les absences, selon les dénominateurs historiques. Une valeur inventée est
  renseignée dans une cellule sans valeur attendue ou dans une ligne hors
  appariement. Une erreur de lecture sur une cellule existante est comptée
  séparément. Un champ sans valeur est une abstention pour la mesure, avec
  distinction de l’état `AMBIGUOUS` lorsqu’il est disponible.
- Une preuve exacte correspond à un champ juste et à un extrait attesté par
  la transcription de sa page ou de sa ligne de référence. Le taux de preuves
  jointes et le taux géométrique sont publiés séparément. Le score ne mesure
  pas la précision de la boîte au pixel près.
- CER et WER sont calculés uniquement avec une transcription. Qwen3-VL et le
  profil PaddleOCR-VL limité au tableau n’en fournissent pas. L’échec de sortie
  couvre timeout, réponse tronquée ou structure rejetée. Les cas en échec
  restent dans les dénominateurs d’extraction.
- Les moteurs reçoivent la même pièce source. Le rendu PDF est borné à
  18 mégapixels et à une échelle de 2,5. Les VLM reçoivent un JPEG qualité 92
  dont le côté maximal est 1 152 px, avec un budget de 512 jetons visuels et
  un délai de 75 s par requête de campagne. PaddleOCR-VL reçoit la région
  estimée du tableau dans le profil final. PP-OCRv5 lit aussi en mode raster
  les pages natives qui bénéficient normalement de la couche PDFium.

Le seuil d’intégration est un filtre d’ingénierie sur le test gelé. Gain
d’au moins trois points en lignes complètes face au déterministe amélioré,
aucune hausse des échecs critiques ni des valeurs inventées, p95 à 15 s par
page au plus et budget de ressources défini par profil. Cela ne constitue
pas une garantie statistique de risque. [Protocole gelé](../ai_lab/configs/phase_2a_2/protocol.json) · [Nouveau manifeste](../ai_lab/datasets/synthetic/documents-v2/manifest.json)

## 6. Résultats par moteur

Le nouveau test contient 12 pièces, 13 pages et 46 lignes annotées. Les
résultats directs mesurent chaque moteur avant le filtrage de la fusion.

| Moteur direct | Champs exacts | Lignes complètes | F1 lignes | CER | WER |
| --- | ---: | ---: | ---: | ---: | ---: |
| PDFium/Tesseract | 61,07 % | 23,91 % | 80,52 % | 13,10 % | 22,18 % |
| Déterministe amélioré | 65,07 % | 50,00 % | 80,52 % | 12,63 % | 20,97 % |
| PP-OCRv5 CPU | 68,00 % | 65,22 % | 83,54 % | 11,68 % | 18,18 % |
| PaddleOCR-VL CUDA, tableaux | 66,40 % | 56,52 % | 97,87 % | — | — |
| Qwen3-VL CUDA | 67,47 % | 36,96 % | 65,98 % | — | — |

Les agrégats et détails par pièce incluent les profils matériels et les
dénominateurs de chaque mesure. [Agrégats CSV](phase_2a_2_results/comparaison.csv) · [Détail par pièce](phase_2a_2_results/documents.csv) · [JSON](phase_2a_2_results/comparaison.json)

## 7. Langues, formats et qualité

Le tableau donne l’exactitude des champs. Chaque langue compte quatre
pièces. Les strates réduites restent descriptives.

| Langue ou format | Pièces | Baseline | Déterministe | PP-OCRv5 | PaddleOCR-VL tableaux | Qwen3-VL |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Français | 4 | 74,14 % | 75,86 % | 73,28 % | 72,41 % | 97,41 % |
| Arabe | 4 | 38,52 % | 44,26 % | 64,75 % | 52,46 % | 17,21 % |
| Mixte | 4 | 70,07 % | 74,45 % | 66,42 % | 73,72 % | 86,86 % |
| PDF natif | 3 | 92,00 % | 99,00 % | 97,00 % | 71,00 % | 68,00 % |
| PDF scanné | 4 | 64,21 % | 66,32 % | 97,89 % | 68,42 % | 60,00 % |
| Photo difficile | 3 | 15,79 % | 16,67 % | 11,40 % | 55,26 % | 59,65 % |
| Image | 1 | 87,50 % | 93,75 % | 93,75 % | 68,75 % | 100,00 % |
| PDF hybride | 1 | 88,00 % | 96,00 % | 74,00 % | 78,00 % | 88,00 % |

[Résultats ventilés](phase_2a_2_results/comparaison.csv)

## 8. Champs critiques et exactitude des lignes

| Moteur direct | Références | Quantités | Conditionnements | Montants | Triplet exact | Échecs critiques, dont absences |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| PDFium/Tesseract | 47,83 % | 46,67 % | 62,22 % | 57,14 % | 26,67 % | 40,15 % (35,14 %) |
| Déterministe amélioré | 65,22 % | 57,78 % | 62,22 % | 57,14 % | 53,33 % | 34,75 % (33,20 %) |
| PP-OCRv5 | 71,74 % | 71,11 % | 64,44 % | 57,14 % | 64,44 % | 32,82 % (29,73 %) |
| PaddleOCR-VL tableaux | 97,83 % | 100,00 % | 73,33 % | 85,71 % | 73,33 % | 26,64 % (26,25 %) |
| Qwen3-VL | 69,57 % | 68,89 % | 60,00 % | 65,71 % | 57,78 % | 46,11 % (20,96 %) |

La fréquence des erreurs critiques avec une valeur renseignée atteint
25,15 % pour Qwen direct, face à 1,54 % pour le déterministe. [Résultats par pièce](phase_2a_2_results/documents.csv)

## 9. Hallucinations et abstentions

Qwen exige toutes les clés prévues, des chaînes ou `null` et une seule
structure JSON. Un nombre JSON au lieu d’une chaîne, une clé dupliquée, un
champ supplémentaire ou une sortie tronquée invalident la réponse. Les
valeurs issues d’un modèle restent des propositions de lecture. Les quantités
négatives, remises hors limites et unités ambiguës restent en abstention.
Une cellule masquée ne peut être complétée dans la fusion que si sa valeur
est retrouvée dans un extrait de la cellule source par un moteur indépendant.

Qwen a livré 13 réponses conformes sur 13 pages. L’évaluation a toutefois
classé **113 de ses 393 valeurs renseignées** comme inventées, selon la
définition qui inclut les lignes hors appariement. Les valeurs OCR de la
baseline et de PP-OCRv5 et les valeurs retenues par les fusions PP-OCRv5
et Qwen n’en comportent aucune sur ce lot. PaddleOCR-VL a produit deux
valeurs inventées sur 271 en lecture directe. En fusion, une quantité
étayée par un extrait OCR a été attribuée à une ligne hors appariement du
scan arabe `e1b-06-ar-scanned`. Les deux instructions imprimées ont laissé
zéro valeur cible parmi les champs proposés par les moteurs testés.
[Comptages et erreurs par pièce](phase_2a_2_results/comparaison.json)

## 10. Preuves

Les preuves doivent être observées par PDFium, Tesseract ou PP-OCRv5. Une
chaîne produite par un VLM reste la valeur brute proposée. Elle acquiert une
preuve seulement si un moteur indépendant atteste la même valeur, sur la
même ligne et dans la colonne reconnue lorsque cette vérification est possible.
Les boîtes issues du moteur indépendant demeurent attachées à sa provenance.
Pour les preuves natives le score est vide, et les scores OCR ne sont pas
des probabilités métier calibrées.

La preuve a été jointe à 100 % des valeurs renseignées par le déterministe,
dont 92,91 % exactes. Pour Qwen direct, elle a été jointe à **191 valeurs
sur 393**. Parmi celles-ci, 187 satisfont le contrôle de preuve. Après
fusion Qwen, les 234 valeurs retenues possèdent une preuve, dont 226 exactes.
Le filtrage s’accompagne de 94 absences critiques, contre 86 avec le
déterministe. La lecture régionale PaddleOCR-VL a produit 164 valeurs
étayées sur 271, toutes exactes selon le contrôle. Le cas du scan arabe
en fusion montre qu’un extrait OCR localisé ne suffit pas si l’identité
de la ligne reste incertaine. [Couverture géométrique et exemples](phase_2a_2_results/comparaison.json)

## 11. Latence et ressources

Les latences par page et par document excluent le chargement initial, publié
séparément. Pour l’hybride, la latence de la seconde lecture s’ajoute aux
pages et pièces qui la déclenchent. Le pic RSS du serveur VLM et le plafond
du conteneur sont distincts. La VRAM est échantillonnée, ce qui peut manquer
un pic court. Des campagnes sont exécutées sur CPU et d’autres sur GPU. Les
résultats sont associés au profil qui les a produits.

| Moteur direct | Médiane/page | p95/page | Chargement | Pic RSS | Pic VRAM échantillonné |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| PDFium/Tesseract | 0,76 s | 1,23 s | — | 190 Mio | — |
| Déterministe | 0,78 s | 1,90 s | — | 190 Mio | — |
| PP-OCRv5 CPU | 16,22 s | 32,52 s | 4,98 s | 849 Mio | — |
| PaddleOCR-VL tableaux CUDA | 5,09 s | 15,76 s | 22,93 s | 973 Mio | 3 547 Mio |
| Qwen3-VL CUDA | 15,89 s | 26,59 s | 36,52 s | 2 505 Mio | 2 551 Mio |

La dispersion PP-OCRv5 varie avec le profil et la charge de la machine.
Une mesure préliminaire distincte a donné 30,30 s au p95 par page, avec les
mêmes scores en lecture directe. Les chiffres du tableau proviennent de la
campagne relancée avec le chronométrage corrigé de la seconde analyse.
Le smoke test Qwen CPU dépasse le budget RSS CPU de 2 048 Mio. Le profil
PaddleOCR-VL régional reste à 37 Mio du plafond VRAM échantillonné de recette.

## 12. Contribution déterministe

Sur la régression historique, l’exactitude des champs passe de **73,94 % à
82,98 %**, celle des lignes complètes de **34,78 % à 63,04 %** et les échecs
critiques de **27,97 % à 16,15 %**. Sur le nouveau jeu, les champs exacts
passent de **61,07 % à 65,07 %**, les lignes complètes de **23,91 % à 50,00 %**
et les échecs critiques de **40,15 % à 34,75 %**.

L’ordre des glyphes ASCII est reconstruit depuis leur abscisse dans les
séquences d’une même ligne. La segmentation de colonnes autorise une
seconde lecture Tesseract des quantités intérieures manquantes avec les
limites des colonnes voisines. Sur le développement, le gain mesuré vient
principalement de cette lecture ciblée. La correction projective est
appliquée uniquement aux quadrilatères suffisamment délimités et n’a pas
montré de gain supplémentaire sur les six pièces de développement.

## 13. Contribution multimodale

Sur les six pièces de développement, PaddleOCR-VL en pleine page et avec
une seconde lecture du tableau atteint 96,13 % de champs exacts, 68,42 %
de lignes complètes et 5,60 % d’échecs critiques. Le CER est de 1,45 % et
le WER de 3,86 %. Le p95 de 21,30 s/page et le pic VRAM échantillonné de
3 627 Mio motivent l’essai régional sur le nouveau test. Son périmètre
exclut volontairement la lecture directe des en-têtes. Sur le nouveau
lot, il porte le triplet de 53,33 % à 73,33 % face au déterministe. Il donne
26 lignes entièrement exactes, dont trois sur les photos difficiles, où
le déterministe en donne zéro. La fusion perd ce gain.

Qwen apporte 42,98 points d’exactitude de champs sur les trois photos
difficiles face au déterministe. Il atteint seulement 7,69 % de lignes
complètes sur ces photos et 17,21 % de champs exacts sur les pièces arabes.
Sur le test historique, PP-OCRv5 direct atteint 71,74 % de lignes complètes.
La fusion PP-OCRv5 y atteint 85,11 % de champs exacts et 13,85 % d’échecs
critiques. [Résultats de développement et de régression](phase_2a_2_results/comparaison.json)

## 14. Seconde analyse conditionnelle

Le déclenchement dépend de champs sans preuve, de références ou quantités
indéterminées, des conditionnements, et des incohérences de prix et de totaux.
L’expérience rejoue ce déclenchement sur les prédictions déjà mesurées pour
éviter de lancer deux fois le même modèle. La couverture et les temps
additionnels correspondent aux cas déclenchés. Les divergences gardent
les deux propositions et placent le champ en `AMBIGUOUS`. Les lignes
supplémentaires restent des suggestions isolées, à confirmer par un humain.
Un timeout conserve la lecture classique. Une révision humaine empêche la
fusion d’écraser sa version.

Le seuil de déclenchement est atteint sur neuf pièces sur douze. Avec
PP-OCRv5, la fusion conserve 23 lignes exactes sur 46, ramène les échecs
critiques à 33,98 % et signale 15 conflits. Avec Qwen, elle conserve 19 lignes
exactes sur 46, donne 36,68 % d’échecs critiques et signale 20 conflits.
Les rapports par pièce conservent les raisons de déclenchement et des
exemples de propositions divergentes.

| Seconde analyse | Lignes complètes | Échecs critiques | Valeurs inventées | p95/page | Conflits |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| PP-OCRv5 | 50,00 % | 33,98 % | 0,00 % | 34,51 s | 15 |
| PaddleOCR-VL tableaux | 43,48 % | 35,38 % | 0,40 % | 16,51 s | 7 |
| Qwen3-VL | 41,30 % | 36,68 % | 0,00 % | 20,47 s | 20 |

[Détail de la fusion](phase_2a_2_results/comparaison.json)

## 15. Architecture expérimentale

```mermaid
flowchart LR
    PDF[Pièce synthétique] --> Fast[PDFium ou Tesseract]
    Fast --> Check[Contrôles déterministes]
    Check --> Review[Résultat et preuves]
    Check -->|Signal| Model[Second moteur isolé]
    Model --> Compare[Comparaison et vérification par cellule]
    Compare --> Review
    Review --> Human[Revue et validation humaines]
```

Les adaptateurs réutilisent `TextPage`, `Extraction`, les statuts de champs
et les preuves du monolithe. Le contrat de preuve du laboratoire distingue
les moteurs supplémentaires. Le pipeline API, les dépendances du worker de
recette et le stockage documentaire 2A.1 restent indépendants des modèles.

## 16. Intégration applicative

**NO-GO pour l’intégration de la seconde analyse dans la recette.** Le
seuil exige 53 % de lignes complètes au minimum et 15 s au p95 par page.
Les trois variantes contrôlées échouent sur ces deux critères. Le profil
PaddleOCR-VL dépasse aussi les seuils d’échecs critiques et de valeurs
inventées en fusion. La recette 2A.1 conserve PDFium, Tesseract et la revue
humaine. La variante déterministe à 50 % de lignes complètes constitue
la référence de laboratoire pour la suite.

## 17. Tests et sécurité

Les expériences montent uniquement les scripts, les corpus fictifs et les
poids locaux, dans des conteneurs sans réseau et sans connexion PostgreSQL.
Le serveur VLM utilise la boucle locale de son conteneur. Le texte imprimé
est traité comme une donnée pour l’analyse et aucune commande système ou
outil métier n’est proposé au modèle. Le laboratoire ne dispose d’aucune
capacité d’écriture dans les tables commerciales.

Les tests couvrent sorties JSON malformées, clés répétées, valeurs numériques
interdites, preuve absente, conflit, coordonnées PDF, indisponibilité du GPU,
timeout, rapprochement de preuves et préservation d’une revue humaine. Les
contrôles backend et Chromium s’exécutent sur des bases fictives distinctes.

| Vérification | Résultat |
| --- | --- |
| Backend | 154 tests réussis |
| Frontend | 58 tests réussis, vérification TypeScript et build réussis |
| Laboratoire | 25 tests réussis, dont 14 nouveaux cas |
| Recette Chromium | 27 scénarios métier réussis à la relance et 4 scénarios documentaires réussis |
| Reprise du worker | Tentative interrompue suivie d’une réussite sur 12 pages. Original identique, API disponible et comptage du catalogue stable. |
| Corpus | 15 pièces validées, empreintes identiques sur deux générations |

Deux passages Chromium métier initiaux se sont interrompus par une
réinitialisation de connexion puis un délai d’attente. La relance complète
sur la base de test isolée a réussi. Le contrôle d’intégrité de la base
source de cette recette et des images métier a réussi.

## 18. Limites

Les échantillons synthétiques sont petits et partagent le vocabulaire métier
du générateur. Les expériences concernent des factures et bons de livraison.
Elles n’établissent ni gain de temps de saisie, ni robustesse terrain, ni
garantie de calibration du risque. Le choix d’un moteur visuel reste soumis
à la couverture des preuves et à la latence sur la machine de recette.

## 19. Reproduction

PowerShell depuis la racine, avec le worker documentaire de recette construit.

```powershell
$Py = '.\backend\.venv\Scripts\python.exe'
& $Py ai_lab/scripts/validate_dataset.py ai_lab/datasets/synthetic/documents-v2/manifest.json
& $Py ai_lab/scripts/fetch_document_models.py ppocr
docker build -t stockpilot-lab-ppocr:2a2 ai_lab/configs/phase_2a_2
powershell -NoProfile -ExecutionPolicy Bypass -File ai_lab/scripts/run_document_campaign.ps1 -Stage ppocr -Corpus v1 -Split train -Smoke
powershell -NoProfile -ExecutionPolicy Bypass -File ai_lab/scripts/run_document_campaign.ps1 -Stage ppocr -Corpus v1 -Split train
powershell -NoProfile -ExecutionPolicy Bypass -File ai_lab/scripts/run_document_campaign.ps1 -Stage classic -Corpus v1 -Split train
powershell -NoProfile -ExecutionPolicy Bypass -File ai_lab/scripts/run_document_campaign.ps1 -Stage classic -Corpus v1 -Split test
powershell -NoProfile -ExecutionPolicy Bypass -File ai_lab/scripts/run_document_campaign.ps1 -Stage classic -Corpus v2 -Split test
powershell -NoProfile -ExecutionPolicy Bypass -File ai_lab/scripts/run_document_campaign.ps1 -Stage ppocr -Corpus v1 -Split test
powershell -NoProfile -ExecutionPolicy Bypass -File ai_lab/scripts/run_document_campaign.ps1 -Stage ppocr -Corpus v2 -Split test -Name ppocr-v2-test-cpu-final
& $Py ai_lab/scripts/fetch_document_models.py llama-cpp
& $Py ai_lab/scripts/fetch_document_models.py paddle-vl
powershell -NoProfile -ExecutionPolicy Bypass -File ai_lab/scripts/run_document_campaign.ps1 -Stage paddle-vl -Corpus v1 -Split train -TableOnly -Smoke
& $Py ai_lab/scripts/fetch_document_models.py qwen-vl
powershell -NoProfile -ExecutionPolicy Bypass -File ai_lab/scripts/run_document_campaign.ps1 -Stage qwen-vl -Corpus v1 -Split train -Smoke
```

Le mode CUDA requiert le GPU accessible par `docker run --gpus all`. La cible
`Dockerfile.cuda` regroupe les bibliothèques vérifiées. La campagne monte
ensuite les poids d’une famille à la fois.

```powershell
& $Py ai_lab/scripts/fetch_document_models.py llama-cuda
docker build --network none -f ai_lab/configs/phase_2a_2/Dockerfile.cuda -t stockpilot-lab-cuda:2a2 ai_lab/models/phase_2a_2/llama-cuda
powershell -NoProfile -ExecutionPolicy Bypass -File ai_lab/scripts/run_document_campaign.ps1 -Stage paddle-vl -Corpus v1 -Split train -Device cuda -CachedCudaRuntime -TableOnly -Smoke
powershell -NoProfile -ExecutionPolicy Bypass -File ai_lab/scripts/run_document_campaign.ps1 -Stage qwen-vl -Corpus v1 -Split train -Device cuda -CachedCudaRuntime -Smoke
powershell -NoProfile -ExecutionPolicy Bypass -File ai_lab/scripts/run_document_campaign.ps1 -Stage paddle-vl -Corpus v1 -Split train -Device cuda -CachedCudaRuntime
powershell -NoProfile -ExecutionPolicy Bypass -File ai_lab/scripts/run_document_campaign.ps1 -Stage qwen-vl -Corpus v1 -Split train -Device cuda -CachedCudaRuntime
powershell -NoProfile -ExecutionPolicy Bypass -File ai_lab/scripts/run_document_campaign.ps1 -Stage qwen-vl -Corpus v2 -Split test -Device cuda -CachedCudaRuntime
powershell -NoProfile -ExecutionPolicy Bypass -File ai_lab/scripts/run_document_campaign.ps1 -Stage paddle-vl -Corpus v2 -Split test -Device cuda -CachedCudaRuntime -TableOnly -Name paddle-vl-v2-test-table-cuda
```

Sur un hôte GPU externe x86-64, transférer uniquement le code et les pièces
synthétiques autorisées. Configurer Docker avec NVIDIA Container Toolkit et
un pilote compatible CUDA 12.8, vérifier `nvidia-smi`, puis construire le worker
de base avec `docker build --target document-worker -t
stockpilot-documents-demo-document-worker backend`. Construire l’image CUDA
avec la commande précédente et monter le corpus, les scripts, le code labo,
le protocole, le modèle et la sortie comme dans `run_document_campaign.ps1`.
Exécuter `python /lab/scripts/benchmark_documents_v2.py /corpus/manifest.json
--stage qwen-vl --split test --gpu-layers 99 --model-path /models
--llama-runtime /opt/llama/llama-b13070 --protocol /config/protocol.json
--output /results/qwen-externe` dans ce conteneur avec `--gpus all`,
`--network none` et `PYTHONPATH=/app`. Aucun benchmark externe n’a été effectué.
[Script de lancement et montages](../ai_lab/scripts/run_document_campaign.ps1)

Les sorties complètes restent dans `ai_lab/results/phase_2a_2`. L’export publie
les mesures, erreurs et exemples de preuves. Les poids, caches et réponses
brutes restent hors Git.

```powershell
$Runs = @(
    'classic-v1-train-cpu', 'classic-v1-test-cpu', 'classic-v2-test-cpu',
    'ppocr-v1-train-cpu', 'ppocr-v1-test-cpu', 'ppocr-v2-test-cpu-final',
    'paddle-vl-v1-train-cuda', 'qwen-vl-v1-train-cuda',
    'qwen-vl-v2-test-cuda', 'paddle-vl-v2-test-table-cuda'
) | ForEach-Object { "ai_lab/results/phase_2a_2/$_.json" }
& $Py ai_lab/scripts/export_document_campaigns.py --output docs/phase_2a_2_results @Runs
```

## 20. Recommandation pour la phase 2A.3

**GO pour une qualification documentaire ciblée.** Reprendre le déterministe
amélioré comme référence et tester l’appariement des lignes sur des pièces
commerciales explicitement autorisées, avec un lot réservé par famille de
documents et une mesure opérateur du temps de correction. PP-OCRv5 offre un
comparateur sur les scans arabes. PaddleOCR-VL ciblé offre un comparateur
pour les tableaux difficiles, avec un contrôle de l’identité de la ligne
avant toute proposition. Toute intégration reste soumise aux seuils de
preuve, d’erreur critique et de latence, avec validation humaine.
