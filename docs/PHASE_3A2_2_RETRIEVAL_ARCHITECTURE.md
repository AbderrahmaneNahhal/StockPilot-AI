# StockPilot AI · Architecture documentaire 3A.2.2

La brique documentaire vit dans le plan de contrôle IA. Elle renvoie un dossier de passages et de diagnostics au futur orchestrateur. La recette accepte uniquement les éditions techniques approuvées dans le namespace `technical-*`. Le dossier de revue expérimental reste à l’état brouillon, sans montage dans les conteneurs de recette.

```mermaid
flowchart LR
    D["Manifeste et originaux UTF-8"] --> V["Contrôle et approbation"]
    V --> P["Parser · ancres et offsets"]
    P --> C["Quatre projections"]
    C -->|"/tokens puis /encode"| E["E5-small privé"]
    E --> C
    C --> T["Publication SQL atomique"]
    T --> PG[("stockpilot_ai · éditions et fragments")]
    B["Périmètre signé métier"] --> R["Contrôle IA · retriever"]
    L[("Registre de révocation indépendant")] --> R
    R --> PG
    R -->|"/encode du seul texte requête"| E
    R --> F["Fusion · dossier borné · revérification"]
    F --> O["Passages et diagnostics"]
```

## Origine des preuves et publication

Un manifeste décrit autorité, source, révision, famille, lignée, groupe de traductions, ACL, canaux, dates d’application, cycle de vie et liens clause–exception. Une seule source faisant autorité est permise dans un groupe de traductions d’une même révision. La priorité éditoriale entre types de documents reste celle du plan de corpus. Les FAQ et notices peuvent être récupérées comme candidates, avec leur type et leur niveau de preuve transmis au futur orchestrateur.

- **Original** — octets du fichier Markdown UTF‑8 et SHA‑256. Le lecteur accepte un nom plat dérivé de `source@revision`, refuse les liens symboliques et borne manifestes, octets, sections et texte. Aucune résolution de lien, exécution HTML ou téléchargement.
- **Canonique** — texte décodé strictement avec conversion CRLF/CR vers LF. La normalisation Unicode reste réservée à la projection lexicale. Les ancres sont explicites et les caractères de contrôle ou de réordonnancement incorporés sont refusés. Les lettres et diacritiques arabes sont conservés.
- **Offsets** — indices de points de code Unicode, origine zéro et borne de fin exclusive, dans l’ordre logique du texte canonique. Un client qui travaille en UTF‑16 ou en octets doit convertir les unités avant de surligner. La citation est strictement la tranche `texte[start:end]`, y compris pour une écriture affichée de droite à gauche. PostgreSQL recalcule la tranche avant la restitution.
- **Projection** — titre, ancre, référence et en-tête de tableau peuvent être ajoutés au texte d’indexation. Ces ajouts sont comptés dans le budget et restent distincts de l’extrait cité. La projection lexicale normalise casse, certaines marques arabes et glyphes décimaux. Les sources, unités, nombres et références d’origine demeurent intacts dans la citation.

La publication vérifie l’approbation et son empreinte, puis prépare les projections et embeddings avant toute transaction d’activation. Le verrou d’édition, les insertions immuables et le pointeur actif sont mis à jour dans une transaction unique. Republier le même lot ne réécrit aucun fragment. Une révision existante dont le manifeste diffère est refusée en entier. Les extensions sont installées dans la seule base IA de recette avec une migration séparée du backend métier. Le rôle d’indexation peut insérer et changer le pointeur actif. Le runtime lit les projections et métadonnées autorisées par son rôle SQL sans droit d’écrire les fragments ni de lire les octets originaux. [Migration IA](../services/ai/ai_service/migrations/0002_retrieval.sql)

## Sélection à deux branches

La projection suit les quatre tailles du [protocole gelé](PHASE_3A2_EVALUATION_PROTOCOL.md). La fenêtre glissante utilise 240/40 et le parent–enfant 120/20 avec parent à 300. Les lignes de tableaux restent entières et l’en-tête accompagne les lignes isolées. Les budgets sont calculés via le tokenizer E5 réellement monté. Le modèle local et la version historique sont conservés. Le service d’inférence documentaire admet au plus 512 tokens par séquence, sans troncature, et retourne des vecteurs L2 de 384 dimensions. Le contrôle IA n’importe ni PyTorch ni le backend métier. [Paramètres d’exploitation](../ai_lab/configs/phase_3a2_2/protocol-lock.json) · [Carte E5-small](https://huggingface.co/intfloat/multilingual-e5-small)

Les deux requêtes PostgreSQL partent d’une relation matérialisée préfiltrée par collection, édition, rôle, famille, canal, date, cycle de vie et révocation. Le lexical combine la recherche plein texte `simple` et les trigrammes, avec contrôle d’au moins un jeton numérique complet quand la requête en contient. Les textes courts ou les transcriptions variables peuvent affaiblir cette branche en arabe et Darija latine. Le dense utilise le cosinus exact pgvector, le seuil technique de similarité 0,65 et les préfixes `query: ` et `passage: `. Aucun candidat inéligible ou dépourvu de signal minimal n’est ajouté pour atteindre la limite de 20. [pgvector](https://github.com/pgvector/pgvector)

RRF s’exécute avec (k) 10, 30 ou 60 et départage au rang puis à l’identifiant. Les trois politiques reprennent l’ordre du protocole. Les enfants d’un même parent remontent avec le meilleur rang par branche. La déduplication est limitée à la même révision. Le dossier conserve au plus six fragments entiers et 1 400 tokens, avec passages sautés et perte de champions observables. Si E5 s’arrête, la branche lexicale sert le dossier marqué `e5_unavailable`. Une campagne de comparaison devra enregistrer ce repli comme un échec de la configuration dense ou hybride prévue.

## Autorisation et restauration

La route privée `POST /internal/v1/retrieval` vérifie un jeton Business Ed25519 distinct, à audience et finalité propres. Le jeton lie requête, rôle, collection, famille et canal au corps, puis consomme le nonce. Le client sans accès est refusé. Les contrôles de session web et l’émission de ce grant dans le parcours utilisateur appartiennent à l’intégration 3A.2.3. Le harnais 3A.2.2 teste le contrat signé avec des identités techniques de recette.

Le registre de refus est conservé séparément du volume PostgreSQL et monté en lecture seule dans le service IA. L’ajout séquentiel d’un refus est verrouillé et synchronisé sur disque. À chaque récupération, le contrôle lit le registre avant sélection, puis le reconsulte sous verrou partagé avant transmission. Un changement, une session révoquée, une expiration ou une divergence d’édition fait échouer l’appel sans extrait. Une bascule SQL ou la restauration de la seule base ne ramène pas un document révoqué tant que le registre courant reste disponible. Si le registre est absent, incohérent ou d’identité différente, la lecture est indisponible. Pour une restauration, vérifier l’identité et la dernière séquence du registre auprès du propriétaire avant de rouvrir. Une restauration conjointe d’un registre ancien et de la base ne fournit pas cette garantie. Le verrou couvre la dernière validation du dossier côté IA. L’intégration ultérieure revérifiera les droits au moment de l’affichage.
