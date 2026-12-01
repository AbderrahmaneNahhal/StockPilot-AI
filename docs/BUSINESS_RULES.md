# Règles de gestion — livraisons et cible

Les règles ci-dessous viennent du brief ou sont des propositions techniques
explicitement marquées. La Phase 1A implémente authentification et catalogue,
conditionnements, conversions, codes et images. La Phase 1C applique les règles
de stock et réservation détaillées dans [STOCK_MANAGEMENT.md](STOCK_MANAGEMENT.md).
Ventes, tournées commerciales et retours clients restent une cible, sans transaction commerciale livrée.

## Référentiels et échanges — livrés en Phase 1B

Clients et fournisseurs ont un code unique stable, des coordonnées facultatives,
un statut actif/archivé et une version pour les modifications concurrentes. Les
noms et téléphones partagés ne sont pas des contraintes d’unicité. Les classifications
sont libres ; les exemples commerciaux ne sont pas présentés comme des règles confirmées.

Un client peut avoir zéro ou un compte CUSTOMER, et réciproquement. Aucune fiche
ni import ne crée de compte automatiquement. Les notes/conditions fiscales et de
crédit sont réservées à ADMIN ; le commercial lit seulement les coordonnées des actifs.
Les plafonds et délais sont des références, sans solde ni calcul de créance.

Les associations produits-fournisseurs sont multiples, avec référence unique
normalisée chez un fournisseur et prix rattaché à son conditionnement. La
référence fournisseur provisoire existante reste conservée, sans rapprochement automatique.

Un import a un aperçu privé, une expiration et une confirmation explicite. La
prévisualisation n’écrit pas de données métier. Les erreurs bloquent le lot ; les
noms proches avertissent sans fusion. Une transaction applique le lot intégralement
ou annule ses écritures. Les champs stables, images, codes internes et statuts
existants ne sont pas modifiés implicitement. Les permissions, formats et hypothèses
sont détaillés dans [PARTNERS.md](PARTNERS.md) et [IMPORT_EXPORT.md](IMPORT_EXPORT.md).

## Produits et conditionnements

SKU identifiables, code fabricant lorsqu’il existe, code interne unique lorsqu’il
manque. Un code interne n’est pas un identifiant officiel GS1. Plusieurs produits
ne peuvent partager un même code interne. Le format et l’unicité des codes
fabricants par variante restent à confirmer.

Boîte et carton sont des conditionnements ; les facteurs sont configurables par
produit et strictement positifs. Décision Phase 1A : référence boîte proposée
par défaut, exceptions configurables par produit, exactement une référence active
de facteur 1 et conversions directes vers cette référence. Pas de vente à la pièce.
La suite du modèle stock demeure à préciser : unité de base explicite par SKU,
quantités converties avant mouvement, conservation du conditionnement vendu et
du facteur utilisé dans l’historique. Une modification de facteur ne doit pas
réinterpréter une ancienne vente. Les quantités de conditionnements sont des entiers
positifs en Phase 1A ; les fractions de facteurs représentent des exceptions à confirmer.

Exemple **fictif uniquement** : 1 carton = 10 boîtes, 1 boîte = 12 unités ;
2 cartons = 240 unités. Ces facteurs ne décrivent aucun produit réel du grossiste.

## Stocks et emplacements

Les deux dépôts et le camion sont des emplacements de stock. Un chargement
camion est un transfert : débit de l’emplacement source et crédit du camion
dans la même transaction. Le stock global reste identique. Seule une sortie
définitive justifiée diminue le stock global : vente livrée, retour fournisseur,
perte validée, etc. Le moment exact de sortie commerciale sera confirmé en Phase 6.

Convention implémentée en 1C : `physique = commercialisable + endommagé + quarantaine`
et `disponible = commercialisable - réservé`. Le réservé est inclus dans le
commercialisable ; les états non commercialisables restent physiquement localisés.
Ne jamais compter deux fois une quantité endommagée et réservée.

Chaque mouvement livré conserve identifiant, produit, quantité de référence, source,
destination, type, motif, document d’origine, horodatage et acteur. Les inventaires
produisent des ajustements justifiés ; aucune réécriture silencieuse de l’historique.
Un mouvement validé se corrige par une contrepassation liée à l’original.

## Concurrence et idempotence

Les services 1C contrôlent disponibilité et réservations sous transaction SQL,
avec verrouillage cohérent des emplacements/produits et contraintes en base.
Un transfert doit réussir intégralement ou être annulé intégralement.
Implémentation : clé d’idempotence unique par opération, empreinte de la requête,
rejeu identique renvoyant le même résultat ; même clé avec contenu différent
refusée. Les retries et synchronisations mobiles ne doivent pas doubler le stock,
les ventes ou les encaissements futurs. Les tests concurrents sont exécutés avec
deux connexions PostgreSQL dans une base exclusivement dédiée, sans SQLite.

## Réservations et tournées

Le stock réservé à une commande est distingué du stock libre en camion.
Le commercial ne peut consommer la réservation d’une autre commande sans
autorisation explicite et traçable. Les règles de libération et dérogation sont
à confirmer. Le chargement ne vaut ni vente ni encaissement.

La tournée suivra préparation, chargement, livraison des commandes existantes,
ventes directes, encaissements et retours. Les invendus reviennent par transfert.
À la clôture, rapprocher stock physique et théorique, identifier et justifier
les écarts, puis valider les ajustements selon le rôle autorisé.

## Prix, ventes et créances

Prix variables selon client, quantité et accords ; conserver le prix effectivement
pratiqué et ses conditions dans la vente. Devise MAD par défaut, Python `Decimal`
et PostgreSQL `NUMERIC`, jamais des flottants pour les calculs financiers.
Précision, arrondis, TVA et ordre de priorité des règles de prix restent à valider.

Ventes comptant ou crédit, paiements partiels et historique des encaissements.
Une vente et un paiement sont des faits distincts. Aucun remboursement ni
ajustement de créance ne doit être déduit sans référence au document et aux
paiements d’origine. Règles d’échéance et limites de crédit à confirmer.

## Retours

Retour client relié à la vente originale, quantités cumulées contrôlées pour éviter
de dépasser les quantités vendues. Conserver motif, date, acteur et état constaté.
Le retour physique, l’avoir éventuel et le remboursement sont liés mais distincts.

Un produit retourné ne redevient pas commercialisable automatiquement. Il attend
un contrôle et une décision explicite ; circuit de quarantaine et responsabilité
à valider. Les retours fournisseur, produits endommagés et invendus camion ont
des justifications et des effets de stock différents. Un invendu transféré n’est
pas un retour commercial client et ne crée pas automatiquement un remboursement.

## Accès et IA

Un client n’accède jamais aux prix négociés, commandes ni créances d’un autre.
L’identité client vient de l’authentification serveur, pas d’un identifiant libre
fourni au frontend. Administrateur, gestionnaire de stock, commercial et client
sont les rôles implémentés selon la [matrice Phase 1A](AUTHENTICATION.md).
Les délégations terrain restent à confirmer ; le client n’accède qu’à son profil
tant que l’espace B2B n’est pas livré.

Toute donnée structurée citée par l’IA vient d’un service fiable. Aucun agent
n’écrit directement en base. Propositions de devis, commandes et extractions
documentaires passent par validation humaine selon la sensibilité. La recherche
visuelle propose des candidats, avec abstention si confiance insuffisante.
Les seuils de confiance et critères d’approbation feront l’objet d’une validation.
