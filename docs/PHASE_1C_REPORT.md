# StockPilot AI — Rapport de livraison Phase 1C

Date de référence : **30 novembre 2026**. Version **0.4.0**.
La Phase 1A est validée manuellement par le propriétaire. La recette utilisateur
combinée 1B/1C reste à exécuter. Aucune Phase 2 commencée, aucun commit ni push.

## 1. Résumé du travail réalisé

Emplacements configurables, stocks locaux/globaux, registre immuable, entrées et
sorties, transferts internes multi-produits, stock camion, réservations avec
libération/expiration contrôlée, dommages/quarantaine/récupération/destruction,
inventaires partiels, seuils/alertes, import initial compté, exports CSV/Excel,
bons imprimables et indicateurs logistiques calculés. Aucun stock ni partenaire
fictif n’a été injecté dans la base principale.

## 2. Architecture mise en place

Monolithe existant conservé. Module `backend/app/modules/stocks/` : modèles,
schémas Pydantic, services transactionnels, requêtes paginées, import et routes.
Réutilisation auth/RBAC, catalogue/conditionnements/codes et moteur de fichiers
et lots privés Phase 1B. React utilise le même client HTTP authentifié.
Les valeurs décimales API sont des chaînes ; aucune quantité persistée en float.

## 3. Modèle relationnel actualisé

