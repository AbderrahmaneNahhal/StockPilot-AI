# StockPilot AI · Frontières et délégation 3A.1

## Frontière web et service

La façade métier conserve le JWT web, la session SQL et la décision d’autorisation. Elle construit un périmètre de recette côté serveur. Pour l’adaptateur HTTP, elle rend sa connexion métier au pool avant l’appel réseau, puis vérifie de nouveau la session et les permissions avant de restituer la réponse. Un test à une seule connexion confirme le retour effectif au pool et le refus d’une restitution après révocation.

Les délégations internes utilisent Ed25519 et un type JWT propre. Chaque profil contrôle l’algorithme, l’émetteur, l’audience, la finalité, la portée, des UUID de sujet, session, jeton et requête, ainsi que les bornes `iat`, `nbf` et `exp`. La durée maximale est de 20 secondes. Le jeton lie l’identifiant de requête et le SHA‑256 du corps canonique JSON. Un destinataire reçoit la clé publique de vérification. La clé privée du sens Business → IA reste dans le Business Service pendant l’exécution. Les identités du harnais de qualification sont générées localement pour la recette fictive. [Profils de délégation](../packages/interservice/delegation.py) · [Bonnes pratiques JWT](https://www.rfc-editor.org/rfc/rfc8725.html) · [Algorithmes PyJWT](https://pyjwt.readthedocs.io/en/stable/algorithms.html)

| Sens | Émetteur | Audience | Finalité et portée |
| --- | --- | --- | --- |
| Business → IA | `stockpilot-business` | `stockpilot-ai` | `answer_request`, `answers:request` |
| IA → futurs outils | `stockpilot-ai` | `stockpilot-business-read` | `tool_read`, `tools:read` |

Le premier sens est exercé sur l’API réelle. Le second est préparé avec une clé et un vérificateur distincts. Le validateur côté métier bornera les capacités à des lectures, reverra l’utilisateur et la session en base et exige une fonction de consommation unique. Les tests vérifient le refus d’un jeton rejoué, d’une mutation et d’une session révoquée. Aucune route d’outils n’est publiée. Le futur outil devra contrôler l’objet métier concret, utiliser un registre de rejeu durable du côté métier et appliquer les droits courants avant restitution. Les états privés du Business Service ne sont pas transmis au runtime d’inférence.

## Rejeu, saturation et limites

Le service IA réserve atomiquement `jti` via une contrainte primaire PostgreSQL et `INSERT … ON CONFLICT DO NOTHING`. La réservation n’est possible qu’avant l’expiration, vérifiée aussi par l’horloge SQL. Deux appels simultanés portant le même jeton donnent un seul succès et un refus `409`. Le registre contient uniquement le nonce et son expiration. Le rôle applicatif ne peut effacer un nonce. Une bascule ou un redémarrage des processus conserve cette protection tant qu’ils partagent la même base durable. Une restauration sur un état antérieur ou des bases divergentes par réplique peut perdre des réservations. La remise en service dans ce cas exige une fenêtre couvrant la durée de vie maximale des jetons ou la rotation de la clé d’émission. Une purge des jetons expirés relève d’une opération distincte du propriétaire SQL. La recette n’installe pas de purge planifiée.

Le client limite à deux les appels en vol dans la recette, avec délai total de 1,5 s et sans relance automatique. Un appel abandonné côté client garde sa place jusqu’à la fin réelle du travail transport. Le service limite aussi à deux ses admissions simultanées, borne la taille de corps et son temps de lecture et renvoie `429` en saturation. Il refuse d’utiliser une délégation si son registre SQL est indisponible. Les contrôles de PostgreSQL bornent le délai de connexion, de verrou et d’instruction. Les journaux gardent UUID, état HTTP et durée. Les questions, clés et jetons complets ne figurent pas dans les traces. Les services écoutent sur des réseaux Compose privés sans port hôte publié. Dans cette recette fictive à un hôte, le lien est HTTP interne. Un transport chiffré et authentifié, la rotation des clés et une politique d’accès aux sources sont à qualifier avant tout usage externe ou réel.

## Isolation PostgreSQL

Les deux bases applicatives `stockpilot` et `stockpilot_ai` partagent une instance de recette. Une base technique de provisionnement identifie le projet isolé. L’AI Service rejoint son réseau SQL et le réseau de contrôle. Le Business Service rejoint son propre réseau SQL et le réseau de contrôle. Les droits `PUBLIC` de connexion ont été retirés sur les bases du périmètre et les droits de schéma sont attribués explicitement.

| Identité | Droits pertinents |
| --- | --- |
| `stockpilot_ai_owner` | Propriétaire de la base et du schéma IA, sans login. |
| `stockpilot_ai_migrator` | Connexion à la base IA et passage explicite au rôle propriétaire pour la migration versionnée. Son secret est limité au job de migration. |
| `stockpilot_ai_runtime` | Connexion à la base IA, `USAGE` sur `ai_security`, lecture de la révision et insertion des deux colonnes du registre avec lecture de retour de `jti`. Pas de DDL, modification ou suppression de nonce. |
| `stockpilot_business_runtime` | Connexion à la base métier et droits de lecture du profil de recette, plus les seules écritures de session, de limitation de connexion, d’audit et de réhachage nécessaires au login. Aucun droit sur la base IA. |

Les essais de connexion entre bases ont été faits avec les identités réelles de la recette. Les rôles IA applicatif et migrateur sont refusés sur `stockpilot`, et le rôle métier est refusé sur `stockpilot_ai`. La base IA contient seulement les tables `schema_revision` et `used_delegations`. L’extension pgvector de l’image PostgreSQL est disponible pour le futur. Elle n’est pas installée dans la base IA à cette étape. [Migration IA](../services/ai/ai_service/migrations/0001.sql) · [Provisionnement de recette](../ai_lab/phase_3a1/recipe.py) · [Privilèges PostgreSQL](https://www.postgresql.org/docs/17/ddl-priv.html) · [Preuves de qualification](phase_3a1_results/qualification.json)
