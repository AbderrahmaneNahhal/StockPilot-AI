# Recette manuelle combinée — Phases 1B et 1C

Ce guide décrit une **recette à effectuer par le propriétaire**. La Phase 1A a
été validée manuellement ; aucune validation manuelle utilisateur 1B/1C n’est
prétendue. Effectuer de préférence la recette sur une installation/base dédiée,
ou identifier clairement les fiches FICTIVES si l’opérateur choisit sa base locale.
Ne pas modifier ou archiver les fiches existantes du grossiste pour ces essais.
Conserver les identifiants des fiches créées ; aucun nettoyage destructif automatique.

## Préparation reproductible

```powershell
.\backend\.venv\Scripts\python.exe scripts/generate_stock_fixtures.py
docker compose ps
docker compose exec backend alembic current
```

Les huit fichiers sont dans `.cache/phase1c-fixtures/` (ignoré Git). Le générateur
n’accède jamais à la base. Il crée deux produits avec boîte de référence et
carton de 20 boîtes, un fournisseur et un client, tous nommés FICTIF.
Se connecter sur `http://localhost:5173` avec son compte ADMIN existant.
Préparer si nécessaire un STOCK_MANAGER et un SALES_AGENT fictifs via Utilisateurs,
avec mots de passe saisis dans l’interface, jamais dans ce guide ni dans Git.

| Étape | Action exacte | Résultat attendu |
| --- | --- | --- |
| 1 — Client | Import / Export : télécharger le modèle Clients, ou ouvrir `customers-fictif.xlsx`. Examiner les valeurs ; analyser, confirmer. Ouvrir Clients et modifier la ville. | Une fiche fictive, code stable, modification persistée. SALES_AGENT ne voit pas notes/plafond/ICE. |
| 2 — Fournisseur | Même parcours avec `suppliers-fictif.xlsx`. Examiner et modifier le pays ; archiver puis réactiver cette seule fiche fictive. | Historique et référence conservés, actif rétabli. |
| 3 — Catalogue Excel | Charger `products-fictif.xlsx`, autoriser explicitement la création de sa catégorie fictive. Vérifier l’aperçu avant confirmation. | Deux produits `DEMO-STOCK-001/002`, deux conditionnements chacun, aucun stock créé. |
| 4 — Fournisseur produit | Ouvrir `DEMO-STOCK-001`, ajouter le fournisseur fictif, référence `REF-FICTIF-001`, conditionnement Boîte, prix de référence facultatif en MAD/boîte. | Association persistée ; aucun prix global ni dette. Champ provisoire antérieur préservé. |
| 5 — Codes | Consulter codes internes boîte et carton, rechercher chacun par valeur exacte ; imprimer une étiquette de chaque type. | Le carton reste associé au facteur 20. Format A4/thermique Phase 1A disponible. |
| 6 — Erreurs import 1B | Sur une copie du fichier, dupliquer un SKU et provoquer une erreur de conditionnement ; analyser sans confirmer. | Erreurs visibles, aucune création métier. Historique privé. |
| 7 — Dépôt 1 | Emplacements → Créer : code `DEP-FICTIF-1`, nom `[FICTIF] Dépôt 1`, type Dépôt. | Ligne active créée, aucun stock inventé. |
| 8 — Dépôt 2 | Créer `DEP-FICTIF-2`, nom `[FICTIF] Dépôt 2`, type Dépôt. | Deux dépôts indépendants, zéro calculé initial. |
| 9 — Camion | Créer `CAM-FICTIF-1`, nom `[FICTIF] Camion 1`, type Véhicule ; affecter le SALES_AGENT fictif par recherche. | Le commercial verra ce camion uniquement ; le code et le type deviennent stables. |
| 10 — Stock initial | Import / Export → Stock initial compté → `stock-initial-fictif.xlsx`. Examiner les trois lignes puis confirmer. Réessayer la confirmation puis analyser à nouveau le même fichier. | Produit 001 : D1=1000 boîtes, D2=15 cartons×20=300 ; camion=0 ; global=1300. Produit 002 : D1=50. Répétitions refusées, pas de duplication. |
| 11 — Entrée | Stocks → Entrée/sortie/état : Entrée, destination D1, produit 001, Boîte, quantité 10, motif `FICTIF entrée comptée`. Ajouter, prévisualiser, confirmer. | D1=1010, global produit 001=1310. Aucun achat ni facture. |
| 12 — Dépôt vers dépôt | Transferts internes → source D1, destination D2, produit 001, 5 cartons, motif fictif, ajouter puis prévisualiser/confirmer. | D1=910, D2=400, global=1310. Bon de transfert avec source/destination, 5 cartons et deltas de 100 boîtes. |
| 13 — Chargement | Stock camion → Charger/décharger : D1 vers camion, produit 001, 10 cartons. Confirmer. | D1=710, D2=400, camion=200, global=1310. Aucune vente. |
| 14 — Réservation | Réservations → créer sur camion, produit 001, 150 boîtes, référence `CMD-FICTIF-001`, motif fictif. | Camion physique=200, commercialisable=200, réservé=150, disponible=50. |
| 15 — Protection | Tenter une sortie ou transfert de 51 boîtes du camion. Puis une ligne multiple de 30 et 30 boîtes. | Refus pour insuffisance ; aucune ligne appliquée, solde intact. Deux scans du même code ne doivent pas incrémenter automatiquement une quantité. |
| 16 — Invendus | Camion vers D1, produit 001, 20 boîtes commercialisables, motif `FICTIF invendus`. | Camion physique=180, réservé=150, disponible=30 ; D1=730 ; global=1310. Aucun remboursement. |
| 17 — Dommage et retour | Mouvement Produit endommagé, source camion, 5 boîtes, état commercialisable. Puis transfert camion→D1 de 5 boîtes avec état Endommagé. | Avant retour : camion physique180, commercialisable175, endommagé5, réservé150, disponible25. Après : camion physique175, D1 physique735 dont commercialisable730 et endommagé5. |
| 18 — Inventaire avec écart | Inventaires : D1, sélectionner produit 001 par SKU/code, motif fictif. Créer puis ouvrir. Compter commercialisable728, endommagé5, quarantaine0 avec justification. Soumettre puis valider ADMIN. | Théorique730/5/0, écart−2/0/0 ; avant validation aucun ajustement. Après D1 physique733, global produit001=1308. Deuxième validation refusée. |
| 19 — Sans écart | Inventaire D1, produit002 : ouvrir, compter 50/0/0, justifier et valider. | Validé, aucune écriture de quantité supplémentaire pour un écart nul. |
| 20 — Concurrence inventaire | Ouvrir un inventaire produit001 sur D2 ; compter400/0/0, puis entrée fictive de1 boîte sur D2 ; soumettre/valider l’ancien inventaire. | Validation refusée : stock modifié. Annuler et préparer un nouveau comptage de401, sans écraser l’entrée. |
| 21 — Libération | Libérer 50 unités de référence de la réservation du camion, avec motif. Puis libérer le reliquat en laissant le champ vide. Option : réservation à échéance courte, constater son expiration après l’heure passée. | Réservé150→100→0, physique175 inchangé. Expiration explicite, avant échéance refusée. |
| 22 — Seuils | Stocks camion produit001 : configurer minimum200, cible300. Filtrer « Sous le minimum ». | Disponible175, alerte faible. Les états endommagés/quarantaine ne gonflent pas le disponible. |
| 23 — Historique et exports | Ouvrir les détails d’entrée, transfert, dommage, ajustement ; exporter stock local/global, mouvements et inventaires en CSV puis Excel. | Filtres respectés, facteurs et versions figés, aucune formule exécutée. Bon de transfert imprimable A4/PDF, document logistique. |
| 24 — Archivage | Tenter d’archiver D1 ou le camion encore occupé. | Refus explicite, aucune donnée supprimée. |
| 25 — Droits | STOCK_MANAGER : entrées/transferts/comptages permis, administration emplacements/validation inventaire/destruction/contrepassation refusées. SALES_AGENT : seul camion affecté, lecture seule. CUSTOMER : aucun stock interne. | Contrôles visibles et API 403. Ne pas se limiter au masquage de boutons : vérifier les réponses réseau. |
| 26 — Déconnexion | Déconnecter, puis réessayer un appel authentifié capturé avant déconnexion dans un environnement de test. Ne partager aucun Bearer/cookie. | Ancien jeton refusé HTTP401 ; nouvelle connexion nécessaire. |
| 27 — Persistance | Recharger l’interface et redémarrer les services avec `docker compose restart` si souhaité, sans option de suppression. | Produits, partenaires, mouvements et quantités conservés. |

