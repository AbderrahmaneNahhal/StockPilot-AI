# Authentification et permissions — Phase 1A

## Stratégie livrée

Connexion par identifiant nominatif (3–120 caractères, normalisé en minuscules)
et mot de passe. Les nouveaux mots de passe comportent 12 à 128 caractères et
sont hachés avec Argon2id : mémoire 19 456 Kio, deux passes, parallélisme 1,
sel aléatoire. Aucun mot de passe ni hash n’est retourné dans les schémas API.
Les erreurs de validation n’exposent pas les valeurs saisies.

Le `username` est nettoyé aux extrémités et normalisé en minuscules de manière
identique à la création, à la connexion et à la récupération locale. Le nom
affiché n’est pas un identifiant de connexion. Les mots de passe conservent
exactement leur casse, leurs caractères et leurs espaces ; aucun nettoyage
silencieux ne leur est appliqué. Un secret composé uniquement d’espaces est refusé.

JWT d’accès HS256, durée par défaut 10 minutes, uniquement en mémoire JavaScript.
Les claims `sub`, `sid`, `exp`, `iat`, `nbf`, `iss`, `aud`, `typ` sont requis,
l’algorithme est imposé au décodage, émetteur/audience contrôlés. Ni localStorage
ni sessionStorage ne contiennent de token. Swagger utilise le bouton Authorize
avec un Bearer issu d’une connexion ; ne pas partager cette valeur.

Chaque requête privée vérifie aussi en PostgreSQL que l’utilisateur est actif,
que sa session lui appartient, n’est pas révoquée et n’a pas expiré. Le rôle vient
de la base, pas d’un claim de permissions périmé. Désactivation, changement de
rôle et changement de mot de passe révoquent les sessions de l’utilisateur.
Déconnexion : révocation de la session courante, donc des JWT déjà émis qui s’y
rattachent, puis suppression des cookies. Une panne réseau ne prétend pas avoir
effectué une déconnexion serveur.

Session de renouvellement : secret opaque aléatoire, cookie `sp_refresh`,
`HttpOnly`, `SameSite=Strict`, chemin `/api/v1/auth`, sans domaine explicite.
Seule son empreinte SHA-256 est conservée dans `auth_sessions`. Rotation à chaque
renouvellement sous verrou de ligne ; durée absolue par défaut de 12 heures,
sans prolongation de l’expiration en base. Les requêtes concurrentes du même
frontend partagent un seul renouvellement en cours. Les anciens refresh ne sont
jamais acceptés ; un refresh incorrect avec CSRF actuel révoque la session.

Les cookies sont `Secure` en `APP_ENV=production` et sans `Secure` uniquement
pour permettre le développement HTTP sur localhost. Ne pas déployer cette
configuration locale telle quelle sur Internet. Le fonctionnement supporté est
le proxy de même origine Vite/Nginx ; le navigateur ne connaît pas les hôtes Docker.

## CSRF et limitation des tentatives

Login, refresh et logout refusent une origine hors de `CORS_ORIGINS` et
`Sec-Fetch-Site: cross-site`. Refresh/logout exigent en plus un double jeton :
cookie lisible `sp_csrf` (chemin `/`) et header `X-CSRF-Token` identiques, puis
vérification de l’empreinte liée à la session en base. Le refresh est HttpOnly,
le jeton CSRF ne donne pas accès aux ressources à lui seul. Les CLI peuvent
omettre Origin mais restent soumises à ces contrôles de session et CSRF.
Les mutations du catalogue utilisent un Bearer explicite, pas une authentification
implicite par cookie ; les cookies seuls ne permettent pas d’écrire dans le catalogue.

Limitation partagée et persistante PostgreSQL : 5 tentatives par identifiant et
30 par adresse de connexion sur 15 minutes, réussites incluses. Les clés de
compteurs sont HMACées avec la clé serveur ; aucun mot de passe n’est stocké.
HTTP 429 et `Retry-After` lorsque la fenêtre est épuisée. Ne pas faire confiance
à un header IP arbitraire fourni au backend. Derrière Nginx, la limite IP est
conservatrice et agrège les connexions du proxy ; son dimensionnement devra être
réévalué sur le terrain. Cette mesure limite les essais, sans prétendre éliminer
tous les scénarios de déni de service.

## Matrice explicite

| Opération | ADMIN | STOCK_MANAGER | SALES_AGENT | CUSTOMER |
| --- | --- | --- | --- | --- |
| Connexion / renouvellement / déconnexion | Oui | Oui | Oui | Oui |
| Lire/modifier son nom et changer son mot de passe | Oui | Oui | Oui | Oui |
| Dashboard interne | Oui | Oui | Oui | Non |
| Lire catalogue, catégories et marques actifs | Oui | Oui | Oui | Non |
| Lire archives | Oui | Oui | Non | Non |
| Créer/modifier/archiver catalogue et référentiels | Oui | Oui | Non | Non |
| Ajouter codes fabricants / générer codes internes | Oui | Oui | Non | Non |
| Lire images et imprimer étiquettes autorisées | Oui | Oui | Oui | Non |
| Téléverser/remplacer/retirer une image | Oui | Oui | Non | Non |
| Vérifier des conversions | Oui | Oui | Oui | Non |
| Administrer utilisateurs, rôles et activation | Oui | Non | Non | Non |
| Accéder à un catalogue B2B | Prévu Phase 8 | Prévu Phase 8 | Prévu Phase 8 | Prévu Phase 8 |

