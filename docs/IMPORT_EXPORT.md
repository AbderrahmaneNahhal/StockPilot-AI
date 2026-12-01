# Import et export — Phase 1B

## Extension Phase 1C : stock initial et logistique

Le type `initial_stock` réutilise les modèles CSV/Excel sécurisés, l’aperçu,
l’historique privé et la confirmation signée. Son modèle sans JSON contient SKU,
Code emplacement, Conditionnement, Quantité, État, Motif. Chaque confirmation
produit des mouvements `INITIAL_STOCK`, dans une transaction unique pour tous les
emplacements. Les couples déjà mouvementés et les doublons produit/emplacement/état
sont refusés. Les facteurs/versions sont revalidés sous verrou ; aucune modification
directe des soldes ni mise à jour automatique des stocks existants.

Les exports de stocks locaux/globaux, mouvements et inventaires sont accessibles
depuis leurs pages dédiées, avec filtres et permissions serveur et les protections
CSV/Excel existantes. Procédures et limites : [STOCK_MANAGEMENT.md](STOCK_MANAGEMENT.md).
Fichiers fictifs reproductibles, sans accès à la base :
`python scripts/generate_stock_fixtures.py` depuis l’environnement Python du projet.

## Parcours guidé

Page **Import / Export**, réservée à ADMIN et STOCK_MANAGER. ADMIN dispose en plus
des clients. L’écran sépare choix du type, modèle, fichier, aperçu, confirmation,
résultat et historique personnel. Aucune donnée n’est transmise à un service externe.

1. Télécharger le modèle officiel CSV UTF-8 ou `.xlsx`.
2. Remplacer les exemples `[FICTIF]` par les données autorisées ; conserver les en-têtes.
3. Choisir création uniquement (défaut) ou mise à jour contrôlée et ses champs.
4. Pour les produits, rapprocher les noms inconnus de catégories/marques avec
   des valeurs existantes, ou cocher la proposition de création.
5. Analyser : aucun produit, partenaire, catégorie ou code n’est écrit à cette étape.
6. Vérifier compteurs, échantillon de 10 fiches, erreurs/avertissements paginés et
   référentiels proposés. Télécharger le rapport CSV si nécessaire.
7. Corriger et relancer une analyse du même fichier si les options ont changé.
8. Cocher la confirmation explicite, puis exécuter le lot. Le résultat indique
   réellement créations, mises à jour et fiches ignorées.

## Formats officiels

Même structure dans CSV et Excel : **une ligne par produit ou partenaire**.
Excel comporte `Instructions` puis `Données`. La première ligne de `Données`
contient les en-têtes. Pas de feuilles techniques à rapprocher manuellement.
La correspondance libre de colonnes est hors de cette version : un nom de
colonne inconnu ou répété est refusé plutôt qu’interprété implicitement.

CSV : UTF-8 avec BOM accepté, séparateur virgule ou point-virgule, guillemets CSV
doubles, avec doublement des guillemets internes. Les retours de ligne dans une
cellule doivent rester correctement entre guillemets. Excel : `.xlsx`, sans macro,
formule ni lien externe de classeur. Les identifiants doivent être des cellules
**Texte**, jamais des nombres affichés avec un format `0000` : les zéros perdus
par Excel ne peuvent pas être reconstruits sans deviner.

### Produits

Colonnes obligatoires : `SKU`, `Nom`, `Catégorie`, `Conditionnements JSON`.
Colonnes facultatives : `Description`, `Marque`, `Pièces par boîte`,
`Caractéristiques JSON`, `Fournisseurs JSON`, `Actif`,
`Référence fournisseur provisoire`.

SKU : 2–64 caractères, alphanumériques, tirets et underscores, majuscules après
normalisation. Les caractéristiques sont un objet JSON de chaînes :

```json
{"Couleur":"Bleu","Format":"A4"}
```

`Conditionnements JSON` contient une liste, limitée à 12 conditionnements :

```json
[
  {"name":"Boîte","unit":"BOX","factor":"1","is_reference":true,
   "manufacturer_barcodes":[{"value":"000000012345","format":"CODE128"}]},
  {"name":"Carton","unit":"CARTON","factor":"20","is_reference":false,
   "manufacturer_barcodes":[]}
]
```

