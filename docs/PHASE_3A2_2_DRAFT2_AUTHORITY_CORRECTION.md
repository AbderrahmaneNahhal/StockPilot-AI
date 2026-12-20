# StockPilot AI · Correction d’autorité et finalisation de Draft-2

**Prêt pour approbation humaine.** Le véritable chargeur valide les 83 documents de `draft-2-final` avec le schéma v2. Le manifeste reste en état `draft`. Les essais PostgreSQL et HTTP utilisent une collection technique distincte. Draft-2 n’a été monté que dans le conteneur de validation sans réseau ni base.

| Empreinte SHA‑256 | Valeur |
| --- | --- |
| Fichier du manifeste final | `c2e78e1627165a51c2231a7b0108b47930cf469f12c1de5209dd75625405eea3` |
| Contenu à approuver, hors champ d’approbation | `153e1adf579d9c8abf463e0c390e3a5070617441be25fd47401abc6fa75ead78` |
| Contenu de Draft-1 tel que validé auparavant | `2c82666f057af835df170ed9d2d0aab46c7ed6cb702920250f990ca3bcb857b0` |

[Manifeste final](../ai_lab/datasets/synthetic/phase-3a22-draft-2/manifest.json) · [Validation humaine et guide H](PHASE_3A2_2_DRAFT2_HUMAN_VALIDATION.md)

## Contrat de manifeste et compatibilité

Le schéma v2 détermine la nature d’un groupe par l’attribut `kind`. Un groupe de politiques ou d’exceptions exige exactement une version faisant autorité. Un groupe de FAQ, catalogues ou notices ne porte aucune autorité normative. Un groupe mixte est refusé dans les deux schémas. Dans le schéma v2, toutes les traductions d’un même groupe doivent aussi partager le type exact et le même éventuel renvoi. Langue unique, autorité éditoriale, droits d’accès, canal, dates, cycle de vie, révision, empreintes et approbation restent contrôlés.

Le schéma v1 reste le défaut des manifestes existants. Il conserve la règle historique d’une référence éditoriale par groupe et sa sérialisation, à laquelle aucun champ vide n’a été ajouté. Draft-1 reste valide et garde son empreinte. Le schéma v2 ajoute le renvoi facultatif `policy_ref` vers les identifiants exacts d’une politique de référence de la même famille et lignée. Les 36 sources informatives de Draft-2 déclarent ce renvoi vers leur politique r2. Le validateur contrôle son existence et son type indépendamment de la visibilité au moment d’une demande. Aucune migration de données SQL n’est requise. [Validateur de manifeste](../services/ai/ai_service/retrieval/corpus.py)

## Autorité rendue par le retrieval

La restitution distingue référence de politique, référence d’exception, traduction et source informative via `evidence_role`. Le champ `authoritative` de la réponse indique désormais **l’autorité normative**, y compris lorsque le corpus v1 portait une autorité purement éditoriale. Les anciens manifestes restent interprétés tels quels par le chargeur. Les futurs consommateurs de la réponse doivent utiliser cette sémantique et le statut ci-dessous.

Un renvoi normatif n’est transmis que si la référence exacte passe elle-même la dernière vérification SQL de la collection, de l’édition, des droits, du canal, des dates et des révocations. Une traduction reçoit le renvoi unique de son groupe s’il reste autorisé. Une FAQ seule ne fournit aucune preuve normative et n’émet aucune décision. Un renvoi visible peut servir à retrouver une référence mais ne fait pas entrer son texte dans le dossier.

`normative_status` donne `unavailable` si le dossier ne contient aucune politique de référence exploitable, `requires_clarification` s’il reste plusieurs politiques de référence applicables dans le périmètre documentaire, ou `policy_candidate` si le dossier contient la seule politique candidate. Le dernier état n’atteste pas à lui seul qu’une exception a été correctement appliquée. La Phase 3A.2.3 devra convertir les états sans preuve suffisante en abstention ou clarification, vérifier les clauses et exceptions effectivement transmises et refaire le contrôle de session utilisateur avant affichage. Les deux conflits voulus de Draft-2 sont conservés. [Contrôle d’autorité](../services/ai/ai_service/retrieval/authority.py)

## Édition et texte canonique

La correction ciblée touche **11 documents et 15 passages**. Elle reformule les neuf délais en Darija, clarifie le justificatif des cahiers en Darija et en mixte, corrige capacité, personnalisation et titre du coffret, puis explicite l’accord préalable pour la vente à distance dans la politique mixte des stylos. Les variantes française, arabe et Darija des stylos exprimaient déjà cette obligation. Les 72 autres documents sont identiques octet par octet. Les 83 documents, neuf familles, délais, liens clause–exception, cycles de vie, contradictions voulues et partitions sont conservés.

Le parseur canonique actuel décode l’UTF‑8 puis convertit CRLF et CR en LF. Il conserve les points de code Unicode, y compris les diacritiques et combinaisons. Les fichiers éditoriaux sont écrits en NFC et LF. Le contrôle NFC des fichiers donne donc les mêmes empreintes que le canonique du parseur, sans ajouter une normalisation au parseur. Les offsets sont recalculés pour les seuls passages édités à partir des textes révisés. Les offsets et empreintes historiques ne changent pas. [Corrections exactes et motifs](phase_3a2_2_corpus_final/EDITORIAL_CHANGES.json) · [Diff des documents](phase_3a2_2_corpus_final/documents.diff)

## Qualification

La recette Docker isolée a exécuté les tests de manifeste, de révisions et de recherche avec les modèles locaux existants. Les tests ciblés couvrent les cardinalités d’autorité, les trois types informatifs, les catégories mixtes, l’ACL divergente, les langues dupliquées, les renvois erronés et les offsets. L’essai HTTP vérifie les révisions échues et révoquées, les références invisibles ou périmées, la FAQ contradictoire, la traduction, la compatibilité de la FAQ v1 et les politiques concurrentes. Les essais de publication refusent explicitement le brouillon expérimental et un document modifié après approbation.

Les **14 tests ciblés**, les **4 tests du contrôle IA**, les **68 tests du laboratoire** et les **120 contrôles documentaires de régression** ont réussi. La recette est arrêtée et son volume PostgreSQL est conservé.

[Résultats et contrôles de conservation](phase_3a2_2_corpus_final/validation.json)

Les 164 empreintes historiques et les artefacts gelés de la Phase 2D sont préservés. Aucun jeu H ou G, test final ou résultat de campagne n’a été créé. Le protocole scientifique est inchangé. AUD‑11 reste ouvert.
