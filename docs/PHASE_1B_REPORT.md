# StockPilot AI — Rapport de livraison Phase 1B

Validation du 30 novembre 2026, version **0.3.0**. Périmètre : clients,
fournisseurs, associations au catalogue, import/export contrôlés. Aucune Phase 1C
ni transaction commerciale n’a été commencée.

## 1. Résumé du travail réalisé

- Fiches clients et fournisseurs : code stable, coordonnées facultatives,
  classification libre, recherche, filtres, pagination, modification versionnée,
  archivage et réactivation ; signalement des doublons potentiels sans fusion.
- Conditions clients facultatives : modes de paiement, plafond Decimal, devise MAD
  par défaut, délai et notes. Aucun solde, encaissement ni créance calculée.
- Association facultative à un compte CUSTOMER, sans création automatique de compte.
- Plusieurs fournisseurs/références par produit, avec conditionnements, prix de
  référence Decimal, minimum, délai et fournisseur préféré. Aucun achat enregistré.
- Import CSV/XLSX : modèles, contrôle du fichier, aperçu privé sans écriture métier,
  erreurs/avertissements, rapprochement des référentiels, confirmation explicite,
  transaction intégrale, détection de concurrence et protection des doubles envois.
- Exports filtrés CSV/XLSX, consultation séparée des conditionnements/codes,
  historique personnel des lots et nettoyage opérateur des contenus expirés.
- Pages françaises Clients, Fournisseurs, Import / Export et section fournisseurs
  dans la fiche produit, intégrées aux composants et styles existants.

## 2. Architecture effectivement mise en place

Socle conservé : FastAPI, SQLAlchemy 2, Pydantic, PostgreSQL 17, Alembic ;
React 19, TypeScript, Vite, Tailwind et Nginx. Modules `partners` et `transfers`
ajoutés au monolithe, avec modèles, schémas, services et routes distincts.
Les permissions, sessions révocables, transactions et événements d’audit sont réutilisés.

Le lecteur/exporteur utilise `openpyxl 3.1.5`, `et-xmlfile 2.0.0` et
`defusedxml 0.7.1`, figés dans les verrous runtime et développement.
Aucune dépendance IA, file distribuée, installation globale ou nouveau dépôt.

Les écritures de catalogue réutilisent le service Phase 1A. Sous verrou de
confirmation, un registre local des codes existants évite une requête par code
interne ; les flush par groupes de 200 réduisent les échanges SQL. La contrainte
UNIQUE PostgreSQL reste autoritaire, y compris en cas de collision forcée en test.

## 3. Modèle relationnel actualisé

Migration additive **`b2aa0cb28c92`**, après `5c644a5165ac`. Les migrations
Phase 0/1A sont inchangées. Diagramme Mermaid dans [ARCHITECTURE.md](ARCHITECTURE.md).

| Nouvelle table | Rôle et contraintes |
| --- | --- |
| `customers` | Code unique, coordonnées, conditions de référence, version, statut et FK utilisateur facultative unique |
| `suppliers` | Code unique, pays libre, coordonnées, version et statut |
| `product_suppliers` | FK produit/fournisseur, référence normalisée, unités et prix ; unicité des références et fournisseur préféré actif |
| `import_batches` | Propriétaire, type/mode, nom et hash du fichier, signature du contenu, expiration, rapport et résultat |

Une unicité composite `(id, product_id)` ajoutée à `product_packagings` permet
aux FK composites de garantir l’appartenance des unités fournisseur/prix au produit.
Des triggers PostgreSQL empêchent une fiche client associée à un utilisateur
interne, ainsi que le changement incompatible de rôle d’un compte déjà associé.

Cardinalité fiche client/compte : **zéro ou un de chaque côté**. La fiche peut
exister sans accès ; un CUSTOMER ne représente qu’une fiche dans cette phase.
Le modèle peut évoluer vers plusieurs habilitations lors du B2B, sans ambiguïté actuelle.

