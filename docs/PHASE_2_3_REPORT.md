# StockPilot AI · Phase 2.3

**7 décembre 2026 · Casablanca**

La pile principale fonctionne sur **PostgreSQL 17.12, pgvector 0.8.7 et
pg_trgm 1.6**. Le frontend, l’API et les connexions en lecture-écriture
sont disponibles sur les ports habituels. Le redémarrage contrôlé et
la restauration de la première sauvegarde pgvector ont réussi.

## 1. Autorisation de bascule

Le propriétaire a déclaré avoir consulté la recette 2.2 et validé
l’ordre du catalogue. Il a explicitement autorisé la bascule sous
réserve des contrôles d’intégrité, avec conservation de toutes les
données, sauvegardes et volumes historiques.

## 2. État initial

- Branche `main`, commit `acdb52c`, alignée sur la référence locale
  `origin/main`. Les modifications 2.1 et 2.2 ont été conservées.
- Projet `stockpilot-ai`, backend, frontend et PostgreSQL sains,
  PostgreSQL 17.12 Alpine, révision `c3dd31a7f104`. Digest de l’image
  `sha256:f9cf3e1f0066f0eb0c48707d864f0ac5941e9ff454a072077d97a4d278d07d73`.
  Les services écoutaient sur 5173, 8000 et 5432, en boucle locale.
- Espace avant bascule **240,91 Gio** disponibles sur C:. Image
  Debian/pgvector qualifiée disponible localement. Le contrôle source
  correspondait au dernier snapshot 2.2 et le rapprochement stocks
  signalait zéro écart.

## 3. Sauvegardes réalisées

| Capture | Dossier local protégé | Dump logique | TAR médias | Exercice de restauration |
| --- | --- | ---: | ---: | --- |
| Alpine sous gel | `data/backups/phase21-20261207t163340z-5043/` | 83 346 octets | 81 920 octets | Copie Alpine sur le port 55443, puis nouvelle pile Debian |
| pgvector après reprise | `data/backups/phase21-20261207t163559z-2b2a/` | 83 963 octets | 81 920 octets | Copie Debian sur le port 55446, avec pgvector et révision préservés |

SHA-256 contrôlés et dossiers avec ACL protégées à deux entrées.
Le second contrôle de la source pgvector concordait avec son
manifeste. Les deux copies de contrôle sont arrêtées et leurs volumes
sont conservés. Le préfixe `phase21-` est le format du script réutilisé.

## 4. Procédure exécutée

1. Construction des images du nouveau projet et exécution des suites
   non destructives sur des bases fictives de qualification. Le
   catalogue principal est resté disponible pendant ces vérifications.
2. Arrêt du frontend et du backend historiques, absence de clients SQL
   concurrents vérifiée. Une transaction PostgreSQL a gardé des verrous
   `SHARE` sur les tables métier pendant la sauvegarde et son contrôle.
   Le TAR a été lu sur un montage en lecture seule, sans réseau.
3. Sauvegarde logique et inventaire de lignes issus du même snapshot,
   vérification de l’archive, restauration de contrôle sur Alpine.
   Arrêt de PostgreSQL historique après comparaison avec le snapshot.
4. Démarrage de PostgreSQL Debian sans port hôte pour la restauration.
   Chargement logique transactionnel avec propriétaires et privilèges,
   puis chargement média sur le nouveau volume. Vérifications avant
   migration, application explicite d’Alembic et contrôle d’index.
5. Démarrage normal avec PostgreSQL en lecture seule, vérifications
   applicatives, redémarrage contrôlé et comparaison des données.
   Levée du gel après les contrôles, renouvellement des connexions
   backend et confirmation du fonctionnement en lecture-écriture.

## 5. Configuration PostgreSQL finale

Projet Compose officiel `stockpilot-ai-pgvector`. Serveur
**17.12 (Debian 17.12-1.pgdg12+1)** sur linux/amd64. Image
`pgvector/pgvector@sha256:b513c48566e4777cd3370451400000c78eda6a08131d68f4c31d4a76f27bd8fd`.
UTF-8, fournisseur libc, `en_US.utf8` pour la collation et la
classification, versions de collation enregistrée et effective 2.36.
PostgreSQL sur `127.0.0.1:5432`, API sur `127.0.0.1:8000` et
frontend sur `127.0.0.1:5173`. Les trois services sont sains.
Qdrant et MinIO restent dans le profil optionnel.

