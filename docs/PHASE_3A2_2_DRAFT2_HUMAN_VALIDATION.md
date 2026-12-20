# Draft-2 final · Approbation du propriétaire

**Statut actuel · brouillon, sans activation.** L’approbation doit viser l’empreinte de contenu du manifeste publiée dans le [rapport de correction](PHASE_3A2_2_DRAFT2_AUTHORITY_CORRECTION.md). Une correction ultérieure change cette empreinte.

## Passages à valider

| Passage | Contrôle attendu |
| --- | --- |
| Les neuf délais en Darija latine | La formulation en jours calendaires garde le point de départ à la remise et le même nombre de jours que les autres registres. |
| Cahiers en Darija et en mixte | La preuve identifie la même ligne d’achat. Un film retiré reste distinct d’une page annotée, retirée ou déchirée. |
| Classeurs en Darija | Valider « capacité dyal classeur » et le duplicata de la même ligne. |
| Marqueurs en Darija | Valider l’intitulé du coffret acheté à la borne ou sur le site. Le canal d’origine reste déterminant. |
| Blocs-notes en Darija | L’ajout d’un nom ou d’une inscription sur demande exprime la personnalisation. Le film intact ne lève pas l’exception. |
| Stylos en mixte | Pour une vente à distance, l’accord préalable du canal est obligatoire avant le dépôt, comme dans les autres registres. |
| Autorité et divergences | Une FAQ, un catalogue et une notice restent informatifs. Les deux conflits voulus sur les cahiers et marqueurs restent des cas de clarification ou d’abstention. |

[Les 15 corrections mot à mot](phase_3a2_2_corpus_final/EDITORIAL_CHANGES.json) · [Manifeste final](../ai_lab/datasets/synthetic/phase-3a22-draft-2/manifest.json)

## Démarrer l’annotation H

1. Travailler dans les composantes développement ou validation déjà affectées. Écrire une question naturelle à partir d’un besoin plausible. Les paraphrases et traductions restent dans le même groupe.
2. Consigner la question, sa famille, son groupe, le registre, le canal et le rôle. Utiliser `human_authored` pour une question effectivement rédigée par une personne. Marquer `ai_assisted` pour une rédaction ou reformulation assistée, et `template_generated` pour un gabarit à oracle déterministe. Ces deux dernières provenances sont distinctes de H.
3. Indiquer le résultat attendu, résoluble, à clarifier ou à abstention. Si un fait métier est demandé, préciser la source de référence, la valeur et l’unité. Pour une politique, relever la source, la révision, l’ancre et les offsets canoniques de la clause et des exceptions nécessaires. Consigner le discriminant manquant, les éventuelles options visibles et les erreurs qui seraient critiques.
4. Ajouter le nom du relecteur et la date uniquement après relecture effective. Si une seule personne annote, signaler une éventuelle relecture différée comme telle. Une seconde annotation indépendante doit provenir d’une seconde personne.

Champs à remplir sur une fiche vide ou via le [schéma JSON d’annotation](PHASE_3A2_2_ANNOTATION_GUIDE.md). Identifiant du scénario, groupe, famille, langue, question, provenance, rôle, canal, issue attendue, références des preuves, lien clause–exception, discriminant et relecteur. Le registre final H/G reste séparé et aucune ouverture du test final n’est prévue à cette étape.
