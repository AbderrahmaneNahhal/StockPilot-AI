# StockPilot AI · Guide d’annotation et de validation

## Relecture des sources par le propriétaire

Ouvrir le [manifeste du lot proposé](../ai_lab/datasets/synthetic/phase-3a22-draft/manifest.json) et son [inventaire par groupe](../ai_lab/datasets/synthetic/phase-3a22-draft/review.json). Pour chaque famille, vérifier la nature fictive des références, les unités de conditionnement, le délai et son exception, la visibilité, le canal, le rattachement des traductions, les dates et les contradictions volontaires. Les brochures explicatives et FAQ ne font pas foi pour les délais. Confirmer la lignée indépendante de chaque famille ainsi que l’absence de quasi-doublons qui imposeraient de regrouper plusieurs familles. Consigner les corrections par identifiant `source@revision`.

Après correction, le propriétaire approuve l’empreinte exacte du manifeste hors champ `approval`. L’outil `annotation.py validate-corpus` valide les octets, révisions et ancres et restitue cette empreinte. Les champs d’approbation nomment le relecteur, la date et l’empreinte. Toute modification d’un document impose de mettre à jour ses empreintes et de soumettre la nouvelle version.

## Saisie après approbation

Utiliser `annotation.py schema` pour générer le schéma JSON du formulaire ou du fichier JSONL. Un enregistrement identifie le groupe et la famille, le registre, la question, l’origine de la rédaction, le rôle, le canal, l’issue attendue et le relecteur. En présence d’une ambiguïté, consigner le discriminant et les options visibles dans le dossier d’annotation. Pour chaque unité de preuve attendue, conserver un ou plusieurs intervalles équivalents avec `source`, `revision`, `section`, `start` et `end`. Associer les unités à leurs couples clause–exception. Pour les faits métier, enregistrer la valeur, l’unité, le produit, le dépôt, la conversion attendue et le snapshot. Signaler séparément les erreurs critiques.

Les questions H sont formulées humainement. Les questions assistées ou issues de gabarits gardent leur provenance même après relecture. La validation propriétaire des annotations est requise pour les fichiers de sélection. Une éventuelle seconde lecture à l’aveugle est comptée seulement si une autre personne a effectivement annoté le sous-ensemble. Avec une seule personne, une relecture différée est consignée comme contrôle intra-annotateur. [Protocole humain](PHASE_3A2_EVALUATION_PROTOCOL.md#guide-dannotation)

## Garde du test final

Le propriétaire prépare et conserve séparément les futurs lots H et G finaux. Le module `final_seal.py` permet de sceller chaque lot via AES‑256‑GCM avec une clé détenue hors workspace. Aucun lot final ni clé d’évaluation n’a été créé dans cette phase. Le chargeur de sélection ne lit que les fichiers développement et validation et refuse une partition test ou un lien symbolique. Le déchiffrement pour la qualification commune retrieval et pipeline exige le reçu signé par le propriétaire, la clé publique de confiance fournie séparément, l’empreinte des lots chiffrés et l’empreinte de la configuration exacte incluant le candidat et les comparateurs. Le propriétaire utilise ces éléments uniquement pour la qualification finale de 3A.2.3. [Outil de scellement réservé au propriétaire](../ai_lab/phase_3a2_2/final_seal.py)
