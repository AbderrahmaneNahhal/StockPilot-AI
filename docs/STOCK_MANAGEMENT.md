# Gestion des stocks — Phase 1C

Les emplacements sont configurables : dépôts `WAREHOUSE` et véhicules `VEHICLE`.
Créer deux dépôts et un camion est un scénario de recette, jamais une constante
du moteur. Aucune quantité n’est initialisée automatiquement sur les produits existants.

## Unités, états et disponibilité

Chaque produit conserve son unité de référence Phase 1A. Toutes les quantités
persistées sont des `NUMERIC(30,6)` PostgreSQL, manipulées avec `Decimal` et une
précision de calcul de 60 chiffres. Entrées limitées à six décimales ; une
conversion nécessitant une septième décimale est refusée, sans arrondi silencieux.

`physique = commercialisable + endommagé + quarantaine`.
`disponible = commercialisable − réservé`.
Le réservé est un sous-ensemble du commercialisable. Il n’est jamais ajouté au
physique. Exemple : physique 100, endommagé 5, réservé 20 ⇒ disponible 75.
Les quantités de produits d’unités différentes ne sont jamais additionnées dans
un indicateur de tableau de bord. Les indicateurs comptent des références.

Le formulaire montre une conversion indicative ; le serveur recalcule exactement
et exige le facteur et la version vus par l’opérateur. Chaque écriture conserve
nom/unité du conditionnement, quantité saisie, facteur, version et quantité normalisée.
Un changement ultérieur de facteur ne réécrit aucun mouvement. Les changements
d’unité ou de conditionnement de référence existants restent interdits par le catalogue.

## Modèle relationnel

```mermaid
erDiagram
    USERS ||--o{ STOCK_LOCATIONS : responsable_ou_commercial
    PRODUCTS ||--o{ STOCK_BALANCES : possede
    STOCK_LOCATIONS ||--o{ STOCK_BALANCES : contient
    STOCK_OPERATIONS ||--o{ STOCK_MOVEMENTS : ecritures_immuables
    STOCK_LOCATIONS ||--o{ STOCK_MOVEMENTS : localise
    PRODUCTS ||--o{ STOCK_MOVEMENTS : trace
    PRODUCT_PACKAGINGS ||--o{ STOCK_MOVEMENTS : instantane
    STOCK_LOCATIONS ||--o{ STOCK_RESERVATIONS : reserve
    STOCK_RESERVATIONS ||--o{ STOCK_RESERVATION_EVENTS : liberations
    STOCK_LOCATIONS ||--o{ STOCK_INVENTORIES : compte
    STOCK_INVENTORIES ||--o{ STOCK_INVENTORY_LINES : lignes
    PRODUCTS ||--o{ STOCK_THRESHOLDS : seuil_local_ou_global
    IMPORT_BATCHES ||--o{ STOCK_OPERATIONS : reference_documentaire
```

Le lien lot/bon utilise la référence documentaire du bon, sans nouveau fichier brut
persisté. Un transfert produit deux écritures par ligne : delta négatif à la
source, positif à la destination. Les états restent distincts dans les deux dépôts.
Les soldes constituent une projection du registre ; aucune API ne permet de les éditer directement.

## Opérations et contrôles

| Opération | Effet et autorité |
| --- | --- |
| INITIAL_STOCK | Premier comptage uniquement pour un couple sans historique ; pas de réinitialisation |
| STOCK_IN | Entrée justifiée, fournisseur actif et document facultatifs ; aucune facture |
| STOCK_OUT | Sortie commercialisable justifiée, limitée au disponible ; aucune vente |
| TRANSFER | Deux emplacements actifs distincts ; conservation physique globale |
| DAMAGE / QUARANTINE | Commercialisable vers l’état choisi ; physique conservé |
| RECOVERY | Endommagé ou quarantaine vers commercialisable ; physique conservé |
| DISPOSAL | Retrait physique définitif, administrateur et motif obligatoires |
| INVENTORY_ADJUSTMENT | Écarts issus uniquement d’un inventaire validé par ADMIN |
| REVERSAL | Contrepassation ADMIN unique et motivée ; reprend les instantanés historiques |

