# Travail réalisé pour WEEK3 par ROLE1

Auteur : Ali (Rôle 1 : données, ML, gRPC, infrastructure, intégration, documentation).
Date : 7 décembre 2026. Branche : `Alibranch` (= `WEEK3-Build` + le travail ci-dessous), à fusionner ensuite dans `testmain`.

**À quoi sert ce fichier.** Chaque rôle peut le donner tel quel (ou seulement la section commune + sa section) comme contexte à son assistant de programmation, pour qu'il comprenne ce que le Rôle 1 a changé et ce que cela implique pour son propre code. Les sections « À transmettre » de chaque rôle sont écrites pour être copiées-collées.

Sommaire :
0. [Pour débloquer l'équipe : l'ordre à suivre](#0-pour-débloquer-léquipe--lordre-à-suivre)
1. [Ce que le Rôle 1 a changé](#1-ce-que-le-rôle-1-a-changé)
2. [Ce qui change pour tout le monde](#2-ce-qui-change-pour-tout-le-monde)
3. [Rôle 2 — Mohamed](#3-rôle-2--mohamed)
4. [Rôle 3 — Adem](#4-rôle-3--adem)
5. [Rôle 4 — Mouin](#5-rôle-4--mouin)
6. [Rôle 5 — Mahdi](#6-rôle-5--mahdi)
7. [Formats et contrats de référence](#7-formats-et-contrats-de-référence)
8. [Résultats vérifiés](#8-résultats-vérifiés)

---

## 0. Pour débloquer l'équipe : l'ordre à suivre

**Avant de commencer, veuillez faire Update From Main.**

Ensuite, chacun suit ces étapes **dans cet ordre**, sur sa propre machine. Elles prennent environ 15 minutes (surtout la reconstruction de l'image Docker). Ne passez à l'étape suivante que si le résultat attendu est obtenu.

### Étape 1 — Mettre à jour son fichier `.env`

Remplacer son `.env` (à la racine du dépôt) par le **`.env` commun envoyé par Ali**. Ne pas le recréer à partir de `.env.example` : la clé `TELEMETRY_HMAC_KEY` et la clé Groq doivent être **les mêmes pour toute l'équipe**.

Vérifier que ces lignes sont présentes :

```
TELEMETRY_HMAC_KEY=<clé commune, 64 caractères>
GRID_EMISSION_FACTOR_KG_CO2_PER_KWH=0.468
N8N_WEBHOOK_URL=http://localhost:5678/webhook/solarsouk-critical-alert
CONTRACT_ADDRESS=0xe7f1725E7734CE288F8367e1Bb143E90bb3F0512
```

Pourquoi c'est la première étape :
- sans `GRID_EMISSION_FACTOR_KG_CO2_PER_KWH`, aucune preuve ni aucun crédit carbone n'est calculé (`EmissionFactorError`) ;
- avec l'ancienne `CONTRACT_ADDRESS` (`0x5FbDB…`, l'adresse du vérificateur), un nouveau contrat est déployé à chaque lancement ;
- si la clé HMAC diffère entre le simulateur et le serveur gRPC, **tous les paquets sont rejetés**.

Le `.env` ne doit jamais être partagé publiquement ni ajouté au dépôt.

### Étape 2 — Installer les dépendances (mode `.venv`)

```powershell
cd C:\SOA2-Solar
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
.\contracts\zk\zk.ps1 npm ci          # une seule fois par machine, Docker Desktop lancé
```

Résultat attendu : pas d'erreur. `langgraph-checkpoint-postgres` est maintenant installé (sinon l'agent affiche « agent sans checkpointing »).

### Étape 3 — Repartir d'un état propre et reconstruire l'image Docker

```powershell
docker compose down -v
docker compose up -d --build
docker compose ps -a
```

- ⚠️ `down -v` efface la base, l'état de la blockchain locale **et les données n8n** (Adem : réimporter ensuite le workflow et l'identifiant Telegram). Les données de démonstration sont recréées à l'étape 4.
- La première construction prend 5 à 10 minutes (l'image contient maintenant Node pour les preuves ZK).
- Résultat attendu : `db` healthy, `init` Exited (0), `grpc` healthy, `web`, `dashboard`, `anvil-blockchain`, `n8n-boundary`, `redis` Up.

Le service `init` applique les migrations et le seed : les comptes de test sont remis en état (seul `admin_national` a `is_staff=True`).

### Étape 4 — Charger les données de démonstration

```powershell
docker compose run --rm simulate
```

Résultat attendu (environ 2 minutes) :
- `Signature HMAC-SHA256 des paquets : activée` puis `accepted_count = 33600 / 33600` ;
- `Total : 244 événement(s) en base, dont 42 surcharge(s) feeder.` ;
- `Anomalie … (FEEDER_OVERLOAD, …) -> exécution de l'agent …` ;
- une ligne `Alerte n8n non envoyée … (HTTP Error 404)` est normale tant que le workflow n'est pas importé et activé dans n8n.

Si `accepted_count = 0` : la clé HMAC n'est pas la même partout → revenir à l'étape 1.

### Étape 5 — Vérifier que la chaîne complète fonctionne chez soi

```powershell
docker compose exec -T web python backend/manage.py shell -c "from tunisovereign_core.models import *; e=AgentLoopExecution.objects.latest('id'); print(e.status, e.confidence_score, [t.get('mode') for t in e.mcp_tools_invoked]); r=OnChainZKReceipt.objects.filter(agent_execution=e).first(); print(r and (r.tx_hash, r.is_verified_on_chain))"
```

Résultat attendu : `COMPLETED 0.9 ['mcp', 'mcp', 'mcp', 'mcp']`, puis un `tx_hash` avec `True`.

Puis vérifier la transaction de façon indépendante (depuis le `.venv`, en remplaçant par le `tx_hash` affiché) :

```powershell
python contracts\verify_tx.py 0x<tx_hash>
```

Résultat attendu : `"is_verified": true`, 7 contrôles à `true` (dont `groth16_proof_valid`).

Enfin : dashboard sur `http://localhost:8501` (compte `auditeur_tozeur`), API sur `http://localhost:8000/api/v1/`, GraphQL sur `http://localhost:8000/graphql/`.

### Étape 6 — Lancer les tests avant de toucher à son code

```powershell
cd backend; python manage.py test tunisovereign_core; cd ..
python -m unittest agent.skills.test_irradiance_forecaster agent.skills.test_pump_optimizer agent.skills.test_darja_parser agent.test_langgraph_agent agent.test_mcp_bridge grpc_service.test_telemetry_hmac
```

Résultat attendu : 137 tests puis 71 tests, tous `OK`. Si un test échoue **avant** vos propres changements, prévenir Ali avec la sortie complète.

### Étape 7 — Reprendre son travail, par ordre de priorité

Ces tâches débloquent la démonstration finale ; les détails sont dans la section de chaque rôle.

| Priorité | Rôle | Tâche | Ce qu'elle débloque |
|---|---|---|---|
| 1 | Rôle 4 — Mouin | Écrire `NetMeteringSettlement` et `CarbonCredit` dans `run_agent` (correspondance des champs dans `docs/models.md`) | Onglets règlements et crédits carbone du dashboard, `carbonCreditSummary` en GraphQL |
| 1 | Rôle 2 — Mohamed | `POST /api/v1/darja-intent/` (appelle `run_agent_from_text`) | Console de l'agent du dashboard (Rôle 3), démonstration en darija |
| 2 | Rôle 3 — Adem | Rendre visibles pour l'auditeur les exécutions sans anomalie (darija) ; importer et activer le workflow n8n | Onglet Agent complet ; alerte Telegram de bout en bout |
| 2 | Rôle 2 — Mohamed | `GET /api/v1/zk-receipts/` ; aligner `anomalies_visible_to` avec GraphQL | Conformité à l'énoncé (§ 1.1) ; cohérence REST / GraphQL |
| 3 | Rôle 5 — Mahdi | Préparer la démonstration on-chain (preuve, transaction, tokens, vérification dans le dashboard) | Segment blockchain de la vidéo et des slides |
| 3 | Tous | Captures d'écran de sa partie et relecture de son `docs/notes_roleN.md` | Slides, vidéo, soutenance |

Après chaque changement : relancer les tests de l'étape 6, puis, pour une démo, refaire les étapes 3 et 4.

---

## 1. Ce que le Rôle 1 a changé

| Sujet | Fichiers | En bref |
|---|---|---|
| Signature HMAC des paquets gRPC | `grpc_service/telemetry_hmac.py` (nouveau), `grpc_service/server.py`, `simulator/tunisian_simulator.py` | Le champ `signature_hmac` du `.proto` est maintenant rempli par le simulateur et vérifié par le serveur (clé `TELEMETRY_HMAC_KEY`). Paquet non signé, mal signé ou modifié : rejeté |
| Alerte n8n | `backend/tunisovereign_core/agent_trigger.py` | `notify_n8n_critical(event)` envoie un `POST` JSON au webhook n8n pour chaque incident CRITICAL pris en charge par l'agent. Jamais bloquant |
| Déclenchement de l'agent testable | `agent_trigger.py` | `trigger_agent_on_critical(max_runs, log, run_agent=None)` : `run_agent` peut être injecté (tests) ; sinon il est importé depuis `agent.langgraph_agent` comme avant |
| Seed | `management/commands/seed_solarsouk.py` | `update_or_create` sur les 7 comptes : `role`, `governorate`, `is_staff`, `is_superuser`, `is_active` sont remis en état à chaque seed ; le mot de passe n'est fixé qu'à la création |
| Tests (46 nouveaux) | `test_detection_trigger.py`, `test_grpc_service.py`, `test_seed.py` (dans `backend/tunisovereign_core/`), `grpc_service/test_telemetry_hmac.py` | Détection, déclenchement, alerte n8n, serveur gRPC, seed, HMAC |
| Image Docker | `Dockerfile`, `.dockerignore` | Node + npm et `npm ci` de `contracts/zk` dans l'image : la preuve ZK fonctionne dans un conteneur. `.dockerignore` récursif (le build échouait sur `contracts/zk/node_modules`) |
| Services Docker | `docker-compose.yml` | Anvil persistant (`--state`, volume `anvil_state`) ; `N8N_WEBHOOK_URL` et `API_BASE_URL` pour les conteneurs ; le dashboard dépend de `web` ; `simulate` lance 1 seule exécution de l'agent |
| Pont MCP (correctif d'intégration) | `agent/mcp_bridge.py` (fichier du Rôle 4, 1 ligne) | Le serveur MCP reçoit l'environnement complet (`env=dict(os.environ)`) : sans cela il ne démarrait pas dans Docker |
| Configuration | `.env.example` | Complet et commenté ; `CONTRACT_ADDRESS` corrigé (adresse du **ledger**, plus celle du vérificateur) |
| Documentation | `docs/uml.md` (nouveau), `docs/READMEWEEK3.md` (nouveau, brouillon), `docs/contrats_interfaces.md`, `docs/models.md`, `docs/notes_role1.md` | UML de classes, séquences, graphe de l'agent, architecture ; brouillon du rapport de la Semaine 3 (chaque rôle complète sa partie aux repères « À compléter », il remplacera `README.md` en fin de semaine) ; contrats à jour ; décision « qui écrit quoi » |

**Rien n'a changé** dans `models.py` ni dans `migrations/` : pas de migration à appliquer.

---

## 2. Ce qui change pour tout le monde

À faire une fois après avoir récupéré la branche :

1. **Mettre à jour son `.env`** (Ali envoie le `.env` commun ; sinon recopier depuis `.env.example`). Nouvelles variables :

   | Variable | Valeur | Rôle |
   |---|---|---|
   | `TELEMETRY_HMAC_KEY` | clé partagée, **la même pour tous** (dans le `.env` commun) | Signature des paquets gRPC |
   | `GRID_EMISSION_FACTOR_KG_CO2_PER_KWH` | `0.468` | Crédits carbone (valeur validée, source IEA) |
   | `N8N_WEBHOOK_URL` | `http://localhost:5678/webhook/solarsouk-critical-alert` | Alerte Telegram (vide = pas d'alerte) |
   | `CONTRACT_ADDRESS` | `0xe7f1725E7734CE288F8367e1Bb143E90bb3F0512` | Adresse du ledger sur un Anvil neuf (l'ancienne valeur `0x5FbDB…` était celle du vérificateur) |
   | `API_BASE_URL`, `DASHBOARD_USER`, `DASHBOARD_PASSWORD`, `DARJA_INTENT_URL` | voir `.env.example` | Dashboard |
   | `SEED_USER_PASSWORD`, `AGENT_MCP_MODE`, `AGENT_CHECKPOINT`, `ZK_PROVER_PRIVATE_KEY`, `ZK_NODE_BIN` | voir `.env.example` | Facultatives |

   ⚠️ **HMAC : le simulateur et le serveur gRPC doivent avoir la même clé.** Si le serveur a une clé et le simulateur non (ou une autre), **tous les paquets sont rejetés** (`accepted_count = 0`, message « signature HMAC absente ou invalide » côté serveur). Sans clé du tout, le serveur accepte tout et l'annonce au démarrage (mode développement).

2. **Installer les dépendances** : `pip install -r requirements.txt` (notamment `langgraph-checkpoint-postgres`, sinon l'agent tourne sans checkpointing) et, une fois, `.\contracts\zk\zk.ps1 npm ci`.

3. **Reconstruire l'image** : `docker compose up -d --build` (l'image contient maintenant Node). Le volume `anvil_state` est créé automatiquement.

4. **Relancer le seed** (`python manage.py seed_solarsouk` ou service `init`) : il corrige les comptes de test qui avaient `is_staff=True` à tort (seul `admin_national` est staff et superutilisateur).

5. **Avant d'enregistrer une démo** : `docker compose down -v` puis `docker compose up -d --build` et `docker compose run --rm simulate`. Base et blockchain repartent ensemble. ⚠️ `down -v` efface aussi la base, l'état d'Anvil et les données n8n (identifiants Telegram à recréer).

6. **Git** : ne **pas** fusionner `origin/mouin-role4` (ancienne copie compressée du Rôle 4 : elle effacerait le dashboard, les tests GraphQL et le workflow n8n du Rôle 3). Tout le reste est déjà réuni dans `Alibranch`.

**Lancer tous les tests :**

```powershell
cd backend; python manage.py test tunisovereign_core; cd ..      # 137 tests (base de test temporaire)
python -m unittest agent.skills.test_irradiance_forecaster agent.skills.test_pump_optimizer agent.skills.test_darja_parser agent.test_langgraph_agent agent.test_mcp_bridge grpc_service.test_telemetry_hmac   # 71 tests
python -m unittest contracts.test_zk_pipeline                    # 16 tests (Anvil lancé)
.\contracts\forge.ps1 test                                       # 19 tests
```

État au 7 décembre : **243 tests, 243 réussis**.

**Décisions prises par le Rôle 1 (désormais la référence) :**
- Facteur d'émission : **0,468 kgCO₂/kWh** (moyenne IEA, rapport « EPIC Deploy: Tunisia Cooling assessment », 2026).
- « Qui écrit quoi » (`docs/models.md`) : le **Rôle 4** écrit `NetMeteringSettlement` (calcul `billing.py` du Rôle 2) et `CarbonCredit` (dictionnaire `carbon_credit` du Rôle 5), en plus d'`OnChainZKReceipt`. Une table = un seul rôle qui écrit.
- `green_kwh` = énergie de pompage déplacée vers la fenêtre solaire ; `quota_kwh` = `daily_quota_limit` de la coopérative.
- Fenêtre solaire : 10 h–15 h heure locale = **09 h–14 h UTC** (corrigé dans `docs/contrats_interfaces.md`).

---

## 3. Rôle 2 — Mohamed

**Impact des changements du Rôle 1 :**
- Le serveur MCP (`mcp_server/solargrid_mcp.py`) n'est pas modifié. Mais il est maintenant réellement utilisé par l'agent **dans Docker** : le pont MCP lui transmet l'environnement complet. Avant, il plantait au démarrage dans un conteneur (`DATABASE_URL est absent`) et l'agent passait en appel direct sans le dire clairement.
- Les 4 outils métier sont **réels** (plus aucun stub) : `docs/contrats_interfaces.md` est à jour, `docs/mcp_tools.md` (ton fichier) affiche encore 3 outils en « stub ».
- Les 58 tests du Rôle 2 passent toujours (suite complète : 137/137).

**Ce qui reste à faire de ton côté (bloque d'autres rôles) :**
1. `POST /api/v1/darja-intent/` : il suffit d'appeler `run_agent_from_text(text) -> int` (`agent/langgraph_agent.py`) et de renvoyer l'id d'exécution (et éventuellement son statut). Le dashboard du Rôle 3 attend cette URL dans `DARJA_INTENT_URL`.
2. `GET /api/v1/zk-receipts/` (exigé par l'énoncé, § 1.1).
3. Aligner `anomalies_visible_to` (`permissions.py`, ligne ~103 : `events.none()` pour `COOP_MEMBER`) avec GraphQL, qui montre au membre les anomalies de **ses** nœuds. Proposition : `events.filter(node__in=nodes_visible_to(user))` + adapter le test.
4. Mettre `prove_green_origin`, `settle_on_chain`, `optimize_pump_schedule` en « réel » dans `docs/mcp_tools.md`.

**À transmettre à ton assistant :**

> Contexte projet SolarSouk-STEG (Django 6, DRF, JWT simplejwt, serveur MCP `mcp_server/solargrid_mcp.py`). Je suis le Rôle 2 (REST, JWT, permissions, facturation, MCP). Le Rôle 1 a modifié en Semaine 3 : `agent/mcp_bridge.py` transmet maintenant tout l'environnement au sous-processus MCP (sinon Django échouait sans `DATABASE_URL` dans Docker) ; le seed fait `update_or_create` sur les comptes ; `.env` contient de nouvelles variables (`TELEMETRY_HMAC_KEY`, `GRID_EMISSION_FACTOR_KG_CO2_PER_KWH=0.468`, `N8N_WEBHOOK_URL`, `CONTRACT_ADDRESS=0xe7f17…`). Aucune migration. Tous les outils MCP sont réels. Je dois livrer : `POST /api/v1/darja-intent/` qui appelle `run_agent_from_text(text: str) -> int` de `agent/langgraph_agent.py` (l'exécution n'a pas d'anomalie, l'intention est dans `parsed_intent_json`) ; `GET /api/v1/zk-receipts/` (modèle `OnChainZKReceipt`, filtré par rôle) ; aligner `anomalies_visible_to` pour `COOP_MEMBER` sur GraphQL (anomalies de ses nœuds). La durée de vie du jeton d'accès JWT est de 30 minutes (`SIMPLE_JWT` dans `settings.py`). Tests : `python manage.py test tunisovereign_core` (137 tests, tous verts avant mes changements).

---

## 4. Rôle 3 — Adem

**Réponses à tes questions :**
- **Webhook n8n** : intégré dans `agent_trigger.py`, à partir de ton code, avec deux corrections : tout le calcul est dans le `try` (un `reading_timestamp` vide ne plante plus) et l'alerte part **une fois par incident lancé** (pas une par anomalie : sinon 62 messages Telegram). Le corps JSON contient tous tes champs, plus `node_code` (voir § 7).
- **`git branch --contains 7af72c3`** : `git branch` ne liste que les branches **locales**, et aucune des tiennes ne contient ce commit. `git branch -a --contains 7af72c3` donne `Alibranch`, `WEEK3-Build`, `origin/Alibranch`, `origin/WEEK3-Build`, `origin/mouin-agent`.
- **`is_staff=True`** pour `auditeur_tozeur`, `agent_service`, `coop_tozeur` : pas normal. Le seed a toujours mis `False`, mais `get_or_create` ne corrigeait jamais un compte déjà présent. Corrigé (`update_or_create`) : relance le seed.
- **README** : tes demandes sont intégrées dans le brouillon `docs/READMEWEEK3.md` (commande `streamlit run dashboard/streamlit_command_center.py`, ligne `workflows/`, `check_graphql.py` gardé comme page d'essai hors démonstration) ; ta partie (§ 4.3) est à compléter aux repères « À compléter ». Le `README.md` à la racine reste celui de la Semaine 2 jusqu'à la fin de la semaine.
- **Format de `mcp_tools_invoked` et `skills_executed`** (vérifié sur une exécution réelle) : voir § 7.
- **Durée de vie du jeton JWT** : 30 minutes (ton rafraîchissement toutes les 4 minutes est donc large).

**Impact des changements du Rôle 1 :**
- Docker : `API_BASE_URL=http://web:8000` est défini pour les conteneurs, et le service `dashboard` attend `web`. Le dashboard dans Docker se connecte donc à l'API.
- Anvil est persistant (`--state`) et `CONTRACT_ADDRESS` désigne le ledger : les reçus restent **vérifiables après un redémarrage d'Anvil** (vérifié). « Non vérifiable » ne doit apparaître qu'après `docker compose down -v` ou pour des reçus d'une ancienne chaîne.
- n8n : le workflow doit être **importé et activé** dans chaque instance n8n (sinon le webhook répond 404 ; la détection continue quand même). Dans Docker, l'URL utilisée est `http://n8n-boundary:5678/webhook/solarsouk-critical-alert` ; en local `http://localhost:5678/...`.
- `NetMeteringSettlement` et `CarbonCredit` sont **encore vides** : le Rôle 4 doit les écrire. Les onglets règlements / crédits carbone resteront vides d'ici là.

**Problèmes trouvés dans `schema_graphql.py` (à corriger de ton côté) :**
1. **L'auditeur ne voit pas les exécutions lancées en darija.** `visible_agent_runs` filtre par `anomaly__in=visible_anomalies(user)` ; or `run_agent_from_text` crée des exécutions **sans anomalie**. De plus, `detect_anomalies --clear` supprime les anomalies, ce qui met `anomaly` à vide sur les anciennes exécutions (elles disparaissent aussi pour l'auditeur). Vérifié : connecté en `auditeur_tozeur`, seule la dernière exécution est visible. Correction proposée :
   ```python
   if user.role == Role.REGIONAL_AUDITOR:
       return qs.filter(
           Q(anomaly__in=visible_anomalies(user))
           | Q(parsed_intent_json__governorate=user.governorate)
           | Q(pump_schedules__node__feeder__governorate=user.governorate)
       ).distinct()
   ```
   Même logique pour `visible_receipts` (via `agent_execution__...`), plus un test avec une exécution darija sans anomalie.
2. **Incohérence avec `permissions.py`** pour `COOP_MEMBER` et les anomalies : à trancher avec Mohamed (proposition : garder ton comportement, il modifie `permissions.py`).
3. À l'oral : la prévention N+1 couvre `feeders → nodes` (`Prefetch`) et `settlements` (`select_related`) ; il n'y a pas de DataLoader (l'énoncé le demande, le point est partiel mais justifié par la vue synchrone).

**À transmettre à ton assistant :**

> Contexte projet SolarSouk-STEG. Je suis le Rôle 3 (GraphQL `backend/tunisovereign_core/schema_graphql.py`, dashboard `dashboard/streamlit_command_center.py`, workflow `workflows/solarsouk_n8n_critical_alert.json`). Le Rôle 1 a intégré en Semaine 3 l'alerte n8n dans `agent_trigger.py` : `POST` JSON vers `N8N_WEBHOOK_URL` (une fois par incident CRITICAL pris en charge par l'agent, délai 5 s, jamais bloquant) avec les clés `anomaly_id`, `anomaly_type`, `severity`, `node_code`, `feeder_name`, `governorate`, `reading_timestamp` (ISO UTC avec `Z`), `peak_load_pct`. Docker : `API_BASE_URL=http://web:8000` dans les conteneurs, Anvil persistant (`--state`), `CONTRACT_ADDRESS` = ledger `0xe7f1725E7734CE288F8367e1Bb143E90bb3F0512`. Format en base : `AgentLoopExecution.mcp_tools_invoked` = liste de dicts avec au moins `tool` et `mode` (`mcp`, `direct`, `direct-secours`) ; `skills_executed` = liste de chaînes. `NetMeteringSettlement` et `CarbonCredit` sont encore vides (Rôle 4). Bug à corriger : `visible_agent_runs` et `visible_receipts` ne montrent pas à l'auditeur les exécutions sans anomalie (entrée darija `run_agent_from_text`, ou anomalie supprimée par `detect_anomalies --clear`) ; filtrer aussi par `parsed_intent_json__governorate=user.governorate` et `pump_schedules__node__feeder__governorate`, et ajouter un test. JWT : jeton d'accès valable 30 min. Tests GraphQL : `python manage.py test tunisovereign_core.test_graphql tunisovereign_core.test_graphql_week3 tunisovereign_core.test_graphql_nplus1`.

---

## 5. Rôle 4 — Mouin

**Changement dans ton fichier (correctif d'intégration, 1 ligne) :** `agent/mcp_bridge.py`, dans `_session()` :

```python
params = StdioServerParameters(command=self.python, args=[str(self.server_script)], cwd=str(ROOT),
                               env=dict(os.environ))
```

Pourquoi : par défaut, le client MCP stdio ne transmet au sous-processus qu'un environnement minimal (`PATH`, `HOME`...). Sous Windows le défaut était masqué parce que `settings.py` relit le `.env` à la racine ; dans Docker il n'y a pas de fichier `.env` (les variables viennent de `docker-compose.yml`), donc le serveur s'arrêtait (`DATABASE_URL est absent`) et l'agent repassait en `mode = direct`. Après correction : les 4 outils en `mode = mcp` dans Docker. Tes 29 tests (`test_mcp_bridge`, `test_langgraph_agent`) passent.

**Impact des autres changements du Rôle 1 :**
- `agent_trigger.py` appelle toujours `run_agent(anomaly_id)` ; le contrat 2.5 (renseigner `AgentLoopExecution.anomaly`, renvoyer l'id) est **vérifié** sur une exécution réelle. Un faux `run_agent` respectant ce contrat sert dans les tests.
- `simulate` (Docker) lance maintenant `detect_anomalies --clear --max-agent-runs 1` : une seule exécution de ton agent par démo (~1 min).
- L'image Docker contient Node : `prove_green_origin` fonctionne dans un conteneur.
- `langgraph-checkpoint-postgres` doit être installé dans chaque `.venv` (`pip install -r requirements.txt`) ; sinon message « agent sans checkpointing ».
- `CONTRACT_ADDRESS` corrigé : l'agent réutilise le même ledger au lieu d'en redéployer un à chaque conteneur.

**Ce qui reste à faire de ton côté :**
1. **Écrire `NetMeteringSettlement` et `CarbonCredit`** dans `run_agent` (décision dans `docs/models.md`, exemple dans `contracts/ZK_DESIGN.md` § 3) :
   - `NetMeteringSettlement.objects.update_or_create(node=..., period_start=..., period_end=..., defaults=<calcul billing.py>)`, puis `zk_receipt = reçu` ;
   - `CarbonCredit.objects.get_or_create(settlement=reglement, defaults=preuve["carbon_credit"])`.
   Sans cela, les onglets règlements et crédits carbone du dashboard restent vides.
   ⚠️ Les noms ne sont pas identiques : `compute_bill` renvoie `total_import_kwh`, `total_export_kwh`, `total_import_cost_millimes`, `total_export_credit_millimes`, `net_amount_millimes` ; le modèle attend `imported_kwh`, `exported_kwh`, `import_cost_millimes`, `export_credit_millimes`, `net_amount_millimes`. Table de correspondance complète dans `docs/models.md`.
   ⚠️ La période prouvée est la fenêtre de pompage **planifiée** (lendemain) : au moment de l'exécution, `compute_bill` donne une facture à zéro. Règle retenue : règlement sur la période prouvée, créé en `PENDING`, montants recalculés quand les mesures de la période existent (`update_or_create`), puis `SETTLED`.
2. **Reçu sur une période déjà réglée** : la preuve redonne le même commitment (sel déterministe), `settle_on_chain` renvoie `already_settled=True`, et ton code réutilise le reçu existant (`filter(zk_commitment_hash=...)`), qui reste rattaché à la **première** exécution (`OnChainZKReceipt.agent_execution` est un OneToOne). Conséquence : la nouvelle exécution n'a pas de reçu, et `TriggerUrgentAudit` renvoie `tx_hash` vide. Amélioration possible : mentionner le `tx_hash` existant dans `final_recommendation`, ou le renvoyer dans `parsed_intent_json`.
3. Démonstration d'un cas `ESCALATED` pour la vidéo.

**À transmettre à ton assistant :**

> Contexte projet SolarSouk-STEG. Je suis le Rôle 4 (agent LangGraph `agent/langgraph_agent.py`, pont MCP `agent/mcp_bridge.py`, skills `agent/skills/pump_optimizer.py` et `darja_parser.py`, LLM `agent/llm.py`). Le Rôle 1 a modifié en Semaine 3 une ligne de `agent/mcp_bridge.py` : `StdioServerParameters(..., env=dict(os.environ))`, parce que le client MCP stdio ne transmettait pas `DATABASE_URL` au serveur dans Docker (le serveur plantait et l'agent passait en appel direct). Le Rôle 1 a aussi : intégré une alerte n8n dans `backend/tunisovereign_core/agent_trigger.py` après chaque `run_agent` réussi ; limité `simulate` à `--max-agent-runs 1` ; mis Node dans l'image Docker ; corrigé `CONTRACT_ADDRESS=0xe7f1725E7734CE288F8367e1Bb143E90bb3F0512` (ledger, plus vérificateur) ; ajouté `GRID_EMISSION_FACTOR_KG_CO2_PER_KWH=0.468` au `.env`. Décision d'équipe (`docs/models.md`) : c'est à moi d'écrire `NetMeteringSettlement` (`update_or_create` sur `(node, period_start, period_end)`, montants via `compute_bill(node, start, end)` de `billing.py` du Rôle 2, dont les clés `total_import_kwh`, `total_export_kwh`, `total_import_cost_millimes`, `total_export_credit_millimes`, `net_amount_millimes` correspondent aux champs `imported_kwh`, `exported_kwh`, `import_cost_millimes`, `export_credit_millimes`, `net_amount_millimes` ; la période prouvée étant la fenêtre planifiée du lendemain, le règlement est créé en `PENDING` et recalculé quand les mesures existent ; puis `zk_receipt` = le reçu) et `CarbonCredit` (`get_or_create(settlement=..., defaults=preuve["carbon_credit"])`), comme dans `contracts/ZK_DESIGN.md` § 3. Contrainte en base : `net_amount_millimes = import_cost_millimes - export_credit_millimes`. Limite connue : sur une période déjà réglée, le commitment est identique, le reçu existant reste lié à la première exécution (OneToOne), et la nouvelle exécution n'a pas de reçu. Tests : `python -m unittest agent.test_langgraph_agent agent.test_mcp_bridge agent.skills.test_pump_optimizer agent.skills.test_darja_parser`.

---

## 6. Rôle 5 — Mahdi

**Tes demandes au Rôle 1 : toutes faites.**
- `Dockerfile` : `nodejs npm` installés, puis `npm ci --omit=dev` dans `contracts/zk` (avant `COPY . .`, pour le cache). Vérifié : Node v20 et snarkjs présents dans l'image ; preuve générée dans un conteneur pendant la démo Docker.
- `.dockerignore` : `**/node_modules/`, `contracts/out/`, `contracts/cache/`, `contracts/deployment.json` exclus (le `deployment.json` local ne doit pas suivre dans l'image).
- **Anvil persistant** (`docker-compose.yml`) : `--state /anvil/state.json --state-interval 30`, volume `anvil_state`, `user: root` (sinon pas de droit d'écriture sur le volume), `stop_grace_period: 20s` (laisser Anvil écrire son état à l'arrêt). Vérifié : après `docker compose restart anvil-blockchain`, le ledger et ses règlements sont toujours là.
- `CONTRACT_ADDRESS` : l'ancienne valeur `0x5FbDB…` était l'adresse du **vérificateur** (nonce 0), donc ton client ne trouvait pas de ledger et redéployait à chaque conteneur. Nouvelle valeur : `0xe7f1725E7734CE288F8367e1Bb143E90bb3F0512` (ledger, nonce 1, sur un Anvil neuf). Avec `--state`, il reste à cette adresse.
- `docs/contrats_interfaces.md` : `prove_green_origin` et `settle_on_chain` passés en « réel », clés ajoutées (`private_opening`, `carbon_credit`, `onchain_receipt`, `carbon_token`, `contract_address`, `already_settled`) et erreurs possibles documentées.
- `.env.example` : `GRID_EMISSION_FACTOR_KG_CO2_PER_KWH=0.468` avec sa source ; `ZK_PROVER_PRIVATE_KEY` et `ZK_NODE_BIN` en commentaire.
- `docs/models.md` : « qui écrit quoi » validé selon ta proposition (toi : calcul du CO₂ et champs prêts ; Rôle 4 : écriture en base).

**Résultats vérifiés avec ton code :** chaîne de bout en bout réelle, transaction au bloc 211, `verify_tx.py` **7 contrôles sur 7** (`groth16_proof_valid` et `commitment_matches_db` compris), 14 040 g de TSCO2 émis ; tes 19 tests Foundry et 16 tests Python passent.

**Points d'attention :**
- `docker compose down -v` efface aussi le volume `anvil_state` : la chaîne repart de zéro (normal, la base aussi).
- Si un Anvil contient déjà d'autres déploiements, le ledger n'est plus forcément à `0xe7f17…` ; ton client le détecte et redéploie (comportement inchangé).
- Restent à toi : démonstration on-chain pour la vidéo, partie blockchain/ZK des slides ; cérémonie à plusieurs participants si le temps le permet.

**À transmettre à ton assistant :**

> Contexte projet SolarSouk-STEG. Je suis le Rôle 5 (`contracts/` : `TuniSovereignLedger.sol`, `Groth16Verifier.sol`, circuit `contracts/zk/green_origin.circom`, client `contracts/web3_zk_client.py`, `contracts/verify_tx.py` ; `agent/skills/zk_origin_prover.py`). Le Rôle 1 a modifié en Semaine 3 : `Dockerfile` (Node + npm, `npm ci --omit=dev` dans `contracts/zk`) ; `.dockerignore` (exclut `**/node_modules/`, `contracts/out/`, `contracts/cache/`, `contracts/deployment.json`) ; `docker-compose.yml` (Anvil `--state /anvil/state.json --state-interval 30`, volume `anvil_state`, `user: root`, `stop_grace_period: 20s`) ; `.env.example` (`CONTRACT_ADDRESS=0xe7f1725E7734CE288F8367e1Bb143E90bb3F0512`, l'adresse du ledger sur un Anvil neuf, l'ancienne valeur était celle du vérificateur ; `GRID_EMISSION_FACTOR_KG_CO2_PER_KWH=0.468`). La chaîne complète a été vérifiée de bout en bout (agent → MCP → preuve Groth16 → transaction → reçu en base → `verify_tx.py` 7/7). Le Rôle 4 écrit `OnChainZKReceipt`, `NetMeteringSettlement` et `CarbonCredit` à partir de mes dictionnaires. Tests : `.\contracts\forge.ps1 test` (19) et `python -m unittest contracts.test_zk_pipeline` (16), tous verts.

---

## 7. Formats et contrats de référence

**Alerte n8n** (`agent_trigger.notify_n8n_critical`, `POST`, `Content-Type: application/json`) :

```json
{
  "anomaly_id": 860,
  "anomaly_type": "FEEDER_OVERLOAD",
  "severity": "CRITICAL",
  "node_code": null,
  "feeder_name": "Feeder-TOZ-01",
  "governorate": "TOZEUR",
  "reading_timestamp": "2026-12-06T18:00:00Z",
  "peak_load_pct": 97.3
}
```
`node_code` est rempli pour une anomalie de nœud (le feeder est alors celui du nœud). `peak_load_pct` = somme des `GRID_NET_KW` du feeder à cet instant / `capacity_kw` × 100 (`null` si inconnu).

**Signature HMAC** (`grpc_service/telemetry_hmac.py`) : HMAC-SHA256 en hexadécimal (64 caractères), clé `TELEMETRY_HMAC_KEY`, message `node_code|governorate|metric_type|repr(float(value))|iso_timestamp|1 ou 0` (dernier champ : `is_injected_anomaly`). Tout autre client gRPC doit signer de la même façon (fonction `sign_packet(key, packet)` réutilisable).

**Exécution de l'agent en base** (vérifié sur l'exécution 11) :
```python
mcp_tools_invoked = [{"tool": "forecast_peak_load", "mode": "mcp", ...}, ...]   # liste de dicts
skills_executed  = ["LLMPlanner", "IrradianceAndLoadForecasterSkill", "PumpPeakShavingOptimizerSkill",
                    "ZKGreenEnergyOriginProverSkill", "LLMExplainer"]           # liste de chaînes
```

**Statuts de `TriggerUrgentAudit`** (gRPC) : `UNKNOWN_NODE`, `NO_CRITICAL_ANOMALY`, `AGENT_NOT_CONNECTED`, `AGENT_ERROR`, sinon le statut de l'exécution (`COMPLETED`, `ESCALATED`, `FAILED`) avec `tx_hash` (vide si pas de reçu pour cette exécution).

**Règles du déclenchement automatique** (inchangées) : un incident = anomalies CRITICAL d'un même nœud (ou feeder) le même jour ; un lancement par incident, jamais deux ; les plus récents d'abord ; `--max-agent-runs N` (défaut 5) ; `--no-agent` désactive.

Toutes les signatures entre rôles : `docs/contrats_interfaces.md`. UML et architecture : `docs/uml.md`.

---

## 8. Résultats vérifiés

| Contrôle (7 décembre 2026) | Résultat |
|---|---|
| Simulateur → gRPC (signé HMAC) | 33 600 / 33 600 paquets acceptés |
| Détection | 42 surcharges + 202 anomalies de nœud = 244 événements ; F1 IsolationForest 0,83 |
| Agent réel (anomalie 860, Feeder-TOZ-01) | `COMPLETED`, confiance 0,9, 4 outils via MCP, pointe 98,3 % → 40,5 % |
| Blockchain | Transaction au bloc 211, reçu vérifié en base ; `verify_tx.py` 7/7 ; 14 040 g de TSCO2 |
| `TriggerUrgentAudit` | TOZ-001 → `COMPLETED` ; KEB-001 → `NO_CRITICAL_ANOMALY` ; XXX-999 → `UNKNOWN_NODE` |
| Docker (`up -d` puis `run --rm simulate`) | Même chaîne dans les conteneurs, MCP en `mode = mcp`, preuve générée dans l'image |
| Anvil `--state` | Ledger et règlements conservés après redémarrage |
| Dashboard (Docker) | HTTP 200 ; connexion JWT `auditeur_tozeur` ; GraphQL filtré (seul Feeder-TOZ-01 visible) |
| Tests | 243 / 243 |
| Non vérifié | Alerte Telegram réelle (workflow n8n non importé sur la machine du Rôle 1 : réponse 404, détection non bloquée) |