## 6. Extensions

| Extension | Version | Origine |
| --- | --- | --- |
| `vector` | 0.8.7 | Activée par la révision `a21e5173b804` |
| `pg_trgm` | 1.6 | Présente dans la source, restaurée et vérifiée |
| `plpgsql` | 1.0 | Extension standard |

Le test de cosinus sur le clone Debian a retrouvé les deux vecteurs
attendus, à distances **0** et **0,2**. Le benchmark complet de phase 2.1
reste la référence. Aucun index approximatif ajouté.

## 7. Migrations Alembic

Tête unique **`a21e5173b804`**. Le fichier de la révision qualifiée
a rejoint `backend/alembic/versions/` sans changer son identifiant,
son parent `c3dd31a7f104` ni son SQL. Les migrations métier préexistantes
ont été conservées. `backend/alembic_phase21.ini` reste un alias des
commandes historiques, avec le même graphe que `backend/alembic.ini`.
En fonctionnement normal, `alembic current --check-heads` contrôle le
schéma avant Uvicorn. Une montée de version est une commande explicite
de maintenance.

## 8. Données avant et après

Les inventaires des **23 tables** ont les mêmes nombres de lignes.
Les empreintes des **22 tables métier** sont identiques. La
23e table, `alembic_version`, contient la nouvelle révision.
Les **37 clés étrangères** et leur état de validation correspondent.
Les **84 index B-tree** ont passé `amcheck`, sans anomalie et sans
index invalide. Les propriétaires, ACL et permissions SQL concordent
avec le rôle de la pile source. Le rapprochement principal est
cohérent sur zéro solde. La suite Chromium a contrôlé cinq soldes
fictifs sans écart sur la base de test.

## 9. Intégrité des médias

Un média référencé a été restauré et comparé par SHA-256. Le TAR
avant et après bascule est identique. La route de lecture d’image
du backend a servi ces mêmes octets dans la sonde privée. Le
démarrage ordinaire a confirmé le montage du nouveau volume média.

## 10. Tests

| Contrôle | Résultat |
| --- | --- |
| Backend PostgreSQL/pgvector | **141 tests réussis** dans la base de test isolée |
| Frontend | **55 tests réussis** |
| Playwright Chromium | **27 scénarios réussis** dans une base fictive distincte, y compris connexion et rôles |
| Laboratoire | **9 tests réussis** |
| TypeScript, Vite et build Docker | Réussis |
| Compose, Alembic et cosinus exact | Réussis |
| Pile principale | `/health`, `/ready` et proxy Nginx disponibles. Refus d’un accès sans session, avec jeton invalide ou sans session enregistrée. |

Sur la base principale en lecture seule, une instance ASGI locale sans
port réseau a utilisé un principal de lecture pour contrôler les routes
produits, catégories, marques, clients, fournisseurs, stocks et images,
les quatre tris et le rapprochement. Aucune connexion authentifiée avec
un mot de passe réel n’a été tentée sur cette base. Le parcours de
connexion complet et les écritures sont couverts par la recette isolée.
La première sonde du clone avait omis sa variable de chemin média.
Elle a réussi après alignement sur la configuration Compose.

## 11. Persistance après redémarrage

La pile cible a été arrêtée et redémarrée par le Compose officiel avec
le gel SQL encore actif. Après redémarrage, les deux montages, les
empreintes des données et du média, les droits, la révision et les
extensions étaient conformes. Après réouverture, une nouvelle connexion
backend indiquait `transaction_read_only=off`. Aucun scénario d’écriture
fictive n’a été exécuté sur la base principale.

## 12. Indisponibilité

**106,39 secondes** mesurées entre le début de l’arrêt historique
et la confirmation du retour du backend en lecture-écriture,
le **7 décembre de 17:33:38 à 17:35:24** à Casablanca. La mesure inclut
la sauvegarde fraîche, la restauration de contrôle, la bascule,
les vérifications et le redémarrage.

