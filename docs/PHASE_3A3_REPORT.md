# StockPilot AI · Phase 3A.3 — Assistant conversationnel multilingue

**GO fonctionnel de la recette isolée, NO-GO pour la qualification d'un LLM autonome et toute activation générative principale.** La génération contrôlée a été exercée avec Qwen2.5. Le mode extractif reste le défaut de la recette. AUD‑11 demeure ouvert. La campagne scientifique complète et le test final restent réservés à Master 2.

## Architecture et fonctionnalités

```mermaid
flowchart LR
    U["React · assistant de recette"] --> B["Business · session, permissions, clarification"]
    B -->|"Question signée"| A["AI Service · routage multilingue"]
    A --> L["llama.cpp · réseau d'inférence privé"]
    A --> T["RAG extractif 3A.2.3"]
    T -->|"Grant et preuve par appel"| B
    B --> M[("PostgreSQL métier")]
    T --> R[("PostgreSQL IA · pgvector et pg_trgm")]
    T --> E["E5 privé"]
    T --> B
    B -->|"Dossier vérifié et signé"| A
    A --> L
    A -->|"Plan structuré ou motif de repli"| B
    B -->|"Revérification session, objets et citations"| U
```

- `POST /api/v1/ai/conversation/answers` reçoit la question libre. Le routeur local couvre les quatre registres avec des règles explicites pour les références, noms de familles, sujets, emplacements et quantités. Une classification JSON proposée par le LLM est contrôlée par le serveur. En cas de divergence, le routage déterministe prévaut. La résolution et les choix de produits, dépôts et conditionnements restent sous autorité métier. Le lexique est consacré aux fournitures présentes dans les fixtures et à quelques synonymes.
- Le pipeline extractif qualifié est réutilisé avec les mêmes grants, preuves par appel, snapshots, ACL, clarification à usage unique et citations canoniques. Une demande de trois cartons de 20 pièces est calculée côté serveur par arithmétique décimale à partir du facteur autorisé. Les stocks n'ont aucune origine documentaire.
- La génération est **contrainte**. Le modèle compose un plan de présentation dans la langue détectée, choisit l'ouverture, la disposition et l'ordre des blocs de preuves. Le serveur vérifie l'ensemble des références et restitue les chiffres exacts et les extraits normatifs. Les formulations d'accompagnement sont localisées par gabarits bornés. Une paraphrase documentaire libre et sa qualité linguistique restent à qualifier. Une sortie incomplète, inconnue ou un délai de génération provoquent le repli extractif.
- Les requêtes vers l'IA sont signées et séparées par profils de délégation. Les instructions dans les sources sont traitées comme données. Les FAQ informatives et politiques inapplicables restent exclues de la restitution normative. Des politiques concurrentes déclenchent une demande de confirmation métier sans affirmation de retour. Les sources, objets et droits sont revérifiés après l'inférence. La révocation de la session est contrôlée même pour les recherches sans citation. Le Business Service libère sa transaction avant les appels réseau.
- L'interface React réutilise l'authentification, la navigation et le client API existants. Elle affiche réponse, mode utilisé, preuves métier, citations, choix de clarification, partiels et repli. Son activation de build exige `VITE_RAG_RECIPE=true`. La passerelle et le service IA ont leurs propres flags désactivés par défaut. Aucun changement de la configuration Compose principale.

## Choix du runtime et matériel

L'environnement réel identifie un Intel Core i7‑8850H à 2,60 GHz, 12 processeurs logiques, et une NVIDIA Quadro P2000 de 4 096 Mio, capacité de calcul 6.1, pilote 573.71. Le passage GPU dans Docker et l'inférence CUDA des deux modèles ont réussi. Le chargement CUDA initial a dépassé 100 secondes, ce qui a nécessité un temps d'attente de démarrage adapté et un cache JIT local. Le profil CPU a aussi exécuté les deux modèles.

| Runtime considéré | Compatibilité et coût d'intégration |
| --- | --- |
| llama.cpp | GGUF direct, API HTTP privée avec contrainte JSON, contrôle du contexte, parallélisme, threads et déport GPU. Images CPU/CUDA verrouillées et réellement utilisées. Adaptateur léger en bibliothèque standard Python. |
| Ollama | Gestion simplifiée des modèles et serveur local. Sa documentation indique la compatibilité Pascal sous pilote approprié, ce qui correspond au pilote détecté. Une seconde installation et une seconde gestion des poids ajouteraient du coût sans fonctionnalité nécessaire à cette recette. |

