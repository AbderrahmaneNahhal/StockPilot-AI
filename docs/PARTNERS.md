# Clients et fournisseurs — Phase 1B

## Périmètre livré

Fiches clients et fournisseurs paginées, filtres, recherche, consultation,
création, modification versionnée, archivage/réactivation. Les noms et téléphones
ne sont pas uniques : seul le code métier identifie une fiche. Le code, de
2–64 caractères majuscules/chiffres/tirets/underscores, reste stable après création.
Les suggestions de doublons comparent nom normalisé et téléphone ; elles ne
fusionnent ni ne bloquent arbitrairement deux clients partageant des coordonnées.

Les coordonnées sont facultatives sauf le nom et le code ; ni téléphone marocain
ni format fiscal spécifique ne sont imposés. Les classifications sont des libellés
configurables, pas une taxonomie confirmée par l’entreprise. Les fiches fournisseurs
admettent un pays libre. Le modèle ne contient aucun solde ni transaction.

## Confidentialité et permissions proposées

Cette matrice est une proposition initiale, à confirmer sur le terrain :

| Fonction | ADMIN | STOCK_MANAGER | SALES_AGENT | CUSTOMER |
| --- | --- | --- | --- | --- |
| Clients, coordonnées des actifs | Oui | Non | Lecture | Non |
| Clients archivés | Oui | Non | Non | Non |
| Fiscalité, notes internes et conditions clients | Oui | Non | Non | Non |
| Créer/modifier/archiver/réactiver clients | Oui | Non | Non | Non |
| Fournisseurs et associations, prix de référence | Oui | Oui | Non | Non |
| Import/export produits et fournisseurs | Oui | Oui | Non | Non |
| Import/export clients | Oui | Non | Non | Non |
| Détail/confirmation/rapport d’un lot | Ses propres lots | Ses propres lots autorisés | Non | Non |

La lecture commerciale porte provisoirement sur tous les clients actifs et leurs
coordonnées utiles. Il n’existe pas encore d’affectation client/commercial : cette
restriction par portefeuille devra être précisée avant exploitation. Les champs
confidentiels sont exclus des schémas de réponse SALES_AGENT côté API, en plus
des restrictions de navigation. CUSTOMER reste limité au profil de connexion.

## Fiche client et compte utilisateur

Cardinalité **0..1 ↔ 0..1** : une fiche peut ne pas avoir de compte ; un compte
CUSTOMER peut être associé à une seule fiche. Ce choix simple évite les ambiguïtés
d’isolation avant le B2B. Plusieurs contacts de connexion pour la même entreprise
pourront nécessiter une table d’habilitations dans une phase ultérieure.

Aucun compte n’est créé par une fiche ou par un import. L’administration recherche
un utilisateur existant puis choisit un compte CUSTOMER. Le service et les triggers
PostgreSQL empêchent une association à un utilisateur interne, y compris si son
rôle est modifié ensuite. Détacher la fiche avant un passage à un rôle interne.
Associer une fiche ne réactive pas un compte désactivé et n’ouvre aucun espace B2B.

Les modes de paiement sont des libellés facultatifs. Plafond de crédit Decimal
non négatif, devise MAD par défaut et délai en jours ne sont que des références.
Ils ne déclenchent ni créance, ni échéancier, ni blocage commercial automatique.

## Associations produits-fournisseurs

`ProductSupplier` conserve fournisseur, produit, référence/désignation, unités,
prix de référence Decimal, devise, minimum de commande et délai estimé. Plusieurs
références peuvent exister pour un même couple produit/fournisseur. Une référence
non vide normalisée est unique chez ce fournisseur, même sur des produits différents.
Le couple produit/fournisseur/référence vide ne peut pas être dupliqué.

Un prix exige son conditionnement ; un minimum exige son unité fournisseur. Les
deux doivent appartenir au même produit, garantie par les services et des clés
étrangères composites PostgreSQL. Il peut y avoir zéro ou un fournisseur préféré
actif par produit. Ce choix est configurable fiche par fiche, sans fournisseur
imposé automatiquement. Une association s’archive par modification de son statut.

La fiche fournisseur affiche les produits associés actifs dans la relation,
paginés côté serveur. Les écritures sensibles utilisent un numéro de version :
une modification périmée renvoie 409 au lieu d’écraser une modification récente.

## Référence provisoire héritée

`products.supplier_reference` reste présent, sans modification de ses valeurs.
La migration ne devine aucun fournisseur et ne crée aucune association à partir
d’une référence isolée. Procédure de rapprochement :

1. Ouvrir la fiche produit et relever sa référence provisoire.
2. Identifier le fournisseur réel avec le grossiste.
3. Créer/retrouver sa fiche fournisseur, puis une association produit-fournisseur
   avec cette référence et le conditionnement connu.
4. Contrôler les doublons et le prix de référence avant enregistrement.

L’ancien champ reste conservé pour audit et compatibilité ; sa suppression
nécessiterait une décision et une migration sans perte explicitement justifiées.
Les nouveaux exports/imports peuvent transporter ce champ provisoire sans
inventer d’association.

## Démonstration facultative

```powershell
docker compose exec backend python -m app.cli seed-partners --confirm-fictitious
```

Génère de façon idempotente 15 clients et 8 fournisseurs préfixés `[FICTIF]`,
sans vraies coordonnées. Associe plusieurs fournisseurs uniquement aux produits
déjà marqués de démonstration (`is_demo`). Ne modifie pas les produits réels,
ne crée aucun compte ni transaction. Aucun jeu de démonstration n’est appliqué
automatiquement au démarrage ou pendant les validations sur la base principale.