Neuf tables : `stock_locations`, `stock_balances`, `stock_operations`,
`stock_movements`, `stock_reservations`, `stock_reservation_events`,
`stock_inventories`, `stock_inventory_lines`, `stock_thresholds`.
Le diagramme Mermaid et les cardinalités figurent dans
[STOCK_MANAGEMENT.md](STOCK_MANAGEMENT.md#modèle-relationnel).
Clé composée produit/emplacement, contraintes de non-négativité, réservation
incluse dans le commercialisable, idempotence et contrepassation uniques.
Migration additive `c3dd31a7f104` après `b2aa0cb28c92` ; anciennes migrations préservées.

## 4. Fichiers créés et modifiés

Créés : module `stocks` (7 fichiers Python dont initialisation), migration 1C,
`test_stocks.py`, `test_stock_integrity.py`, `test_stock_concurrency.py`,
`test_stock_volume.py`, `Stocks.tsx`, types et tests frontend de stock,
`generate_stock_fixtures.py`, ce rapport, guide stock et recette combinée.
Modifiés : permissions/router/Alembic, CLI, intégration import/export 1B,
version/santé, navigation/App/dashboard/styles, package et lock (version seulement),
README et documents de conception. Les modifications 1B présentes au départ
restent conservées ; elles ne sont pas attribuées à la Phase 1C.

## 5. Endpoints disponibles

Préfixe `/api/v1`, contrats d’entrée détaillés dans `/docs` :

| Routes | Usage |
| --- | --- |
| GET/POST `/stock/locations`, GET/PUT `/stock/locations/{id}` | Recherche, création, administration, archive/réactivation |
| GET `/stock/balances` | Stocks par emplacement ou `global_stock=true`, recherche/code, catégorie, alertes, pagination |
| GET `/stock/dashboard` | Indicateurs calculés et derniers mouvements/transferts |
| POST `/stock/operations/preview`, POST `/stock/operations` | Aperçu puis confirmation atomique |
| GET `/stock/operations`, GET `/stock/operations/{id}` | Historique filtré et détails |
| POST `/stock/operations/{id}/reverse` | Contrepassation ADMIN |
| GET `/stock/operations/{id}/print` | Bon de transfert HTML A4/PDF |
| GET/POST `/stock/reservations`, GET `/stock/reservations/{id}` | Consultation et création |
| POST `/stock/reservations/{id}/release` ou `/expire` | Libération partielle/totale ou expiration contrôlée |
| GET/POST `/stock/inventories`, GET `/stock/inventories/{id}` | Inventaires partiels |
| POST `/stock/inventories/{id}/{open,submit,validate,cancel}` | Cycle de vie protégé |
| PUT `/stock/inventories/{id}/lines/{product_id}` | Comptage explicite par état |
| PUT `/stock/thresholds`, GET `/stock/reconcile` | Seuil local/global et rapprochement ADMIN |
| GET `/stock/exports/{locations,global,movements,inventories}` | CSV/Excel filtré |
| `/imports/templates/initial_stock`, `/imports/preview`, `/imports/{id}/confirm` | Parcours 1B étendu au stock initial |

Les listes de mouvements retournent au plus trois écritures de résumé par
opération ; le détail est chargé à la demande. Les autres listes paginent à20
par défaut et100 maximum. Aucun chargement du catalogue complet dans les sélecteurs.

## 6. Règles métier appliquées

Physique = commercialisable + endommagé + quarantaine. Disponible = commercialisable
− réservé. Les réservations ne modifient pas le physique. Transfert/chargement/
déchargement conservent le physique global ; dommages et quarantaine aussi.
Les sorties ne constituent aucune vente ni chiffre d’affaires. Les données de
conditionnement sont figées dans chaque écriture et vérifiées à la confirmation.
Précision six décimales, calcul Decimal 60 chiffres et refus de tout arrondi nécessaire.

## 7. Permissions

ADMIN : tous les emplacements, écritures et validations. STOCK_MANAGER : lecture/
gestion sur tous les emplacements actifs, imports/exports et comptages ; pas
d’administration d’emplacements, validation d’écarts, destruction ou contrepassation.
SALES_AGENT : lecture des véhicules affectés seulement, aucune écriture, aucun
inventaire ni export global. CUSTOMER : aucun accès aux stocks internes.
Les écritures d’un dépôt impliqué dans un transfert ne sont pas révélées au
commercial qui lit son camion. Contrôles appliqués sur les accès directs par UUID.
Cette délégation reste une proposition à valider avec le grossiste.

## 8. Procédure de création des emplacements

ADMIN → Emplacements → Créer : code stable, nom, type, champs facultatifs,
responsable et commercial actif pour un véhicule. Modifier permet archive ou
réactivation. Code/type immuables. Stock, réservations ou inventaire ouvert
empêchent l’archivage. La recette propose deux dépôts et un camion fictifs ;
aucun de ces emplacements n’est créé automatiquement dans la base principale.

## 9. Procédure d’entrée et sortie de stock

Stocks → Entrée/sortie/état → type → source ou destination → recherche/scan →
conditionnement → quantité → Ajouter la ligne → motif → Prévisualiser → Confirmer.
Le code exact sélectionne son conditionnement ; aucun incrément par scan répété.
Les disponibilités affichées sont indicatives, recontrôlées sous verrou au serveur.
Les réservations protègent les quantités contre toute sortie ou mise au rebut.

## 10. Transfert entre dépôts

Transferts internes → source et destination distinctes → plusieurs lignes →
motif → aperçu → confirmation. Aucune ligne appliquée si l’une échoue. La même
clé ne crée pas de doublon. Historique → détail → Bon de transfert imprimable/PDF.

## 11. Chargement et déchargement du camion

Stock camion → Charger/décharger → dépôt vers véhicule ou inversement. Ce sont
les mêmes transactions que les transferts. Retour d’invendus : état commercialisable ;
retour de dommage : état endommagé, sans remise en vente implicite. Aucun retour
client, avoir, remboursement, vente, GPS ou application mobile développé.

## 12. Réservations

Créer une réservation localisée avec conditionnement, quantité, motif, référence
et expiration facultative. La libération partielle utilise l’unité de référence ;
champ vide = totalité. Échéance passée : expiration explicite et auditée, jamais
de libération silencieuse. Une réservation peut référencer un client existant via
l’API ; le formulaire de cette phase utilise la référence externe sans sélecteur client.
Le transfert de la portion réservée reste différé et interdit par le contrôle du disponible.

## 13. Inventaires

Sélection par produits/codes ou catégorie. Brouillon, ouverture avec photographie
des trois états/version, comptage explicite (vide distinct de zéro), soumission,
validation ADMIN et clôture. Une variation depuis l’ouverture, y compris une
réservation, impose annulation puis nouvel inventaire de rapprochement.
Le serveur bloque les ajustements qui consommeraient du réservé. Sans écart,
aucune écriture de quantité ; avec écart, registre et solde atomiques.

## 14. Importation du stock initial

Même écran et protections que 1B, type « Stock initial compté ». CSV/Excel sans
JSON : SKU, Code emplacement, Conditionnement (nom exact ou UUID), Quantité,
État, Motif. Aperçu sans écriture métier, contrôle des doublons et conversions,
confirmation HMAC avec revalidation sous verrou. Un bon INITIAL_STOCK par
emplacement, ensemble atomique pour tout le lot. Les motifs par ligne sont
conservés dans le registre. Couple ayant déjà un mouvement : réinitialisation refusée.
La correction passe par mouvement/inventaire, jamais par un nouvel import initial.

## 15. Transactions et concurrence

Verrous déterministes sur emplacements, produits et soldes, clés d’idempotence
transactionnelles et contraintes PostgreSQL. Deux connexions réelles, base
`stockpilot_stock_race_test`, données fictives distinctes et conservées :

| Course | Résultat vérifié |
| --- | --- |
| Deux transferts de 70 sur 100 | Un succès, un 409, disponible final 30 |
| Deux réservations de 70 sur 100 | Un succès, un 409, disponible final 30 |
| Deux confirmations d’un même transfert | Même opération restituée deux fois, un seul transfert de 70 |
| Deux validations du même inventaire | Un succès, un conflit, un seul ajustement |

Les contrôles métier échoués annulent leur transaction. Aucun reset de base,
suppression de ligne métier existante ou assouplissement de protection pour les tests.

## 16. Résultats réels des tests

**136 tests backend et 54 tests frontend réussis, aucun échec ni test ignoré.**
Durées finales : backend 70,41 s ; frontend 5,78 s.
Preuves locales ignorées : `.cache/phase1c-backend.xml`, `phase1c-frontend-final.log`.
La couverture inclut les régressions auth/catalogue/partenaires/imports, unités,
conversions, transfert et échec multi-lignes, réservations/libérations/expiration,
dommages/quarantaine/récupération/destruction, historique figé et contrepassation,
inventaire nul/non renseigné/écarts/concurrence, alertes, codes, exports, droits et
session refusée après déconnexion. Tests frontend : pagination/filtres, carton
par code exact, aperçu/confirmation, double soumission, erreur, vide, camion,
export, comptage et rôles. TypeScript et build Vite vérifiés.

## 17. Tests de volumétrie

Mesures réelles dans PostgreSQL Docker, Python 3.11 Windows, TestClient ; 4 001
produits fictifs, 8 002 conditionnements boîte/ramette et carton, deux dépôts et
un véhicule. Transaction annulée après mesure, aucune injection dans la base principale.

| Mesure | Dernier passage complet de référence |
| --- | ---: |
| Aperçu import initial 4 001 lignes | 1 053,21 ms |
| Confirmation import initial | 11 070,02 ms |
| Lecture paginée20 lignes parmi 12 003 couples | 18,34 ms |
| Recherche exacte par code et disponibilité | 26,80 ms |
| Stock global paginé, 4 001 références | 40,47 ms |
| Transfert atomique de 100 produits | 227,56 ms |
| Rapprochement de 4 101 soldes | 180,46 ms |
| Pic mémoire du processus de tests | 227,65 Mio |

Ces valeurs dépendent de la machine et de la charge Docker ; pas de garantie de
production ni de comparaison causale entre mesures instrumentées différemment.
Le pic comprend tout le processus et les autres tests exécutés avant ce scénario.

## 18. Docker et PostgreSQL

Images backend/frontend reconstruites, Compose validé sans afficher sa configuration
privée. Migration additive appliquée sur la base principale et les bases de test.
Services liés à localhost uniquement ; backend 8000, frontend 5173, PostgreSQL 5432.
MinIO/Qdrant non activés. Ni `.env`, volume ni base existante recréés.
Comparaison par empreintes privées : mêmes2 utilisateurs,1 catégorie,1 marque,
1 produit,2 conditionnements,2 codes et1 image ; tables partenaires/lots existantes
vides toujours préservées. Aucun emplacement/solde fictif dans la base principale.

## 19. Rapprochement registre/soldes

`docker compose exec backend python -m app.cli reconcile-stock` : lecture seule,
zéro écart sur la base principale. Les scénarios volumétriques et concurrents
rapprochent aussi les trois états et le réservé actif sans écart. Le moteur ne
répare jamais silencieusement un solde. Triggers d’immutabilité testés directement
en PostgreSQL ; aucune API de modification directe des soldes.

## 20. Audit de sécurité final

Analyse séparée du contenu réellement indexé et du travail non ignoré, incluant
les XML des classeurs. Recherche de clés privées, JWT, formats courants de tokens,
fichiers sensibles et valeurs privées locales exactes : aucune détection.
`.env` non suivi, ignoré et inchangé ; clé JWT ignorée, absente des sources et
du frontend construit. Identifiants Compose/exemple de développement fictifs
identifiés comme tels ; aucun secret réel ni hash affiché dans ce rapport.
RBAC et révocation de session conservés. Anciens fichiers de migration inchangés.
Ne pas forcer l’ajout de fichiers ignorés lors d’un éventuel commit opérateur.

## 21. Problèmes, limites et hypothèses

- Revue visuelle tentée : fenêtres Chrome StockPilot et neutre minimisées,
  restauration non exposée par l’outil disponible ; aucune validation navigateur revendiquée.
- Impression et lecture Code128 par matériel réel restent à valider.
- STOCK_MANAGER autorisé sur tous les emplacements actifs ; délégation terrain à confirmer.
- Inventaire modifié : annuler/recompter ; pas de recalage automatique des écarts.
- Pas de transfert de réservation, d’exécution de commande ni d’expiration planifiée.
- Les sélecteurs de produits sont paginés ; la liste simple d’emplacements et catégories
  affiche jusqu’à100 actifs, adaptée à cette phase, à faire évoluer si le référentiel grandit.
- Exports bornés, filtrer les12 003 couples de l’essai volumétrique par emplacement.
- Bon HTML imprimable/PDF navigateur ; pas de génération PDF serveur autonome.
- Des passages avant ajustement ont montré une recherche à15,52s et une page
  à3,84s. L’instrumentation a identifié le coût des compilations JIT ; celles-ci
  sont écartées pour les transactions de lecture de stock. Deux imports successifs
  avec plans instrumentés ont ensuite produit des lectures inférieures à100ms.
  La charge de la machine et les statistiques restent des facteurs de variabilité ;
  les mesures finales de la section 17 sont des observations, pas un engagement de délai.
- Avertissement connu de dépréciation du couple Starlette TestClient/httpx ; les tests passent,
  aucune dépendance changée uniquement pour masquer cet avertissement.

## 22. État Git

Branche `main`, HEAD de départ `92797f9`. Modifications 1B déjà présentes conservées ;
nouveaux changements 1C dans l’arbre de travail uniquement. Aucun `git add`, commit
ou push effectué ; index inchangé. `git diff --check` sans erreur de contenu.
Audit des secrets favorable pour les fichiers non ignorés examinés ; relancer
l’audit si d’autres fichiers sont ajoutés avant une publication opérateur.

## 23. Guide de recette combinée 1B/1C

[PHASE_1B_1C_MANUAL_TESTS.md](PHASE_1B_1C_MANUAL_TESTS.md) décrit27 étapes,
fichiers fictifs reproductibles, quantités attendues, tests de refus, rôles,
persistance, SQL de lecture et rapprochement. Le propriétaire pourra ainsi valider
clients/fournisseurs/import catalogue et stocks ensemble. Les essais logiciels
ne remplacent pas cette validation ni les essais d’imprimante/douchette.

## 24. Recommandations pour la Phase 2

Clôturer d’abord la recette combinée et la validation du matériel ; confirmer
les délégations et la procédure de rapprochement avec le grossiste. Pour la
future extraction documentaire, conserver une validation humaine, appeler les
services métier et leurs clés d’idempotence, sans écriture directe par une IA.
La Phase 2 et les achats/ventes/commandes/factures/prix/crédit/retours restent hors livraison.
