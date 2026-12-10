# Fiche interne · E5 spécialisé StockPilot

## Identification

| Champ | Valeur |
| --- | --- |
| Usage évalué | Candidats de recherche texte pour fournitures scolaires et bureautiques |
| Modèle parent | `intfloat/multilingual-e5-small` · révision `614241f622f53c4eeff9890bdc4f31cfecc418b3` · MIT |
| Checkpoint sélectionné | `lora-easy-17/best.pt`, pas 90 par MRR de validation |
| SHA-256 du checkpoint | `a8eb35777b2ccb7d231b97ae14b173acbeff355626b3f22ce31c688cb267e549` |
| Données | `stockpilot-catalog-adaptation-v1` · 360 requêtes d’apprentissage synthétiques |
| Langues évaluées | Français, arabe, Darija latine, Darija arabe, mixte |
| Sortie | Vecteur FP32 normalisé, 384 dimensions, moyenne masquée des tokens |
| Adaptateur | LoRA Q/V des quatre dernières couches, rang 8, alpha 16, 49 152 paramètres entraînables |
| Taille | 202 483 octets pour l’adaptateur de lecture. Le modèle parent reste nécessaire. |
| Statut | Expérience interne de laboratoire, E5 pré-entraîné retenu en recette. |

Le modèle utilise les préfixes `query:` et `passage:`, avec troncature à 96 tokens. Chaque requête d’apprentissage est associée à un positif et deux négatifs explicites. Le modèle sélectionné à la validation utilise des négatifs de familles différentes. Les trois répétitions LoRA avec variantes proches et le dégel partiel servent de comparateurs. [Carte du parent](https://huggingface.co/intfloat/multilingual-e5-small) · [LoRA](https://arxiv.org/abs/2106.09685)

## Usage et supervision

Le laboratoire teste le classement dans un catalogue fictif. La correspondance finale reste soumise aux preuves disponibles, aux contradictions explicites et à une confirmation humaine. Pour reproduire un essai, régénérer les vecteurs du catalogue avec le même checkpoint. L’identifiant d’espace inclut l’empreinte du checkpoint et le prétraitement, y compris lorsque les dimensions correspondent à celles du parent.

Les textes sont générés avec des gabarits, des références fictives et des perturbations OCR simulées. La régression OCR est calculée sur la sortie historique d’un moteur appliqué à des documents synthétiques. Les nouveaux usages, les nouvelles familles et les quantités absentes restent des sources de variabilité. L’évaluation de la recherche image et la calibration du risque attendent leurs corpus et protocoles dédiés.

Le checkpoint, l’optimiseur et les poids parents restent dans les dossiers ignorés. Les validations, traces de loss et résultats détaillés sont consultables dans le dépôt. [Protocole et décision](PHASE_2C_REPORT.md) · [Résultats](phase_2c_results/comparaison.json) · [Manifeste](../ai_lab/datasets/synthetic/catalog-adaptation-v1/manifest.json)