Les sorties, transferts et dommages ne peuvent pas consommer les quantités
réservées. Une contrepassation est refusée si les quantités nécessaires ont été
consommées ou réservées. Un registre validé ne se modifie ni ne se supprime : des
triggers PostgreSQL protègent opérations, mouvements et événements de libération.
Les opérations à plusieurs lignes sont intégralement atomiques.

## Transactions, concurrence et idempotence

Ordre de verrouillage commun : clé d’idempotence (`pg_advisory_xact_lock`), puis
emplacements triés, produits triés, soldes triés et verrouillés `FOR UPDATE`.
Les verrous produits sérialisent aussi les opérations du même produit entre
plusieurs emplacements et ses changements de conditionnement. Les créations de
soldes utilisent une clé composée et `ON CONFLICT DO NOTHING`.
Les inventaires verrouillent leur en-tête ; les libérations verrouillent leur
réservation, avant les mêmes verrous logistiques. Aucun de ces services ne prend
ensuite un verrou sur un autre inventaire ou une autre réservation.

Les contraintes SQL refusent les négatifs et `réservé > commercialisable`.
Les lectures paginées des stocks utilisent `SET LOCAL jit = off` dans leur
transaction : les compilations LLVM ne sont pas adaptées à ces petites lectures.
Les plans SQL instrumentés ont confirmé le coût de compilation ; les paramètres
globaux PostgreSQL sont conservés. Les statistiques après import peuvent faire
varier le choix de plan et les mesures doivent être refaites sur le serveur cible.
Le serveur recontrôle à la confirmation, après l’aperçu. La même clé et le même
contenu, pour le même acteur, restituent l’opération existante ; changer le
contenu sous la même clé est refusé. Les imports et validations d’inventaire
répétés retournent un conflit et ne produisent aucune seconde écriture.
Un délai réseau ne signifie pas une annulation : réessayer la même confirmation
ou consulter l’historique avant de préparer une nouvelle demande.

## Réservations et camion

Créer une réservation avec produit, emplacement, conditionnement, quantité,
motif, référence externe et éventuellement client/expiration. La libération
partielle saisit une quantité **en unité de référence** ; vide libère tout.
L’expiration est contrôlée : l’échéance passée reste réservée jusqu’à l’action
explicite « Constater l’expiration », auditée et idempotente. Aucun ordonnanceur implicite.

Le transfert de la portion réservée est volontairement différé. Libérer puis
transférer et réserver à nouveau nécessite des actions explicites : cette suite
n’est pas atomique et ne remplace pas un futur transfert de réservation.
Il n’existe pas de statut FULFILLED sans future opération métier physique définie.

Le camion est un emplacement. Chargement/déchargement = transfert interne ;
retour d’un invendu = transfert, sans remboursement. Un retour de marchandises
endommagées reste `DAMAGED`. Aucun module de vente, GPS, tournée ou Flutter.
Le scan clavier sélectionne le produit **et son conditionnement** ; il n’ajoute
ni ligne ni quantité automatiquement. Chaque ajout de ligne est explicite pour éviter les doubles lectures.

## Inventaires et seuils

`DRAFT → IN_PROGRESS → PENDING_VALIDATION → VALIDATED` ; annulation possible
avant validation. Choisir des produits ou une catégorie. L’ouverture fige chaque
état et la version de solde. Chaque ligne doit compter les trois états, même à
zéro, et fournir un motif. Vide reste « Non renseigné » et empêche la soumission.
La validation génère les seuls écarts, puis clôture l’inventaire ; sans écart,
le bon est conservé et aucune écriture de quantité n’est créée.

