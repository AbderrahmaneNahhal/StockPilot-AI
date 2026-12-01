# Recette automatisée — Phases 1B et 1C

**1er décembre 2026 — version applicative 0.4.0.** Résultat final : **27 scénarios
End-to-End réussis sur 27, zéro échec et zéro scénario ignoré**. Cette exécution
automatisée ne constitue aucune validation humaine, impression physique ou
lecture avec une douchette réelle. Aucune Phase 2 commencée, aucun commit ni push.

## 1. Environnement de test

Windows, Python 3.11, Node.js 24, PostgreSQL 17 Docker existant. Playwright
**1.65.1**, Chromium **159.0.8154.6**, entièrement headless. Les fenêtres Chrome
du propriétaire ne sont pas utilisées. FastAPI et Vite temporaires écoutent
uniquement sur `127.0.0.1`, sur des ports libres générés à chaque exécution.

Base finale : `stockpilot_e2e_20261201_113448_e678111c_test`, créée spécifiquement
pour cette recette, migrations jusqu’à `c3dd31a7f104`. Quatre comptes applicatifs
fictifs ADMIN/STOCK_MANAGER/SALES_AGENT/CUSTOMER, avec identifiants et mots de passe
aléatoires générés par `secrets`. Aucun mot de passe réel demandé ou saisi.
La base est conservée ; les comptes de recette sont désactivés et leurs sessions
révoquées en fin d’exécution. Les services temporaires sont arrêtés.

Résultats ignorés par Git :
`.cache/e2e/20261201_113448_e678111c/`. Ce dossier contient aussi une configuration
privée d’exécution : ne pas le publier. Les huit fichiers CSV/Excel existants de
`.cache/phase1c-fixtures/` ont été réutilisés sans modification. Seul un CSV
invalide dérivé a été créé dans le dossier de résultats pour les tests négatifs.

## 2. Architecture des tests End-to-End

- `scripts/run_e2e.py` : nouvelle base par exécution, empreintes privées avant/après,
  migrations, comptes fictifs, démarrage/arrêt des services, vérifications et révocation.
- `frontend/playwright.config.mjs` : Chromium headless, un worker, aucun retry,
  sorties dans `.cache/e2e/`. Refus de démarrer sans configuration de recette isolée.
- `frontend/e2e/combined.e2e.mjs` : 27 tests en série, dans l’ordre du guide, avec
  sélecteurs accessibles et assertions sur les réponses et les résultats PostgreSQL.
- `scripts/e2e_probe.py` : lecture SQL limitée à une base `stockpilot_e2e_*_test`,
  soldes, doublons, inventaires et rapprochement ; aucune correction de quantité.
- `scripts/review_e2e_templates.py` : lecture des modèles, types, JSON et dimensions,
  sans sauvegarde ni modification Excel ; projections HTML de contrôle.
- `scripts/verify_e2e_documents.py` : décodage logiciel des Code 128, formats PDF,
  contenus des huit exports et respect des filtres.
- `scripts/audit_git_secrets.py` : audit index/arbre de travail, sans afficher les secrets.

Les parcours métier passent réellement par React : formulaires, sélections,
téléversements, confirmation, téléchargements et recherche. Aucun mock ni réponse
API simulée. Les comptes initiaux sont des prérequis créés dans la base isolée.
Les appels HTTP directs complètent les parcours pour les refus de permissions,
les rejeux et les courses concurrentes ; ils ne remplacent pas les étapes UI.
Les transferts temporaires des essais de concurrence sont contrepassés de manière
tracée, puis le stock supplémentaire est sorti via l’interface pour restaurer le scénario.

Les traces réseau et vidéos sont désactivées pour éviter d’enregistrer les
identifiants d’authentification. Les captures demandées portent sur des données fictives.

## 3. Tableau des 27 scénarios

« Réussi » désigne le périmètre logiciel automatisé, uniquement.

