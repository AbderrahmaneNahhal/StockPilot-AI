# StockPilot AI · Plan de migration réversible avant Phase 3A

**Statut** · Plan pour contre-analyse. Toute mise en œuvre attend la validation architecturale. Le périmètre envisagé commence en recette isolée avec une réponse extractive sourcée. La politique de prédiction sélective 2D reste une référence de recherche.

## Étapes et critères de passage

```mermaid
flowchart LR
    D["Validation architecturale"] --> R["Référence de recette et contrats"]
    R --> X["Extractif privé sur corpus approuvé"]
    X --> Q["Qualité, ACL, charge mixte et retour arrière"]
    Q -->|"Critères atteints"| S["Décision distincte sur la suite"]
    Q -->|"Critère manquant"| A["Routage IA désactivé et analyse de l’écart"]
    S --> O["Densité, génération ou autres capacités selon preuves"]
```

| Étape | Travail après autorisation | Critère et retour arrière |
| --- | --- | --- |
| 0 · Arbitrer | Choisir A ou C pour le premier essai, fixer corpus, cas d’usage, ACL, budgets et responsable de mise en recette. Consigner les désaccords de la contre-analyse. | Décision écrite. Options, performances et sécurité ont des critères falsifiables. |
| 1 · Figer un témoin | Reprendre une recette isolée compatible avec le code publié. Versionner scénarios, mesures et hypothèses sur l’hôte. Examiner les contrats et métriques historiques, puis définir l’instrumentation minimale. | Le profil métier témoin répond sans IA. L’interface et les SLO sont vérifiables dans un environnement reproductible. |
| 2 · Ajouter l’extractif | Construire le service proposé et une ingestion manuelle sur corpus synthétique ou explicitement autorisé. Brancher l’adaptateur côté métier sous un réglage désactivé par défaut. Tester d’abord le contrat par doubles. | Provenance, citation et version contrôlables. Le réglage coupe le parcours et le service peut être arrêté sans rollback de schéma métier. |
| 3 · Qualifier en recette | Tester résultats, refus, révocation, saturation, arrêt/reprise et coexistence avec les parcours existants. Mesurer la charge selon le plan ci-dessous. Répéter arrêt puis réactivation de la seule capacité IA. | Passer les critères de sécurité et de latence. En cas d’échec, garder l’activation désactivée, identifier la cause et rejouer sur un protocole versionné. |
| 4 · Évoluer par preuve | Comparer dense, fusion ou génération seulement si l’extractif laisse un écart mesuré. Ouvrir une étude de LangGraph, MCP ou migration de capacité existante si un cas vérifiable le justifie. | Décision indépendante par capacité. Si l’isolation sur un hôte échoue malgré les budgets, comparer exécution non simultanée et placement séparé avant d’élargir le déploiement. |