## 13. Volumes historiques

| Projet | PostgreSQL | Médias | État |
| --- | --- | --- | --- |
| `stockpilot-ai` | `stockpilot-ai_postgres_data` | `stockpilot-ai_product_images` | Volumes présents, trois conteneurs historiques arrêtés |
| `stockpilot-ai-pgvector` | `stockpilot-ai-pgvector_postgres_data` | `stockpilot-ai-pgvector_product_images` | Volumes actifs, montages vérifiés |

Les volumes de recette ont également été conservés, après arrêt
des conteneurs temporaires. Le cluster Debian a utilisé son propre
volume dès sa création.

## 14. Retour arrière

**Avant toute écriture sur la cible**, arrêter le projet pgvector,
relancer PostgreSQL Alpine puis son backend et son frontend par
leurs identifiants historiques conservés. Attendre la readiness et
comparer la base et le média à la sauvegarde fraîche avant
réouverture. Cette voie était intégrée à l’orchestrateur et
avait été répétée en 2.2. Aucune anomalie critique ne l’a déclenchée.

**Depuis la reprise des écritures**, maintenir les deux chemins
séparés. En cas d’incident, geler les services et les clients SQL,
produire une nouvelle sauvegarde pgvector et inventorier les
opérations depuis le point de bascule. Valider sur une copie
un rejeu idempotent ou une reprise complète avant une nouvelle
ouverture. Redémarrer directement l’ancienne base perdrait les
opérations intervenues après bascule.
[Runbook PostgreSQL](PHASE_2_1_POSTGRES_RUNBOOK.md)

## 15. Sécurité et Git

Le contrôle des empreintes de `.env` et de la clé JWT confirme leur
préservation. Les sauvegardes, archives ZIP d’audit, accès de recette,
secrets, datasets privés, poids et venv sont exclus de Git. Les archives
préexistantes restent sur le poste. Les journaux et certificats
contenant des métadonnées privées se trouvent sous ACL dans le dossier
de sauvegarde ou dans les caches ignorés. Aucun commit, push ou
changement de mot de passe.
L’audit Git a vérifié 179 fichiers indexés et 217 chemins de travail
sans signalement de secret.

## 16. Fichiers modifiés

- `docker-compose.yml` cible pgvector, ses nouveaux volumes et la
  vérification Alembic. `ai_lab/configs/postgres-cutover.compose.yml`
  conserve la compatibilité des anciennes commandes.
- La révision `a21e5173b804` a été déplacée vers
  `backend/alembic/versions/`. `backend/alembic_phase21.ini` a été
  aligné sur le graphe unique.
- `scripts/cutover_postgres.py` et `scripts/verify_phase23_app.py`
  exécutent l’exercice et la sonde. `scripts/qualify_postgres.py`,
  `scripts/rehearse_postgres.py` et le Compose de recette ont été adaptés.
- `.gitignore`, README, documentation du laboratoire, architecture,
  décisions techniques, guide de développement, roadmap et runbook
  ont été actualisés.

## 17. Commandes de démarrage et de maintenance

```powershell
docker compose config --quiet
docker compose up -d
docker compose ps
docker compose exec backend alembic current --check-heads
docker compose exec backend python -m app.cli reconcile-stock
py -3.11 scripts/qualify_postgres.py backup --source pgvector
docker compose stop
```

Lors d’une initialisation ou d’une migration approuvée, lancer
`docker compose up -d --wait postgres`, puis
`docker compose run --rm --no-deps backend alembic upgrade head` et
`docker compose up -d --wait`. Utiliser le projet officiel pour
la maintenance courante. Le script de bascule est réservé au transfert
initial et refuse un volume cible déjà présent.

## 18. Décision pour la phase 2A

**GO technique.** Le socle PostgreSQL/pgvector est en service, les
tests passent et la sauvegarde post-bascule a été restaurée. La
phase 2A reste conditionnée à l’autorisation du corpus et à la
validation de son périmètre. Elle pourra démarrer sur CPU, selon
la roadmap. Aucun chantier OCR, VLM, adaptation ni agentique n’a
été démarré pendant la phase 2.3.
