# StockPilot AI · Phase 3A.2.2 · Point de validation

**GO technique sur fixtures isolées. Corpus expérimental en attente d’approbation humaine.** Les 74 documents sont proposés à la revue et n’ont pas été publiés dans la recette. La grille scientifique, le pipeline 3A.2.3 et les tests finaux H/G restent à exécuter aux étapes prévues. AUD‑11 reste ouvert.

## Référence et lot à relire

Le checkpoint publié sur `main` est `e4a6e65cc98d81c57a7a07d2d9cd7792b03b3f9e`. Les empreintes du protocole et du plan de corpus sont consignées dans le fichier de paramètres. Les graines, familles, affectations, tokenizer, bornes de recherche et formule lexicale de référence y ont été fixés avant la production des brouillons. Les critères scientifiques gelés restent inchangés. [Paramètres et empreintes](../ai_lab/configs/phase_3a2_2/protocol-lock.json)

Le lot de revue comprend 74 documents de fournitures fictives sur neuf sous-familles, avec des politiques, exceptions, notices, FAQ, tableaux et révisions concurrentes ou périmées. Répartition documentaire de 29 documents en français, 18 en arabe, 9 en Darija latine et 18 en langage mixte. Les textes proviennent de gabarits conçus avec assistance IA et rendus automatiquement. Les neuf composantes famille–lignée se répartissent en trois groupes par partition sans lignée commune. Aucun lot de questions n’a été constitué. Cette vérification structurelle précède la revue des quasi-doublons et règles par le propriétaire. [Éditions de revue](../ai_lab/datasets/synthetic/phase-3a22-draft/) · [Liste des groupes](../ai_lab/datasets/synthetic/phase-3a22-draft/review.json)

Le manifeste `fournitures-3a22 / draft-1` a été validé hors réseau et sans base. Son empreinte de contenu soumise à approbation est `2c82666f057af835df170ed9d2d0aab46c7ed6cb702920250f990ca3bcb857b0`. L’état reste `draft`. L’approbation devra porter sur l’empreinte exacte après corrections éventuelles. [Manifeste](../ai_lab/datasets/synthetic/phase-3a22-draft/manifest.json) · [Guide du propriétaire](PHASE_3A2_2_ANNOTATION_GUIDE.md)

## Qualification technique observée

| Contrôle | Résultat |
| --- | --- |
| Ingestion et édition | Brouillon refusé, publication idempotente, révision immuable et pointeur d’édition inchangé après échec en transaction. |
| Chunkings et citations | 17 fragments structurels, 19 par fenêtre, 57 entrées parent–enfant et 17 fragments contextuels sur la fixture longue multilingue. Offsets exacts, bornes de tokens, tableaux et liens parent–enfant contrôlés. |
| Recherche | PostgreSQL plein texte et trigrammes, cosinus exact sur E5-small local à 384 dimensions, trois valeurs de RRF et trois politiques de réservation exercées. Les champions ont été conservés dans les quatre scénarios hybrides techniques observés. |
| Contrôles documentaires | Sur 120 essais ciblés, 15 cas à cible éligible, 75 à cible exclue et 30 refus de profil. Les branches observées ont respecté les ACL et les révisions applicables. Un jeton d’audience erronée et un corps altéré sont également refusés. |
| Révocation et revérification | Révocation d’une source ou session entre classement et restitution. Retour à une édition antérieure avec maintien du retrait grâce au registre indépendant. |
| Isolation | Quatre connexions PostgreSQL croisées refusées, octets originaux inaccessibles au rôle d’exécution et absence d’écriture commerciale par les appels de qualification. |
| Arrêts réels | Après arrêt d’E5, retour HTTP `200` avec deux passages lexicaux et `e5_unavailable`. Après arrêt IA, la route métier des stocks répond toujours `200`. |
| Régressions | 68 tests du laboratoire, quatre tests unitaires de contrôle IA et trois tests des outils de protocole réussis. |

Les 120 essais couvrent le sous-périmètre documentaire technique de A, par combinaison de quatre profils, deux ACL, cinq états documentaires et trois modes. La matrice scientifique complète exige encore les politiques et cas approuvés, les sessions utilisateur du parcours et la restitution de bout en bout en 3A.2.3. Les nombres ci-dessus décrivent des essais techniques et ne mesurent ni le rappel ni l’exhaustivité sur le corpus proposé. [Observations brutes](phase_3a2_2_results/README.md)

Le relevé Docker ponctuel indique 52,8 Mio pour le contrôle IA, 553,5 Mio pour E5, 96,27 Mio pour PostgreSQL et 102,3 Mio pour le métier. Les plafonds correspondants sont 256 Mio, 1,5 Gio, 768 Mio et 384 Mio. Aucun port hôte n’est publié. Le projet est arrêté et son volume est conservé. [Relevé de ressources](phase_3a2_2_results/resources.json)

## Fichiers et validation attendue

| Périmètre | Apport |
| --- | --- |
| `services/ai/ai_service/retrieval/`, `services/ai/ai_service/migrations/0002_retrieval.sql` et configuration IA | Manifestes, parser, chunking, persistance et revérification, requêtes lexicales et vectorielles, fusion et dossier. |
| `ai_lab/phase_3a2_2/` et `ai_lab/configs/phase_3a2_2/` | Encodeur documentaire, recette, harnais, gabarits, annotation, comparaison bornée et mécanisme de scellement propriétaire. |
| `ai_lab/datasets/synthetic/phase-3a22-draft/` | Documents à approuver, manifeste et inventaire. |
| `docs/PHASE_3A2_2_*.md`, `docs/phase_3a2_2_results/`, `docs/PROJECT_ROADMAP.md` | Architecture, résultats, guide et conditions de reprise. |

Pour autoriser la campagne, valider les textes, révisions, exceptions, traductions, ACL et contradictions voulues. Confirmer ensuite les groupes d’évaluation, la provenance des questions et les annotations nécessaires au développement et à la validation. Consigner séparément l’approbation du corpus exact. Les tests finaux H/G sont **non constitués et non ouverts**. Le mécanisme de scellement et de reçu signé a été testé sur un artefact technique éphémère. Le futur candidat et ses comparateurs devront être gelés avant toute ouverture de ces lots par le propriétaire. [Guide d’annotation et de scellement](PHASE_3A2_2_ANNOTATION_GUIDE.md)
