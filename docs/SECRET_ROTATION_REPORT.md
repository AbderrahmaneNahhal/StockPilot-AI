# Rotation des identifiants PostgreSQL exposés

Intervention du 10 décembre 2026, heure de Casablanca. Le mot de passe du
rôle `stockpilot` a été renouvelé sur la base principale. Une nouvelle
connexion avec l’ancien mot de passe est refusée après redémarrage de
PostgreSQL. Le propriétaire a confirmé les sept vérifications du profil métier.
Les anciens conteneurs Alpine ont été retirés après archivage vérifié.

## Cible et dépendances

| Élément | Vérification |
| --- | --- |
| Projet | `stockpilot-ai-pgvector`, arrêté en début d’intervention |
| PostgreSQL | Conteneur existant `stockpilot-ai-pgvector-postgres-1`, base et rôle `stockpilot`, port publié sur loopback |
| Stockage | Volume `stockpilot-ai-pgvector_postgres_data`. Volumes média `stockpilot-ai-pgvector_product_images` et `stockpilot-ai-pgvector_document_storage` |
| Schéma | Révision Alembic `a21e5173b804` avant et après intervention |
| Dépendances | PostgreSQL et API principale utilisaient l’ancien mot de passe. L’URI native privée le contenait également. Les scripts natifs résolvent la configuration via `get_settings()` et la recette documentaire utilise ses propres identifiants. |
| Récupération | Accès d’administration par socket Unix, exercé sur le conteneur. Établissement d’une nouvelle identité de mot de passe par ce canal testé sur la fixture. |
| Réutilisation historique | L’API et PostgreSQL Alpine du projet `stockpilot-ai` utilisaient les anciens paramètres. Leur configuration est conservée dans l’archive chiffrée. |

Le rapprochement des paramètres de connexion s’est fait localement en mémoire.
La mise à jour privée porte sur les deux champs qui contenaient le mot de passe
PostgreSQL. L’empreinte du fichier JWT concorde avant et après.

## Sauvegarde et vérification sur cible isolée

