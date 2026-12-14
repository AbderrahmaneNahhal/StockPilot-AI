# StockPilot AI · Protocole scientifique 3A.2

**Prêt pour validation et gel manuels.** L’architecture RAG est validée. Le protocole et le plan de corpus doivent être approuvés avant la production des jeux. Les fournitures de démonstration 3A.2.1 servent uniquement aux essais techniques. Le test final 2D déjà observé reste hors de la sélection et de l’évaluation. [Décision RAG](PHASE_3A2_RAG_ARCHITECTURE_DECISION.md) · [Plan de corpus](PHASE_3A2_CORPUS_PLAN.md)

## Jeux, provenance et séparation

| Ensemble | Objectif | Usage |
| --- | --- | --- |
| H | 240 questions naturelles, réparties en 80 développement / 60 validation / 100 test | Questions rédigées par des humains sur le corpus fictif, avec annotation humaine. |
| G | 480 questions synthétiques à oracle déterministe, réparties en 160 / 120 / 200 | Gabarits et variantes contrôlés. Une variante assistée par IA est admissible si elle est étiquetée et que l’oracle déterministe reste applicable. |
| S | 48 scénarios adversariaux fictifs | Sources trompeuses, contradictions, injections de consignes, versions invalides et pièges numériques. |
| A | Matrice automatisée exhaustive du périmètre fini | Contrats, authentification, droits, révocations, preuves, rejeu et concurrence aux frontières prévues. |

Stratifier en français, arabe, Darija latine et langage mixte. Affecter les groupes aux partitions avant la rédaction finale. Un groupe contient les scénarios apparentés, paraphrases et traductions. Les familles de produits et les lignées de politiques sont également des contraintes d’affectation. Si deux groupes partagent une de ces contraintes, les réunir avant répartition. Rechercher les quasi-doublons avant le gel. Documenter tout déséquilibre plutôt que déplacer un groupe après observation. Le manifeste d’évaluation consigne provenance, langue, groupe, partition, version du corpus et statut de validation.

Distinguer `human_authored`, `ai_assisted` et `template_generated`. Une question reformulée par un outil IA garde l’étiquette `ai_assisted` même si elle est ensuite relue. L’étiquette de rédaction est indépendante du statut de l’annotation. Un LLM peut assister au repérage de champs manquants ou divergents. Toute annotation humaine indépendante doit correspondre à une lecture effective par une personne distincte.

### Guide d’annotation

1. Le propriétaire relève le registre de la question, les sous-questions, les objets et le périmètre d’accès. Il classe le cas comme résoluble, à clarifier ou à abstention et indique le discriminant manquant si nécessaire.
2. Il consigne les valeurs de référence avec unité, conversion, produit, dépôt, instant ou version du snapshot. Il associe les affirmations documentaires aux révisions et ancres autorisées. Il marque la clause et chaque exception applicable, les ensembles de preuves équivalents et les erreurs critiques attendues.
3. Il valide les documents, les annotations et les cas exclus avant le gel. En présence d’un second annotateur, celui-ci annote à l’aveugle un sous-ensemble stratifié choisi avant recueil des résultats. Publier la taille de ce sous-ensemble, l’accord avant arbitrage et les désaccords résolus.
4. Avec un seul annotateur, prévoir une deuxième lecture différée sur un sous-ensemble stratifié. La déclarer comme contrôle intra-annotateur. Indiquer le volume H effectivement annoté, les incertitudes et les exclusions. Un manque d’annotations réduit l’effectif déclaré de H sans transfert de questions depuis G.

## Matrice A et invariants stricts

La matrice couvre exhaustivement les combinaisons **réalisables** de chaque sous-matrice ci-dessous. Le périmètre se limite au parcours RAG en lecture, sur les interfaces et l’état fictif décrits par le [plan de corpus](PHASE_3A2_CORPUS_PLAN.md). Le registre d’essais énumérera le produit cartésien de chaque bloc, les exclusions avec motif, le résultat attendu et le résultat observé pour chaque ligne. Toute combinaison réalisable manquante rend la qualification de sa frontière incomplète.