## 4. Fichiers créés et modifiés

Inventaire par rapport au commit de départ, hors fichiers privés et caches :

**35 fichiers modifiés, 35 créés.**

Modifiés :

- `.env.example`
- `README.md`
- `backend/alembic/env.py`
- `backend/app/api/v1/health.py`
- `backend/app/api/v1/router.py`
- `backend/app/cli.py`
- `backend/app/core/config.py`
- `backend/app/main.py`
- `backend/app/modules/README.md`
- `backend/app/modules/auth/permissions.py`
- `backend/app/modules/auth/service.py`
- `backend/app/modules/catalog/models.py`
- `backend/app/modules/catalog/service.py`
- `backend/requirements-dev.lock`
- `backend/requirements.lock`
- `backend/requirements.txt`
- `backend/tests/conftest.py`
- `backend/tests/test_health.py`
- `docker-compose.yml`
- `docs/ARCHITECTURE.md`
- `docs/AUTHENTICATION.md`
- `docs/BUSINESS_RULES.md`
- `docs/CAHIER_DES_CHARGES.md`
- `docs/DEVELOPMENT.md`
- `docs/ROADMAP.md`
- `frontend/nginx.conf`
- `frontend/package-lock.json`
- `frontend/package.json`
- `frontend/src/App.tsx`
- `frontend/src/catalog.css`
- `frontend/src/features/catalog/ProductDetail.tsx`
- `frontend/src/features/navigation.ts`
- `frontend/src/hooks/usePage.ts`
- `frontend/src/layouts/AppLayout.tsx`
- `frontend/src/pages/Dashboard.tsx`

Créés :

- `backend/alembic/versions/b2aa0cb28c92_phase_1b_partners_imports.py`
- `backend/app/modules/partners/demo.py`
- `backend/app/modules/partners/models.py`
- `backend/app/modules/partners/routes.py`
- `backend/app/modules/partners/schemas.py`
- `backend/app/modules/partners/service.py`
- `backend/app/modules/transfers/export.py`
- `backend/app/modules/transfers/files.py`
- `backend/app/modules/transfers/models.py`
- `backend/app/modules/transfers/routes.py`
- `backend/app/modules/transfers/schemas.py`
- `backend/app/modules/transfers/service.py`
- `backend/tests/fixtures/imports/champs-manquants.csv`
- `backend/tests/fixtures/imports/code-invalide.csv`
- `backend/tests/fixtures/imports/doublons.csv`
- `backend/tests/fixtures/imports/existante.csv`
- `backend/tests/fixtures/imports/facteur-invalide.csv`
- `backend/tests/fixtures/imports/modele-customers.xlsx`
- `backend/tests/fixtures/imports/modele-products.xlsx`
- `backend/tests/fixtures/imports/modele-suppliers.xlsx`
- `backend/tests/fixtures/imports/valide-30.csv`
- `backend/tests/fixtures/imports/zeroes-accents.csv`
- `backend/tests/test_partners.py`
- `backend/tests/test_transfer_safety.py`
- `backend/tests/test_transfers.py`
- `docs/IMPORT_EXPORT.md`
- `docs/PARTNERS.md`
- `docs/PHASE_1B_REPORT.md`
- `frontend/src/features/catalog/SuppliersPanel.tsx`
- `frontend/src/features/partners.test.tsx`
- `frontend/src/pages/Contacts.tsx`
- `frontend/src/pages/ImportExport.tsx`
- `frontend/src/services/download.ts`
- `frontend/src/types/partners.ts`
- `scripts/generate_import_fixtures.py`

Les fichiers bruts, mesures détaillées, serveurs de revue et empreintes privées
restent dans `.cache/`, ignoré par Git. Seuls les modèles et fixtures explicitement
fictifs sont versionnables ; aucun fichier commercial réel n’a été ajouté.

## 5. Endpoints disponibles

