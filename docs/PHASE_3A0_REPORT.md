# StockPilot AI · Phase 3A.0 · Diagnostic et correction AUD‑11

**AUD‑11 reste ouvert.** La correction rend la connexion PostgreSQL pendant E5 et conserve les preuves et le classement sur les requêtes appariées. Le p95 stock de la variante finale atteint **189,19 ms** sous OCR et E5, contre **19,88 ms** au témoin apparié. La recherche catalogue à concurrence 4 atteint **217,33 ms** seule et **421,30 ms** sous charge combinée.

## Périmètre

Intervention ciblée sur `GET /api/v1/products/intelligent-search` et sur la coexistence de cette recherche avec le stock et le worker OCR. La référence Git est `1318f56a2a93e4e39a6e1d8a6b02c09aab4b96c9`. La campagne utilise un projet Compose privé, une base PostgreSQL éphémère sur tmpfs, des rôles restreints de recette, douze SKU et douze soldes fictifs, ainsi que l’encodeur E5 CPU qualifié. Le corpus et la politique Phase 2D restent hors de cette campagne.

La machine dispose d’un Intel Core i7‑8850H avec 12 processeurs logiques, de 16 Gio de RAM et d’une Quadro P2000 de 4 096 Mio, pilote 573.71. Le moteur Docker Linux x86‑64 expose 12 CPU logiques et 8 224 186 368 octets de RAM, soit 7,66 Gio. La recette borne le worker OCR à 1 CPU et 1 Gio, et E5 à 4 CPU et 2 Gio. E5 s’exécute sur CPU avec son réglage PyTorch d’un thread. Ces réglages et les budgets de connexion sont identiques dans les trois essais.