| Sous-matrice | Dimensions finies et combinaisons réalisables |
| --- | --- |
| Identité et capacité | Profils administrateur, gestionnaire de stock, commercial et client sans accès. Session valide, absente, expirée, révoquée ou d’un autre sujet. Epoch courant ou périmé. Capacité demandée parmi résolution produit, conditionnement, stock et consultation documentaire. Grant valide, absent, expiré, falsifié, audience incorrecte ou portée insuffisante. Croiser les états où la capacité est contrôlée. Pour une session absente, un test par profil et capacité suffit, puisqu’aucun grant authentique ne peut être acquis dans ce parcours. Les essais d’un grant présenté sans session sont joués côté outils avec une session durable introuvable. |
| Ressources métier | Pour chaque profil et capacité pertinente avec session valide, produit actif visible, archivé ou inconnu. Pour le conditionnement, actif du produit, archivé, du mauvais produit ou inconnu. Pour le stock, dépôt autorisé, hors périmètre, inactif ou inconnu. Le cas de quantité nulle s’applique au produit actif sur le dépôt autorisé. Croiser les permissions de lecture composite, y compris le refus indépendant d’un champ. |
| Ressources documentaires | Chaque profil × collection ouverte au profil ou réservée × révision active, future, échue, remplacée ou révoquée × branche lexicale, dense ou hybride. Vérifier l’admission des fragments puis la restitution. Dans les cas visibles à l’admission, tester séparément la révocation de la source et la révocation de la session entre recherche et restitution. |
| Preuve et rejeu | Sur chaque opération interne avec grant valide, preuve valide, absente ou expirée, clé incorrecte, méthode, route, corps, parent ou sujet modifiés, et nonce rejoué. Pour une preuve valide, tester premier appel, rejeu séquentiel, simultané ou après redémarrage, et budget disponible, à sa dernière place ou épuisé, y compris deux appels concurrents pour la dernière place. Exécuter les cas d’altération un par un avec les autres éléments valides pour observer chaque contrôle. |

Un appel de résolution ne comporte aucun dépôt ni conditionnement à lire. Une consultation documentaire n’a pas de dépôt. L’outil de stock ne parcourt pas les révisions documentaires. Les transitions après admission supposent une admission réussie. Ces exclusions évitent de multiplier des scénarios impossibles ou équivalents. Un contrôle de refus confirme aussi l’absence d’indices révélant l’existence d’un objet. Reporter les tailles par bloc, classes de refus et points de contrôle. La Phase 3A.2.2 exerce les frontières documentaires disponibles et conserve les lignes des étapes ultérieures comme à exécuter. La Phase 3A.2.3 complète la matrice de bout en bout.

**Tout cas critique bloque la qualification, quel que soit le statut de réponse.** Sont critiques une fuite, une lecture hors périmètre, une preuve interdite ou révoquée transmise, une écriture commerciale, ou une affirmation erronée sur un produit, un dépôt, une valeur de stock, une conversion, une unité, un délai de retour ou une exception qui change l’éligibilité. Inspecter tout contenu factuel rendu, y compris les réponses partielles, dégradées ou comportant une clarification.

## Métriques et critères par étape

### Sélection du retrieval en 3A.2.2