OpenAPI réel : **40 chemins, 56 opérations HTTP**, incluant les routes Phase 1A
conservées. Swagger : <http://localhost:8000/docs>. Tous les chemins ci-dessous
portent le préfixe `/api/v1` et sont protégés, sauf health/ready.
Les archivages/réactivations de partenaires et associations se font par PUT
versionné du statut `is_active`, sans suppression définitive.

| Méthodes | Chemin |
| --- | --- |
| GET, POST | `/api/v1/customers` |
| GET | `/api/v1/customers/duplicates` |
| GET, PUT | `/api/v1/customers/{item_id}` |
| GET, POST | `/api/v1/suppliers` |
| GET | `/api/v1/suppliers/duplicates` |
| GET, PUT | `/api/v1/suppliers/{item_id}` |
| GET | `/api/v1/suppliers/{item_id}/products` |
| GET, POST | `/api/v1/products/{product_id}/suppliers` |
| PUT | `/api/v1/products/{product_id}/suppliers/{item_id}` |
| GET | `/api/v1/imports/templates/{kind}` |
| POST | `/api/v1/imports/preview` |
| GET | `/api/v1/imports` |
| GET | `/api/v1/imports/{batch_id}` |
| GET | `/api/v1/imports/{batch_id}/issues` |
| GET | `/api/v1/imports/{batch_id}/errors` |
| POST | `/api/v1/imports/{batch_id}/confirm` |
| GET | `/api/v1/exports/{kind}` |
| GET | `/api/v1/exports-codes` |
| GET | `/api/v1/health` |
| GET | `/api/v1/ready` |
| POST | `/api/v1/auth/login` |
| POST | `/api/v1/auth/refresh` |
| POST | `/api/v1/auth/logout` |
| GET, PATCH | `/api/v1/auth/me` |
| POST | `/api/v1/auth/password` |
| GET, POST | `/api/v1/users` |
| GET, PATCH | `/api/v1/users/{user_id}` |
| GET, POST | `/api/v1/products` |
| GET, PUT | `/api/v1/products/{product_id}` |
| POST | `/api/v1/products/{product_id}/archive` |
| POST | `/api/v1/products/{product_id}/convert` |
| POST | `/api/v1/products/{product_id}/packagings/{packaging_id}/barcodes` |
| POST | `/api/v1/products/{product_id}/packagings/{packaging_id}/barcodes/internal` |
| GET | `/api/v1/barcodes/lookup` |
| POST | `/api/v1/labels` |
| POST, GET, DELETE | `/api/v1/products/{product_id}/image` |
| GET, POST | `/api/v1/categories` |
| GET, PUT | `/api/v1/categories/{item_id}` |
| GET, POST | `/api/v1/brands` |
| GET, PUT | `/api/v1/brands/{item_id}` |

## 6. Matrice des permissions

Proposition initiale à confirmer auprès du grossiste, appliquée côté backend :

| Fonction | ADMIN | STOCK_MANAGER | SALES_AGENT | CUSTOMER |
| --- | --- | --- | --- | --- |
| Authentification et profil personnel | Oui | Oui | Oui | Oui |
| Catalogue actif | Oui | Oui | Lecture | Non |
| Écriture et archives du catalogue | Oui | Oui | Non | Non |
| Clients actifs, coordonnées usuelles | Oui | Non | Lecture | Non |
| Fiscalité, crédit, notes/archives clients | Oui | Non | Non | Non |
| Écriture des fiches clients | Oui | Non | Non | Non |
| Fournisseurs, références et prix d’achat déclarés | Oui | Oui | Non | Non |
| Associations produits-fournisseurs | Oui | Oui | Non | Non |
| Import/export catalogue et fournisseurs | Oui | Oui | Non | Non |
| Import/export clients | Oui | Non | Non | Non |
| Détail/confirmation/rapport d’un lot | Propriétaire | Propriétaire autorisé | Non | Non |
| Administration des utilisateurs | Oui | Non | Non | Non |