401 signifie session manquante/invalide/expirée/révoquée ; 403 signifie identité
connue sans permission ou contrôle CSRF/origine refusé. Les ressources archivées
hors du périmètre d’un commercial renvoient 404. Le dernier administrateur actif
est protégé contre désactivation/déclassement, sous verrou transactionnel partagé.
Aucune permission d’administration n’est accordée par un champ frontend seul.

## Clé et premier administrateur sous Windows

Depuis la racine, avec l’interpréteur existant :

```powershell
$Python311 = "$env:LOCALAPPDATA\Python\pythoncore-3.11-64\python.exe"
& $Python311 scripts/init_secrets.py
docker compose up --build -d --wait
docker compose exec backend python -m app.cli bootstrap-admin
```

Sur une installation standard, `py -3.11 scripts/init_secrets.py` convient aussi.
Le générateur utilise 64 octets aléatoires, crée `.secrets/jwt.key` uniquement
s’il manque et ne l’affiche pas. Le fichier est ignoré par Git et monté en lecture
dans `/run/secrets/jwt_key` pour Docker. En natif, ce même fichier est lu depuis
la racine ; `JWT_SECRET` dans l’environnement du processus est une alternative.
Sans clé privée valide, le backend refuse le démarrage : aucun secret public de secours.

La commande bootstrap demande identifiant, nom affiché, puis mot de passe masqué
et confirmation. Elle refuse si un administrateur actif existe déjà. Pour une
exécution non interactive, `STOCKPILOT_ADMIN_PASSWORD` peut venir d’un gestionnaire
de secrets/variable de processus, jamais d’un argument ou d’un fichier suivi.
Les autres comptes sont créés via l’interface Utilisateurs par l’administrateur.
La commande n’est pas exécutée automatiquement au démarrage et aucun compte
administrateur réel n’est livré.

## Récupération locale d’un compte existant

Depuis un terminal PowerShell interactif à la racine du projet :

```powershell
docker compose up -d --build --no-deps --wait backend
docker compose exec backend python -m app.cli reset-password --username admin@stockpilot.local
```

Saisir deux fois le nouveau mot de passe masqué (12 à 128 caractères). Aucun
argument de mot de passe ni variable d’environnement n’est accepté pour cette
réinitialisation : `STOCKPILOT_ADMIN_PASSWORD` concerne uniquement le bootstrap.
Ne pas utiliser `-T`, un pipe ou une redirection. Si la saisie masquée n’est pas
disponible, l’opération refuse le repli en clair ; le bootstrap interactif utilise
la même protection.

La commande exige l’accès opérateur au conteneur et à la base, ne crée aucun
utilisateur, conserve nom, rôle et activation, hache/vérifie le nouveau secret
avec Argon2id, révoque toutes les sessions de ce compte et journalise uniquement
un événement d’audit sans secret. Elle ne supprime aucune donnée et ne remet pas
à zéro les compteurs de connexion. Un compte désactivé reste désactivé.

Sur <http://localhost:5173>, saisir le `username` exact et le mot de passe qui
vient d’être défini. Un HTTP 429 demande d’attendre la fin de la fenêtre de
15 minutes ; redémarrer le service ou réinitialiser le mot de passe ne contourne
pas cette protection. Un HTTP 401 signifie que la paire identifiant/mot de passe
n’a pas été acceptée ; une requête mal formée renvoie 422 et une origine refusée 403.
Diagnostic de l’incident : [AUTH_LOGIN_FIX.md](AUTH_LOGIN_FIX.md).

## Limites et décisions

Les permissions Phase 1B s’ajoutent à cette matrice, avec projections des réponses
clients pour SALES_AGENT, fournisseurs/prix réservés à ADMIN/STOCK_MANAGER,
imports/exports interdits aux comptes CUSTOMER et lots privés au propriétaire.
Voir [PARTNERS.md](PARTNERS.md) pour la matrice complète des partenaires.

Pas d’inscription publique, d’email de récupération, de MFA ou d’intégration SSO
dans cette phase. L’administrateur peut définir un nouveau mot de passe dans
l’interface ; un opérateur local peut utiliser la CLI ci-dessus. La remise
sécurisée et la politique organisationnelle de récupération restent à convenir.
Les cookies Strict limitent les intégrations intersites futures. Plusieurs onglets
peuvent entrer en concurrence sur la rotation ; une reconnexion peut être requise.
Les tokens restent sensibles même lorsqu’ils sont seulement en mémoire ; la
prévention XSS et les mises à jour des dépendances restent nécessaires.

Références : [FastAPI JWT](https://fastapi.tiangolo.com/tutorial/security/oauth2-jwt/),
[PyJWT : vérification des claims](https://pyjwt.readthedocs.io/en/latest/usage.html).