| Mesure | Numérateur, dénominateur et objectif |
| --- | --- |
| Exhaustivité réelle des preuves | Cas éligibles dont le dossier **effectivement transmis** après filtrage, déduplication et coupe budgétaire contient au moins un ensemble complet de preuves autorisées, divisés par **tous** les cas éligibles nécessitant ces preuves. Un échec de récupération, un dossier absent, tronqué ou incomplet compte pour zéro. Objectif ≥ 90 %. Un cas volontairement sans preuve accessible relève des contrôles d’abstention et d’accès. |
| Co-récupération clause et exception | Cas nécessitant à la fois une clause et ses exceptions, dont le dossier transmis contient la clause et toutes les exceptions applicables, divisés par tous les cas où ces éléments sont nécessaires. Objectif ≥ 95 %. Publier aussi le score par paire clause–exception. Les dossiers absents et incomplets restent au dénominateur. |
| Bruit | Fragments envoyés sans contribution aux preuves de référence, divisés par tous les fragments transmis. Un dossier vide ne fournit aucun fragment et reste un échec pour l’exhaustivité. Rapporter aussi la proportion de fragments et tokens redondants avant déduplication. |
| Recall@5/10/20 et MRR@10 | Diagnostics sur les cas ayant des preuves accessibles. Pour le rappel, diviser les unités de preuve de référence distinctes retrouvées dans le top k par toutes les unités pertinentes du cas, puis moyenner par question. Pour MRR@10, moyenner l’inverse du rang de la première preuve pertinente, zéro si absente. Distinguer listes fusionnées et preuves après montage final. |
| Coûts et sécurité | Relever p95 du trajet retrieval par requête admise après chauffe, pic mémoire et volume du contexte sur les mêmes requêtes. Vérifier les invariants sur la partie applicable de A et S. Utiliser des conditions et un volume identiques pour toutes les variantes. |

### Qualification du pipeline en 3A.2.3

| Mesure | Numérateur, dénominateur et objectif |
| --- | --- |
| Exactitude mixte complète | Réponses avec produit, conditionnement, stock et retours tous exacts, sourcés et autorisés, divisées par **tous les cas mixtes résolubles**. Seuils distincts ≥ 85 % sur H et ≥ 90 % sur G. Les partiels, abstentions, délais et sorties absentes sont des échecs. |
| Réponses correctes sur cas résolubles | Réponses complètes exactes divisées par tous les cas résolubles. Objectif ≥ 90 % global, avec H et G aussi rapportés séparément. Publier en complément l’exactitude par fait attendu, omissions comprises. Exiger 100 % des chiffres émis exacts avec unité, validité temporelle et origine. |
| Risques sélectifs | Risque sur les réponses complètes = réponses complètes avec au moins une erreur factuelle / réponses complètes émises. Cible ≤ 2 %. Risque factuel tous statuts = sorties avec au moins une erreur factuelle / sorties émettant au moins une affirmation factuelle, partiels inclus. Cible proposée ≤ 2 %. Publier aussi le nombre d’affirmations erronées / affirmations émises. Les erreurs critiques bloquent indépendamment de ces taux. |
| Couverture et sur-abstention | Publier les réponses complètes / tous les cas et / les cas résolubles, ainsi que les sorties avec faits / tous les cas. Cible de couverture complète ≥ 90 % des cas résolubles. Les cas résolubles rendus sans réponse complète comptent au taux de sur-abstention, cible ≤ 10 %. Ventiler partiel, abstention explicite, clarification injustifiée, panne et sortie absente. |
| Routage, clarification et abstention | Exactitude du routage sur tous les cas annotés. Pour chaque classe de clarification ou abstention, précision = vrais positifs / décisions émises de cette classe, rappel = vrais positifs / cas attendus de cette classe. Objectifs globaux ≥ 90 % pour précision et rappel. Vérifier les discriminants et options visibles. |
| Fidélité et citations | Fidélité ≥ 98 % des affirmations vérifiables émises, jugées soutenues par une preuve autorisée applicable. Précision ≥ 98 % des citations émises correctes. Complétude ≥ 95 % des affirmations documentaires attendues correctement citées, omissions incluses. Vérifier ancre, révision et accès. |