À **16 h 41 min 26 s**, la capture du cluster principal a été prise avant
rotation, avec les services métier arrêtés. Le dump de base et l’export global
des rôles sans leurs mots de passe, ainsi que les copies de configuration,
ont été chiffrés en AES‑256‑GCM. La clé de sauvegarde est protégée séparément
par DPAPI, pour le compte Windows local. Les archives ont été relues et
authentifiées après écriture. [Documentation de pg_dump](https://www.postgresql.org/docs/17/app-pgdump.html)

La restauration a duré **6,421 s** sur un nouveau volume et dans un conteneur
PostgreSQL sans réseau ni port publié. Les comptages et empreintes concordent
pour **23 tables et 45 lignes**, et Alembic indique `a21e5173b804`. L’export
global conserve les définitions des rôles, et le dump conserve les
propriétaires et les ACL de la base. La vérification sur cible utilise une
identité fictive et omet l’application des propriétaires et ACL d’origine.
Le conteneur restauré a été arrêté. Le volume et les archives sont conservés
dans leur périmètre privé.

## Qualification fictive et rotation principale

- Le test isolé a utilisé un PostgreSQL pgvector neuf, la chaîne Alembic
  réelle jusqu’à `a21e5173b804` et une image API à part. L’image démarre sur
  ce schéma sans migration automatique. Le login et les lectures du catalogue,
  des clients, des fournisseurs et des stocks donnent `200` avec le compte
  fictif. Les documents restent désactivés.
- Le test a confirmé l’acceptation du nouveau mot de passe, le refus de l’ancien
  et la fermeture d’une session ouverte avant la rotation. Une seconde rotation
  via le socket d’administration a validé la récupération, avec un troisième
  mot de passe. Les essais initiaux ont permis de reconnaître le refus renvoyé
  par libpq et de cibler les sessions à fermer via une sélection matérialisée.
- Sur la base principale, le vérificateur SCRAM a été calculé côté client et
  envoyé par entrée standard de la session SQL d’administration. Le mot de passe
  en clair a été transmis uniquement aux clients autorisés et au fichier privé
  de configuration. La session témoin antérieure a été fermée, puis le nombre
  de sessions antérieures a été vérifié à zéro avant la recréation PostgreSQL.
  Les essais TCP ont confirmé le refus de l’ancien mot de passe avant et après
  cette recréation. [Vérificateurs libpq](https://www.postgresql.org/docs/17/libpq-misc.html#LIBPQ-PQENCRYPTPASSWORDCONN) ·
  [Fermeture de session PostgreSQL](https://www.postgresql.org/docs/17/functions-admin.html)
- Les conteneurs PostgreSQL et API ont été recréés avec les paramètres privés
  actualisés. Le frontend existant a été redémarré. À **16 h 44 min 14 s**,
  le profil métier était accessible, **13,406 s** après le début de la bascule.
  La séquence de recréation PostgreSQL a pris **1,890 s**. La pile métier étant
  déjà arrêtée au départ, le début de son indisponibilité historique est inconnu.

## Vérifications après reprise

| Contrôle principal | Résultat |
| --- | --- |
| Identifiant renouvelé | Connexion TCP acceptée après redémarrage. Ancien mot de passe refusé. |
| Services | PostgreSQL disponible, `/health` et `/ready` à `200`. Frontend `/healthz` et readiness via son proxy à `200`. |
| Authentification | Appel anonyme à `/auth/me` refusé avec `401`. Le propriétaire a récupéré l’accès ADMIN et confirmé sa connexion sur la pile principale. |
| Catalogue, clients, fournisseurs et stocks | Les quatre lectures authentifiées ont réussi sur la fixture et ont été validées manuellement par le propriétaire sur la pile principale. |
| Photos produits | Affichage validé manuellement par le propriétaire. |
| Intégrité | Les 23 empreintes de table avant réouverture et l’empreinte du média concordent. Le contrôle après réouverture confirme la même intégrité métier. |
| Révision | Même système PostgreSQL et révision `a21e5173b804` après intervention. |
| Profil | Seuls PostgreSQL, l’API et le frontend sont actifs pour le projet principal. La capacité documentaire indique `disabled`, `/documents` répond `404` et le propriétaire a confirmé la désactivation des fonctions IA. |
| Journaux | Le contrôle local trouve zéro occurrence des mots de passe PostgreSQL ancien et nouveau, du mot de passe MinIO historique et de la clé JWT dans les journaux depuis la bascule. |

## MinIO et ancien environnement Alpine

Aucun conteneur MinIO StockPilot ni connexion applicative à MinIO n’a été
trouvé dans le périmètre local contrôlé. Le conteneur MinIO arrêté d’un autre
projet ne réutilise pas le mot de passe historique dans sa configuration examinée.
Les paramètres MinIO subsistent dans la sauvegarde privée et dans le `.env`
historique par conservation de la configuration. Aucun service MinIO n’a été
relancé ni aucune identité extérieure modifiée.

L’ancien mot de passe PostgreSQL est révoqué sur pgvector. Les trois conteneurs
`stockpilot-ai-postgres-1`, `stockpilot-ai-backend-1` et `stockpilot-ai-frontend-1`
étaient arrêtés avec la politique de redémarrage `no`. Leur retrait empêche
un `docker start` accidentel de leur ancienne configuration. L’opération a
conservé les volumes `stockpilot-ai_postgres_data` et
`stockpilot-ai_product_images`, ainsi que les réseaux `stockpilot-ai_host_access`,
`stockpilot-ai_internal` et `stockpilot-ai_web`. Ces ressources sont distinctes
de celles du projet principal `stockpilot-ai-pgvector`. [Retrait de conteneurs Docker](https://docs.docker.com/reference/cli/docker/container/rm/)

Le dernier dump logique Alpine et son archive média concordent avec leurs
empreintes enregistrées. Le dossier est protégé par ACL et la restauration
historique avait confirmé la révision `c3dd31a7f104`. Une nouvelle archive à
froid contient les deux volumes, les systèmes de fichiers exportés des trois
conteneurs, leurs images et leur configuration. La relecture authentifiée et
les empreintes ont été vérifiées une seconde fois avant le retrait. Le cluster
source est resté arrêté pendant la copie. L’archive est privée, chiffrée en
AES‑256‑GCM, et sa clé est protégée séparément par DPAPI.

### Restauration future d’Alpine

1. Retrouver le manifeste privé, l’archive et la clé DPAPI. Vérifier les
   empreintes des fichiers chiffrés et authentifier les archives avant
   extraction. Les flux de sauvegarde contiennent le nonce de 12 octets,
   l’archive gzip chiffrée et l’étiquette GCM de 16 octets.
2. Charger les images conservées et extraire les deux archives de volumes
   dans de nouveaux volumes dédiés en gardant permissions et propriétaires.
   Utiliser des noms distincts et garder les volumes d’origine en archive.
3. Démarrer uniquement la copie PostgreSQL Alpine, avec `--network none`
   et sans port publié. Vérifier la révision, les données et les médias via
   le canal local. Le dump logique vérifié constitue une autre source de
   restauration pour une cible Alpine compatible.
4. Renouveler le mot de passe de l’ancien rôle via le canal local. Vérifier
   le refus de l’ancien mot de passe. Générer des identités et une clé JWT
   propres à la recette si une API de restauration devient nécessaire. Toute
   exposition réseau exige une validation distincte après ces contrôles.

## Worker de recette et CLI

Le worker `stockpilot-documents-demo-document-worker-1` était actif et
`unhealthy`. Sa seule base cible était la base PostgreSQL fictive du même projet,
à l’arrêt. Aucun processus de décodage ni d’OCR n’était actif. Le worker a été
arrêté proprement et ses ressources de recette sont conservées.

Le refus de la réinitialisation ADMIN provenait d’une saisie hors de la
politique de 12 à 128 caractères, dont au moins un caractère non blanc.
La CLI déployée masquait cette erreur de validation. Le correctif local
affiche la règle et limite le diagnostic SQL au `SQLSTATE`. Les **cinq tests
ciblés** et les essais de réinitialisation, de révocation et de login sur la
recette à `a21e5173b804` ont réussi. Le backend principal utilise l’image
déployée lors de la rotation. Le correctif de diagnostic est qualifié en
recette et sa livraison sur la pile principale relève d’une décision distincte.
[Code CLI](../backend/app/cli.py) · [Tests ciblés](../backend/tests/test_cli.py)

## Restrictions restantes

Les cibles de latence sémantique et de latence stock sous charge restent
dépassées. La qualification d’un profil PyTorch corrigé et l’application
d’une politique de rétention approuvée restent partielles. Les décisions sur
l’activation IA principale, les données commerciales réelles et l’ouverture
de la Phase 2D restent distinctes de la publication du code.
[Matrice de validation 2C.1](PHASE_2C1_VALIDATION_MATRIX.json)

## Lot Git

Le script d’audit corrigé et une recherche explicite des valeurs anciennes et
nouvelles donnent zéro occurrence dans les fichiers versionnables actuels.
Les valeurs des cinq commits historiques restent documentées par catégorie et
commit dans la checklist. Les paramètres privés, sauvegardes, clés de
chiffrement, archives, poids et checkpoints satisfont les tests d’exclusion.
Les 164 empreintes gelées concordent.

Le lot final reprend les 326 chemins de la rotation et ajoute la CLI, ses
tests et la règle Git de préservation des fichiers gelés. La checklist
établit le nombre, la taille et la liste exacte. L’autorisation couvre
l’ajout sélectif à l’index. Le commit et le push restent soumis à la
validation finale du propriétaire.
[Checklist Git actualisée](PHASE_2C1_GIT_CHECKLIST.md)