Le runtime retenu est llama.cpp (image CPU version `1.2.0-dev`, build `13499`, commit `79513e8fb`; image CUDA épinglée). Le profil borne à 3 CPU, 3 Gio de mémoire conteneur, 2 048 tokens de contexte, un seul slot et 96 tokens de sortie structurée. L'instance LLM est raccordée exclusivement au réseau interne `llm_inference` avec montage en lecture seule des modèles. Aucun accès PostgreSQL ni identifiant métier n'est fourni au runtime. Les couches GPU sont déportées dans la variante CUDA et désactivées dans le profil CPU. La VRAM est bornée indirectement par le modèle, le contexte et le parallélisme, et mesurée extérieurement. [Documentation serveur llama.cpp](https://github.com/ggml-org/llama.cpp/blob/master/tools/server/README.md) · [Documentation GPU Ollama](https://docs.ollama.com/gpu)

## Comparaison des modèles

| Modèle | Quantification, poids | Licence déclarée |
| --- | --- | --- |
| Qwen2.5-1.5B-Instruct | Q4_K_M, 1 117 320 736 octets | Apache-2.0, [dépôt officiel GGUF](https://huggingface.co/Qwen/Qwen2.5-1.5B-Instruct-GGUF) |
| Gemma 3 1B Instruct | Q4_K_M, 806 058 240 octets | Gemma Terms of Use, [GGUF](https://huggingface.co/ggml-org/gemma-3-1b-it-GGUF) · [conditions](https://ai.google.dev/gemma/terms) |

Les deux fichiers publics ont été téléchargés à une révision exacte et vérifiés par SHA-256. Les poids restent dans `.cache/phase3a3/models/`, hors Git. Les licences diffèrent et une redistribution éventuelle de Gemma doit respecter ses conditions. [Verrou des modèles et images](../ai_lab/configs/phase_3a3/model-lock.json)

Le petit ensemble indépendant comporte 12 questions synthétiques de développement, trois par registre. La première passe CPU a employé le prompt de routage initial. Après son échec, une unique révision avec exemples a été exercée sur les deux mêmes modèles en CUDA. Les résultats sont des mesures descriptives sur développement. Le changement conjoint du prompt et du profil matériel limite l'interprétation de l'écart CPU/GPU.

| Modèle / profil | Routage autonome correct | Plans de génération valides | Routage médian | Génération médiane / p95 | Mémoire Docker maximale échantillonnée | VRAM totale maximale échantillonnée |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Qwen CPU, prompt initial | 0/12 | 12/12 | 4,99 s | 8,65 / 13,30 s | 1 378 Mio | — |
| Gemma CPU, prompt initial | 0/12 | 11/12 | 7,23 s | 10,45 / 12,41 s | 282 Mio | — |
| Qwen CUDA, prompt révisé | 4/12 | 12/12 | 0,92 s | 3,55 / 4,99 s | 1 719 Mio | 1 302 Mio |
| Gemma CUDA, prompt révisé | 2/12 | 10/12 | 1,15 s | 5,21 / 6,48 s | 955 Mio | 1 092 Mio |

Les durées portent sur les sorties structurées obtenues. La mémoire conteneur correspond à l'indicateur Docker `stats` échantillonné (working set, distinct de la taille du fichier GGUF et du RSS complet). La VRAM totale est lue via `nvidia-smi`, avec un niveau initial de 194 Mio pour les deux comparaisons CUDA. Ces relevés indiquent la faisabilité sur la machine, dont le profil d'exécution réel, et ne constituent pas des garanties de latence sous charge.

| Registre CUDA, 3 cas | Qwen routage / plan | Gemma routage / plan |
| --- | ---: | ---: |
| Français | 2/3 · 3/3 | 2/3 · 2/3 |
| Arabe | 1/3 · 3/3 | 0/3 · 3/3 |
| Darija latine | 1/3 · 3/3 | 0/3 · 2/3 |
| Mixte | 0/3 · 3/3 | 0/3 · 3/3 |

La vérification du routage mesure la concordance de langue, action et sujets ainsi que la présence littérale de la mention proposée. Deux mentions inventées sont observées chez Qwen CUDA, une chez Gemma CUDA. Le routeur local corrigé obtient 12/12 sur cet ensemble de développement. La composition vérifie le plan, l'exhaustivité de ses blocs de preuves et les chiffres rendus par le serveur. Aucun bloc inventé accepté n'est observé dans les réponses rendues. Cette propriété ne mesure ni les hallucinations d'une génération libre, ni une appréciation humaine de la qualité du Darija.

Les seuils techniques fixés avant la comparaison (9/12 routages corrects, 11/12 plans et au moins 2/3 par registre) ne sont atteints par aucun modèle. Qwen est donc retenu **pour la démonstration expérimentale de composition contrôlée uniquement**, avec le meilleur nombre de plans utilisables, le meilleur routage autonome relatif et la latence de génération CUDA la plus faible. Le verdict de sélection fonctionnelle du LLM autonome reste NO-GO. Le profil extractif est conservé par défaut.

[Comparaison agrégée JSON](phase_3a3_results/model-comparison.json) · [Qwen CPU](phase_3a3_results/model-qwen.json) · [Gemma CPU](phase_3a3_results/model-gemma.json) · [Qwen CUDA](phase_3a3_results/model-qwen-gpu.json) · [Gemma CUDA](phase_3a3_results/model-gemma-gpu.json)

## Qualification fonctionnelle de l'intégration

| Contrôle ciblé | Résultat |
| --- | --- |
| Contexte multilingue | Questions libres en FR, AR, Darija et mixte routées et traitées dans la recette. |
| Faits et calculs | 75 pièces de stylo disponibles, facteur carton 20, trois cartons demandés = 60 pièces. |
| Retrieval et citations | Question mixte, 25 pièces de cahier, cinq citations remises avec offsets exacts. |
| Ambiguïtés et permissions | Clarification de l'emplacement, reprise authentifiée, replay refusé, ambiguïté produit, politique contradictoire, client refusé, produit archivé et dépôt hors périmètre, révocation de session refusée. |
| Injection / écritures | Instructions hostiles de la question et de la FAQ ignorées, valeur 999 absente des restitutions. Demande de suppression abstention, lignes commerciales de fixture intactes. |
| Génération contrôlée | 11 demandes avec réponse générative contrôlée, médiane 4,39 s, p95 descriptif 4,88 s. |
| Arrêt réel du LLM | Réponse extractive complète en 745,4 ms, 75 pièces, facteur 20, 3 cartons et 15 pièces. Repli `unavailable` affiché. |
| Disponibilité métier | Trois lectures de catalogue HTTP 200 pendant une conversation en cours (39,48 à 80,56 ms) et une après l'arrêt LLM (88,31 ms). |
| Contrôles locaux | Quatre tests ciblés de routage, rendu, valeurs et garde-fous réussis. Compilation TypeScript/Vite et captures de l'interface authentifiée. |

Un instantané intégré mesure environ 1,27 Gio pour llama.cpp, 56 Mio pour le contrôle IA, 110 Mio pour le métier, 663 Mio pour E5, 97 Mio pour PostgreSQL et 11 Mio pour le frontend, tous sous leurs limites de conteneurs. Le relevé réseau confirme que le LLM ne rejoint que le réseau d'inférence. L'indexation initiale concurrente a rencontré un délai E5 dépassé et a été reprise avec un budget d'indexation hors ligne adapté, avec le délai de retrieval en service conservé. La faible taille des sondes métier et l'absence de comparaison appariée sous charge empêchent de conclure sur AUD‑11.

[Tests fonctionnels](phase_3a3_results/functional.json) · [Arrêt LLM](phase_3a3_results/outage.json) · [Relevé des ressources](phase_3a3_results/integration-resources.json)

[Démonstration mixte avec citations](phase_3a3_results/demonstration-mixte.png) · [Clarification](phase_3a3_results/demonstration-clarification.png) · [Repli après arrêt LLM](phase_3a3_results/demonstration-repli.png)

## Reproduction sur la machine locale

Les images de recette 3A.2.2 et E5 locales sont réutilisées. Les fichiers scientifiques sont conservés à l'extérieur de la recette. Depuis la racine, vérifier les poids (ajouter `--download` uniquement s'ils sont absents), et récupérer les images verrouillées si nécessaire.

```powershell
& backend/.venv/Scripts/python.exe ai_lab/phase_3a3/fetch_assets.py
docker pull ghcr.io/ggml-org/llama.cpp@sha256:1643806f19c11bb7fbc84716d09ca3a7ee66b39b944e53d05e84e7e8d04340c6
docker pull ghcr.io/ggml-org/llama.cpp@sha256:be3d4d956db624268f4d5cbe265b699a2b24c0c23e3fb24e578dcae5b06c89d5
```

Construire le frontend de recette dans le cache, avec le verrou `frontend/package-lock.json` existant.

```powershell
$root = (Get-Location).Path
$env:VITE_RAG_RECIPE = 'true'
$env:VITE_API_BASE_URL = '/api/v1'
Push-Location frontend
npm.cmd run build -- --outDir ../.cache/phase3a3/frontend-dist
Pop-Location
$env:COMPOSE_DISABLE_ENV_FILE = '1'
$lab = @('compose','-p','stockpilot-phase3a3',
  '-f','ai_lab/configs/phase_3a1/compose.yml',
  '-f','ai_lab/configs/phase_3a2_2/compose.yml',
  '-f','ai_lab/configs/phase_3a2_3/compose.yml',
  '-f','ai_lab/configs/phase_3a3/llm.compose.yml',
  '-f','ai_lab/configs/phase_3a3/compose.yml')
$gpu = $lab + @('-f','ai_lab/configs/phase_3a3/llm.cuda.yml')
```

Lors d'une première installation uniquement, provisionner les identités et la base fictive 3A.3, sans utiliser les identités ni volumes des phases précédentes.

```powershell
New-Item -ItemType Directory -Force .cache/phase3a3/credentials,.cache/phase3a3/ledger,.cache/phase3a3/evidence,.cache/phase3a3/cuda-cache | Out-Null
docker run --rm --pull never --network none --mount "type=bind,source=$root/ai_lab/phase_3a1,target=/recipe,readonly" --mount "type=bind,source=$root/ai_lab/phase_3a2_2,target=/retrieval-recipe,readonly" --mount "type=bind,source=$root/ai_lab/phase_3a3,target=/conversation-recipe,readonly" --mount "type=bind,source=$root/.cache/phase3a3/credentials,target=/credentials" --mount "type=bind,source=$root/.cache/phase3a3/ledger,target=/ledger" stockpilot-phase3a22-control:local python /conversation-recipe/bootstrap.py
docker @lab up -d --wait --pull never postgres encoder
foreach ($service in @('provision','extension-init','ai-migrate','business-init')) {
  docker @lab run --rm --no-deps $service
  if ($LASTEXITCODE) { throw "Échec $service" }
}
docker @lab run --rm --no-deps qualify python /conversation-recipe/fixtures.py
```

Démo recommandée en mode extractif avec le volume fictif existant. L'interface est disponible sur `http://127.0.0.1:8033/#assistant`. Le compte fictif est `phase3a1.fixtureoperator`, son mot de passe se trouve dans le fichier privé `.cache/phase3a3/credentials/fixture_user`.

```powershell
$env:SPO_3A3_ENABLE_LLM = 'false'
docker @lab up -d --wait --pull never postgres encoder ai business frontend
```

Pour reproduire uniquement l'expérience générative Qwen et le repli réel, activer explicitement le mode expérimental. La variante CPU utilise `$lab` à la place de `$gpu` (sans le fichier CUDA). Les tests ne doivent jamais recevoir les jeux H/G/S ni le corpus Draft-2.

```powershell
$env:SPO_3A3_ENABLE_LLM = 'true'
$env:SPO_3A3_MODEL_FILE = 'qwen2.5-1.5b-instruct-q4_k_m.gguf'
docker @gpu up -d --pull never postgres encoder llm ai business frontend
docker @gpu run --rm --no-deps qualify python /conversation-recipe/qualify.py --require-llm
node ai_lab/phase_3a3/capture_demo.cjs
docker @gpu stop llm
docker @gpu run --rm --no-deps qualify python /conversation-recipe/qualify.py --outage
node ai_lab/phase_3a3/capture_demo.cjs --outage
docker @gpu stop ai business frontend encoder postgres
```

Le comparateur des modèles de développement est `ai_lab/phase_3a3/compare_models.py` (service `llm-qualify`, un seul modèle actif à la fois). Une éventuelle reproduction de développement utilise le même prompt révisé, un identifiant de sortie inédit et des conditions identiques entre candidats. Par exemple, `docker @gpu run --rm --no-deps llm-qualify python /llm-recipe/compare_models.py qwen-gpu --run repetition-01` après démarrage du modèle correspondant. `summarize_models.py` agrège les essais. Les versions des dépendances existantes restent celles de `services/ai/requirements.lock` et `frontend/package-lock.json`. Le protocole scientifique, les corpus et les jeux de sélection préparés ne sont pas modifiés par 3A.3.