## Vérifications PostgreSQL en lecture seule

```powershell
docker compose exec backend python -m app.cli reconcile-stock
docker compose exec backend alembic current
```

Attendu : zéro écart et migration `c3dd31a7f104`. Les requêtes suivantes peuvent
être exécutées dans un client PostgreSQL autorisé, sans exporter ses identifiants :

```sql
SELECT p.sku, l.code, b.saleable, b.damaged, b.quarantine, b.reserved,
       b.saleable - b.reserved AS available,
       b.saleable + b.damaged + b.quarantine AS physical
FROM stock_balances b JOIN products p ON p.id=b.product_id
JOIN stock_locations l ON l.id=b.location_id
WHERE p.sku LIKE 'DEMO-STOCK-%' ORDER BY p.sku,l.code;
SELECT type, count(*) FROM stock_operations GROUP BY type ORDER BY type;
```

La requête agrégée compte les opérations de toute la base ; elle ne constitue
pas une permission d’accès aux données d’un tiers. Ne pas consulter la table des mots de passe.

## Validation terrain restant à signer

À consigner séparément : date, testeur, navigateur, anomalies, matériel, résultat.
Les impressions A4 et thermiques doivent être réalisées sur les imprimantes
réelles à taille100 %, en-têtes/pieds de page désactivés, puis lues avec la douchette
réelle. Vérifier marges, contraste, zones de silence Code128 et sélection du carton.
Cette validation physique n’a pas été effectuée par les tests logiciels.
