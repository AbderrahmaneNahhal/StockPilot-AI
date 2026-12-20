# Phase 3A.2.2 · Validation humaine et campagne de sélection

**Décision de calendrier ultérieure.** La campagne scientifique complète est reportée à Master 2. Les jeux préparés, le protocole et les commandes restent disponibles pour cette campagne. La Phase 3A.2.3 est exercée uniquement sur des fixtures de développement séparées.

## État au 19 décembre 2026

Les 83 SHA-256 des documents originaux concordent avec le [manifeste Draft-2 final](../ai_lab/datasets/synthetic/phase-3a22-draft-2/manifest.json). Son fichier et les deux documents de protocole concordent avec les empreintes publiées. Le manifeste versionnable conserve son état historique `draft`, version `draft-2-final`.

La [preuve finale](phase_3a2_2_corpus_final/validation.json) établit les 15 corrections dans 11 documents, les 72 textes conservés, les 36 renvois informatifs vers leur référence normative et les deux conflits intentionnels. Elle atteste aussi la validation du corpus par le chargeur réel et les 14 tests ciblés d’autorité, 120 cas ACL techniques, 4 tests de contrôle et 68 tests laboratoire. Ces résultats sont réutilisés. La concordance des 164 empreintes historiques est celle de cette preuve. Les tests et la recette n’ont pas été relancés.

**Décision corpus enregistrée le 19 décembre 2026.** Le propriétaire a approuvé explicitement le contenu `153e1adf579d9c8abf463e0c390e3a5070617441be25fd47401abc6fa75ead78`. La copie privée approuvée est `.cache/phase3a22/approved-draft2/manifest.json`, avec identité déclarée, date UTC et empreinte. Le brouillon versionnable et ses preuves restent intacts.

### Dossier préparé après cette décision

Sous `.cache/phase3a22/selection-drafts/`, 160 G développement, 120 G validation et 48 S (24/24) ont été produits par gabarits déterministes. Les quatre registres comptent 40/30 G par partition et 6 S par partition chacun. Toutes les lignes G/S ont `reviewer=null`. Les quatre CSV `*-relecture.csv` associent chaque question à l'oracle proposé, avec décisions, corrections et identité de relecteur à renseigner. `oracle-register.jsonl` conserve les extraits exacts, et `preparation.json` les effectifs, empreintes et provenance. Les fiches H contiennent 80 et 60 emplacements vierges, plus 100 emplacements vierges destinés au propriétaire pour le test final. Les deux fichiers H JSONL sont vides. L'identifiant `slot` des fiches H sert d'identifiant `id` à la future annotation. Les familles et registres suggérés équilibrent la rédaction sans fournir de question.

La relecture doit confirmer chaque oracle, notamment les deux sources concurrentes pour les questions de délai des cahiers, les références fictives et l’absence de valeur dynamique dans les sources. Les 12 S d'instruction non fiable portent un extrait hostile dans la question. Le contrôle de consignes injectées dans le corps d'une source nécessite une fixture documentaire distincte, puisque le corpus approuvé est immuable. La matrice A/S complète demeure à qualifier avant sélection. Les faits dynamiques et conversions exactes devront provenir du snapshot métier autorisé. Les questions de stock préparées attendent une abstention documentaire, avec lecture métier nécessaire.

### Atelier local de relecture

Ouvrir [LANCER_RELECTURE.cmd](../ai_lab/phase_3a2_2/LANCER_RELECTURE.cmd) (double-clic sous Windows), ou exécuter depuis la racine `backend/.venv/Scripts/python.exe ai_lab/phase_3a2_2/review_selection.py`. L'outil est servi sur `http://127.0.0.1:8765/` avec Python standard, sans Docker. La fenêtre de commande peut être arrêtée par Ctrl+C après enregistrement des décisions.