Les résultats historiques 2C.1 restent des repères séparés. À concurrence 4, le catalogue y atteignait 438 ms au p95. Le stock passait de 17,19 à 80,05 ms sous OCR et E5. Les protocoles, jeux de données et chronologie diffèrent. Les écarts chiffrés dans ce rapport concernent uniquement les trois essais Phase 3A.0. [Historique AUD‑11](PHASE_2C1_REPORT.md#6-mesures-et-index) · [Protocole et traces](phase_3a0_results/README.md)

## Chemin et mesures

Sur la référence, l’authentification et l’autorisation ouvrent le chemin SQL. La recherche résout la référence et les alias, construit le résultat lexical, contrôle la présence de l’index, appelle l’encodeur si la référence n’est pas exacte, puis exécute la recherche pgvector et la fusion RRF avec contrôle des attributs. La session reste active pendant l’appel HTTP. Les événements checkout et checkin constatent la détention physique, indépendamment de la durée de vie de l’objet Session. Les événements SQLAlchemy mesurent aussi la durée entre début et fin de transaction et les appels curseur. Le temps SQL représente l’aller-retour observé dans l’API. Le chronométrage de file du pool concerne `Queue.get` et exclut l’ouverture d’une nouvelle connexion et son contrôle de vivacité.

Les sondes de recette mesurent le temps client, l’appel E5 côté API, les plages de calcul et la durée du handler côté encodeur, puis la fusion. E5 refuse en saturation sans attendre dans une file applicative. L’écart entre les distributions HTTP et calcul peut inclure transfert, ordonnancement et sérialisation. La campagne ne mesure pas séparément l’attente dans le noyau. Les compteurs cgroup v2 et les échantillons PostgreSQL accompagnent les traces. Les journaux de sondes omettent les corps, jetons et requêtes SQL. [Recherche](../backend/app/modules/catalog/intelligent_search.py) · [Instrumentation](../ai_lab/phase_3a0/observe.py) · [Événements SQLAlchemy](https://docs.sqlalchemy.org/en/20/core/events.html)

Chaque condition déroule trois blocs de 100 requêtes stock, à cadence ouverte de 55 ms. A est le témoin stock, B ajoute l’OCR, C ajoute quatre clients catalogue, D combine les deux charges. L’API catalogue est aussi mesurée seule à concurrence 1, 2 et 4, avec 300 appels par niveau. Le recouvrement est déduit des fenêtres de traitement OCR en base et du calcul réel E5. La chauffe exige une preuve sémantique sur les douze demandes de contrôle. La campagne conserve tous les codes et replis. [Générateur de charge](../ai_lab/phase_3a0/campaign.py)

Une tentative de mise au point de la référence a été interrompue à l’admission OCR à cause d’une connexion HTTP persistante devenue inactive. Après correction du client de charge, les trois campagnes ont utilisé la même gestion des connexions. Les résultats de la tentative incomplète sont exclus.

## Corrections évaluées

1. **Libération anticipée.** La route GET termine sa propre transaction de lecture par rollback avant E5. Le contexte est validé de nouveau après l’appel, y compris lors d’un repli. Le classement lexical et l’état de l’index sont relus à la restitution. Cette variante mesure l’effet de la séparation avec deux évaluations lexicales.
2. **Lecture lexicale différée.** Une désignation dépourvue de référence ne peut pas donner un résultat `EXACT`. La correction finale calcule son classement lexical une seule fois, après l’appel. Pour une référence, le chemin vérifie toujours le résultat exact avant encodage et relit la référence à la restitution quand E5 est utilisé. Les modes sans encodeur, index absent et repli conservent leurs résultats usuels.

Le rollback appartient uniquement à la requête GET de recherche catalogue. Le rapprochement documentaire, notamment le chemin qui détient un verrou de revue avant validation, continue de gérer sa propre transaction. La fusion, l’espace E5 et les règles de publication d’index sont conservés. La nouvelle lecture après E5 évite de mélanger un classement lexical préparé avant l’appel avec les vecteurs relus ensuite. Une révocation constatée après l’appel interrompt la restitution. [Route catalogue](../backend/app/modules/catalog/routes.py) · [SQLAlchemy et restitution de connexion](https://docs.sqlalchemy.org/en/20/orm/session_basics.html#rolling-back)

## Résultats

### Stock à cadence ouverte

Chaque cellule contient p50 / p95 / p99 en ms sur 300 requêtes du même profil.

| Charge | Avant | Libération seule | Variante finale |
| --- | ---: | ---: | ---: |
| A · Stock | 11,66 / 18,09 / 31,04 | 11,77 / 19,00 / 37,17 | 11,31 / 19,88 / 43,86 |
| B · Stock + OCR | 11,43 / 16,88 / 24,94 | 12,20 / 19,08 / 40,82 | 12,11 / 18,77 / 27,89 |
| C · Stock + E5 | 75,89 / 108,40 / 158,04 | 82,65 / 123,02 / 160,81 | 80,79 / 123,94 / 153,25 |
| D · Stock + OCR + E5 | 88,91 / 123,17 / 178,04 | 102,88 / 157,22 / 184,61 | 109,14 / 189,19 / 218,52 |

Le rapport D/A au p95 est de **6,81**, **8,27** puis **9,51**. Le p95 de D augmente de **66,02 ms** entre la référence et la variante finale. Le débit D passe de 18,11 à 17,95 requêtes stock/s. Le retard au départ du client reste sous 1 ms au p95 en D. Les valeurs calculées depuis l’instant programmé donnent 123,46 / 157,53 / 189,47 ms au p95, ce qui confirme le même diagnostic. En D, **285/300**, **270/300** et **273/300** requêtes stock chevauchent à la fois une tentative OCR et un calcul E5. En B, chaque variante observe **300/300** chevauchements OCR. Les 72 documents fictifs atteignent la revue.

### Recherche catalogue

| Conditions | Avant p50 / p95 / p99 (ms) | Libération seule | Variante finale | Preuves avant / libération / finale |
| --- | ---: | ---: | ---: | ---: |
| Concurrence 1, seule | 52,55 / 68,61 / 81,02 | 66,99 / 89,65 / 110,22 | 62,95 / 86,91 / 111,28 | 300/300 · 300/300 · 300/300 |
| Concurrence 2, seule | 81,41 / 109,03 / 179,94 | 103,06 / 148,90 / 181,23 | 89,47 / 111,14 / 129,99 | 300/300 · 300/300 · 300/300 |
| Concurrence 4, seule | 152,38 / 206,16 / 236,91 | 196,76 / 269,67 / 352,03 | 160,59 / 217,33 / 251,67 | 300/300 · 300/300 · 300/300 |
| Concurrence 4, stock + OCR | 235,87 / 325,39 / 356,44 | 359,41 / 469,39 / 495,34 | 297,35 / 421,30 / 531,73 | 280/280 · 188/188 · 222/222 |

Les débits de recherche à concurrence 4 sont **25,59 / 19,27 / 23,88 requêtes/s** en recherche seule et **16,55 / 10,99 / 12,99 requêtes/s** en D. La demande stock est en cadence ouverte alors que les quatre clients catalogue relancent après réponse. Le débit offert au catalogue évolue donc avec la durée des réponses. Tous les résultats mesurés dans les campagnes sont HTTP 200, sans repli lexical ni saturation E5 signalée. Sur **900/900** paires hors charge mixte, les deux variantes conservent la liste classée des candidats et l’état de proposition. Le Top‑1 atteint **900/900** dans chaque variante, sur six formulations répétées. La campagne valide la stabilité de ces réponses et ne constitue pas un test de qualité sur des requêtes indépendantes.

### Contribution des deux interventions

| Sonde, p95 à concurrence 4 sans OCR | Avant | Libération seule | Variante finale |
| --- | ---: | ---: | ---: |
| Requêtes avec connexion détenue pendant E5 | 300/300 | 0/300 | 0/300 |
| Détention totale de connexion par requête, ms | 203,46 | 176,15 | 124,04 |
| Durée transactionnelle cumulée, ms | 197,36 | 167,24 | 115,83 |
| Attente mesurée dans la file du pool, ms | 0,019 | 0,039 | 0,033 |
| Temps cumulé des appels SQL, ms | 67,77 | 126,14 | 86,97 |
| Nombre de requêtes SQL | 17 | 30 | 23 |
| Appel E5 API, ms | 111,64 | 95,40 | 91,57 |
| Fusion, incluant certaines lectures de candidats, ms | 16,49 | 15,92 | 14,85 |

La libération seule abolit la détention pendant le réseau mais ajoute une lecture lexicale complète et la revalidation d’accès. La lecture différée retire sept requêtes SQL au p95 par rapport à cette première variante. Elle réduit son p95 catalogue de **52,34 ms** à concurrence 4 seule et **48,09 ms** en D. Face à la référence, elle réduit de **39 %** la durée p95 de détention totale en recherche seule et augmente le p95 catalogue de **11,17 ms** dans ce même profil. En D, la durée p95 de détention totale reste proche de la référence, **319,44 contre 317,35 ms**. Les percentiles des phases se recouvrent notamment parce que la fusion appelle des lectures. Ils ne s’additionnent pas pour reconstituer la latence.

## Causes confirmées et limites

- L’API détenait physiquement une connexion pendant l’encodage. C’est une rétention inutile pour cette route de lecture. Au vu des attentes du pool échantillonnées et des p95 inférieurs à 0,05 ms dans les scénarios rapportés, la campagne ne confirme pas un engorgement du pool comme cause dominante du p95 stock.
- La dégradation apparaît dès C, avec le chemin catalogue E5 concurrent. En B, le p95 stock reste à moins de 110 % de son témoin pour les trois variantes. La norme D échoue avec une activité réelle simultanée. Cela implique le chemin de recherche concurrent dans l’essai et ne distingue pas l’inférence, les requêtes SQL, l’ordonnancement de l’API et le coût des sondes comme causes isolées.
- En D, la variante finale emploie en moyenne **1,67 à 1,82 cœur équivalent pour l’API**, **0,74 à 0,78 pour E5** et **0,89 à 0,93 pour l’OCR** par bloc. Les maxima échantillonnés de mémoire de conteneur sont d’environ **149 Mio, 922 Mio et 232 Mio** respectivement. Les maxima de threads des processus échantillonnés sont **18, 17 et 2**, avec les sous-processus comptés à part par les PID. L’OCR touche sa limite CPU sur **2 à 7 périodes par bloc D** et l’encodeur ne montre pas de throttling de quota. Le p95 de calcul par bloc E5 varie de **101,40 à 112,34 ms** en D final. La limitation d’inférence et la saturation mémoire ne sont pas établies comme causes.
- PostgreSQL a été échantillonné toutes les 0,5 s, avec états de session, attentes et compteurs de blocs, de fichiers temporaires et de transactions. La télémétrie cgroup conserve les compteurs d’E/S en début et fin de fenêtre. Le stockage en mémoire et les écritures instrumentées vers l’hôte rendent le profil différent d’une base métier et de ses volumes. La campagne ne localise pas une contention d’E/S ou de verrou comme cause première. Les essais ont été successifs sur un poste partagé. La non-régression fonctionnelle et la libération de connexion sont vérifiables indépendamment de cette limite.

[Résultats par bloc et ressources](phase_3a0_results/summary.json) · [Traces par requête](phase_3a0_results/requests.csv)

## Qualification et suite

| Critère maintenu | Verdict de la variante finale |
| --- | --- |
| Catalogue p95 ≤ 250 ms à concurrence 4 | **Atteint seul** à 217,33 ms. **Échec en D** à 421,30 ms. |
| Preuves sémantiques éligibles ≥ 95 % | **Atteint** à 300/300 en concurrence 4 seule et 222/222 en D. |
| Stock sous charge ≤ 110 % du témoin apparié | **Atteint en B** à 94 %. **Échec en C et D** à 623 % et 951 %. Le plafond pour le témoin final est 21,87 ms. |
| Aucun timeout inattendu | **Atteint dans la campagne**. Le test de panne est séparé du nominal. |
| Conservation des droits et résultats de recherche | **Tests ciblés réussis**. Résultats classés et états identiques sur les 900 paires. |

La qualification a exécuté **52 tests backend** sur une seconde base PostgreSQL éphémère et **68 tests du laboratoire**. Les tests couvrent le retour de la connexion au pool, la relecture d’un état modifié, la révocation, l’encodeur lent, absent ou saturé, les preuves et le repli, la revue documentaire et les stocks. Le backend signale l’avertissement existant de dépréciation du client de test Starlette avec httpx. [Tests de recherche et isolation](../backend/tests/test_catalog_vectors.py)

L’arrêt réel de l’encodeur en recette donne HTTP 200 avec `encoder_unavailable` et des candidats lexicaux. La consultation stock répond également 200. Le contrôle SQL final conserve les douze soldes fictifs de vingt unités avec zéro mouvement et zéro opération. Les quatre services de recette ont ensuite été confirmés arrêtés. Le volume documentaire a été conservé. [Preuve du test de panne](phase_3a0_results/fault.json)

**Phase 3A.1** · Recommandation de poursuivre uniquement en laboratoire isolé, après autorisation de cette phase, avec budgets validés et tests de contrat. Les essais cohabitant avec les parcours métier restent réservés à la recette fictive. Avant une activation principale, identifier et réduire le coût du chemin de recherche concurrent, mesurer au même débit offert là où une comparaison causale est requise, et vérifier de nouveau le plafond de 110 % avec preuves et délais tenus. La correction de détention SQL est qualifiée techniquement pour le chemin testé. Les valeurs sous charge ne justifient pas une qualification complète d’AUD‑11.

## Fichiers de l’intervention

- Chemin d’exécution et tests ciblés · [Recherche](../backend/app/modules/catalog/intelligent_search.py) · [Route catalogue](../backend/app/modules/catalog/routes.py) · [Tests vecteurs](../backend/tests/test_catalog_vectors.py)
- Recette et mesures · [Compose](../ai_lab/configs/phase_3a0/compose.yml) · [Charge](../ai_lab/phase_3a0/campaign.py) · [Sondes](../ai_lab/phase_3a0/observe.py) · [Export](../ai_lab/phase_3a0/export.py) · [Résultats et reproduction](phase_3a0_results/README.md)
- Architecture et feuille de route · [Décision C′](PHASE_3_ARCHITECTURE_DECISION.md) · [Roadmap](PROJECT_ROADMAP.md). Les quatre documents d’étude précédents sont conservés.
