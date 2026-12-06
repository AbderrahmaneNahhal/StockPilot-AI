# Roadmap StockPilot AI

**5 décembre 2026.** Cette roadmap reflète l’audit 2.0. Les numéros historiques
0–10 sont conservés et la phase visuelle est découpée en 2A et 2B. Les jalons
suivent des critères de passage et la disponibilité des données. Les
estimations sont des ordres de grandeur pour une personne, hors attente
d’accès aux données, recette grossiste et calendrier de soutenance.

## Socle et points de départ

| Phase | Statut et preuve | Critère de clôture restant |
| --- | --- | --- |
| 0 · Fondations | Livrée. FastAPI, React, proxy, PostgreSQL, Compose et migrations. | Exercice de restauration coordonnée DB/médias avant exploitation terrain. |
| 1A · Identité/catalogue | Livrée, recette humaine rapportée. SKU, unités, codes, images et étiquettes. | Essai réel de l’imprimante et de la douchette avec références représentatives. |
| 1B · Partenaires/échanges | Livrée. Import/export, clients, fournisseurs et relations catalogue. | Valider pratiques d’import Excel, délégations et portefeuilles avec le grossiste. |
| 1C · Stocks | Livrée. Registre, inventaires, transferts, réservations et camion. | Recette terrain, décision sur archivage de produits ayant un solde et exploitation de l’historique. |
| Recette 1B/1C | 27 scénarios Chromium, 136 backend, 55 frontend lors de la dernière recette. | Maintenir la référence de test et ajouter des droits par objet selon nouveaux parcours. |
| 2.0 · Architecture | Audit, architecture, ADR, protocole et roadmap remis. | Valider le corpus autorisé et l’enveloppe de calcul du pilote. |

Référence de preuve [rapport E2E](PHASE_1B_1C_E2E_REPORT.md) et
[audit](PHASE_2_0_ARCHITECTURE_AUDIT.md).

## Module d’IA générative

| Jalon | Priorité, dépendances et données | Sortie mesurable | Repli | Effort indicatif |
| --- | --- | --- | --- | --- |
| 2A.1 · Corpus et règles | Prioritaire. Autoriser 40–60 pièces FR/AR stratifiées. Annoter champs, lignes, unités, preuves et gabarits. Confirmer qui peut déposer et valider. | Manifeste et splits signés, champs critiques et attentes opérateur définis, baseline manuelle. | Documents entièrement fictifs pour interfaces et tests. Restreindre la généralisation annoncée. | 3–7 jours + collecte |
| 2A.2 · Lecture PDF/image | Prioritaire. Dépôt privé, historique, lecture native, OCR CPU et tâches durables. Limites uploads et artefacts dimensionnées. | Récupération sans effet doublé, métriques E1 par strate, charge métier acceptée, dossier consultable par utilisateur autorisé. | Réduire concurrence ou limiter à PDF natifs et scans lisibles avec saisie manuelle. | 1–2 semaines |
| 2A.3 · Revue de pièce | Prioritaire. Validation des champs et lignes, références/catalogue, preuves et contrôle fournis. | Parcours E2E fichier réel autorisé ou fictif → revue → brouillon approuvé. Zéro commande stock et ACL testées, exactitude critique et corrections mesurées. | Saisie structurée et lien vers la page source pour toute ambiguïté. | 1–2 semaines |
| 2A option · Layout avancé/VLM | Sur preuves E1. Tables difficiles, arabe ou photos bruitées, préférence aux régions difficiles. | Gain mesuré sur erreurs critiques et temps de correction dans le budget CPU/GPU/coût. | OCR structuré et revue humaine. | 3–7 jours de comparaison |
| 2B · Recherche multimodale | Priorité académique après 2A stable. Collecter photos, variantes et requêtes, coder la baseline exacte et lexicale puis E2/E3. | Top-K explicable avec conditionnement, abstention sur inconnus, Recall@K et faux rapprochements publiés. | Code interne, référence fournisseur et lexique. Réserver ANN et second service aux mesures favorables. | 1–2 semaines + collecte |
| 3 · RAG sourcé | Priorité académique. Procédures, doc et preuves autorisées, ACL et citations validées. Peut progresser sur documentation pendant collecte photo. | Comparaison extractif/local et distant autorisé au besoin. Cibles E4, aucun accès croisé et valeurs stock issues des services. | Extraits et lectures structurées dans l’interface. | 1–2 semaines |
| 4 · Assistant à outils | Limité à un cas utile, par exemple expliquer une rupture avec procédure et stocks. Dépend des lectures typées, de 3 et du test E5. | outils bornés, refus d’accès, reprise sans doublon. LangGraph ou MCP restent conditionnels à un usage démontré. | Workflow déterministe ou bouton de lecture métier. | 3–7 jours |
| 5 · Démonstration et évaluation | Préparer la soutenance du module génératif avec étapes 2A, 2B et 3 au niveau validé. | Scripts de mesure, récit action–preuve–correction humaine, métriques et limites, démo reproductible sans exposition de données réelles. | Mode hors ligne sur corpus fictif avec extraits, recherche et revue humaine. | 3–5 jours |