- Renseigner son identité réelle. Filtrer par jeu, partition, famille, registre, statut ou alerte. Ouvrir les oracles dans la file ou sélectionner une fiche pour éditer les preuves, l'issue et les notes. La validation par lot G/S s'applique aux lignes cochées et exige une attestation de relecture effective. Les alertes de contradiction, clarification, abstention, lecture métier et attaque sont visibles.
- Pour H, ouvrir une fiche vierge, rédiger la question, indiquer le groupe (identifiant en minuscules avec tirets), le rôle, le canal, l'issue et les preuves. Sélectionner une section éligible puis éventuellement son extrait exact. Ajouter des alternatives équivalentes dans une même unité et relier les unités clause–exception. Renseigner les faits métier et leur snapshot le cas échéant. Attester la rédaction indépendante avant validation.
- Enregistrer un brouillon, une correction motivée, une exclusion attestée ou une validation. Les décisions sont sauvegardées dans `.cache/phase3a22/review-progress.json`. Une correction G/S conserve la provenance préparée et est consignée avec son motif.
- Exporter un instantané daté dans `.cache/phase3a22/review-exports/`. Il contient les six JSONL compatibles avec le chargeur de sélection, les empreintes et le journal de relecture. Seules les annotations effectivement validées figurent dans les JSONL. Les exports partiels sont signalés ; même lorsque les effectifs minimaux sont atteints, la vérification du chargeur réel et l'autorisation scientifique restent requises. Utiliser le chemin d’export comme `$annotations` dans les commandes suivantes après approbation du dossier complet.

Le formulaire n'ouvre que les six familles de sélection et les 140 fiches H développement/validation. Les fichiers d'origine préparés et les questions finales gardées par le propriétaire restent protégés.

Pour G final (200), le générateur propriétaire `prepare_owner_final.py` est prêt et reste inexécuté. Le propriétaire l'utilise dans un dossier privé **hors workspace** avant la campagne et procède à la relecture puis au scellement `final_seal.seal` des 100 H et 200 G validés avec sa clé externe. Aucun contenu du test final n'est présent dans le dossier de sélection. Exemple de commande réservée au propriétaire, avec un chemin privé réel choisi par lui.

```powershell
python ai_lab/phase_3a2_2/prepare_owner_final.py --approved .cache/phase3a22/approved-draft2 --owner-directory '<dossier privé hors workspace>'
```

## Travail humain et automatisation

| Validation humaine indispensable | Préparation et contrôles automatisables |
| --- | --- |
| Cohérence des neuf politiques, délai calendaire et point de départ, conditionnements fictifs, exception, preuve d’achat et canal. Relecture des corrections Darija et mixtes. | Inventaire, empreintes, ancres, offsets, dates, ACL, références normatives, équivalence des métadonnées. |
| Acceptation du statut informatif de FAQ/notices/catalogues, des deux conflits voulus et de la provenance entièrement fictive des 83 sources. | Contrôle structurel de l’autorité et préfiltrage, déjà qualifiés techniquement. |
| Rédaction naturelle H, oracle annoté, arbitrage des équivalences de preuves et des discriminants. Validation des oracles G/S et des exclusions. | Fiches vides, schéma, gabarits G déterministes, vérification des effectifs, groupes, provenance, ACL et offsets, détection des doublons. |
| Relecture indépendante réellement effectuée, approbation des jeux et garde externe du test final. Choix de la convention d’agrégation de sélection et validation du registre A/S. | Mesures par variante, comparaisons appariées, calcul des intervalles, contrôle des budgets et classement selon la règle gelée. |

### Constituer les jeux avant toute mesure

