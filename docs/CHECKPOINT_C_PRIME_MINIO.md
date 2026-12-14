# Checkpoint C′ · Clôture du résidu MinIO

**14 décembre 2026.** Le contrôle du checkpoint a retrouvé dans le fichier privé `.env` une valeur de `MINIO_ROOT_PASSWORD` identique à celle documentée dans cinq anciens commits. Le scanner du contenu versionnable courant et la recherche dans l’historique répondent à deux questions distinctes. [Rapport de rotation](SECRET_ROTATION_REPORT.md) · [Checklist et références des cinq commits](PHASE_2C1_GIT_CHECKLIST.md)

## Correction ciblée

- Les configurations Compose actuelles, les scripts actifs, le code applicatif et les paramètres locaux associés ne référencent plus MinIO. Le Compose principal ne déclare aucun service MinIO. Aucune autre variable privée active ni variable du processus de contrôle ne reprend l’ancienne valeur.
- Les seules lignes retirées du fichier privé correspondent à `MINIO_API_PORT`, `MINIO_CONSOLE_PORT`, `MINIO_ROOT_USER` et `MINIO_ROOT_PASSWORD`. Les 15 autres variables, dont la configuration PostgreSQL, les lignes conservées, la clé JWT et les ACL du fichier concordent avant et après. Le fichier privé demeure exclu de Git.

## Statut des identifiants

| Catégorie | Conclusion |
| --- | --- |
| Exposition historique | Les anciennes valeurs MinIO et PostgreSQL restent consultables dans les cinq commits recensés. Le contrôle ciblé confirme leur absence des fichiers versionnables actuels et du `.env` nettoyé. L’exposition Git historique demeure. |
| Valeur résiduelle MinIO | La valeur retirée figurait dans la configuration privée locale et n’était requise par aucun service StockPilot configuré. Le rapport de rotation atteste l’absence de service MinIO StockPilot et l’absence de réutilisation détectée dans la configuration du conteneur MinIO arrêté d’un autre projet. |
| Secret actif | Le PostgreSQL principal utilise l’identité renouvelée lors de la rotation antérieure. Le refus de l’ancien mot de passe a été vérifié alors. Aucune identité MinIO active ou réutilisation n’a été identifiée dans le périmètre contrôlé. Docker Desktop et sa distribution WSL étaient arrêtés lors de ce contrôle. Le dernier inventaire des conteneurs provient donc de la clôture antérieure et aucun test de connexion MinIO n’a été effectué. |

## Archives et redémarrage

Les empreintes des fichiers chiffrés de la sauvegarde de rotation et de l’archive Alpine concordent avec leurs manifestes. Les archives et clés DPAPI sont conservées hors de Git. Les trois conteneurs Alpine ont été retirés lors de l’intervention précédente, avec une politique de redémarrage `no` avant retrait. Leurs volumes et réseaux sont conservés et le Compose actuel n’inclut pas le profil Alpine retiré. Un redémarrage par Docker de ces anciens conteneurs supprimés est impossible. La reconstitution explicite à partir des archives reste une opération distincte. Elle doit se faire sur une cible isolée, renouveler les identifiants hérités et vérifier le refus des anciennes valeurs avant toute exposition réseau. [Procédure de restauration isolée](SECRET_ROTATION_REPORT.md#restauration-future-dalpine)

Ce document est le seul ajout au lot candidat du checkpoint C′. La proposition RAG destinée à Claude reste hors index. AUD‑11 reste ouvert.
