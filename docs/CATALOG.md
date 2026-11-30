# Catalogue, conditionnements et codes-barres — Phase 1A

## Modèle relationnel livré

```mermaid
erDiagram
    USER ||--o{ AUTH_SESSION : "possède"
    USER o|--o{ AUDIT_EVENT : "réalise"
    CATEGORY ||--o{ PRODUCT : "classe"
    BRAND o|--o{ PRODUCT : "identifie"
    PRODUCT ||--|{ PRODUCT_PACKAGING : "propose"
    PRODUCT_PACKAGING ||--o{ BARCODE : "identifié par"
    USER {
        uuid id PK
        string username UK
        string password_hash
        string role
        boolean is_active
    }
    AUTH_SESSION {
        uuid id PK
        uuid user_id FK
        string refresh_hash
        string csrf_hash
        datetime expires_at
        boolean revoked
    }
    LOGIN_BUCKET {
        string key_hash PK
        int attempts
        datetime window_start
    }
    AUDIT_EVENT {
        uuid id PK
        uuid actor_id FK
        uuid entity_id
        string action
        jsonb changes
        datetime created_at
    }
    CATEGORY {
        uuid id PK
        string name
        string name_key UK
        boolean is_active
    }
    BRAND {
        uuid id PK
        string name
        string name_key UK
        boolean is_active
    }
    PRODUCT {
        uuid id PK
        string sku UK
        string name_key
        uuid category_id FK
        uuid brand_id FK
        jsonb characteristics
        int pieces_per_box
        string image_key
        boolean is_active
        boolean is_demo
    }
    PRODUCT_PACKAGING {
        uuid id PK
        uuid product_id FK
        string unit
        decimal factor
        boolean is_reference
        boolean is_saleable
        boolean is_active
        int version
    }
    BARCODE {
        uuid id PK
        uuid packaging_id FK
        string value UK
        string kind
        string format
    }
```

Catégories plates : aucune hiérarchie réelle n’a été confirmée, donc pas de
gestion d’arbres prématurée. Noms de catégories/marques normalisés sans accents,
sans distinction de casse et avec espaces normalisés, puis contrainte unique.
L’archivage conserve les liens existants ; une référence archivée ne peut être
affectée à un nouveau produit. Les produits déjà liés restent modifiables.

Chaque variante commercialisée séparément dispose d’un produit et d’un SKU stable.

Création du SKU : 2 à 64 caractères ASCII, lettres, chiffres, tirets `-` et
underscores `_`, premier caractère alphanumérique. Le formulaire et l’API retirent
les espaces aux extrémités et normalisent en majuscules ; les espaces internes,
points et tirets typographiques sont refusés. `STY-BIC-001` et `STY_BIC_001` sont
valides. Un jeu de cas commun vérifie le pattern HTML natif et les réponses API.
Les SKU déjà présents sont conservés et ne sont pas réécrits par cette correction.
Les caractéristiques sont un dictionnaire borné de libellés/valeurs, pas un moteur
de variantes. Catégorie obligatoire, marque et référence fournisseur provisoire
facultatives. Aucun prix ou stock global n’est présent dans le modèle produit.

## Conditionnements

Boîte proposée comme référence lors de la création, avec exceptions configurables
`CARTON`, `PACK`, `REAM`, `OTHER`. Aucun conditionnement « pièce » n’est vendu.
`pieces_per_box` est une information facultative et positive, sans création
d’une vente à la pièce. Le facteur carton est obligatoirement renseigné par produit,
sans facteur universel présupposé.

Tous les facteurs sont directs vers la référence, stockés en `NUMERIC(16,6)` et
traités par `Decimal` : pas de graphe de conversions ambigu. Un seul conditionnement
de référence, actif, facteur 1 : contrôles Pydantic/service, index unique partiel
et triggers différés PostgreSQL. Noms distincts par produit, facteurs strictement
positifs, quantités de conditionnements entières et strictement positives.

