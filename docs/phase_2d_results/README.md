# Résultats du pilote Phase 2D

- Corpus, configuration et gel · [Manifeste](manifest.json) · [Configuration](protocol.json) · [Sceau](seal.json) · [Seuils, coefficients et politique](policy.json)
- Baselines et comparaisons · [Métriques par mode](baseline.json) · [Comparaison CSV](comparaison.csv) · [Comparaison JSON](comparaison.json)
- Courbes · [Risque-couverture](risque-couverture.png) · [Points CSV](risque-couverture.csv) · [Fiabilité](fiabilite.png) · [Intervalles de score CSV](fiabilite.csv)
- Strates et incertitude · [CSV](strates.csv) · [JSON](strates.json) · [Intervalles bootstrap](intervalles.json)
- Test détaillé · [Texte brut et décisions](test-final.jsonl) · [Mode présegmenté](test-presegmente.jsonl) · [Analyse des erreurs](analyse-erreurs.json)
- [Exécution et contrôle d’isolation](execution.json) · [Rapport et reproduction](../PHASE_2D_REPORT.md)

La valeur `null` signale un taux indéfini pour un dénominateur nul. Les JSONL conservent le texte fictif et les propositions forcées qui servent à l’évaluation. La politique gelée est `logistic_gated`. Les décisions des autres méthodes servent à la comparaison.