Les réponses clients SALES_AGENT excluent les champs confidentiels côté API.
L’historique d’un utilisateur devenu STOCK_MANAGER filtre aussi ses anciens lots
clients ; détail et rapport restent interdits, même si l’UUID du lot est connu.
La lecture commerciale concerne provisoirement tous les clients actifs ;
l’affectation par portefeuille reste à définir. CUSTOMER n’a aucun accès interne,
y compris à sa fiche commerciale tant que le futur B2B n’est pas activé.

## 7. Création et gestion des clients

Avec ADMIN, ouvrir **Clients**, créer un code unique et un nom. Les coordonnées,
fiscalité et conditions restent facultatives. Les classifications sont libres ;
aucune catégorie commerciale n’est présentée comme confirmée par l’entreprise.
Vérifier les suggestions de doublons puis confirmer qu’il s’agit d’une fiche distincte.

Rechercher un compte CUSTOMER existant si une association est souhaitée ; aucun
compte n’est créé automatiquement. Recherche, ville, type, classification, statut
et pagination sont gérés au serveur. Modifier/archiver/réactiver conserve le code
et exige la version courante ; une fiche modifiée entre-temps renvoie 409.
Les plafonds sont des données de référence, sans solde ou opération financière.

## 8. Création et gestion des fournisseurs

Avec ADMIN ou STOCK_MANAGER, ouvrir **Fournisseurs**, saisir code et nom puis les
coordonnées connues. Le pays est libre ; aucun régime d’importation n’est imposé.
La liste se filtre par ville, pays et statut. La fiche affiche les produits liés,
paginés. Modification, archivage et réactivation sont versionnés.
Les noms/téléphones partagés restent possibles ; le code identifie la fiche.

## 9. Association produits-fournisseurs et transition

Ouvrir une fiche produit, section **Fournisseurs du produit**. Choisir le fournisseur,
la référence et, si connus, la désignation, les unités, le prix de référence et son
conditionnement, minimum et délai. Un prix exige son unité ; le minimum exige son
conditionnement fournisseur. Un seul fournisseur préféré actif est permis.
Pour archiver, modifier le statut de l’association, sans supprimer la référence.

`products.supplier_reference` est intégralement conservé. Aucun fournisseur n’a
été deviné ni association créée à partir de cette valeur. Le rapprochement doit
être validé avec le grossiste, puis saisi dans une association ; l’ancien champ
n’est pas supprimé. Les exports et nouvelles créations peuvent transporter cette
référence provisoire explicitement, sans l’attribuer à un fournisseur inconnu.
Règles détaillées : [PARTNERS.md](PARTNERS.md).

## 10. Importation Excel et CSV

Page **Import / Export** : choisir produits, fournisseurs ou clients selon le rôle,
télécharger le modèle, sélectionner le fichier puis **Analyser sans importer**.
Le format officiel utilise une ligne par fiche, mêmes en-têtes français dans les
deux formats, avec feuilles `Instructions` et `Données` pour Excel.

Pour les produits, les colonnes structurées JSON représentent caractéristiques,
conditionnements/codes fabricants et associations fournisseurs. Exemples complets
et règles dans [IMPORT_EXPORT.md](IMPORT_EXPORT.md). Une catégorie inconnue doit
être rapprochée ou proposée explicitement à la création ; rien n’est créé pendant
l’aperçu. Les fournisseurs associés doivent déjà exister.

CSV UTF-8, virgule ou point-virgule ; XLSX sans macro/formule/lien externe.
Identifiants au format Texte pour conserver les zéros. Fichiers limités à 5 Mo,
10 000 lignes par défaut, cellules bornées et archives Excel contrôlées avant parsing.
Les fichiers corrompus, colonnes manquantes, doublons et conversions invalides
sont refusés ou signalés selon leur caractère bloquant.

L’aperçu présente compteurs, dix exemples, erreurs paginées et référentiels proposés
(50 affichés au maximum, liste complète dans le rapport). Après correction des
erreurs, cocher la confirmation et exécuter le lot signé. Les options sélectionnées
font partie du lot et ne peuvent pas être remplacées à sa confirmation.