## Master 2 et évolution métier

| Jalon | Priorité, dépendances et données | Sortie mesurable | Repli |
| --- | --- | --- | --- |
| M2.1 · Données et simulateur | En parallèle de 2A pour la conception. Inventorier papier, définir événements demandés/servis, unités, ruptures, coût et capacité. | Générateur versionné, scénarios de référence, baselines et détection des plans infaisables. | Réduire à une simulation transparente si le papier est indisponible. |
| M2.2 · Chargement sous incertitude | Contribution principale après M2.1. Comparer point, scénarios et terme de risque sous contraintes communes. | Protocole gelé, comparaison appariée, temps solveur et faisabilité, effets et incertitudes publiés. | Glouton auditable ou solveur ponctuel si la variante robuste échoue aux critères. |
| 6 · Commerce avancé | Prioriser achats/réceptions et capture des commandes/ventes pour la collecte réelle. Prix par client/quantité, documents, paiements, créances et retours par sous-jalons. | Transactions sûres et idempotentes, unités et prix figés dans l’historique, paiements et retours réconciliés, audit et non-régression. | Digitalisation contrôlée minimale et exports datés, sans déployer les actes financiers incomplets. |
| 7 · Distribution mobile | Après services commerce et gouvernance du stock camion. Flutter, sync et conflits, tournée et clôture. | Tests hors connexion, reconnexion, doublons et révocation. Préparation/vente/retours alignés sur droits et contraintes réels. | Web responsive en ligne pour workflows déjà disponibles. |
| 8 · Catalogue client B2B | Après commandes et prix autorisés, rattachement compte–client et tests croisés. | Prix/commandes et documents strictement isolés, parcours panier, suivi et accès révoqué vérifiés. | Vue catalogue sans prix négociés, si elle est autorisée, ou profil actuel. |
| 9 · Décisionnel et évaluation réelle | Données temporelles suffisantes de 6/7, relevés de ruptures, ventes et saison. Connecter M2.2 et tester en conseil. | Validation glissante contre baselines puis observation prospective. Anomalies, réapprovisionnement et recommandations traçables. | Indicateurs déterministes et règles de seuil, résultats scientifiques synthétiques clairement identifiés. |
| 10 · Terrain | Candidats validés, contrat d’hébergement, droits, sécurité et démarche utilisateur. | Restauration répétée, sauvegarde, observabilité, validation matérielle et humaine, procédure de support et de bascule. | Déploiement local et pilote restreint sur données autorisées. |

```mermaid
flowchart LR
    S["Socle 0 → 1C et recette"] --> A["2.0 · audit"]
    A --> D["2A · pièces et revue"]
    A --> C["M2.1 · collecte et simulateur"]
    D --> V["2B · recherche multimodale"]
    D --> R["3 · RAG et citations"]
    R --> G["4 · assistant à outils"]
    D --> E["5 · soutenance générative"]
    V --> E
    G -.-> E
    C --> M["M2.2 · chargement sous incertitude"]
    S --> B["6 · commerce et collecte numérique"]
    B --> F["7 · Flutter et distribution"]
    B --> W["8 · B2B"]
    B --> L["9 · évaluation décisionnelle réelle"]
    M --> L
    F -.-> L
    L --> T["10 · pilote terrain"]
```

### Décisions de passage

- Si l’accès au papier est retardé, avancer sur interfaces, droits et
  simulations. Les mesures terrain attendent les pièces et séries autorisées.
- Si l’OCR CPU marque un gain, livrer la revue avant le VLM. Si le GPU local
  ou distant est inadapté, garder le service CPU et réserver le VLM à la comparaison.
- En cas de latence vectorielle conforme, garder la recherche exacte. À la
  première contrainte réelle d’ANN ou de multi-hôte, rouvrir l’ADR concerné.
- Si la démonstration doit être raccourcie, garder le parcours de pièce
  sourcée, la recherche à candidats et le RAG sur documentation. Les agents
  multiples, MCP et le commerce avancé restent optionnels pour cette démo.
- Pour le Master 2, figer rapidement l’hypothèse, les baselines, la définition
  du coût et les groupes de test. Éviter de retarder l’expérience en attendant
  une application de vente complète. Comparer simulation et réel en deux chapitres.

**Prochaine étape concrète.** Constituer un lot autorisé de pièces FR/AR
stratifiées et une grille d’annotation des champs critiques. Puis, dans
une Phase 2A autorisée, chronométrer la saisie de référence et comparer
extraction native et OCR CPU sur le même lot. En parallèle, cadrer la
collecte temporelle et les contraintes du camion avec le grossiste.
[Critères de l’expérience E1](AI_EXPERIMENTATION_PLAN.md#3-expériences-ia-générative)