| Nº | Scénario | Statut | Résultat réellement observé |
| --- | --- | --- | --- |
| 1 | Client | Réussi | Import XLSX, répétition CSV sans doublon, modification de ville depuis le formulaire ; une fiche de recette. |
| 2 | Fournisseur | Réussi | Imports XLSX/CSV, modification du pays, archivage puis réactivation ; une fiche conservée. |
| 3 | Catalogue | Réussi | Deux produits, quatre conditionnements et quatre codes ; répétition CSV sans duplication, aucun stock automatique. |
| 4 | Association fournisseur | Réussi | `REF-FICTIF-001`, unité boîte et prix de référence 12,25 MAD enregistrés depuis la fiche produit. |
| 5 | Codes et étiquettes | Réussi | Recherche exacte boîte/carton, quatre PDF A4/thermiques ; deux images Code 128 décodées et comparées aux codes attendus par logiciel. |
| 6 | Erreurs d’import | Réussi | SKU dupliqué et conditionnements invalides signalés ; confirmation désactivée et aucun produit supplémentaire. |
| 7 | Dépôt 1 | Réussi | `DEP-FICTIF-1` créé depuis le formulaire ; code validé nativement par Chromium. |
| 8 | Dépôt 2 | Réussi | `DEP-FICTIF-2` créé sans quantité initialisée automatiquement. |
| 9 | Camion | Réussi | `CAM-FICTIF-1` créé et affecté au commercial fictif. |
| 10 | Stock initial | Réussi | Produit 001 : D1=1000, D2=300, camion=0, global=1300 ; produit 002 : D1=50. Double confirmation et nouvelle initialisation refusées. |
| 11 | Entrée | Réussi | Dix boîtes ajoutées : D1=1010 et global=1310. |
| 12 | Transfert dépôt/dépôt | Réussi | Cinq cartons×20 : D1=910, D2=400, global inchangé à 1310. |
| 13 | Chargement camion | Réussi | Scan du code carton, dix cartons : D1=710, camion=200. Un second scan n’incrémente pas la quantité. |
| 14 | Réservation | Réussi | Camion : physique=200, réservé=150, disponible=50. |
| 15 | Protection du réservé | Réussi | Sortie de 51 et transfert multi-lignes 30+30 refusés ; aucune application partielle. |
| 16 | Invendus | Réussi | Transfert de 20 boîtes : camion=180, réservé=150, disponible=30, D1=730 ; global=1310. |
| 17 | Dommage et retour | Réussi | Dommage de cinq boîtes sans perte physique ; retour dans l’état endommagé : camion=175, D1=735 dont cinq endommagées. |
| 18 | Inventaire avec écart | Réussi | Théorique 730/5/0, compté 728/5/0 ; aucun ajustement avant validation, puis D1=733 et global=1308. Revalidation refusée. |
| 19 | Inventaire sans écart | Réussi | Produit 002 : comptage 50/0/0, validation sans nouvelle écriture de quantité. |
| 20 | Mouvement pendant inventaire | Réussi | Ancien comptage de 400 refusé après entrée de 1 ; annulation puis nouvel inventaire à 401, sans écraser l’entrée. |
| 21 | Libérations | Réussi | Réservé camion 150→100→0 ; physique constant à 175. Expiration optionnelle couverte par les tests backend. |
| 22 | Seuils | Réussi | Minimum 200, cible 300 : disponible 175 et alerte FAIBLE sur le camion. |
| 23 | Historique et exports | Réussi | Huit exports CSV/XLSX local/global/mouvements/inventaires relus et filtrés ; bon de transfert A4/PDF généré. |
| 24 | Archivage protégé | Réussi | Refus HTTP 409 d’archiver D1 ou le camion occupés ; données conservées. |
| 25 | Quatre rôles | Réussi | Contrôles UI et API ; écritures/comptages autorisés au gestionnaire, validation refusée ; commercial limité au camion, client sans stock interne. Quatre courses HTTP supplémentaires réussies. |
| 26 | Déconnexion | Réussi | Accès avec l’ancien jeton vérifié 200 avant déconnexion puis 401 après ; reconnexion UI réussie. |
| 27 | Persistance et responsive | Réussi | Rechargement, quantités SQL conservées, aucun négatif/doublon ; 27 contrôles page/résolution, menu et formulaire mobiles testés. |

## 4. Résultats attendus et observés

Les assertions vérifient chaque étape, pas seulement le solde final. Pour le
produit 001, le physique global suit **1300 → 1310 → 1308 → 1309** : entrée +10,
inventaire −2, puis entrée concurrente au comptage +1. Tous les transferts,
chargements, dommages et retours endommagés conservent ce total à leur étape.