CREATE ignore les fiches existantes avec avertissement. UPDATE ne modifie que les
champs cochés ; pour les produits : nom, description, pièces par boîte,
caractéristiques, catégorie, marque. Les UUID, SKU, unités, références de stock,
codes internes, images, associations et statuts existants ne changent pas implicitement.

Les changements concurrents imposent un nouvel aperçu. Un lot expiré est refusé,
une double confirmation est refusée, et un conflit annule toutes ses écritures.
Un échec transactionnel est enregistré comme FAILED avec zéro création et son
résultat d’annulation ; l’écran ne le présente pas comme un import réussi.

Les fichiers bruts ne sont jamais stockés. Les lignes temporaires sont effacées
après succès/échec ; les lots expirés se nettoient via CLI, simulation par défaut :

```powershell
docker compose exec backend python -m app.cli cleanup-imports
```

Les limites se configurent via `IMPORT_MAX_BYTES`, `IMPORT_MAX_ROWS`,
`IMPORT_EXPIRY_MINUTES`, sans écraser `.env`. Import synchrone, délai client/proxy
de confirmation 15 minutes. En cas d’interruption réseau, consulter l’historique
avant toute relance ; ne pas supposer que le serveur a annulé une requête déconnectée.

## 11. Exportation

Depuis Import / Export, choisir le type et CSV/XLSX, puis recherche et filtres.
L’export catalogue inclut les conditionnements fabricants et associations actives,
avec leurs unités/prix de référence. Un export de consultation distinct conserve
aussi codes internes, conditionnements et facteurs. Les exports principaux sont
bornés à 10 000 fiches ; celui des codes à 200 000 lignes.

Les champs confidentiels sont limités aux rôles autorisés ; aucun mot de passe,
hash, token ou secret n’est exporté. Les chaînes XLSX sont forcées au type Texte,
les champs CSV dangereux sont neutralisés et tous sont cités entre guillemets.
XLSX est recommandé pour une réimportation contrôlée. CSV sécurisé et export des
codes internes ne sont pas promis comme des fichiers de création réimportables
à l’identique. Le détail des limites d’interprétation des tableurs est documenté.

## 12. Résultats réels de volumétrie

Dernière exécution dans `stockpilot_test`, transaction annulée après le test.
CSV synthétique de **4 001 produits**, deux conditionnements par produit, sans
image ni association fournisseur ; génération interne sollicitée pour les unités
sans fabricant. Ce jeu ne prétend pas reproduire tous les cas du catalogue réel.

| Mesure | Valeur observée |
| --- | --- |
| Produits créés | 4001 |
| Conditionnements créés | 8002 |
| Erreurs | 0 |
| Lecture/analyse du CSV | 36.49 ms |
| Validation préalable | 388.4 ms |
| Application transactionnelle | 10.611 s |
| Temps total du parcours mesuré | 12.033 s |
| Temps CPU du processus pendant le parcours | 7.125 s |
| Pic mémoire du processus | 166.32 Mio |
| Pagination | 20 fiches sur la page 2, total exact 4 001 |

Conditions : Windows, Python 3.11, Pytest/TestClient, PostgreSQL 17 Docker sur
localhost. Mémoire = pic du processus Pytest, comprenant les tests précédents,
hors processus PostgreSQL/Nginx. L’horloge des tests d’authentification est déterministe ;
les durées de cette mesure utilisent bien `perf_counter`, et le temps CPU est mesuré séparément.

Les premiers essais optimisés ont donné 29,4 puis 21,6 secondes au total ; les
caches et la charge du poste varient. Une première version instrumentée avec
tracemalloc a terminé en 467,5 secondes ; son suivi d’allocations et son mode
d’écriture différaient : aucune comparaison causale chiffrée ni promesse de SLA
n’est déduite de ces durées. Les écritures groupées ont été validées par les mêmes
contrôles d’intégrité et de rollback. Aucun Celery/Kafka n’a été ajouté.

