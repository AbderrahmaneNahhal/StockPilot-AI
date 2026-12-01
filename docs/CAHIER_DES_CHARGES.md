# Cahier des charges — StockPilot AI

## Contexte et problématique

Le projet vise un grossiste en fournitures scolaires et bureautiques à Derb Omar,
Casablanca. L’activité nécessite une vision fiable des produits, des deux dépôts,
du camion et des opérations commerciales. Les commandes arrivent par WhatsApp,
téléphone ou papier ; l’historique est principalement papier. La solution reste
spécialisée dans ce secteur : elle ne vise pas un ERP généraliste.

## Faits recueillis auprès du grossiste

- Plus de 4 000 références, dont certaines sans code-barres.
- Vente principalement par boîte et carton, deux dépôts et un camion commercial.
- Le chauffeur exerce généralement aussi le rôle de commercial.
- Le camion emporte des commandes confirmées et du stock pour ventes directes.
- Prix variables par client, quantité et accord commercial ; comptant et crédit.
- Retours clients pouvant entraîner des remboursements.
- Difficultés de suivi des stocks, marchandises en camion et retours.
- Souhait d’un catalogue en ligne permettant aux clients de commander.

Ces faits viennent du brief utilisateur. Aucun historique de transactions ni
document commercial réel n’a été fourni pour cette initialisation.

## Objectifs et périmètre fonctionnel cible

| Domaine | Fonctionnalités prévues | Phase principale |
| --- | --- | --- |
| Produits | Catégories, marques, variantes, SKU, images, codes fabricants et internes, étiquettes, import CSV/Excel, recherche | 1, puis 2 pour la vision |
| Conditionnements | Boîtes/cartons, facteurs par produit, conversions contrôlées | 1 |
| Stocks | Deux dépôts et emplacement mobile, physique/réservé/disponible/non commercialisable, mouvements, inventaires, seuils et écarts | 1 et 7 |
| Partenaires | Clients et fournisseurs | 1 |
| Commerce | Devis, commandes, achats, ventes, factures, bons de livraison, prix négociés et historiques | 6 |
| Paiements | Comptant, crédit, paiements partiels, créances et encaissements en MAD | 6 |
| Distribution | Préparation, chargement, livraisons, vente directe, retours, rapprochement et clôture | 7 |
| Retours | Lien à la vente, contrôle d’état, retour fournisseur, remboursement et ajustement des créances | 6 et 7 |
| B2B | Authentification client, catalogue, prix autorisés, panier, commandes et suivi | 8 |
| Décisionnel | Prévisions, saisonnalité, réapprovisionnement, chargement et anomalies | 9 |

## Axe académique IA

L’IA est un axe central de la cible, absent de la Phase 0 mais prévu dès les
frontières d’architecture. La priorité académique suit les phases 2 à 5.

**Vision et multimodalité :** OCR/VLM pour factures image/PDF, extraction des
références, quantités, prix et totaux ; validation humaine avant intégration.
Recherche visuelle et identification assistée : proposer des candidats avec un
niveau de confiance, demander une confirmation lorsque la preuve est insuffisante.

**Génération textuelle :** fournisseur LLM configurable, RAG sourcé sur documents
autorisés, préparation de devis/rapports et extraction de commandes depuis des
messages WhatsApp copiés ou importés manuellement. Aucune intégration automatique
à WhatsApp n’est promise. Les montants, stocks et créances viendront des services
métier, jamais d’une génération non vérifiée.

**Agents :** LangGraph et MCP pourront orchestrer la préparation de devis,
l’analyse des stocks/tournées, le réapprovisionnement et les rapports. Les agents
n’auront aucun accès direct en écriture à la base. Les opérations sensibles
suivront les services, autorisations et validations humaines.

**Évaluation prévue :** jeu annoté et anonymisé, exactitude d’extraction par champ,
cohérence des totaux, pertinence des candidats visuels, justesse des réponses et
sources RAG, refus hors périmètre et absence de fuite entre clients. Mesurer
latence et coût sur CPU/API ; aucune valeur de performance n’est annoncée ici.
Les modèles prédictifs attendront des historiques suffisants ; les données
synthétiques seront explicitement identifiées.

## Livraison actuelle : Phases 1A, 1B et 1C

La Phase 0 est conservée. La Phase 1A livre authentification JWT/Argon2id,
sessions révocables, RBAC, administration des utilisateurs et profil, catalogue
produits/catégories/marques, conditionnements, conversions, codes-barres et
étiquettes Code 128, recherche/pagination serveur et images privées.
La Phase 1B ajoute clients et fournisseurs, associations multiples au catalogue,
prix et conditions de référence facultatifs, imports prévalidés CSV/Excel et
exports filtrés. Le champ fournisseur provisoire reste conservé sans attribution
arbitraire. La Phase 1C livre la logistique décrite dans [STOCK_MANAGEMENT.md](STOCK_MANAGEMENT.md) : emplacements, quantités par état, réservations, transferts et inventaires.
Les modules hors périmètre restent « À venir » : aucun achat,
vente, encaissement, créance ni modèle IA n’est implémenté. Les classifications,
plafonds, modes de paiement et règles de délégation sont des propositions à valider.

## Contraintes non fonctionnelles

Monolithe modulaire, API `/api/v1`, types monétaires décimaux et devise MAD,
transactions fiables, traçabilité et idempotence des opérations de stock futures.
Développement Windows, Python 3.11, Node compatible Vite, CPU Intel i7 sans GPU
NVIDIA requis. Docker Compose pour le développement. Aucun fournisseur IA payant
obligatoire. Validation backend, isolation client et journalisation des futures
opérations sensibles ; secrets par environnement et données réelles hors Git.

## Hypothèses et décisions métier à valider

| Sujet | Proposition ou question ouverte |
| --- | --- |
| Unité de référence | Boîte par défaut, autres conditionnements configurables ; facteurs par produit à recueillir, pièces non vendues dans cette phase |
| Retours | Circuit de contrôle, états autorisés, responsable et destination physique |
| Réservations | Moment de réservation/libération, durée, priorités et autorité de dérogation |
| Crédit | Plafonds, échéances, règles de blocage et remboursement après paiement partiel |
| Rôles | ADMIN, STOCK_MANAGER, SALES_AGENT, CUSTOMER implémentés selon la matrice Phase 1A ; validation terrain des délégations à poursuivre |
| Commerce | Fiscalité, TVA, numérotation, documents et arrondis à confirmer avant facturation |
| Historique | Qualité, volume et méthode de reprise des documents papier à évaluer |
| Mobile | Durée hors connexion et résolution des conflits stock/prix/droits à définir |
| Langues et accès | Français demandé pour l’interface ; autres langues, hébergement et comptes à confirmer |
| Code interne | SP- suivi de 12 caractères hexadécimaux, unicité PostgreSQL ; Code 128, sans prétention GS1 |

## Acceptation

Le backend démarre, Swagger répond, health renvoie 200 et ready renvoie 200
uniquement après une requête SQL réussie (sinon 503). Migrations configurées,
frontend compilable et responsive, communication API réelle, PostgreSQL connecté,
Compose opérationnel, tests essentiels exécutés et documentation présente.
Les résultats simulés en tests ne remplacent pas la vérification PostgreSQL réelle.
L’état de chaque critère est consigné dans le rapport de livraison.