| Produit / emplacement | Commercialisable | Endommagé | Quarantaine | Réservé | Disponible | Physique |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 001 / Dépôt 1 | 728 | 5 | 0 | 0 | 728 | 733 |
| 001 / Dépôt 2 | 401 | 0 | 0 | 0 | 401 | 401 |
| 001 / Camion | 175 | 0 | 0 | 0 | 175 | 175 |
| 002 / Dépôt 1 | 50 | 0 | 0 | 0 | 50 | 50 |
| 002 / Dépôt 2 | 0 | 0 | 0 | 0 | 0 | 0 |

Le solde zéro du produit 002 au dépôt 2 provient des essais HTTP complémentaires,
pas d’une initialisation fictive dans la base principale. Le produit 002 a
temporairement reçu 50 unités supplémentaires pour tester deux demandes de 70
sur 100 ; les contrepassations et la sortie autorisée rétablissent son total à 50.

## 5. Anomalies détectées

1. La carte **Gestion des stocks** du dashboard restait marquée « À venir », et
   le texte de bas de page annonçait encore des stocks futurs malgré leur disponibilité.
2. Le motif HTML du code d’emplacement contenait un tiret non échappé, invalide
   avec la sémantique Unicode `v` des navigateurs actuels. Le contrôle navigateur
   pouvait être ignoré ; la validation backend continuait à protéger l’API.
3. Ergonomie préexistante des modèles catalogue : les cellules H2/H3 contiennent
   206 caractères JSON pour une largeur de 26 caractères, sans hauteur de ligne
   explicite, avec renvoi à la ligne. La projection de contrôle montre un risque
   de contenu masqué sans ajustement de hauteur. Aucun défaut de syntaxe JSON détecté.

Les premières exécutions du harnais ont aussi nécessité des ajustements de
sélecteurs aux noms accessibles réels, aux menus repliés et aux images PNG des
étiquettes. Il s’agissait de corrections du test, pas de défauts du backend.

## 6. Corrections réalisées

- `Dashboard.tsx` : disponibilité de Stocks affichée et description mise à jour.
- `Stocks.tsx` : tiret du motif HTML correctement échappé ; domaine autorisé inchangé.
- `App.test.tsx` : assertion de disponibilité de la carte Stocks.
- `stocks.test.tsx` : compilation du motif en Unicode `v`, acceptation des tirets/
  underscores, refus des espaces. Le navigateur vérifie aussi la validité des codes créés.

Le contrat d’import, les colonnes, les JSON, les huit fichiers fournis, les
migrations et les règles métier ne sont pas modifiés. Pour les modèles Excel,
recommandations : ajuster la hauteur après saisie, fournir des blocs JSON prêts
à copier et accompagner la préparation du premier catalogue. Un éventuel format
multifeuille plus simple demande une conception et une validation distinctes.

## 7. Résultats des tests automatisés

| Vérification | Résultat final |
| --- | --- |
| Backend complet PostgreSQL | **136 réussis**, zéro échec/ignoré, 82,26 s |
| Frontend Vitest | **55 réussis**, zéro échec, 7,57 s |
| Playwright Chromium headless | **27 réussis**, zéro échec/ignoré/retry, 158,64 s |
| TypeScript et build Vite | Réussis |
| Compilation Python | Réussie |
| Docker Compose et image frontend | Configuration valide, image reconstruite, trois services healthy |
| Alembic développement et recette | `c3dd31a7f104`, aucune opération de migration manquante |
| Codes/PDF/exports | Deux codes décodés, cinq PDF contrôlés, huit exports vérifiés |

L’avertissement connu Starlette/TestClient/httpx reste non bloquant. Les durées
dépendent du poste et ne constituent pas une garantie de temps de réponse.

Courses HTTP réelles, avec transactions PostgreSQL distinctes :

| Test | Réponses et effet vérifiés |
| --- | --- |
| Deux transferts distincts de 70 sur 100 | 201 et 409 ; source à 30, aucune ligne partielle |
| Deux réservations de 70 sur 100 | 201 et 409 ; réservé=70 et disponible=30 |
| Deux confirmations avec la même clé | 201 et 201, même identifiant d’opération, un seul transfert |
| Deux validations du même inventaire | 200 et 409, une seule validation |