Les unités sont BOX, CARTON, PACK, REAM ou OTHER. Une référence active, facteur 1,
est obligatoire. Les facteurs sont propres au produit ; aucune vente à la pièce.
`is_saleable` et `is_active` peuvent être précisés (true par défaut). Les codes
fabricants sont validés selon les règles Phase 1A ; aucun identifiant technique
ou code interne ne doit être imposé dans le fichier. Sans fabricant, le service
catalogue crée un code interne unique, non GS1, pour le conditionnement.

`Fournisseurs JSON` est une liste facultative ; les fournisseurs doivent déjà
exister et être actifs. Exemple :

```json
[{"supplier_code":"FOU-DEMO-001","reference":"0000123",
  "designation":"[FICTIF] Stylo fournisseur","packaging_name":"Boîte",
  "last_purchase_price":"12.50","price_packaging_name":"Boîte",
  "currency":"MAD","minimum_order_quantity":"2","lead_time_days":7,
  "is_preferred":false}]
```

Le prix est une référence déclarée, pas un achat. Les conditionnements sont
rapprochés par leur nom dans le produit. La référence provisoire reste autonome
tant que le fournisseur réel n’est pas confirmé ; elle n’est pas attribuée par supposition.

Les colonnes JSON permettent la même structure dans CSV et Excel sans multiplier
les lignes d’un SKU. C’est une limite d’ergonomie assumée pour cette phase : utiliser
les exemples du modèle ou préparer le fichier avec une personne formée. Aucun LLM
ne lit ou ne devine les colonnes. Des feuilles liées plus conviviales pourront
être ajoutées après retours terrain sans changer les services de validation.

### Clients et fournisseurs

`Code` et `Nom` obligatoires ; coordonnées facultatives. Colonnes communes :
`Contact`, `Téléphone`, `WhatsApp`, `E-mail`, `Adresse`, `Ville`, `Classification`,
`Identifiant fiscal`, `ICE`, `Notes internes`, `Actif`. Fournisseurs : `Pays`.
Clients : `Type` (INDIVIDUAL/PROFESSIONAL), `Modes de paiement JSON` (liste de
libellés), `Plafond de crédit`, `Délai de paiement`, `Devise`, `Accords commerciaux`.
Aucune colonne d’association à un utilisateur : cette opération administrative
se fait explicitement dans la fiche client. Aucun compte n’est créé par import.

Statuts acceptés : true/false, 1/0, oui/non, actif/archivé. Les montants utilisent
un point décimal, sans symbole monétaire ; MAD est la valeur par défaut.

## Prévalidation et doublons

Les SKU/codes répétés, formats invalides, conversions incohérentes, collisions de
codes-barres et références du même fournisseur sont bloquants. Les noms proches
signalent seulement une vérification de variante : aucune fusion automatique.
La détection de similarité utilise des groupes de préfixes normalisés et un
seuil de rapprochement ; elle n’est pas un moteur de dédoublonnage exhaustif.
Les noms et téléphones seuls ne sont jamais des identifiants uniques.

Les catégories et marques inconnues ne sont jamais créées silencieusement.
Leurs rapprochements ou créations sont récapitulés dans le lot signé puis soumis
à la confirmation finale et aux permissions de l’utilisateur.

## Modes et préservation

**CREATE** : ajoute les nouveaux codes et ignore les fiches existantes avec
avertissement. Les erreurs bloquantes du lot empêchent son exécution.

**UPDATE** : crée les nouveaux et ne modifie les existants que sur les champs
explicitement cochés. Pour les produits : nom, description, pièces par boîte,
caractéristiques, catégorie et marque. Pour les partenaires : coordonnées,
classification et autres champs administratifs autorisés ; l’interface propose
les coordonnées usuelles. Pas de mise à jour implicite des UUID, codes/SKU,
statuts, images, conditionnements, références de stock ou codes internes.
Les associations existantes ne sont pas réécrites par un import produit.

Les nouveaux conditionnements et associations se créent via les services métier.
Les mises à jour descriptives réutilisent le service catalogue et conservent les
conditionnements existants, leurs versions et leurs codes. Les champs fournisseur
provisoires restent inchangés sur les fiches existantes.

## Transaction, concurrence et historique