Une modification de quantité **ou réservation** depuis l’ouverture invalide la
photographie : validation refusée, annuler puis ouvrir/recompter un inventaire de
rapprochement. Aucun mouvement récent n’est écrasé. Le comptage commercialisable
ne peut pas devenir inférieur aux réservations actives.

Les seuils sont locaux ou globaux, minimum ≥ 0 et cible facultative ≥ minimum.
La vue locale utilise uniquement les seuils locaux ; la vue globale ceux sans
emplacement. Rupture = disponible nul, faible = disponible positif sous minimum.
« À vérifier » inclut endommagé et quarantaine. Aucune prévision ni valorisation.

## Permissions appliquées par l’API

| Fonction | ADMIN | STOCK_MANAGER | SALES_AGENT | CUSTOMER |
| --- | --- | --- | --- | --- |
| Lire les stocks et mouvements | Tous | Tous les emplacements | Véhicules affectés seulement | Non |
| Administrer les emplacements | Oui | Non | Non | Non |
| Entrées, sorties, transferts, états, réservations, seuils | Oui | Oui | Non | Non |
| Préparer et compter un inventaire | Oui | Oui | Non | Non |
| Valider écarts, contrepasser, détruire | Oui | Non | Non | Non |
| Import initial, export filtré | Oui | Oui | Non | Non |

Hypothèse de délégation à faire valider : STOCK_MANAGER est autorisé sur **tous**
les emplacements actifs. Pas de liste d’accès individuelle pour ce rôle à cette
phase. SALES_AGENT ne voit que les écritures de ses véhicules, y compris dans un
transfert impliquant un dépôt ; aucun détail de l’autre emplacement n’est retourné.
Le client n’accède à aucun stock interne. Les sessions déconnectées sont refusées.

## Import, export et impression

Import / Export → « Stock initial compté » → modèle CSV/Excel → fichier → aperçu
→ confirmation explicite. Colonnes : SKU, Code emplacement, Conditionnement
(nom exact ou UUID), Quantité, État (`SALEABLE`, `DAMAGED`, `QUARANTINE`), Motif.
Une seule ligne par produit/emplacement/état, quantité strictement positive.
Ne pas renseigner un zéro initial : l’absence de mouvement représente un stock nul.
Les colonnes ne contiennent aucun JSON. Excel : identifiants en Texte, sans formule.

Limites Phase 1B réutilisées : 5 Mio, 10 000 lignes, détection macros/liens/formules,
protection ZIP, lots privés signés HMAC et expirant par défaut après 60 minutes.
La confirmation vérifie à nouveau produits, emplacements, versions et historique.
Un seul échec annule tous les emplacements du lot. Les motifs de ligne restent
dans le registre ; le fichier brut et le contenu temporaire ne sont pas conservés après exécution.

Exports CSV/Excel depuis Stocks, Mouvements, Inventaires ; filtres contrôlés par
l’API. Maximum 10 000 lignes de stock/inventaire, 50 000 écritures de mouvements ;
filtrer par emplacement pour un catalogue de plus de 4 000 références. Protection
contre les formules réutilisée de 1B. Le bon de transfert HTML s’imprime en A4 ou
s’enregistre en PDF : marges 15 mm, désactiver les en-têtes/pieds de page navigateur.
Les étiquettes A4/thermiques et marges Code 128 Phase 1A sont conservées.
Impression physique et lecture par douchette restent à valider sur le matériel réel.

## Rapprochement et exploitation

```powershell
docker compose exec backend python -m app.cli reconcile-stock
```

Lecture seule en photographie PostgreSQL cohérente. Compare les trois états du
registre et les réservations actives à chaque solde ; aucun recalcul écrit, aucun
« correctif » automatique. `GET /api/v1/stock/reconcile` est réservé à ADMIN et
prend brièvement des verrous partagés. Investiguer tout écart avant de poursuivre.
Migration additive `c3dd31a7f104`, après `b2aa0cb28c92` ; aucun ancien fichier de
migration modifié, aucune base recréée et aucun volume supprimé.