Les protections de sécurité, la limitation de connexion et les durées de session
n’ont pas été désactivées pour ces essais.

## 8. Résultats PostgreSQL

Recette finale : **2 produits, 4 conditionnements, 4 codes, 3 emplacements,
19 opérations, 25 écritures, 5 soldes, 2 réservations et 6 inventaires**.
Les inventaires de contrôle des droits complètent les quatre inventaires du guide.

- Soldes négatifs ou réservations supérieures au commercialisable : **0**.
- Doublons de SKU, codes partenaires/emplacements ou clés d’opération : **0**.
- `reconcile-stock` sur la recette : **5 soldes, 0 écart**, aucune écriture de correction.
- Registre/soldes/réservations : `consistent=true`, `mismatches=[]`.
- La vérification est réalisée sur les données persistées, pas sur des états React simulés.

Les huit exports contiennent respectivement 2 lignes de stock local, 2 de stock
global, 8 écritures filtrées et 2 lignes d’inventaire, dans chacun des deux formats.
Les références d’inventaire exportées appartiennent bien au dépôt 1. Aucun export
XLSX ne contient de cellule de formule ; les protections CSV/Excel existantes
sont également couvertes par les tests backend.

## 9. Revue visuelle et captures

**58 captures PNG**, plus deux images de codes utilisées pour leur décodage.
Trois résolutions : desktop **1920×1080**, tablette **1024×768**, mobile **400×844**.
Neuf pages sont capturées à chaque résolution : dashboard, stocks, clients,
fournisseurs, emplacements, mouvements, réservations, inventaires, imports/exports.
Les 27 mesures DOM confirment l’absence de débordement horizontal global. Le
défilement horizontal local des tableaux larges est conservé. Menu mobile,
modale, boutons bas de formulaire, erreur, état vide et documents sont aussi couverts.

Exemples dans le dossier de résultats
([capture mobile](../.cache/e2e/20261201_113448_e678111c/27-mobile-stocks.png),
[résultats structurés](../.cache/e2e/20261201_113448_e678111c/scenarios.json)) :

- `27-desktop-stocks.png`, `27-tablette-transfers.png`, `27-mobile-stocks.png` ;
- `27-mobile-menu.png`, `27-mobile-formulaire-mouvement.png`,
  `27-mobile-formulaire-actions.png`, `27-mobile-etat-vide.png` ;
- `24-archivage-refuse-DEP-FICTIF-1.png`, `06-erreurs-import.png` ;
- `05-etiquette-boite.png`, `23-bon-transfert.png` ;
- `excel-products-fictif-data.png` et les sept autres projections Excel.

L’agent a inspecté des captures représentatives desktop/tablette/mobile et la
projection des colonnes JSON. Pas de validation humaine revendiquée. Les contrôles
Excel sont une lecture des classeurs et une projection HTML des valeurs/styles/
dimensions enregistrés, **pas un rendu natif dans Excel ou LibreOffice**. Le
contrat reste utilisable mais sa facilité de remplissage des JSON doit être
confirmée avec l’utilisateur métier. Les libellés des contrôles natifs du
navigateur peuvent dépendre de sa langue, indépendamment des libellés français de l’application.

Les PDF générés ont une page : A4 environ **209,89×297,01 mm**, thermique environ
**80,09×45,13 mm**. Ce contrôle de format et le décodage logiciel ne valident ni
les marges d’un pilote réel, ni l’impression, ni une douchette physique.

## 10. Vérification des données existantes

Empreintes privées des **23 tables**, avant et après la recette, incluant authentification,
audit et lots d’import : **toutes identiques**. Les empreintes ne sont pas publiées.
Les images du volume principal sont comparées par empreinte binaire, inchangées.

Notamment : **2 utilisateurs, 1 produit, 2 conditionnements, 2 codes, 1 client
préexistant et 1 lot d’import préexistant** conservés à l’identique. La base
principale ne reçoit ni emplacement ni solde de recette. `.env` et la clé JWT
sont inchangés. La reconstruction frontend ne réinitialise aucune donnée.