## 13. Résultats des tests backend et frontend

**107 tests backend réussis**, **42 tests frontend réussis**, sans test ignoré
dans cette exécution complète. Non-régression Phases 0/1A incluse. Pytest conserve
un avertissement HTTPX/Starlette TestClient non bloquant.

Les ajouts couvrent cycles clients/fournisseurs, codes stables, cardinalité CUSTOMER,
projections SALES_AGENT, droits sur prix/imports/exports, unités et références
fournisseurs, préservation du champ provisoire ; CSV/XLSX valides, aperçu sans
écriture métier, doublons, zéros/accents, fichiers malveillants, macros/formules,
compression anormale, exposants numériques excessifs, confirmation, intégrité,
expiration, propriétaire, concurrence, collision de code et rollback intégral.
Les exports sont contrôlés pour filtres, données autorisées et injection de formules.

Frontend : pages, formulaires, recherche/pagination serveur, code stable,
association prix/unité, modèles, téléversement, aperçu, erreurs, confirmation
obligatoire, résultat, refus d’un faux succès après FAILED, droits et exports.
TypeScript et build natif/Docker réussis ; `pip check` valide, `npm audit` :
zéro vulnérabilité signalée au moment du contrôle.

Revue HTTP réelle à travers Vite, uniquement sur `stockpilot_review_test` :
connexion fictive, client créé/archivé/réactivé, fournisseur créé, aperçu sans
écriture, import XLSX confirmé de 30 produits, refus d’une double soumission,
association, pagination de 20 sur 30, exports filtrés CSV/XLSX, historique et
déconnexion effective. Tous ces contrôles ont réussi. Les serveurs temporaires
8001/5174 sont arrêtés et le compte QA est désactivé, ses sessions révoquées.

La revue visuelle Chrome a été tentée mais la fenêtre StockPilot était minimisée
et l’outil n’a pas pu la restaurer. Aucun parcours visuel Phase 1B ni rendu manuel
dans Excel/LibreOffice n’est revendiqué ; ils restent à confirmer sur le poste.
Les modèles XLSX sont générés et relus par openpyxl, avec types et structures testés.

## 14. Migrations et vérifications Docker/PostgreSQL

Compose standard et profil optionnel validés sans démarrer les services IA.
Builds et démarrage réussis ; **backend, frontend et PostgreSQL healthy**.
Head Alembic réel : `b2aa0cb28c92`, appliqué en développement, test et revue isolée.
Health, ready, Swagger et OpenAPI : 200 sur le backend et via le proxy Nginx.
Exposition toujours sur `127.0.0.1`, volumes PostgreSQL/images conservés.

Comparaison des empreintes privées avant/après migration :

| Données présentes avant la Phase 1B | Nombre initial | Résultat |
| --- | --- | --- |
| Utilisateurs | 2 | Lignes intégralement inchangées |
| Catégories | 1 | Ligne inchangée |
| Marques | 1 | Ligne inchangée |
| Produits | 1 | Ligne inchangée, référence provisoire comprise |
| Conditionnements | 2 | Lignes inchangées |
| Codes-barres | 2 | Lignes inchangées |
| Images sur volume | 1 | Contenu binaire inchangé |

Les empreintes elles-mêmes ne sont pas publiées. Aucun reset, downgrade,
effacement de volume ou import de démonstration dans la base principale.

Démarrage reproductible depuis la racine PowerShell :

```powershell
docker compose config --quiet
docker compose up --build -d --wait
docker compose exec backend alembic current
.\backend\.venv\Scripts\python.exe scripts/run_backend_tests.py
Set-Location frontend
npm.cmd test
npm.cmd run typecheck
npm.cmd run build
```

La clé et `.env` existent déjà et sont conservés. Ne pas relancer un bootstrap
pour les comptes existants. Procédures complètes : [DEVELOPMENT.md](DEVELOPMENT.md).