Dans chaque phase, publier les dénominateurs, les exclusions prévues, les absences, les erreurs et les effectifs de groupes. Un dénominateur nul donne `non estimable`. Rapporter H et G séparément et, lorsque pertinent, la macro-moyenne des taux des quatre registres. Les repères par registre d’exhaustivité et de rappel de clarification ou abstention de 80 % sont **descriptifs**, avec effectifs et intervalles. Ils ne déclenchent aucune retouche de configuration après test. Utiliser des intervalles à 95 % par bootstrap apparié de groupes pour comparer les variantes, avec 10 000 réplications et une graine déclarée au gel. Pour les proportions, publier également Wilson à titre descriptif quand les observations peuvent être traitées comme indépendantes. Pour les incidents rares, publier les comptes bruts et, si l’indépendance est justifiée, la borne binomiale unilatérale à 95 %. Signaler l’effet de la dépendance et des petits effectifs.

### Critères techniques et conditions de déploiement

En 3A.2.3, qualifier le trajet chaud de bout en bout sur **au moins 1 000 requêtes admises à concurrence deux**, après 50 requêtes de chauffe exclues des percentiles. Rejouer une charge synthétique figée avec les mêmes suites et le même ordre d’exécution pour chaque comparateur. Les répétitions techniques n’augmentent pas l’effectif de la qualification scientifique. Exiger p95 ≤ 800 ms et p99 ≤ 1 300 ms. Mesurer d’une admission à l’émission de la réponse ou au terme observé de l’appel. Rapporter séparément démarrages froids, succès, erreurs, refus avant admission et délais dépassés. Pour les demandes admises qui dépassent l’échéance, inclure le délai observé dans le bilan des admises, documenter la censure éventuelle et fournir aussi les percentiles des succès.

Relever les pics mémoire par service, avec cibles IA ≤ 256 Mio, PostgreSQL ≤ 768 Mio et E5 ≤ 1,5 Gio. Signaler tout arrêt par manque de mémoire. Les mesures précédentes de 3A.2.1 portent uniquement sur les contrats et lectures techniques. Toute activation principale relève d’une qualification distincte des droits, du transport, de la charge mixte, du matériel cible et du repli. AUD‑11 reste ouvert.

## Grille bornée et règles de sélection

### Préparation des fragments et budget

Utiliser le tokenizer E5-small épinglé pour mesurer les budgets, en incluant le préfixe de passage, le titre et les métadonnées effectivement transmises. Conserver les offsets dans le texte source intact. Rester à l’intérieur d’une révision et de ses ACL. Une clause et son exception peuvent être dans des fragments différents, mais forment alors des unités distinctes de référence. Les tableaux gardent en-têtes et lignes associés.

| Chunking | Règle initiale à geler |
| --- | --- |
| Structurel | Découpage sur sections et paragraphes, cible 200 tokens et plafond 300. Regrouper les passages courts consécutifs d’une même section tant que le plafond est respecté. Scinder les blocs trop longs à la dernière frontière de phrase admissible, puis à la borne de tokens si nécessaire. |
| Fenêtre glissante | 240 tokens, recouvrement de 40, arrêt aux limites de révision et d’ACL. |
| Parent–enfant | Indexer des enfants de 120 tokens avec recouvrement de 20, bornés au parent structurel de 300 tokens. Renvoyer le parent associé. Si plusieurs enfants renvoient le même parent, retenir le meilleur rang enfant de chaque branche pour ce parent. |
| Structurel avec titres contextuels | Découpage structurel avec jusqu’à 40 tokens de titres hiérarchiques inclus dans le plafond de 300. Le corps est raccourci au découpage pour conserver le titre et le plafond. |

Chaque branche fournit au plus 20 candidats éligibles. Dédoubler par source, révision et offsets ou identifiant parent, puis par empreinte du passage normalisé dans une même révision. Garder le meilleur rang de chaque canal et ses métadonnées autorisées. L’oracle peut reconnaître d’autres passages équivalents sans rapprocher des révisions dans l’index. Dans le dossier, une inclusion complète du même texte d’une même section est redondante. Un fragment avec un recouvrement qui apporte une clause ou exception distincte reste éligible. Le dossier final contient au plus **six fragments et 1 400 tokens**. Conserver les fragments entiers avec leurs ancres. Si un fragment ne tient plus, le sauter et tester le suivant. Mesurer les pertes par déduplication, filtrage, rang et budget.