Le fichier brut est lu en mémoire, puis abandonné. Le lot privé PostgreSQL contient
les lignes normalisées et les options, un hash du fichier, une signature HMAC,
l’utilisateur responsable, les compteurs et une expiration par défaut de 60 minutes.
Le client ne peut pas remplacer son contenu à la confirmation. Un autre utilisateur
ne peut pas consulter, confirmer ni télécharger son rapport, même par UUID connu.

Le catalogue est empreinté avant/après l’analyse puis vérifié à la confirmation.
Une modification concurrente impose une nouvelle prévisualisation (409).
L’exécution verrouille les tables métier concernées contre les écritures concurrentes
et les relit sous la même transaction. Les imports doivent donc être planifiés
sur une période compatible avec ce verrouillage local ; ce n’est pas un système
distribué d’import en arrière-plan.

Le lot est verrouillé et passe à COMPLETED une seule fois. Toute erreur métier
annule toutes ses écritures. Un lot invalide n’est jamais importé partiellement.
Une double confirmation renvoie 409. Après succès, les lignes temporaires sont
effacées ; l’historique conserve les résultats et compteurs. Les dates et le
responsable sont traçables. L’historique affiché est celui de l’utilisateur courant.

Nettoyage des lots expirés (simulation par défaut) :

```powershell
docker compose exec backend python -m app.cli cleanup-imports
# Action opérateur facultative sur le contenu temporaire expiré, pas les données métier :
docker compose exec backend python -m app.cli cleanup-imports --apply
```

La suppression des fichiers bruts est immédiate car ils ne sont jamais enregistrés
sur disque. Le nettoyage des lignes expirées en base doit être lancé régulièrement
par l’opérateur ; aucun planificateur système n’est installé automatiquement.

## Exports et sécurité

Exports CSV/XLSX des produits, clients et fournisseurs selon filtres. Les produits
incluent conditionnements fabricants et associations fournisseurs actives dans
leurs colonnes structurées. Un export de consultation séparé contient aussi les
codes internes, unités et facteurs. Aucun mot de passe/hash/token/secret n’est
exporté. Les exports clients sont réservés à ADMIN ; SALES_AGENT et CUSTOMER n’ont
aucun export global. STOCK_MANAGER n’a pas accès aux conditions clients.

XLSX : chaînes forcées au type Texte, notamment les identifiants et les chaînes
ressemblant à des formules. CSV : tous les champs sont entre guillemets et les
préfixes dangereux sont neutralisés par une apostrophe. Les logiciels tableurs
ne partagent pas une interprétation universelle de CSV : préférer XLSX pour les
échanges sensibles et ne pas supprimer ces protections en réenregistrant.
Voir [OWASP sur l’injection CSV](https://owasp.org/www-community/attacks/CSV_Injection).

Les exports XLSX principaux peuvent être réimportés par le parcours de validation
sans fusion implicite ; seuls les champs sélectionnés seront mis à jour. Les CSV
de consultation neutralisés peuvent contenir des apostrophes de protection et ne
sont pas garantis identiques pour une réimportation automatique. L’export des
codes internes est exclusivement destiné à la consultation, pas à leur création.

Le lecteur Excel utilise `read_only`, refuse les formules et les liens externes,
et borne la taille décompressée avant chargement ; `defusedxml` protège le parsing
XML. Référence : [API openpyxl](https://openpyxl.readthedocs.io/en/stable/api/openpyxl.reader.excel.html).
Les limites configurables `IMPORT_MAX_BYTES` (maximum compatible HTTP : 5 Mo),
`IMPORT_MAX_ROWS` (10 000 par défaut) et `IMPORT_EXPIRY_MINUTES` sont des variables
de processus/Compose. Les exports principaux sont bornés à 10 000 fiches.

## Tests et fichiers fictifs

Les modèles et cas CSV versionnés dans `backend/tests/fixtures/imports` sont
explicitement fictifs, sans véritables coordonnées. Pour les régénérer dans le
cache ignoré, avec un fichier de 4 001 références :

```powershell
.\backend\.venv\Scripts\python.exe scripts/generate_import_fixtures.py --volume
```

Cas : valide-30, doublons, code-barres invalide, facteur invalide, champs manquants,
référence existante (après import du valide), zéros initiaux, accents. Les tests
PostgreSQL sont transactionnels et isolés dans `stockpilot_test`. La mesure réelle
de volumétrie et ses conditions sont consignées dans `PHASE_1B_REPORT.md`.