Preuves : `preservation.json`, `preservation-after-docker.json` et les contrôles
privés de référence. Les comptes principaux ne sont ni réinitialisés ni désactivés.

## 11. Audit de sécurité

Audit des **111 fichiers indexés et 174 fichiers suivis/nouveaux non ignorés** :
aucun secret réel détecté. Inspection des signatures de tokens, clés privées,
JWT, fichiers sensibles, XML des classeurs et correspondances avec les valeurs
privées locales connues. Le build frontend ne contient pas ces valeurs privées.

`.env` et la clé JWT sont ignorés ; `.env` n’est pas suivi. Les accès HTTP Vite
directs à `.env`, à la clé JWT, à la configuration privée de recette et à
`.git/config` sont refusés **403**. Les résultats, téléchargements, données de
connexion de recette, captures et PDF restent sous `.cache/`, ignoré par Git.

Aucun changement indexé, commit ou push effectué. Les migrations existantes
restent inchangées. `npm audit` n’a signalé aucune vulnérabilité lors de
l’installation de Playwright. Aucun nouveau droit n’a été accordé aux comptes
principaux et aucun mécanisme de sécurité n’a été neutralisé.

## 12. Limites restantes

- Validation humaine de l’ergonomie métier et des délégations encore à effectuer.
- Impression A4/thermique et lecture par douchette réelle non exécutées.
- Pas de rendu natif Excel/LibreOffice ; adaptation ergonomique des colonnes JSON à discuter.
- L’expiration optionnelle des réservations est couverte par les tests backend ;
  la recette UI réalise les libérations partielle et totale sans attendre une échéance réelle.
- Persistance vérifiée par rechargement et lecture SQL ; pas de panne brutale ou
  de coupure électrique simulée. Le redémarrage de services du guide était facultatif.
- La série de recette est volontairement séquentielle ; un échec bloque les
  étapes dépendantes et doit être corrigé avant une nouvelle recette complète.
- Chaque exécution conserve sa base fictive et ses résultats. Aucun nettoyage
  destructif automatique. Le compte SQL local doit pouvoir créer la base de recette.
- Aucun transfert de marchandises réservées ni fonctionnalité commerciale reportée développé.

## 13. Commandes de reproduction

Depuis la racine PowerShell, avec Docker principal disponible, Node installé et
l’environnement Python backend **de développement** installé. Aucun bootstrap
du compte administrateur réel n’est nécessaire.

```powershell
npm.cmd --prefix frontend ci --registry=https://registry.yarnpkg.com --cache .cache/npm
$env:PLAYWRIGHT_BROWSERS_PATH = Join-Path (Get-Location) '.cache/playwright'
node frontend/node_modules/@playwright/test/cli.js install chromium
.\backend\.venv\Scripts\python.exe scripts/run_e2e.py
```

Une nouvelle base est créée, aucun fichier `.env` n’est réécrit. Le chemin de
résultats est annoncé sans mot de passe ; `.cache/e2e/last-run.json` indique le
dernier dossier. Ne pas lancer la suite en pointant arbitrairement une application existante.

Autres vérifications exécutées :

```powershell
.\backend\.venv\Scripts\python.exe scripts/run_backend_tests.py -q
npm.cmd --prefix frontend test
npm.cmd --prefix frontend run typecheck
npm.cmd --prefix frontend run build
docker compose config --quiet
docker compose exec backend alembic current
docker compose exec backend alembic check
docker compose exec backend python -m app.cli reconcile-stock
.\backend\.venv\Scripts\python.exe scripts/audit_git_secrets.py
git diff --check
```

Le rapprochement et les contrôles Alembic de la **recette** sont exécutés
automatiquement par `run_e2e.py` avec sa configuration isolée. Les commandes
Docker ci-dessus vérifient le service principal, sans y créer de stock.

## 14. Recommandation concernant la Phase 2

**Avis favorable sur le plan logiciel** : la recette automatisée 1B/1C est
concluante, les droits et transactions sont vérifiés, les données principales sont
préservées. Le rapport et les captures peuvent maintenant servir à la revue métier.
Conserver comme validations restantes la revue humaine des parcours/JSON et les
essais réels d’imprimantes/douchette ; ne pas les présenter comme déjà effectués.
La Phase 2 n’a pas été commencée par cette intervention.
