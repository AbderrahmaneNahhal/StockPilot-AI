# Fiche modèle · Phase 2D

| Champ | Valeur |
| --- | --- |
| Usage | Expérience de prédiction sélective pour commandes synthétiques de papeterie en texte copié |
| Population évaluée | Français, arabe, Darija latine et langage mixte, catalogue fictif de 64 SKU |
| Encodeur | `intfloat/multilingual-e5-small`, révision `614241f622f53c4eeff9890bdc4f31cfecc418b3`, E5 CPU pré-entraîné |
| Représentation | Vecteurs normalisés de dimension 384, préfixes E5, espace `text-rgb-v1-fp32`, troncature à 192 tokens |
| Rapprochement | PostgreSQL, pg_trgm, pgvector et fusion RRF existants, PostgreSQL 17.12 |
| Estimation de confiance | Régression logistique régularisée L2 sur douze signaux agrégés au niveau commande |
| Paramètres | Ajustement sur 112 commandes de développement, 54 positives et 58 négatives. Seuil 0,67 arrêté sur 144 commandes de calibration |
| Décision | ACCEPT pour une proposition à valider par l’opérateur, CLARIFY pour un champ à préciser, ABSTAIN pour une contradiction ou des preuves insuffisantes |
| Résultat pilote | Couverture 39/176, soit 22,2 %. Risque critique 3/39, soit 7,7 %. Brier 0,1410 et ECE 0,0974 |
| Statut | Politique de comparaison au laboratoire. Critères de recette non atteints |

La probabilité estimée porte sur l’exactitude de la proposition complète pour une commande. Les embeddings et le classement fournissent des signaux de preuve. Un score élevé ne lève aucun veto. Chaque résultat conserve le texte, les champs observés, les candidats et les offsets disponibles. Une commande acceptée reste un brouillon pour validation humaine. Le rôle PostgreSQL d’inférence dispose uniquement des droits de lecture nécessaires. Le prototype n’expose aucune route de validation ni d’écriture.

Les variantes de produit proches, les abréviations trop génériques et les suffixes logistiques ajoutés à la désignation peuvent déplacer la proposition vers un SKU voisin. Les quantités placées après la désignation sont un point faible de l’extracteur. Le corpus couvre des messages fictifs à gabarits et les politiques partagent un catalogue connu. Les estimations dépendent de cette distribution et de cette version de l’extracteur. Le texte OCR et les documents sont hors mesure.

La logistique constitue une référence expérimentale pour une nouvelle étude. La validation confirmatoire dépendra d’un test représentatif autorisé, d’annotations indépendantes et du protocole statistique AUD-10. [Rapport](PHASE_2D_REPORT.md) · [Politique et coefficients gelés](phase_2d_results/policy.json) · [Protocole](PHASE_2D_EXPERIMENT_PROTOCOL.md)