Exemple **fictif** : boîte = référence, 50 stylos par boîte, carton = 20 boîtes.
3 cartons = 60 boîtes ; 2 cartons et 5 boîtes = 45 boîtes. Le champ pièces ne
multiplie pas cette conversion : le résultat est en boîtes, pas en pièces.

Le SKU, l’unité et le rôle de référence d’un conditionnement existant sont stables.
On peut ajouter d’autres conditionnements via la fiche produit ou archiver les
anciens ; aucun effacement implicite. Les changements incrémentent `version` et
écrivent un événement d’audit avant/après dans la même transaction. Une conversion
retourne quantité, facteur appliqué et version de chaque ligne. Les futures lignes
de vente/stock devront enregistrer ce snapshot ; aucune vente ni mouvement n’est
créé dans cette phase.

## Codes-barres et étiquettes

Code fabricant enregistré sous forme de chaîne, zéros initiaux préservés.
Formats supportés : Code 128 ASCII imprimable, EAN-13, EAN-8, UPC-A, ITF-14.
Longueur et clé de contrôle sont vérifiées pour les formats numériques. Une clé
valide ne constitue pas une preuve d’attribution GS1 par le fabricant.

Sans code fourni, chaque conditionnement reçoit un code interne `SP-` suivi de
12 caractères hexadécimaux aléatoires. Préfixe réservé, génération exclusivement
côté serveur, unicité globale de `barcodes.value` en PostgreSQL, sans possibilité
d’associer un même code à plusieurs produits/conditionnements. Une collision
concurrente est refusée transactionnellement (409), jamais enregistrée en double.
La génération explicite est idempotente : le code interne existant est renvoyé.
Les identifiants sont immuables via l’API pour préserver la traçabilité.

Les internes sont imprimés en **Code 128 classique, non GS1** ; aucun EAN officiel
n’est fabriqué arbitrairement. Les étiquettes contiennent nom, SKU, conditionnement,
graphique PNG 300 dpi, texte lisible et mention interne/fabricant. L’impression
utilise un document HTML dédié, sans script, aperçu sandboxé dans l’interface.
Le champ `layout` de `POST /api/v1/labels` choisit le support, sans modifier les
identifiants :

| Support | Valeur API | Mise en page |
| --- | --- | --- |
| A4 portrait (défaut) | `A4` | Marges 10 mm ; deux colonnes de 80 × 45 mm et cinq rangées, jusqu’à 10 étiquettes par page |
| Thermique 80 × 45 mm | `THERMAL_80X45` | Une étiquette par page de 80 × 45 mm, marge de page nulle |
| Thermique 100 × 50 mm | `THERMAL_100X50` | Une étiquette par page de 100 × 50 mm, marge de page nulle |

Les codes longs occupent 190 × 45 mm et toute une rangée en A4 ; ils réduisent
donc la capacité de la page. La pagination tient compte de ces rangées et évite
les coupures d’étiquette. Les formats proposés ne présument pas d’une planche
adhésive commerciale précise : alignement et espacement sont à vérifier sur le
papier retenu. Le maximum reste 100 étiquettes par appel, tous formats confondus.

Les modules Code 128 font 0,23 mm, le PNG est à 300 dpi et conserve sa dimension
physique : aucune réduction automatique. Les zones de silence latérales font
3 mm (plus de 10 modules) et la marge intérieure de l’étiquette ajoute 3 mm de
chaque côté. Un code trop large pour le format thermique choisi renvoie 422 ;
choisir un support plus large ou A4. Le texte du produit peut être raccourci,
jamais le motif ni la valeur du code-barres.

Dans l’aperçu, choisir le support puis cliquer **Imprimer** après chargement.
Dans la boîte d’impression du navigateur :

1. Sélectionner A4 ou définir exactement 80 × 45 / 100 × 50 mm dans le pilote
   de l’imprimante thermique. Respecter l’orientation du modèle.
