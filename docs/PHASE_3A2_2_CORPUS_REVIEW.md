# StockPilot AI · Revue qualitative du corpus 3A.2.2

**Draft-2 prêt pour relecture humaine. Activation non autorisée.** La proposition contient 83 documents fictifs de fournitures scolaires et bureautiques sur les neuf sous-familles existantes. Elle diversifie les règles, les exemples et les structures. Les fichiers de draft-1 et leurs empreintes ont été conservés intégralement. [Manifeste draft-2](../ai_lab/datasets/synthetic/phase-3a22-draft-2/manifest.json) · [Brouillons](../ai_lab/datasets/synthetic/phase-3a22-draft-2/)

## Longueur et contenu

| Mesure | Draft-1 | Draft-2 |
| --- | ---: | ---: |
| Documents | 74 | 83 |
| Mots au total | 3 317 | 14 237 |
| Mots par document, min / médiane / max | 21 / 48 / 58 | 41 / 111 / 590 |
| Tokens E5 par document, min / médiane / max | 44 / 84 / 101 | 69 / 203 / 913 |
| Documents de 1 à 120 tokens | 74 | 18 |
| Documents de 121 à 300 tokens | 0 | 38 |
| Documents de 301 à 480 tokens | 0 | 9 |
| Documents de 481 à 720 tokens | 0 | 9 |
| Documents au-delà de 720 tokens | 0 | 9 |
| Politiques r2 avec plus de 240 tokens entre la clause et son exception | 0 | 18 |

Les longueurs ont été mesurées localement avec Tokenizers 0.22.2 et le fichier E5-small épinglé, SHA‑256 `0b44a9d7b51c3c62626640cda0e2c2f70fdacdc25bbbd68038369d14ebdf4c39`. Le compte du document entier inclut le préfixe `passage: ` et les tokens spéciaux, sans troncature. Le compte de l’intervalle clause–exception exclut ces tokens. Les **18 documents de plus de 480 tokens** se répartissent entre 9 en français, 3 en arabe, 3 en Darija latine et 3 en langue mixte. Chaque partition planifiée en contient six. Les mesures décrivent la matière disponible pour comparer les fenêtres. Le découpage réel et ses budgets de métadonnées relèvent de la campagne ultérieure. [Mesures par document](phase_3a2_2_corpus_review/comparison.json)

Les documents courts servent au repérage et à l’identification. Les neuf nouvelles procédures décrivent des contrôles propres à chaque famille. Les politiques longues intercalent articles, cas pratiques, annexes ou tableaux entre la règle et son exception. Les règles distinguent film transparent et scellé interne, lot recomposé et complet, personnalisation, défaut lors de la remise, preuve de la ligne d’achat et circuit de commande. Les deux contradictions voulues et les neuf révisions non applicables sont repérées par identifiant. [Inventaire des scénarios](../ai_lab/datasets/synthetic/phase-3a22-draft-2/review.json)

Les catalogues décrivent **43 variantes fictives**, contre 18 références repères dans draft-1, avec cinq à six variantes proches pour les cahiers, ramettes, stylos et classeurs. Les tableaux enrichissent les formats, pages, réglures, grammages, pointes, couleurs et capacités. Le Business Service reste la source de l’unité de vente, du facteur de conversion et de la disponibilité.

## Indépendance et quasi-doublons

| Comparaisons dans une même langue entre partitions planifiées | Draft-1 | Draft-2 |
| --- | ---: | ---: |
| Politiques r2 comparées | 108 | 108 |
| Politiques r2 à similarité ≥ 95 % | 24 | 0 |
| Politiques r2 à similarité ≥ 85 % | 65 | 0 |
| Tous types de documents comparés | 523 | 724 |
| Tous types de documents à similarité ≥ 95 % | 92 | 0 |
| Tous types de documents à similarité ≥ 85 % | 229 | 0 |

La comparaison applique `difflib.SequenceMatcher` sans `autojunk` au texte canonique, après suppression des blancs aux extrémités. Les nombres et les formulations d’origine restent dans les textes. Pour le contrôle élargi, une borne supérieure écarte les paires qui ne peuvent atteindre 85 %. La similarité maximale des politiques r2 de draft-2 est de **68,3 %**. Ce diagnostic mesure la répétition rédactionnelle. Il ne permet pas de conclure sur la présence ou l’absence de fuites dans les futurs jeux.

Les **54 paires de traductions légitimes** et les **neuf paires de révisions** restent à l’intérieur de leur partition. Les familles, lignées et groupes de traductions conservent l’affectation initiale, trois composantes par partition. Aucun document de même langue n’a d’empreinte canonique identique entre partitions. Un contrôle séparé repère huit blocs de prose communs dans draft-2, dont les mentions de confirmation métier et les renvois à la politique. Les notices arabes similaires repérées lors de la mise au point ont été remplacées par des instructions propres aux articles, avant la mesure finale. [Passages communs et paires comparées](phase_3a2_2_corpus_review/comparison.json)

Reproduire l’analyse avec `ai_lab/phase_3a2_2/review_drafts.py --out comparaison.json`, en utilisant le tokenizer local vérifié et Tokenizers 0.22.2. La validation du regroupement des futurs scénarios et questions reste à faire une fois les annotations disponibles. [Script reproductible](../ai_lab/phase_3a2_2/review_drafts.py)

## Autorité et compatibilité de l’ingestion

Les **neuf FAQ** passent de `authoritative=true` à `false`. Draft-2 emploie l’autorité `information-<famille>` et `authoritative=false` pour les 36 sources informatives, FAQ, catalogues, notices et procédures réunis. Seule la version de référence de chaque groupe de politiques porte `authoritative=true`. Les traductions éclairent cette version. Un document informatif ou une traduction ne décide pas de la politique applicable.

**Un blocage applicatif subsiste avant toute activation.** Le validateur impose exactement une source `authoritative=true` par groupe, y compris pour une FAQ sans traduction. Les 83 documents passent individuellement les contrôles de structure, d’ancres et d’empreintes. La validation du manifeste entier échoue sur les **36 groupes informatifs**. Le contrôle de revue isole cette contrainte en mémoire, sans modifier les fichiers. La correction à instruire séparément concerne le validateur de manifeste. Elle doit distinguer les groupes informatifs sans autorité normative des groupes de politiques avec une seule référence faisant foi, tout en conservant les contrôles de langue, révision et ACL. Aucun changement d’ingestion ou de retrieval n’a été réalisé dans cette revue. [Preuve du contrôle](phase_3a2_2_corpus_review/authority-check.json) · [Validateur actuel](../services/ai/ai_service/retrieval/corpus.py)

## Décision et relecture

Le contenu est **rédigé avec assistance IA et assemblé par script**. Les délais chiffrés sont concordants dans les quatre versions r2 de chaque famille. Les conditions de preuve, de canal, d’état, d’exception et de défaut ont été rédigées dans des champs parallèles. Leur équivalence complète, la fluidité de la Darija et les négations restent à confirmer humainement, en particulier dans les cas pratiques locaux. [Passages et contrôles à relire](phase_3a2_2_corpus_review/HUMAN_REVIEW.md)

La comparaison de revue vérifie les empreintes originales, les versions canoniques NFC/LF et les liens d’exception. Les **77 fichiers de draft-1**, les **164 empreintes historiques** et les artefacts gelés de la Phase 2D concordent. Le protocole et le plan gelés sont préservés. Le corpus reste en état `draft`. Aucun jeu H ou G, test final ou résultat de campagne n’a été produit. AUD‑11 reste ouvert.