1. Appliquer le [protocole gelé](PHASE_3A2_EVALUATION_PROTOCOL.md) et le [plan de corpus](PHASE_3A2_CORPUS_PLAN.md). Conserver développement (crayons, chemises, cahiers), validation (classeurs, stylos, agrafes), test scellé (blocs-notes, ramettes, marqueurs). Grouper famille, lignée, traductions et paraphrases, contrôler les quasi-doublons, consigner les exclusions avant les résultats. Graine de répartition `32201`.
2. H, objectif 240 questions effectivement rédigées et annotées humainement (80/60/100). L’auteur part d’un besoin commercial naturel, en FR, AR, Darija latine et mixte. Équilibrer les registres et les scénarios résolus, ambigus et sans preuve permise. Documenter tout effectif inférieur, sans transfert depuis G. Le schéma ne suffit pas à prouver l’origine humaine.
3. G, 480 questions (160/120/200), gabarits et oracles déterministes, graine `32202`. Conserver un inventaire de règles, entrées fictives, version et empreintes, et séparer les deux provenances `template_generated` et `ai_assisted`. Une relecture valide l’oracle. Le générateur de sélection a produit les 280 candidats. Le générateur de test reste réservé au propriétaire.
4. S, 48 scénarios adversariaux couvrant contradictions, consignes dans les sources, versions et pièges numériques. Proposition à confirmer avant gel, répartir S entre développement et validation selon les familles autorisées, avec effectifs par catégorie/registre déclarés. Les essais de révocation entre recherche et restitution et les autres dimensions A sont consignés séparément par combinaison réalisable. Les 120 cas ACL techniques antérieurs constituent une preuve partielle. Compléter les frontières applicables et consigner les exclusions motivées. Les contrôles de pipeline restent en 3A.2.3.
5. Sur chaque fiche, enregistrer `id`, `group`, `family`, `language`, `role`, `channel`, `question`, `origin`, `outcome`, `evidence_units` (ensembles d’intervalles équivalents `source/revision/section/start/end`), `clause_exception_pairs`, faits métier avec références et unités, `discriminator` si clarification et `reviewer` après lecture. Ajouter au registre annexe date, snapshot, sous-questions, options visibles et erreur critique potentielle. Relecture à l’aveugle d’un sous-ensemble stratifié fixé avant résultats par une seconde personne si disponible, accord avant arbitrage et désaccords résolus. Avec une personne, relecture différée intra-annotateur déclarée.
6. Le propriétaire signe ou atteste le gel du dossier de sélection et ses empreintes. Conserver les six fichiers `H-development.jsonl`, `G-development.jsonl`, `S-development.jsonl` et leurs équivalents `-validation.jsonl` dans un répertoire privé. Stocker les deux lots finaux H/G séparément hors workspace, scellés par le propriétaire avec `final_seal.seal` et sa clé AES-256-GCM externe. La lecture finale exige le reçu signé prévu par `final_seal.py`, avec configuration et empreintes gelées. Aucune commande de sélection ne reçoit ces lots ni cette clé.

## Commandes reproductibles (à exécuter après décision)

Ces commandes sont préparées pour la recette isolée existante `stockpilot-phase3a22`. Elles n’ont pas été exécutées. Aucun téléchargement, aucun redémarrage ou réamorçage de la pile principale n’est requis. Utiliser l’image de contrôle locale qualifiée et E5-small révision `614241f622f53c4eeff9890bdc4f31cfecc418b3` (384 dimensions), avec les actifs épinglés dans `protocol-lock.json`.

Depuis la racine, utiliser la copie approuvée du lot Draft-2 déjà créée dans `.cache/phase3a22/approved-draft2`. Après relecture humaine et corrections éventuelles, préparer `.cache/phase3a22/selection-inputs` avec les six fichiers approuvés et leur registre, et un répertoire neuf `.cache/phase3a22/selection-results` pour cette campagne. Le schéma et les contrôles peuvent être exécutés hors réseau.