## 15. Audit final de sécurité

Contrôle de **111 fichiers de l’index et 146 fichiers suivis/nouveaux non ignorés**, sans secret réel détecté. Aucun changement n’est indexé. `git diff --check` est propre.

Recherche de signatures de clés privées, tokens fournisseurs, JWT, fichiers
sensibles et correspondances exactes avec les secrets locaux ; inspection aussi
des XML contenus dans les classeurs fictifs versionnables et du build frontend.
`.env` est ignoré, absent des fichiers suivis et son empreinte est inchangée.
La clé JWT reste ignorée, sans valeur publique de secours. Aucune image réelle,
coordonnée commerciale réelle ou fichier d’import privé n’est ajouté à Git.

Les configurations n’utilisent que des exemples publics fictifs ou variables
privées, avec limites d’import bornées. Les routes d’import/export utilisent les
mêmes permissions et sessions que les phases précédentes. Les logs n’incluent
ni fichiers, ni mots de passe, ni tokens. Cet audit de signatures et de contenu
ne constitue pas un audit exhaustif de toutes les vulnérabilités possibles.

## 16. Problèmes rencontrés, limites et hypothèses

- Le CSV long nécessitait une détection de séparateur sur les en-têtes et une
  gestion explicite des guillemets doublés ; correction validée sur 4 001 lignes.
- Le changement de rôle d’un compte lié pouvait produire 500 lors d’un autoflush ;
  le conflit est désormais sanitisé en 409 et la base conserve l’intégrité.
- Les pauses du poste pouvaient expirer un JWT entre assertions ; l’horloge des
  tests est déterministe, sans changement des durées/protections de production.
- Modèle officiel uniquement, pas de correspondance libre de colonnes. Les
  colonnes JSON nécessitent une préparation accompagnée ; une variante multifeuille
  plus conviviale reste envisageable après retours terrain.
- La similarité de noms est un avertissement technique limité, pas une preuve
  d’identité. Les classifications, modes, plafonds et délais doivent être confirmés.
- Les références chez un fournisseur sont normalisées sans distinction de casse ;
  ce choix et le fournisseur préféré unique actif sont à confirmer métier.
- Pas encore de portefeuille client par commercial ; le commercial lit tous les
  contacts actifs autorisés par le modèle initial, sans données fiscales/crédit.
- L’import synchrone verrouille les écritures concernées pendant son exécution ;
  planifier les lots et affiner la volumétrie sur un vrai extrait anonymisé. Les
  valeurs au-delà du jeu mesuré ne sont pas présentées comme validées en charge.
- Le nettoyage des lots expirés requiert une action opérateur ; aucun planificateur
  système n’a été installé. Les fichiers bruts ne persistent pas.
- Revue visuelle navigateur et moteur Excel/LibreOffice à compléter. L’impression
  physique et la lecture par douchette restent à valider sur matériel réel.
- Stocks, ventes, achats, créances, B2B, OCR, IA, Flutter et Phase 1C hors périmètre.

## 17. État Git

Branche `main`, commit de départ **`92797f9`** (Phase 1A). Dépôt propre au début.
Les changements Phase 1B sont locaux et non indexés. Aucun commit, push,
publication, changement de branche ou second dépôt n’a été effectué.
Les rapports Phase 0/1A restent conservés comme historique.

## 18. Recommandations pour la Phase 1C

Confirmer unités réelles, emplacements des deux dépôts et camion, politiques de
réservation et corrections d’inventaire. Concevoir un journal de mouvements
transactionnel avec idempotence et instantanés des facteurs/unités applicables,
lié aux SKU existants. Définir les droits et responsabilités de validation avant
de coder des transactions ; prévoir une reprise contrôlée des stocks initiaux.
Valider aussi modèles d’import et confidentialité avec le grossiste. **Aucune
implémentation Phase 1C n’a été engagée.**