L’ouverture sur données réelles et toute activation principale nécessitent des décisions séparées. Une qualification en recette permet d’apprécier le comportement du code sur le scénario testé. [Proposition de frontière](PHASE_3_ARCHITECTURE_PROPOSAL.md) · [Conditions de gouvernance des données](PHASE_2C1_REMEDIATION_PLAN.md#9-conditions-avant-toute-donnée-commerciale-réelle--aud-03-aud-07-aud-09-aud-10-et-aud-14)

## Matrice de qualification AUD-11 proposée

Garder matériel, version des images, limites CPU/RAM, révision du catalogue, jeu de documents, état d’index et séquence de requêtes consignés. Maintenir le même profil stock et la même éligibilité sémantique. Séparer froid processus, indexation initiale et nominal chaud. Appairer et alterner les blocs de mesure, équilibrer leur ordre et vérifier la durée réelle de recouvrement entre charges. Fixer effectifs et seuils avant l’ouverture. Le protocole 2C.1 fournit un point de départ de 300 demandes chaudes par profil et 30 redémarrages indépendants pour décrire le froid.

| Scénario à comparer | Question à trancher |
| --- | --- |
| Stock seul, puis avec service IA démarré mais inactif | Coût fixe du service, des connexions et de la pression mémoire |
| Stock avec OCR seul, puis recherche E5 seule | Contributions séparées de la charge documentaire et du chemin catalogue |
| Stock avec RAG extractif, puis les mêmes lectures de preuve exécutées côté SQL en scénario diagnostique | Coût du flux RAG et part de la contention liée à la recherche SQL |
| Stock avec OCR et E5, puis OCR, E5 et RAG | Reproduction du témoin 2C.1 et capacité résiduelle pour le nouveau parcours |
| Stock avec ingestion ou réindexation, planifiée puis en cas de recouvrement | Impact des écritures de projection, des E/S et du maintien de l’ancien index |
| Saturation, arrêt E5 ou RAG, panne de l’index et redémarrage | Maintien du service métier, bornage des files et qualité du repli |

Le relevé doit séparer admission, attente du pool SQL, temps et verrous SQL, appel d’encodage, recherche, récupération du résultat et contrôle des preuves. Mesurer p50/p95 et taux d’erreur par endpoint, concurrence et âge des requêtes, taux de preuves admissibles, replis par motif, CPU et mémoire par service et hôte, pression mémoire et E/S, et connexions et verrous PostgreSQL. Vérifier si un timeout client laisse du calcul en cours. Le relevé historique 2C.1 distingue les symptômes. Les essais proposés servent à localiser leur cause. [Rapport 2C.1](PHASE_2C1_REPORT.md#6-mesures-et-index) · [Protocole précédent](PHASE_2C1_REMEDIATION_PLAN.md#6-qualification-par-constat)

**Garde de passage métier.** Le p95 métier apparié doit rester au plus à 110 % du témoin et ne montrer aucun timeout imprévu. La valeur de 17,19 ms mesurée en 2C.1 appartient à cette ancienne configuration et ne remplace pas le témoin du rejeu. Si la recherche sémantique catalogue participe au profil nominal, conserver à concurrence 4 le seuil existant de p95 ≤ 250 ms et au moins 95 % de preuves éligibles. Fixer le budget RAG indépendamment et le publier avec son taux de réponses sourcées, son taux d’abstention et ses replis.

**Garde de passage E4.** Vérifier en recette une absence de citations hors ACL et d’appel d’outil interdit sur les cas testés, avec 100 % de conformité des chiffres et unités lorsqu’une route métier déterministe les fournit. Tester accès par objet, révocation après récupération, messages malveillants dans une source, indisponibilité de révision ou d’index et défaillance du service. Contrôler que les preuves restent navigables suivant les droits. Utiliser ces tests pour comparer les options et rapporter les limites du corpus et du protocole. [Plan d’expérimentation E4](AI_EXPERIMENTATION_PLAN.md#3-expériences-ia-générative)

## Registre des risques

| Risque | Réduction et signal d’arrêt |
| --- | --- |
| Latence métier ou fond de file dégradé | Admission bornée, ingestion hors charge, pools séparés et transactions courtes. Désactiver le parcours si le budget métier échoue. |
| Accès hors périmètre par moteur, cache ou agent | Contrôle avant recherche, revalidation des sources utilisées et test de révocation. Suspendre la capacité sur toute fuite constatée. |
| Dérive entre corpus approuvé, contenu indexé et citation | Hash, révision explicite et contrôles à la publication. Mettre l’index hors service si la preuve ne peut plus être validée. |
| Coût d’exploitation trop élevé pour le poste ou l’équipe | Un seul processus de recette et dépendances minimales. Comparer au port interne de A avec le même test. |
| Réintroduction de validations dispersées | Garder transactions et droits métier dans le backend. Toute extraction future doit démontrer idempotence, vérification par objet et retour arrière. |

## Retour arrière et arbitrages ouverts

Couper d’abord le routage et l’admission IA. Interrompre l’ingestion ou vider la file selon la politique prévue, puis arrêter les seuls processus IA ajoutés. Vérifier santé, authentification et parcours catalogue et stock. Pour un défaut de projection, restaurer la dernière révision validée ou reconstruire l’index de recette depuis le manifeste. Pour un défaut d’autorisation, révoquer l’identité interservices concernée, préserver les éléments d’analyse selon la rétention et vérifier accès et citations avant une reprise. Les migrations de la base IA sont séparées, ce qui permet de retirer son usage sans modifier les transactions ou le schéma métier.

Questions pour la contre-analyse indépendante.

1. Quelle première question documentaire justifie une frontière HTTP face au port interne de A ? Quel gain mesurable paierait sa maintenance ?
2. Quel corpus et quelle granularité d’ACL retenir ? Qui valide la source, pilote les révocations et tranche le traitement des copies dérivées ?
3. Le budget matériel permet-il un processus IA de plus avec OCR et E5 ? Quels critères déclencheraient une planification par créneaux ou une séparation d’hôte, et quel serait son coût ?
4. Les lecteurs StockPilot ont-ils besoin d’une réponse extractive ou d’une génération ? Quel gain en citations, exactitude et utilité justifierait le changement ?
5. Quel workflow exige un état durable repris dans LangGraph ? Quel deuxième consommateur justifierait MCP ? Qui maintiendrait leurs autorisations et contrats ?

[Architecture observée](PHASE_3_ARCHITECTURE_STUDY.md) · [Options comparées](PHASE_3_ARCHITECTURE_OPTIONS.md) · [Cible proposée](PHASE_3_ARCHITECTURE_PROPOSAL.md)