2. Choisir **100 % / Taille réelle**, sans « Ajuster à la page ».
3. Dans **Plus de paramètres**, décocher **En-têtes et pieds de page** pour
   supprimer URL, date et numéros ajoutés par le navigateur.
4. Conserver les marges CSS pour A4 ; ne pas ajouter de marges personnalisées.
   En thermique, marge de page nulle ; la marge interne reste intégrée au document.
5. Pour exporter un PDF, choisir **Enregistrer au format PDF**, avec les mêmes
   réglages, puis vérifier le nombre de pages et les dimensions du document.

Le navigateur et le pilote peuvent imposer leurs propres limites : l’application
ne modifie pas les préférences système et ne peut pas garantir le papier choisi.
Le motif est décodé par logiciel dans les tests. **L’impression physique, la
calibration et la lecture par une vraie douchette restent à valider sur le
matériel du grossiste**, pour chaque support. Un code fabricant est aussi rendu
en Code 128 avec la même valeur, sans prétendre recréer son symbole GS1.

`GET /api/v1/barcodes/lookup?value=...` donne exactement le produit et le
conditionnement identifié, ou un 404 explicite. La recherche catalogue accepte
nom/SKU/code exact. Une douchette peut saisir dans le champ puis envoyer Entrée ;
le bouton recherche exacte ouvre la fiche et indique le conditionnement reconnu.
Pas de scan caméra, Flutter ou reconnaissance visuelle dans cette phase.

## Images privées

JPEG/PNG/WebP, maximum 5 Mo, limite HTTP préalable 6 Mo avec ou sans Content-Length.
Vérification par Pillow du contenu réel, limite de pixels, rejet des fichiers
invalides, transcodage JPEG RGB, taille maximale 2000 × 2000 et suppression des
métadonnées. L’extension ou le MIME déclaré par le navigateur ne suffit pas.
Le nom reçu n’est jamais utilisé : clé serveur UUID `.jpg`, chemin validé, aucune
chaîne Base64 dans PostgreSQL, aucun montage statique public.

Lecture par endpoint authentifié, RBAC et `Cache-Control: private, no-store`.
Stockage natif sous `backend/storage/products/` (ignoré par Git), Docker sous
`/app/storage/products`, volume persistant `product_images` accessible à l’utilisateur
non root. Remplacement : nouveau fichier, transaction SQL, puis retrait de l’ancien.
Si l’écriture SQL échoue, le nouveau fichier est retiré. En cas de crash entre
fichier et commit, une commande de réconciliation repère les fichiers non référencés
de plus d’une heure ; mode simulation par défaut :

```powershell
docker compose exec backend python -m app.cli cleanup-images
# Suppression uniquement après revue explicite du résultat :
docker compose exec backend python -m app.cli cleanup-images --apply
```

Les accès au stockage sont regroupés dans `catalog/images.py` pour faciliter une
future migration objet, sans activer MinIO/Qdrant maintenant.

## Pagination et jeux de données

Listes serveur : filtre catégorie/marque/statut, tri nom/SKU/récent avec identifiant
secondaire stable, pages de 1 à 100 références. L’interface utilise 20 par page.
Index SKU/code uniques, clés étrangères et GIN `pg_trgm` sur le nom normalisé.
Les chaînes de recherche sont paramétrées et les caractères LIKE échappés.

`seed-demo --confirm-fictitious` génère 30 références `DEMO-*`, noms `[FICTIF]`,
catégories/marques « Démo », produits actifs/archivés, cartons aux facteurs variés,
codes avec/sans fabricant. Idempotence par SKU, sans écrasement des produits
existants et sans historique commercial. Le jeu de volume de 4 000 références
`PERF-*` est créé exclusivement dans une transaction de la base `*_test`, puis
annulé : jamais ajouté à la base de développement.
