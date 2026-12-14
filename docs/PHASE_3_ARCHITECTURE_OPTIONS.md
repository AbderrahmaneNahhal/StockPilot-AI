# StockPilot AI · Comparaison des architectures avant la Phase 3A

**Décision proposée** · Retenir C pour expérimenter un service RAG borné. Garder A comme référence et solution de retour. Réexaminer B à partir de charges mesurées ou d’un besoin de déploiement indépendant sur les capacités IA existantes. Cette recommandation est soumise à contre-analyse.

## A · Monolithe modulaire et workers

```mermaid
flowchart LR
    F["React et Nginx"] --> B["FastAPI · métier et futur module RAG"]
    B --> P["PostgreSQL · métier et projections"]
    B --> E["Encodeur spécialisé"]
    W["Workers de documents et d’indexation"] --> P
    W --> E
```

Les modules métier, la revue et le futur orchestrateur restent dans l’API FastAPI. Les calculs spécialisés gardent leurs exécutables. L’option favorise les appels en mémoire, la cohérence transactionnelle et le démarrage rapide. Un budget de charge et des frontières internes restent nécessaires pour protéger le rôle de passerelle et son pool SQL. Une version raisonnable de A peut déporter le calcul lourd et utiliser une file bornée. Le coût de cette option augmente si chaque évolution RAG impose de redéployer ou redimensionner l’API métier.

## B · Business Service et AI Service indépendants

```mermaid
flowchart LR
    F["React et Nginx"] --> B["Business Service FastAPI"]
    B --> P["PostgreSQL · base métier et revue"]
    B -->|"Contrats internes et données autorisées"| A["AI Service FastAPI · recherche et extraction"]
    A --> I["PostgreSQL et pgvector · projections IA"]
    W["Workers IA · OCR, embedding et indexation"] --> I
    A --> W
    W -->|"Brouillon et preuves via publication interne"| B
```

Le monorepo peut produire deux images FastAPI, des verrous Python et des cycles de livraison distincts. Le service métier possède les opérations, les sources, l’admission et la revue humaine. L’AI Service porte l’extraction et la recherche déportées, avec des projections dérivées et une publication de brouillon via contrat. Les travailleurs reçoivent les seuls objets autorisés et, pour l’OCR, un accès temporaire à l’original correspondant. La base métier et la base IA peuvent partager une instance au départ si les droits et budgets sont distincts. Cette option impose dès le départ de remplacer les lectures ORM et les jointures, d’expliciter les révisions de catalogue et de gérer les reprises sur une frontière HTTP. Le split HireFlow illustre l’intérêt de déploiements séparés. Ici les deux backends parleraient Python et FastAPI, et la motivation porte sur les droits, l’inférence et l’exploitation plutôt que sur une séparation de langages.

## C · Séparation progressive par capacité

```mermaid
flowchart LR
    F["React et Nginx"] --> B["FastAPI métier · transactions et identité"]
    B --> P["PostgreSQL métier"]
    B -->|"RAG interne · facultatif"| A["AI Service FastAPI · corpus approuvé"]
    A --> I["Base IA · extraits et pgvector si justifié"]
    W["Workers existants · recette et profils actuels"] --> P
    B --> E["Encodeur catalogue existant en recette"]
```

Le premier contrat déporté est la réponse documentaire sourcée sur corpus autorisé. L’API possède l’accès utilisateur et les lectures opérationnelles. Le service IA est déployable seul en recette et garde son propre index. Les flux OCR, revue, alias et recherche catalogue déjà qualifiés restent dans leur périmètre. Une extraction supplémentaire devient une décision explicite, capacité par capacité. Cette option crée une frontière transport et sécurité dès le premier cas sans engager la redistribution des transactions existantes.

## Comparaison

