# Collecte et annotation des données

## Guide pour le propriétaire du commerce

1. Choisir un petit lot de factures, bons de livraison, commandes et photos
   qui représente les situations courantes et quelques cas difficiles.
   Inclure commandes FR, arabe, Darija écrite en lettres latines et
   messages qui mélangent les langues. Pour WhatsApp, copier uniquement le
   message de commande autorisé et le déposer localement.
2. Pour chaque produit retenu, noter la référence exacte, les noms usuels
   et les conditionnements vendus. Photographier séparément la face
   lisible, le code et les variantes. Inclure des unités, boîtes et cartons
   faciles à confondre.
3. Masquer noms de personnes, numéros, adresses, informations de paiement
   et tout détail inutile, y compris s’ils sont visibles sur une image.
   Déposer les copies dans le dossier privé convenu, sans envoyer de pièces
   à un outil IA, un espace partagé public ou un service externe.
4. Indiquer la source, le canal, la date et l’autorisation accordée.
   Pour une commande ambiguë, conserver la formulation et indiquer la
   demande de clarification nécessaire. Consigner séparément la quantité
   commandée, servie, retournée ou manquante quand elle est connue.

## Formats et droits

Un lot contient un manifeste JSON versionné, un JSONL UTF-8 et, si
disponibles, des pièces PDF ou images référencées par chemin relatif et
SHA-256. Le manifeste décrit l’identifiant du lot, sa version, la version
d’annotation, le but, la provenance, l’autorisation, l’échéance de
rétention, la pseudonymisation, l’empreinte du JSONL et la référence de la
revue qualité. Les lots réels sont placés dans `ai_lab/datasets/private/`.
Les références de la table de correspondance et les sources brutes sont
conservées séparément avec des droits plus restreints. Les fixtures
publiées ont l’origine `synthetic`.

Chaque ligne déclare `id`, `kind`, `language`, `split`, `origin`,
`source_ref`, `group_id`, `leakage_keys`, `data` et, si utile, `assets`.
Utiliser `fr`, `ar`, `ary-latn`, `mixed` ou `und`. Les quantités et
facteurs sont des chaînes décimales. Les dates incluent le fuseau.

| Catégorie | Contenu et annotation |
| --- | --- |
| `document` | Facture, bon ou liste photographiée. Référencer la page, la transcription, les lignes annotées et leur preuve dans le texte. Conserver également la boîte sur l’image quand elle est disponible. Grouper les pages et duplicatas de la pièce. Reporter les mentions non lisibles et les lignes hors catalogue. |
| `order` | Canal, texte source conservé avant normalisation, référence de la conversation pseudonymisée et lignes attendues. Annoter les preuves par offsets Unicode début inclus / fin exclue, puis le statut `resolved`, `ambiguous` ou `not_in_catalog`. Pour une ligne résolue, préciser SKU, quantité, unité et conditionnement univoque. |
| `product` | SKU, description, références fournisseur, alias et facteurs par conditionnement. Référencer les images par séance et cadrage. L’origine d’un alias de correction doit pointer vers la révision humaine qui l’a approuvé. |
| `event` | Commande, vente, rupture, retour ou tournée. Enregistrer le moment de survenue et de saisie, le SKU et le conditionnement selon le type, l’emplacement et la quantité observée. Tracer les corrections et les liens entre événements avec leurs références pseudonymes. |

## Découpage et contrôle qualité

- `train` sert à adapter un modèle et à construire le lexique appris.
  `validation` sert à choisir modèle, fusion et prompts. `calibration`
  fixe les seuils de risque une fois le modèle gelé. `test` est verrouillé
  jusqu’à la comparaison finale.
- Grouper par source et doublon avant découpage. Fournir dans
  `leakage_keys` les groupes pertinents pour l’expérience, par exemple
  fil de conversation, gabarit, fournisseur, famille de variantes ou
  séance photo. Une référence catalogue connue peut être indexée dans
  un scénario déclaré. Les requêtes du test et leurs corrections
  restent hors apprentissage. Ajouter un scénario avec SKU nouveaux
  et un autre avec produits réellement absents.
- Détecter copies textuelles, fichiers identiques et quasi-doublons
  visuels ou linguistiques. Contrôler EXIF et pixels, et faire relire
  indépendamment SKU, unités, quantités et ambiguïtés. Déclarer
  le taux d’accord, les champs manquants et les cas exclus par strate.
- Pour l’historique, utiliser des blocs chronologiques disjoints. Une
  information saisie après la coupure reste indisponible à la
  décision simulée. Les événements fictifs demeurent identifiables.
- Geler les empreintes des fichiers, les règles d’annotation et les
  versions du catalogue et du split. Toute correction du jeu de test
  ouvre une version et une campagne distinctes.

Le validateur vérifie les champs minimaux, autorisations déclarées,
empreintes, chemins, quantités, offsets, groupes et chronologie des
événements. La qualité des annotations, les similitudes non exactes et
l’efficacité du masquage sont contrôlées par la revue.