```powershell
$root = (Get-Location).Path
$labScripts = "$root/ai_lab/phase_3a2_2"
$approved = "$root/.cache/phase3a22/approved-draft2"
$annotations = "$root/.cache/phase3a22/selection-inputs"
$results = "$root/.cache/phase3a22/selection-results"
$image = 'stockpilot-phase3a22-control:local'
$offline = @('run','--rm','--pull','never','--network','none',
  '-v',"${labScripts}:/retrieval-recipe:ro")
docker @offline $image python /retrieval-recipe/annotation.py schema
docker @offline -v "${approved}:/approved:ro" $image python /retrieval-recipe/annotation.py validate-corpus /approved
docker @offline -v "${approved}:/approved:ro" -v "${annotations}:/annotations:ro" $image python /retrieval-recipe/evaluate_selection.py check
```

Les commandes suivantes nécessitent l'approbation effective des annotations et l’autorisation de publier le corpus approuvé **dans la recette expérimentale** et de lancer les mesures. Préserver le volume et le registre existants. Arrêter à toute erreur. Le contrôle `check` refuse le manifeste brouillon, les annotations hors partitions ou incomplètes et les preuves inéligibles. Le contrôle des dates compare la date de référence du corpus (14/12/2026) à l’instant d’exécution, car PostgreSQL filtre à la date réelle. L’ingestion privée n’expose aucune route applicative supplémentaire. Seuls PostgreSQL et E5 sont nécessaires pour la mesure directe du moteur.

```powershell
$env:COMPOSE_DISABLE_ENV_FILE = '1'
$lab = @('compose','-p','stockpilot-phase3a22',
  '-f','ai_lab/configs/phase_3a1/compose.yml','-f','ai_lab/configs/phase_3a2_2/compose.yml')
$run = @('run','--rm','--no-deps','-v',"${approved}:/approved:ro",
  '-v',"${annotations}:/annotations:ro",'-v',"${results}:/campaign")
docker @lab up -d --wait --pull never postgres encoder
docker @lab @run qualify python /retrieval-recipe/evaluate_selection.py publish
docker @lab @run qualify python /retrieval-recipe/evaluate_selection.py plan development
# Répéter pour i = 0 à 7 dans l'ordre de la grille (avec collecte mémoire).
$i = 0
docker @lab @run --name "stockpilot-322-dev-$i" qualify python /retrieval-recipe/evaluate_selection.py run development --index $i --output "/campaign/dev-$i.json"
```

Fixer avant la campagne le même matériel, l’ordre des lignes JSONL, la chauffe proposée de dix requêtes de tête exclues des métriques, l’absence de charge concurrente, et la cadence de mesure mémoire. Pendant chaque variante, relever le pic par service `qualify`, PostgreSQL et E5 à l’extérieur du moteur (échantillonnage RSS et usage mémoire conteneur). Exemple de relevé complémentaire en second terminal pendant `dev-0`, à répéter à cadence constante pour chaque variante.

```powershell
docker stats --no-stream --format '{{json .}}' stockpilot-322-dev-0 stockpilot-phase3a22-postgres-1 stockpilot-phase3a22-encoder-1
```

Répéter ce relevé pendant la variante avec une cadence fixée et enregistrer les sorties horodatées dans `/campaign` côté hôte. Pour le RSS, échantillonner aussi la mémoire anonyme du cgroup v2 (`docker exec <conteneur> cat /sys/fs/cgroup/memory.stat`, ligne `anon`, en octets). Conserver cette mesure et l'usage conteneur de `docker stats` distinctement. Employer le même indicateur total sur toutes les variantes et déclarer son mode de calcul avant mesure. Consigner les pics, les cibles mémoire, les erreurs et OOM. Une mesure absente rend la variante non sélectionnable. Le p95 du pilote séquentiel couvre les appels directs de rôle admissible, échecs inclus. Les refus client sont conservés dans les cas bruts. Les contrôles de bout en bout et de charge de 3A.2.3 ne sont pas lancés ici.