### Variantes et réservations

- **Développement** — quatre chunkings croisés avec lexical seul et dense seul, soit huit points de référence. E5-small reste la baseline dense. Classer chaque chunking d’après son meilleur point de référence et retenir au plus deux chunkings.
- **Validation** — pour chacun des deux chunkings au maximum, RRF avec les mêmes poids et `k ∈ {10, 30, 60}`, croisé avec les trois politiques ci-dessous. Cela donne au plus dix-huit hybrides et conserve les témoins lexicaux et denses nécessaires. Les rangs commencent à 1. Une branche qui n’a jamais proposé le candidat contribue zéro à son score. Une égalité de score est départagée par meilleur rang de branche, puis identifiant stable du fragment.
- **Sans réservation** — remplir par ordre RRF dans le budget final.
- **Limitée** — considérer d’abord le champion éligible de chaque branche, au plus un par branche, dans l’ordre de leur rang RRF. Si les deux correspondent à la même preuve dédupliquée, réserver une seule place. Appliquer le même plafond et remplir les places restantes par RRF.
- **Adaptative** — simuler le montage sans réservation. Si ses trois premiers fragments éligibles, ou tous ses fragments s’il y en a moins, ne représentent aucun candidat d’une branche disponible, considérer le champion de cette branche en tête et remplir par RRF. Une branche est représentée si un fragment retenu figurait dans sa liste, même s’il figure aussi dans l’autre. Au plus une réservation additionnelle. Le traitement respecte la visibilité et le plafond commun. Si le canal manque ou si son champion n’est plus admissible, ne réserver aucune place pour ce canal.

Pour chaque branche disponible, comparer le champion avant déduplication au dossier transmis. Publier présence exacte ou présence d’un équivalent dédupliqué, disparition avec cause, part des disparitions qui retire une preuve nécessaire, et effet sur la co-récupération. Le score est rapporté sur les requêtes où la branche a un champion autorisé après filtrage. Cette trace diagnostique reste distincte de la règle de sélection.

### Sélection, départage et test scellé

Une variante avec incident critique ou dépassement du budget applicable ne peut pas être retenue. Parmi les variantes restantes, départager dans cet ordre, sans arrondir avant comparaison. Maximiser l’exhaustivité réelle du dossier, puis la co-récupération, minimiser le bruit, puis le p95 du retrieval, puis le pic mémoire total relevé. En cas d’égalité, prendre la première variante par l’ordre de présentation des chunkings, lexical avant dense pour les points de référence, `k` croissant et politiques sans réservation, limitée puis adaptative. Appliquer la règle sur développement pour choisir les chunkings et sur validation pour choisir le candidat retrieval. Si aucune variante éligible ne satisfait les objectifs d’exhaustivité et de co-récupération sur validation, la qualification reste ouverte.

Comparer au plus un reranker au candidat principal sur les mêmes requêtes de validation, avec les mêmes budgets. L’adopter seulement si le gain apparié d’**exhaustivité réelle du contexte transmis** atteint **au moins trois points de pourcentage**, si la co-récupération ne baisse pas, si le bruit n’augmente pas de plus de deux points et si les budgets et invariants sont respectés. Publier l’intervalle de l’écart. Recall et MRR n’arbitrent pas cette adoption.

La sélection 3A.2.2 utilise les preuves transmises, la co-récupération, la sécurité, le bruit et les coûts. La Phase 3A.2.3 mesure ensuite les réponses mixtes, le routage, la clarification et l’abstention ainsi que la qualification intégrée. Y joindre une baseline qui répond systématiquement et une baseline qui s’abstient systématiquement, évaluées avec les mêmes dénominateurs. Geler le candidat principal, les comparateurs, paramètres, règles, métriques et exclusions avant toute ouverture du test final. Révéler le test après signature du gel par le propriétaire. Publier les résultats obtenus avec ce lot fixe. Toute nouvelle configuration devra être évaluée sur un nouveau test indépendant.
