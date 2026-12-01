# Modules métier — Phases 1A, 1B et 1C

`stocks/` fournit emplacements, projections de soldes, registre immuable,
réservations, inventaires, seuils, imports initiaux et exports logistiques.
Les écritures passent par les services transactionnels ; aucune modification
directe des soldes via une API ou un futur agent IA. Voir `docs/STOCK_MANAGEMENT.md`.

`auth/` contient modèles utilisateurs/sessions, schémas, hachage/JWT, permissions,
accès aux données, services et routes. `catalog/` contient les référentiels produits,
conditionnements, codes, images et étiquettes, avec validation et audit transactionnel.
Les futurs modules conserveront cette séparation au premier cas d’usage utile.
`partners/` contient clients, fournisseurs et associations ; `transfers/` gère
fichiers CSV/XLSX, analyse sans écriture métier, lots privés et exécution confirmée.
Aucun module de stock, vente, transaction financière ou IA n’est ajouté en Phase 1B.
