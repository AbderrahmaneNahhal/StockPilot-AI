# Commandes synthétiques Phase 2D

Le corpus contient 432 scénarios fictifs, chacun matérialisé par une commande. Le catalogue Nacrel contient 64 SKU, issus de 16 familles de papeterie avec quatre variantes chacune. Les désignations catalogue et les alias fictifs ont été écrits indépendamment des messages. Les références `P2D-…` sont propres à ce corpus.

| Partition | Commandes | Lignes annotées | Commandes multilignes | Commandes non résolubles |
| --- | ---: | ---: | ---: | ---: |
| Développement | 112 | 128 | 16 | 44 |
| Calibration | 144 | 164 | 20 | 52 |
| Test | 176 | 200 | 24 | 60 |
| Total | 432 | 492 | 60 | 156 |

Chaque partition équilibre français, arabe, Darija latine et mixte. Les scénarios croisent désignations, références explicites ou partielles, formulations régionales, abréviations, fautes, ponctuation, plusieurs articles, quantités en chiffres arabes ou latins, conditionnements incompatibles ou manquants, et quantités contradictoires ou absentes. Deux familles d’inconnus couvrent le voisinage du catalogue et les produits hors domaine. Les parts de cas sont délibérément fixées par le générateur.

Le fichier JSONL conserve le message brut, la source de génération, la famille de formulation et une annotation par article. Les bornes Unicode début inclus et fin exclue pointent vers la preuve textuelle. Les champs `sku`, `quantity` et `packaging` décrivent le triplet prévu. Sur une ligne incompatible, le fichier conserve le conditionnement demandé comme preuve, même si le catalogue ne peut pas le fournir. Le champ `status` indique quand une proposition est impossible ou exige une clarification.

Les sources et les familles de formulation sont propres à chaque partition. Elles partagent un générateur, les primitives d’écriture quantité–unité et le catalogue. Le contrôle réutilise le vérificateur 2C.1 sur le texte normalisé et les quasi-doublons interpartitions, puis contrôle tous les offsets. Les labels proviennent du scénario généré, avec une vérification automatique et sans annotation indépendante. La campagne ne mesure aucune fréquence commerciale réelle. Une formulation abrégée du test illustre l’écart possible entre le produit prévu par le générateur et l’intention observable. [Analyse des erreurs](../../../../docs/PHASE_2D_REPORT.md#erreurs-et-strates)

La commande `python -m ai_lab.phase_2d.corpus` vérifie la reproduction à l’octet et refuse d’écraser un fichier existant qui diffère. Les données et empreintes du test restent celles du gel initial. [Manifeste](manifest.json)
