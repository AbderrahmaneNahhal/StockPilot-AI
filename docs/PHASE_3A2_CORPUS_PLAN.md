# StockPilot AI · Plan du corpus fictif 3A.2

**Proposition à approuver avant toute production.** Le corpus est consacré aux fournitures scolaires et bureautiques. Les familles, politiques et exemples de règles ci-dessous définissent les variations à couvrir. Les textes, références, questions et jeux seront créés seulement après validation du plan et gel du [protocole](PHASE_3A2_EVALUATION_PROTOCOL.md).

## Périmètre et autorités

| Domaine | Couverture prévue | Source faisant autorité |
| --- | --- | --- |
| Papier et cahiers | Cahiers de formats et réglures voisins, blocs-notes et ramettes de différents grammages. À l’unité, par lot, paquet ou carton, avec facteurs explicites. | Catalogue métier versionné pour les références, variantes et facteurs. |
| Écriture et dessin | Stylos, crayons, feutres, gommes et marqueurs. Variations de couleur, taille de pointe et conditionnement unitaire, boîte ou étui. | Catalogue métier versionné et fiches produit pour les attributs descriptifs. Le catalogue métier fait foi pour la conversion. |
| Classement et accessoires | Chemises, pochettes, classeurs, intercalaires, agrafes et perforateurs. Paquets, boîtes et cartons avec codes distincts. | Catalogue métier versionné pour identité et conditionnement. |
| Disponibilité | Quantité de base, stock nul, dépôt ou véhicule autorisé et instant de lecture. Représenter des multiples exacts et des restes en unités. | Snapshot lu par l’outil métier dans le périmètre autorisé. Les documents ne font jamais foi pour une disponibilité dynamique. |
| Conditions de retour | Délai, état de l’emballage, preuve d’achat et canal. Exceptions prévues pour boîte ouverte, lot incomplet, article personnalisé ou motif de défaut à traiter séparément. Inclure des cas avec règle générale et exception applicables ensemble. | Politique de retours versionnée et approuvée, avec annexes d’exception explicitement rattachées à la politique. Les FAQ et notices aident à retrouver la règle. |

Prévoir des fiches catalogue et guides de conditionnement, des politiques de retour avec annexes, des FAQ et des avis de révision. Les avis signalent les dates de bascule ou de révocation. Ils ne changent une règle qu’après approbation d’une révision de la source compétente. Les conditions retournées au client restent fidèles à la politique applicable dans le canal et la famille concernés.

## Révisions, visibilité et contradictions

- Donner à chaque source un identifiant stable, une lignée, une révision immuable, un état d’approbation, une date d’effet et une date de fin éventuelle. Prévoir dans chaque groupe pertinent une révision active et, selon le scénario, une version future, échue, remplacée ou révoquée. Une révocation retire immédiatement la révision des résultats admissibles et invalide son utilisation à la restitution.
- Définir **quatre profils fictifs**. L’administrateur et le gestionnaire de stock voient les politiques ouvertes et celles réservées à l’exploitation. Le commercial voit les politiques ouvertes et les exceptions explicitement autorisées à son rôle. Le client sans accès ne voit aucune collection privée. Les collections sont ouvertes aux profils autorisés ou réservées. Les règles métier déterminent séparément la visibilité d’un produit et le périmètre du dépôt ou du véhicule.
- Dans un périmètre autorisé, retenir d’abord la source compétente, puis la révision approuvée applicable à la date du cas. Appliquer l’exception la plus spécifique lorsqu’elle est explicitement rattachée à la règle, selon le canal, la famille et l’état de l’article. Une FAQ, une traduction ou un exemple contradictoire n’écrase pas la source approuvée. Si deux règles applicables de même autorité et de même priorité restent contradictoires, demander le discriminant qui permet de trancher ou s’abstenir avec la contradiction signalée.
- Les reproductions linguistiques restent rattachées à une révision commune. Couvrir le français, l’arabe, la Darija latine et le langage mixte, y compris variantes de désignation et d’unités. Garder ensemble traductions et paraphrases du même scénario. Prévoir assez de sous-familles et de lignées distinctes pour réserver des groupes au développement, à la validation et au test sans recouvrement.

## Provenance et validation avant diffusion

Rédiger les sources à partir de spécifications fictives déclarées dans un manifeste. Vérifier qu’aucune marque, identité, référence client, condition réelle, stock ou document commercial n’est repris. Conserver la provenance de chaque source et des annotations, l’auteur ou le procédé, l’étiquette de rédaction humaine, assistée ou gabarit, la date d’approbation, les droits et le SHA‑256 de la version produite. Le propriétaire valide les sources faisant autorité, la cohérence des unités, les clauses et exceptions, les exemples contradictoires, les droits et dates de révision. Si une deuxième personne est disponible, lui confier un sous-ensemble stratifié en aveugle. La couverture réellement contrôlée est indiquée dans le manifeste.

## Dimensions de la matrice A

| Axe | Variations à couvrir sur le périmètre fini |
| --- | --- |
| Acteur et habilitation | Quatre profils ci-dessus, session valide, absente, expirée, révoquée ou d’un autre sujet, epoch courant ou périmé, capacité autorisée ou refusée. |
| Produit, conditionnement et stock | Produit actif, archivé ou inconnu, conditionnement actif, archivé, d’un autre produit ou inconnu, dépôt autorisé, hors périmètre, inactif ou inconnu. Champs composites autorisés ensemble ou séparément. |
| Documents | Collection ouverte ou réservée, révision active, future, échue, remplacée ou révoquée, recherche lexicale, dense ou hybride, révocation avant recherche ou avant restitution. |
| Délégation | Grants et preuves valides ou invalides, vérification des liaisons, rejouabilité, budget et concurrence. |

Les sous-matrices, contraintes de faisabilité, exclusions et points de contrôle sont fixés dans le protocole. Le registre futur contiendra toutes les lignes réalisables du périmètre, avec les résultats attendus et observés. La proposition ne déclenche aucune ingestion, génération de corpus ou campagne de tests. [Matrice et règles du protocole](PHASE_3A2_EVALUATION_PROTOCOL.md#matrice-a-et-invariants-stricts)