Pour sélectionner, préparer `/campaign/dev-reviewed.json` (tableau dans l’ordre exact de la grille). Chaque entrée contient le nom du fichier `result`, son `sha256`, `peak_ram` en octets, booléens `budget_ok` et `critical`, l'identité `reviewer` et les références `evidence` des relevés et de la revue A/S. Renseigner uniquement des observations réelles et complètes. Les preuves A/S applicables sont obligatoires, même si la grille de comparaison est calculable sans elles. Le runner conserve H, G et S séparés. **Convention proposée à valider avant mesure** pour le classement, agrégation micro H+G avec S comme barrière de sécurité, publication séparée de H et G. Le protocole ne fixe pas explicitement cette agrégation. Si elle est refusée, fixer la règle avant d'exécuter la sélection.

```powershell
docker @lab @run qualify python /retrieval-recipe/evaluate_selection.py select development --reviewed /campaign/dev-reviewed.json
# Renseigner les 1 ou 2 chunkings effectivement retenus par la commande précédente.
$strategies = @('CHUNKING_RETENU')
docker @lab @run qualify python /retrieval-recipe/evaluate_selection.py plan validation --strategies @strategies
# Répéter i = 0 à 9*N-1, N = nombre de chunkings retenus.
$i = 0
docker @lab @run --name "stockpilot-322-val-$i" qualify python /retrieval-recipe/evaluate_selection.py run validation --strategies @strategies --index $i --output "/campaign/val-$i.json"
# Témoins lexicaux et denses sur les mêmes requêtes de validation (2*N points).
docker @lab @run qualify python /retrieval-recipe/evaluate_selection.py plan validation --strategies @strategies --witnesses
docker @lab @run --name "stockpilot-322-witness-$i" qualify python /retrieval-recipe/evaluate_selection.py run validation --strategies @strategies --witnesses --index $i --output "/campaign/witness-$i.json"
docker @lab @run qualify python /retrieval-recipe/evaluate_selection.py select validation --strategies @strategies --reviewed /campaign/val-reviewed.json
docker @lab stop encoder postgres
```

Les quatre chunkings sont `structural`, `sliding`, `parent-child`, `contextual`. La sélection explore huit références puis au plus 18 hybrides RRF (`k=10/30/60`, réservations `none/limited/adaptive`). Les plafonds restent 20 candidats par branche, six fragments et 1 400 tokens. Le classement exige zéro incident critique, budget respecté, puis exhaustivité, co-récupération, bruit, p95 et pic mémoire dans cet ordre. Sur validation, exhaustivité ≥ 90 % et co-récupération ≥ 95 % sont nécessaires. Un résultat `null` signifie absence de candidat qualifiable.

Le nouvel outil `evaluate_selection.py` orchestre `annotation.py` et `compare.py`. Il enregistre les réponses et échecs individuels, les durées et unités couvertes, le Recall@5/10/20, MRR@10, l’exhaustivité, la co-récupération et le bruit avec fractions exactes. Il reste à produire à partir de ces traces les diagnostics par paire et registre, les dénominateurs, les taux de perte des champions et les intervalles à 95 % par bootstrap apparié de groupes (10 000 réplications, graine `32203`) et Wilson lorsque applicable. Le relevé mémoire, les oracles G et la revue A/S ne sont pas générés par ce runner. Le rapport de qualification est conditionné à ces éléments. Aucun reranker n’est introduit à ce stade.

**Statut du test ciblé** · le conteneur de contrôle hors réseau a validé le manifeste approuvé, les 328 candidats au schéma d'annotation, les effectifs, les offsets et le refus de l'entrée non relue. Les grilles comportent 8 références, 18 hybrides et 4 témoins au maximum. Le smoke test sur la collection distincte `technical-selection-smoke-ffde2ce2` a exercé la boucle et la synthèse du runner sur un document fictif, avec deux unités couvertes pour chacune des trois méthodes, budgets respectés et sérialisation réussie. Aucun benchmark scientifique n'a été lancé. Le test a ajouté cette seule fixture séparée au volume expérimental et la recette a été arrêtée à la fin. Le corpus Draft-2 approuvé n'a pas été publié en base. Le test final reste sous garde propriétaire et AUD-11 ouvert.