| Critère | A · Modulaire | B · Séparation immédiate | C · Séparation progressive |
| --- | --- | --- | --- |
| Complexité de développement | Faible au départ, mêmes schémas et outils | Élevée, contrats et cohérence distribuée pour les flux déjà livrés | Modérée, premier contrat limité au RAG |
| Effort de migration | Minimal, additions internes | Élevé, reprise des intégrations OCR, catalogue, permissions et index | Faible pour l’existant, nouveau service à qualifier |
| Couplage | Appels directs et schéma partagé, frontières de code suffisantes pour certains modules | Couplage déplacé vers événements, contrats et révisions. Risque de monolithe distribué si les API calquent les tables | Contrat indépendant pour le RAG, couplage métier conservé là où les transactions l’exigent |
| Scalabilité | Réplicas API communs, workers dimensionnables à part | Réplicas indépendants par capacité avec pression possible sur SQL et stockage | Service RAG dimensionnable à part. Une instance suffit tant que la mesure le confirme |
| Isolation CPU, RAM et GPU | Plafonds possibles pour les workers, logique RAG dans le processus API | Plafonds possibles pour chaque service et placement sur un autre hôte. Contentions d’hôte ou DB toujours possibles | Plafonds dédiés pour le nouveau service, OCR et E5 gardent leur enveloppe. Épreuve mixte indispensable |
| Performances et latences | Coût d’appel faible, attente DB et saturation de processus possibles | HTTP, sérialisation et relectures ACL. Gains possibles en isolant files et ressources | Un chemin HTTP nouveau, court et mesurable. Récupération et génération peuvent être chronométrées séparément |
| Sécurité | Contrôles d’identité et de revue au même endroit. Un rôle SQL trop large augmente l’impact d’un incident | Surface réseau, identités de service, délégation et révocation à opérer. Moindre privilège possible à chaque frontière | Service IA sans accès SQL métier et réseau privé. Périmètre de délégation réduit au premier cas |
| Pannes et retour arrière | Peu de dépendances réseau, mode métier possible sans workers. Une défaillance du processus peut toucher l’ensemble | Pannes partielles et reprises à gérer pour plusieurs flux | Arrêt du service RAG et retrait du routage. Les parcours métier gardent leur chemin habituel |
| Testabilité | Harness API et DB actuel, tests transactionnels directs | Contrats, tests de rejeu et conditions de course supplémentaires | Suites historiques et tests ciblés du contrat, ACL, isolement et repli |
| Maintenabilité | Déploiement simple, risque d’accumuler dépendances et orchestration dans l’API | Versions et images séparées, maintenance d’exploitation plus lourde pour une petite équipe | Dépendances IA séparées et nombre de contrats réduit |
| Déploiement Docker | Profils et images déjà connus | Plusieurs images, réseaux, identités, politiques de migrations et de restauration | Profil de recette additionnel et image indépendante. Le principal garde son Compose de référence |
| Matériel local | Empreinte de base la plus basse. Calculs concurrents toujours à limiter | Processus, pools et possibles duplications de modèles supplémentaires. Déploiement distant à justifier | Un seul processus RAG extractif et CPU au départ. Extension conditionnée à la marge mémoire mesurée |
| RAG, LangGraph, MCP | Compatibles derrière une interface interne. L’état et les contrats doivent être définis | Frontière naturelle pour orchestration et protocoles, avec une surface opérationnelle plus large | RAG indépendant dès le premier usage. LangGraph et MCP s’ajoutent si le besoin apparaît |
| Flutter et B2B | Une API publique et la logique métier centralisée | Même façade possible, à maintenir sans exposer le service IA | Une façade métier stable. Droits B2B par objet et stratégie mobile à traiter dans leurs phases |
| Préservation du travail | Forte et immédiate | Risque de requalification des flux éprouvés et de duplication des règles | Forte. Aucun déplacement de la revue, des résultats expérimentaux ou de la politique 2D |

La séparation en conteneurs fournit des mécanismes de quota CPU et de mémoire. Les conteneurs continuent de partager le matériel, les E/S et, le cas échéant, PostgreSQL. Les épreuves 2C.1 ont déjà observé un p95 stock à 466 % de sa référence sous E5 et OCR avec des exécutables séparés. Une comparaison A/C doit tenir constants le corpus, les modèles, le niveau de concurrence, les budgets et la qualité des preuves. Le p95 seul peut baisser si le service renvoie davantage de replis. [Contraintes Docker](https://docs.docker.com/engine/containers/resource_constraints/) · [Mesures 2C.1](PHASE_2C1_REPORT.md#6-mesures-et-index)

## Conditions qui changeraient le choix

- **Choisir A pour la première expérience** si le temps disponible limite la qualification du contrat interservices ou si un processus supplémentaire dépasse la marge mémoire de recette. Garder un port Python documenté pour réévaluer C avec les mêmes jeux de test.
- **Retenir C** si le RAG extractif peut être livré en recette avec un budget de charge, des droits et un retour arrière vérifiables. La propriété des données et les coûts de coordination restent concentrés sur le nouveau parcours.
- **Réexaminer B** si plusieurs capacités partagent réellement une cadence de livraison IA distincte, si le déplacement sur un hôte dédié répond à un besoin mesuré, ou si un flux complet peut sortir avec un contrat stable et un propriétaire identifié. Comparer le gain de disponibilité ou de coût à l’effort de migration et de reprise.

[Architecture observée](PHASE_3_ARCHITECTURE_STUDY.md) · [Cible proposée](PHASE_3_ARCHITECTURE_PROPOSAL.md) · [Plan réversible](PHASE_3_ARCHITECTURE_MIGRATION_PLAN.md)
