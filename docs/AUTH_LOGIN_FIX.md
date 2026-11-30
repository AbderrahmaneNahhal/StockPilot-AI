# Diagnostic et récupération de connexion administrateur

Contrôle local du 30 novembre 2026 après création du compte administrateur.
Aucun mot de passe ni hash réel n’a été affiché ou exporté. Aucune réinitialisation
du mot de passe réel n’a été exécutée : sa nouvelle valeur doit être choisie et
saisie par le propriétaire dans son terminal.

## Constat et cause des réponses

| Point contrôlé | Résultat observé |
| --- | --- |
| Compte recherché par `admin@stockpilot.local` | Trouvé dans la même base que le backend Docker |
| Normalisation stockée | Identifiant canonique, sans espaces aux extrémités, en minuscules |
| Rôle et activation | ADMIN, actif |
| Nom affiché `admin` | Aucun compte avec ce username ; le nom affiché n’est pas un login |
| Hash enregistré | Format Argon2id, version 19, mémoire 19 456 Kio et deux passes |
| Compteur du compte au diagnostic | 3 tentatives dans la fenêtre, compte non bloqué |
| Journaux de connexion | 401 observés ; aucune donnée de formulaire journalisée |
| Frontend | POST JSON `{username, password}`, mot de passe transmis sans transformation |
| Schéma et service | Identifiant email autorisé, recherche insensible à la casse, vérification Argon2id |
| Parcours synthétique bootstrap/schéma/hash | Vérification réussie, sans toucher au compte réel |

Le seul rejet 401 dans le service de connexion correspond à un utilisateur absent,
désactivé ou à un échec de vérification de mot de passe. Pour le username indiqué,
le compte existe et est actif : **le mot de passe présenté n’est pas accepté par
le hash enregistré**. Les JWT ne sont émis qu’après cette vérification.
Ni health/ready, ni la configuration des tokens n’expliquent ce rejet.
Une requête invalide renverrait 422, une origine interdite 403 et la limitation 429.

Le mot de passe réel n’étant ni connu ni collecté, il n’est pas possible d’attribuer
avec certitude l’écart à la saisie du bootstrap, à une variable privée employée
au bootstrap ou à une saisie ultérieure. Le format correct d’un hash ne prouve
pas qu’il correspond au mot de passe que son propriétaire pense avoir défini.

## Défaut logiciel découvert et corrections

Un test supplémentaire a montré que `InputSchema.str_strip_whitespace=True`
supprimait aussi les espaces autour des `SecretStr`. Ce nettoyage était commun
à la création et à la connexion : il ne suffit pas à expliquer les 401 de cet
incident. Il violait néanmoins la conservation exacte d’un mot de passe.

Les schémas d’authentification préservent désormais exactement les secrets,
pour bootstrap, login, création/modification administrative et changement de
mot de passe personnel. Seuls identifiants et noms affichés sont nettoyés ; les
usernames partagent la même règle de validation et de normalisation. Les secrets
vides, uniquement composés d’espaces, et les nouvelles valeurs hors 12–128
caractères restent refusés. Pour un compte créé avec le précédent nettoyage,
utiliser une réinitialisation si le mot de passe choisi comprenait des espaces.

La nouvelle CLI `reset-password --username ...` :

- impose deux saisies masquées, refuse le repli visible de `getpass` et n’accepte
  pas de mot de passe dans les arguments ou l’environnement ;
- ne crée pas de compte, ne change pas le rôle ni l’activation ;
- produit un nouveau hash Argon2id et vérifie son aller-retour avant écriture ;
- révoque les sessions et écrit un événement d’audit sans mot de passe ni hash ;
- conserve les compteurs et toutes les données métier.

L’accès Docker local est nécessaire ; aucune route de récupération publique n’a
été ouverte. Aucun rôle, contrôle CSRF, cookie ou limite de tentatives n’a été réduit.

## Procédure exacte de connexion

Dans PowerShell interactif :

```powershell
Set-Location C:\Users\HP\StockPilot-AI
docker compose up -d --build --no-deps --wait backend
docker compose exec backend python -m app.cli reset-password --username admin@stockpilot.local
```

1. Saisir deux fois un nouveau mot de passe de 12 à 128 caractères. Rien ne
   s’affiche pendant la saisie, ce qui est normal. Ne pas utiliser `-T` ni une
   redirection, et ne pas transmettre le mot de passe dans le chat.
2. Attendre le message de confirmation de réinitialisation et révocation.
3. Ouvrir <http://localhost:5173> et recharger la page. Utiliser comme identifiant
   `admin@stockpilot.local` et saisir le nouveau mot de passe ; ignorer une
   éventuelle ancienne valeur proposée par le navigateur.
4. Si HTTP 429 apparaît, attendre la fin de la fenêtre de 15 minutes, puis faire
   une nouvelle tentative. Ne pas relancer en boucle. Les compteurs ne sont pas
   contournés par cette procédure. Un 401 persistant nécessite de contrôler la
   paire saisie ; aucun secret ne doit être ajouté aux logs pour l’investiguer.

Ne pas relancer `bootstrap-admin` : l’administrateur existe déjà.

## Non-régression et état des données

**54 tests backend et 18 tests frontend réussis**, y compris la régression Phase 0.
TypeScript et build Vite réussis. Le backend corrigé a été reconstruit et démarré,
les trois services Docker sont healthy et Alembic reste au head `5c644a5165ac`.
Health, ready, Swagger et OpenAPI renvoient 200 sur le backend et via le proxy.

Les nouveaux tests couvrent le bootstrap interactif avec username email et casse
mixte, les secrets contenant espaces/accents/symboles, le JSON exact envoyé par le
formulaire, la réinitialisation, la révocation des anciens accès, la conservation
du compte et des limites, le compte inexistant, le compte désactivé, les saisies
invalides et le refus de `getpass` non masqué. Une première exécution a effectivement
reproduit le nettoyage indésirable des secrets ; ce test réussit après correction.
L’avertissement connu HTTPX/Starlette TestClient reste non bloquant.

L’audit de 108 fichiers ne détecte aucun secret ; `.env` est ignoré et son empreinte
reste identique, la clé JWT reste ignorée, le contrôle des valeurs privées locales
dans les sources et le build est valide. `git diff --check` est propre et aucun
changement n’est indexé.

Le compte réel n’est pas utilisé pour les essais de mot de passe. Les tests
d’intégration et la vérification de récupération utilisent exclusivement une base
dédiée et des secrets synthétiques ; le mot de passe réel reste inchangé tant que
le propriétaire n’exécute pas la commande interactive. `.env`, clé JWT, produits,
utilisateurs et volumes sont conservés. Aucun commit ni push.
