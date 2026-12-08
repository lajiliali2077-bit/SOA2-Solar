# Rapport TRACK7 SolarSouk-STEG - WEEK 3

**Rapport Week 1 : https://docs.google.com/document/d/19hsMd_d3huIhSc0m-YV214YjhwfgOZEejylqkyDge6k/edit?usp=sharing**

**Rapport Week 2 : https://docs.google.com/document/d/18-YcGbNMvcsnZCtecL9I-uLF3qEXBgRv4iEamIIV43M/edit?usp=drive_link**

> Chaque rapport décrit l’état du code sur la branche Git de sa semaine : Rapport Week 1 → `WEEK1-Build`, Rapport Week 2 → `WEEK2-Build`, Rapport Week 3 (ce document) → `WEEK3-Build`.

> **Projet DS2 · SOA · Track 7 · 3 BI 1 · ISGT**
> Plateforme de micro-réseau solaire pour fermes et PME en zones arides.

| Information | Détail |
|---|---|
| **Projet** | SolarSouk-STEG (Track 7), plateforme de micro-réseau solaire pour fermes et PME |
| **Cours** | SOA — DS2, Track 7 |
| **Classe** | 3 BI 1 · ISGT |
| **Période couverte** | Semaine 3 (sur 4), du 5 au 8 décembre 2026 |
| **Équipe** | Ali Lajili (Rôle 1) · Mohamed Mahmoudi (Rôle 2) · Adem Ouerfelli (Rôle 3) · Mouin Ziadi (Rôle 4) · Mahdi Hamrouni (Rôle 5) |
| **Branches Git** | **Une branche par membre** : Rôle 1 `Alibranch` · Rôle 2 `Mohamed` · Rôle 3 `Adem` et `role3-graphql` · Rôle 4 `mouin-final` (avant : `mouin-agent`, `mouin-branch`) · Rôle 5 `hamrou`.<br>**Une branche commune de test** : `testmain`, puis `main` après validation de l’équipe.<br>**Une branche par semaine** (code décrit par le rapport de la semaine) : `WEEK1-Build` · `WEEK2-Build` · `WEEK3-Build` |
| **Énoncé officiel** | DS2 2026–2027 « TuniSovereign-AI », Chaouki Bayoudhi (ISG Tunis) |
| **Remise et soutenances** | Remise le mardi 8 décembre 2026 (23 h 59) ; soutenances individuelles du 9 au 11 décembre |

**Légende :** ✅ fait · 🟡 partiel · ⬜ à faire

## Sommaire

1. [Rappel du projet](#1-rappel-du-projet)
2. [Résumé de la Semaine 3](#2-résumé-de-la-semaine-3)
3. [Avancement par rôle](#3-avancement-par-rôle)
4. [Détail des changements de la Semaine 3](#4-détail-des-changements-de-la-semaine-3)
5. [Résultats de contrôle et tests](#5-résultats-de-contrôle-et-tests)
6. [Couverture du barème](#6-couverture-du-barème)
7. [Décisions, risques et dépendances](#7-décisions-risques-et-dépendances)
8. [Travail prévu en Semaine 4](#8-travail-prévu-en-semaine-4)
9. [Justification des principaux choix techniques](#9-justification-des-principaux-choix-techniques)
10. [Annexes](#annexes)

---

## 1. Rappel du projet

SolarSouk-STEG vise les fermes et PME de quatre gouvernorats (**Tozeur, Kébili, Tataouine, Sfax**) avec trois objectifs : éviter les **coupures d’été** dues au pompage d’irrigation du soir, régler automatiquement le **net-metering** avec la STEG et produire des **crédits carbone vérifiables**.

```mermaid
flowchart LR
    A[1. Collecte<br/>gRPC signé HMAC] --> B[2. Détection<br/>et prévision] --> C[3. Optimisation<br/>des pompes] --> D[4. Preuve ZK<br/>d'origine verte] --> E[5. Règlement<br/>et token carbone] --> F[6. Supervision<br/>REST, GraphQL, dashboard, n8n]
```

Un agent **LangGraph** orchestre les étapes 2 à 5 en appelant les outils du serveur **SolarGridMCP**, avec deux garde-fous déterministes : charge du feeder **sous 92 %** et **quota** de la coopérative respecté (3 tours maximum, puis `ESCALATED`).

| Rôle | Membre | Domaine |
|---|---|---|
| 1 | Ali | Données, ML, gRPC, infrastructure, intégration, documentation ; seul à modifier `models.py` et `migrations/` |
| 2 | Mohamed | API REST, authentification JWT, permissions, facturation, serveur MCP |
| 3 | Adem | GraphQL, tableau de bord Streamlit, n8n, temps réel |
| 4 | Mouin | Agent LangGraph, optimiseur des pompes, skill darija |
| 5 | Mahdi | Contrat Solidity, preuve zero-knowledge, crédits carbone |

> Références techniques permanentes : `docs/models.md` (modèles et « qui écrit quoi »), `docs/contrats_interfaces.md` (signatures entre rôles), `docs/mcp_tools.md`, **`docs/uml.md` (UML de classes, séquences, architecture)** et les journaux `docs/notes_roleN.md`.

---

## 2. Résumé de la Semaine 3

**Objectif de la semaine atteint : la chaîne complète a tourné de bout en bout**, de l’anomalie détectée au reçu on-chain écrit en base et vérifié indépendamment (7 décembre 2026), puis jusqu’au **règlement net-metering et au crédit carbone** écrits par l’agent (8 décembre).

```
simulateur (signé HMAC) → gRPC → detect_anomalies → agent LangGraph → 4 outils via MCP
→ pointe 98,3 % ramenée à 40,5 % → preuve Groth16 → transaction sur Anvil → OnChainZKReceipt → verify_tx 7/7
→ NetMeteringSettlement (PENDING) + CarbonCredit (14,04 kg de CO₂)
```

- **Rôle 1 :** test de bout en bout avec le vrai agent ; signature **HMAC** des paquets gRPC ; alerte **n8n** depuis la détection ; 46 nouveaux tests (détection, déclenchement, gRPC, seed, HMAC) ; Node et Anvil persistant dans Docker ; **UML** de classes, séquences et architecture ; intégration des branches.
- **Rôle 2 :** points d’accès **`darja-intent`** (commande en darija → agent réel), **`zk-receipts`** et **`settlements`** ; visibilité REST alignée sur GraphQL (anomalies du membre, exécutions darija de l’auditeur) ; erreurs du Rôle 5 lisibles par l’agent via MCP ; 20 nouveaux tests.
- **Rôle 3 :** GraphQL étendu (exécutions de l’agent, reçus, règlements, crédits carbone) avec prévention N+1 (27 tests) ; **dashboard à 6 onglets** ; **workflow n8n d’alerte Telegram** testé.
- **Rôle 4 :** **agent réel** : graphe LangGraph (ReAct + Plan-and-Solve), optimiseur des pompes, passage par le serveur MCP, LLM Groq, entrée en **darija**, checkpointing PostgreSQL ; **écriture du règlement net-metering et du crédit carbone** ; cas `ESCALATED` démontré ; 58 tests.
- **Rôle 5 :** chaîne blockchain intégrée à l’agent : preuve, transaction et reçu vérifié écrits en base par l’agent.

**Tests : 276 automatisés, 0 échec** (relancés le 8 décembre après la dernière fusion).

**Ce qui manque encore (Semaine 4, § 8) :** branchement de la console du dashboard sur `darja-intent` ; exécutions darija visibles pour l’auditeur dans GraphQL ; temps réel (WebSockets/SSE) ; slides, vidéo et remise.

---

## 3. Avancement par rôle

| Rôle | Fait en Semaine 3 | Prévu en Semaine 4 |
|---|---|---|
| **1 — Ali** | Test de bout en bout avec l’agent réel et `TriggerUrgentAudit` ; HMAC gRPC ; alerte n8n ; tests de `detect_anomalies`, `agent_trigger`, serveur gRPC et seed ; Dockerfile (Node), Anvil `--state` ; `docs/uml.md` ; contrats et `.env.example` à jour ; décisions « qui écrit quoi » et facteur d’émission ; branches réunies dans `Alibranch`, dont `mouin-final` (vérifiée : 276 tests, exécution réelle jusqu’au crédit carbone) | Fusion dans `testmain` puis `main` ; installation de zéro sur une seconde machine ; `tx_hash` d’un reçu réutilisé dans `TriggerUrgentAudit` ; slides, vidéo, archive de remise |
| **2 — Mohamed** | Routes REST restaurées après fusion ; `POST /api/v1/darja-intent/` (agent réel, contrôle du gouvernorat de l’auditeur) ; `GET /api/v1/zk-receipts/`, `/settlements/` et `/pump-schedules/` ; `settlement_amounts` pour le Rôle 4 ; `docs/api_rest.md` ; visibilité alignée sur GraphQL (`agent_runs_visible_to`, `receipts_visible_to`, `settlements_visible_to`) ; erreurs du Rôle 5 transmises en clair par MCP ; `docs/mcp_tools.md` à jour ; 27 tests | Captures de l’API ; segment de la vidéo ; *(secondaire)* validation d’un planning par l’auditeur, recalcul des règlements `PENDING`, tests du serveur MCP |
| **3 — Adem** | Types GraphQL Semaine 3, prévention N+1, 27 tests ; dashboard 6 onglets ; workflow n8n Telegram (CRITICAL envoyé, LOW filtré) | Visibilité des exécutions darija pour l’auditeur ; branchement de `DARJA_INTENT_URL` ; temps réel (SSE ou WebSockets) ; captures |
| **4 — Mouin** | Optimiseur réel ; graphe LangGraph ; MCP ; Groq ; darija ; checkpointing ; reçu on-chain écrit en base ; **`NetMeteringSettlement` et `CarbonCredit` écrits par l’agent** (`write_settlement`) ; cas `ESCALATED` démontré ; 58 tests | Enregistrer les cas `COMPLETED` et `ESCALATED` pour la vidéo ; captures ; préparation de la défense |
| **5 — Mahdi** | Intégration avec l’agent : preuve réelle, transaction et reçu vérifié | Démonstration on-chain pour la vidéo ; partie blockchain et ZK des slides |

---

## 4. Détail des changements de la Semaine 3

### 4.1 Rôle 1 — Ali : chaîne de bout en bout, sécurité gRPC, intégration

**Test de bout en bout avec le vrai agent** (7 décembre). Données rejouées de zéro, puis détection avec une exécution de l’agent :

| Étape | Résultat |
|---|---|
| Simulateur → gRPC | 33 600 / 33 600 paquets **signés HMAC** acceptés |
| Détection | 42 surcharges feeder + 202 anomalies de nœud = 244 événements (identique à la Semaine 2 : détection reproductible) |
| Agent (anomalie 860, Feeder-TOZ-01) | `COMPLETED`, confiance 0,9, 0 nouvelle tentative ; 4 outils **via MCP** ; skills `LLMPlanner`, prévision, optimiseur, preuve ZK, `LLMExplainer` |
| Décision | Pointe prévue **98,3 % → 40,5 %** ; TOZ-001 10 h–12 h UTC, TOZ-002 12 h–14 h UTC (`PumpSchedule` PROPOSED) |
| Blockchain | Preuve Groth16 pour TOZ-001, transaction au bloc 211, `OnChainZKReceipt` vérifié ; 14 040 g de TSCO2 émis |
| Vérification indépendante | `verify_tx.py` : **7 contrôles sur 7**, dont `groth16_proof_valid` et `commitment_matches_db` |
| `TriggerUrgentAudit` | TOZ-001 → `COMPLETED` ; KEB-001 → `NO_CRITICAL_ANOMALY` ; XXX-999 → `UNKNOWN_NODE` |
| n8n arrêté | « Alerte n8n non envoyée », la détection se termine normalement |

**Signature HMAC des paquets gRPC.** Le champ `signature_hmac` du contrat existait sans être utilisé. Le simulateur signe désormais chaque paquet (HMAC-SHA256, clé `TELEMETRY_HMAC_KEY`) ; le serveur rejette tout paquet non signé, mal signé ou modifié en route. Le flux client `StreamTelemetry` (un appel pour 33 600 mesures) était déjà conforme à l’énoncé.

**Alerte n8n.** `agent_trigger.py` appelle le webhook du workflow d’Adem pour chaque incident pris en charge : une seule alerte par incident, jamais bloquante (délai 5 s, erreur seulement écrite au journal). Le corps JSON contient l’anomalie, le feeder, le gouvernorat et la charge du feeder en % à cet instant.

**Tests automatisés (46 nouveaux).** Avant, la détection et le déclenchement n’étaient vérifiés qu’à la main.

| Fichier | Tests | Ce qui est vérifié |
|---|---|---|
| `test_detection_trigger.py` | 23 | Règle « strictement > 92 % », idempotence, `--clear` ; IsolationForest (valeur aberrante → `VOLTAGE_OUT_OF_RANGE` CRITICAL) ; **inverser la vérité terrain ne change rien à la détection** ; un lancement par incident, ordre, limite, idempotence, agent en panne ou absent ; alerte n8n |
| `test_grpc_service.py` | 12 | HMAC valide, absent, falsifié, mauvaise clé ; nœud, métrique, horodatage invalides ; `TriggerUrgentAudit` (4 statuts, `tx_hash`, agent en panne) |
| `grpc_service/test_telemetry_hmac.py` | 7 | Signature stable après sérialisation protobuf ; chaque champ modifié est détecté |
| `test_seed.py` | 4 | Données de référence ; seuls `admin_national` est staff ; un compte modifié est remis en état sans changer son mot de passe |

**Infrastructure.**
- `Dockerfile` : Node et `npm ci` pour snarkjs. Sans eux, l’agent lancé dans Docker ne pouvait pas produire de preuve (`ZKProverUnavailable`).
- `.dockerignore` : `node_modules/` n’excluait que la racine ; le build échouait sur `contracts/zk/node_modules`.
- `docker-compose.yml` : Anvil `--state` dans un volume (les reçus restent vérifiables après un redémarrage) ; `N8N_WEBHOOK_URL` et `API_BASE_URL` adaptés aux conteneurs ; une seule exécution de l’agent par `simulate` (~1 min chacune).
- **Validation dans Docker** (`docker compose up -d` puis `run --rm simulate`) : 33 600 paquets signés, 244 événements, agent `COMPLETED` via MCP **dans le conteneur**, preuve générée par Node dans l’image. Deux défauts d’intégration trouvés et corrigés :
  - le client MCP stdio ne transmettait au serveur qu’un environnement minimal ; dans Docker, sans `DATABASE_URL`, le serveur s’arrêtait et l’agent repassait en appel direct (`agent/mcp_bridge.py` : environnement complet transmis, correctif signalé au Rôle 4) ;
  - `CONTRACT_ADDRESS` désignait le vérificateur et non le ledger : chaque conteneur redéployait un contrat. Corrigé (`0xe7f17…`, adresse du ledger sur un Anvil neuf, stable grâce à `--state`). Persistance vérifiée : après redémarrage d’Anvil, le ledger et ses règlements sont toujours là.
- `seed_solarsouk` : `update_or_create` sur les comptes. Cela explique et corrige les `is_staff=True` observés chez Adem : `get_or_create` ne corrigeait jamais un compte existant.
- `.env.example` complet : HMAC, facteur d’émission avec sa source, n8n, dashboard, options de l’agent.

**Documentation.** `docs/uml.md` (UML de classes, séquence de la chaîne, séquence darija, graphe de l’agent, architecture, matrice des protocoles) ; `docs/contrats_interfaces.md` (statuts réels, fenêtre solaire 09 h–14 h UTC, clés ajoutées par le Rôle 5, contrats `run_agent_from_text`, n8n et HMAC) ; `docs/models.md` (décision « qui écrit quoi »).

**Fichiers :** `agent_trigger.py`, `seed_solarsouk.py`, `grpc_service/server.py`, `grpc_service/telemetry_hmac.py`, `simulator/tunisian_simulator.py`, 4 fichiers de tests, `Dockerfile`, `.dockerignore`, `docker-compose.yml`, `.env.example`, `docs/`.

### 4.2 Rôle 2 — Mohamed : API REST, permissions, MCP

**Nouveaux points d’accès** (`backend/tunisovereign_core/api_rest.py`, JWT obligatoire) :

| Adresse | Entrée | Sortie | Rôles | Erreurs |
|---|---|---|---|---|
| `POST /api/v1/darja-intent/` | `{"text": "..."}` ou `{"message": "..."}` (format de la console du dashboard) | 201 : `execution_id`, `status`, `intent`, `governorate`, `node_code`, `confidence_score`, `skills_executed`, `mcp_tools_invoked`, `final_recommendation`, `pump_schedules`, `tx_hash`, `is_verified_on_chain` | auditeur (son gouvernorat uniquement), admin, agent | 400 vide ou > 2000 caractères ; 401 ; 403 rôle ou gouvernorat ; 503 agent indisponible |
| `GET /api/v1/zk-receipts/` et `/<id>/` | filtres `verified=true\|false`, `tx_hash`, `node` | reçu : commitment, `tx_hash`, bloc, réseau, `is_verified_on_chain`, preuve Groth16, exécution et règlement liés | tous, filtré par rôle | 400 filtre invalide ; 403 reçu hors périmètre |
| `GET /api/v1/settlements/` et `/<id>/` | filtres `node`, `status` | règlement en millimes, `tx_hash`, crédit carbone (kWh verts, CO₂, facteur) | tous, filtré par rôle | 400 statut invalide ; 403 hors périmètre |
| `GET /api/v1/pump-schedules/` et `/<id>/` | filtres `node`, `status`, `agent_execution`, `from`, `to` | créneaux proposés par l’agent (nœud, début, fin en UTC, kW, statut) | tous, filtré par rôle (le membre voit ses pompes) | 400 filtre invalide ; 403 hors périmètre |

Référence complète de l’API : `docs/api_rest.md`.

**Pour le Rôle 4 (règlements).** `billing.settlement_amounts(node, start, end)` renvoie les montants avec les noms exacts des champs de `NetMeteringSettlement` (la contrainte `net = import − export` est respectée), et `billing.period_is_complete(...)` indique quand passer de `PENDING` à `SETTLED`. Exemple prêt dans `docs/api_rest.md`.

**`darja-intent`.** La vue appelle `run_agent_from_text` (Rôle 4) et répond une fois l’exécution terminée : appel synchrone, environ 1 minute pour un décalage de pompes (le client doit attendre au moins 120 s). Le membre de coopérative ne peut pas commander l’agent, car une commande peut aboutir à une transaction on-chain. Pour un auditeur, le gouvernorat cité est lu par les règles déterministes du parseur darija **avant** de lancer l’agent : une commande pour un autre gouvernorat donne 403, sans exécution.

**Permissions alignées sur GraphQL** (`permissions.py`) :
- `anomalies_visible_to` : le membre voit les anomalies de **ses** nœuds (avant : aucune, et 403 sur `/anomalies/`) ; les surcharges de feeder restent réservées à l’auditeur et à l’admin ;
- nouvelles fonctions réutilisables par GraphQL : `agent_runs_visible_to` (l’auditeur voit aussi les exécutions darija sans anomalie et celles dont l’anomalie a été effacée par `--clear`), `settlements_visible_to`, `receipts_visible_to`.

**Serveur MCP.** Les erreurs du Rôle 5 (Anvil arrêté, facteur d’émission absent, snarkjs absent…) arrivaient à l’agent sous la forme « Error executing tool », sans la raison. Elles sont maintenant transmises avec leur nom et leur message, et l’agent peut indiquer la vraie cause de l’escalade. `docs/mcp_tools.md` : 6 outils réels et tableau des erreurs.

**Vérifié de bout en bout par HTTP** (7 décembre, connexion JWT réelle en `auditeur_tozeur`, vrai agent, Anvil) :

| Requête | Résultat |
|---|---|
| `POST /darja-intent/` « 7arrek el pompe TOZ-002 fi Tozeur lil 9ayla » | **201 en 18 s** : `SHIFT_PUMPS` / `TOZEUR` / `TOZ-002`, `COMPLETED`, confiance 0,9, 4 outils en `mode = mcp`, pointe 98,3 % → 40,5 %, `tx_hash` `0x7d103e56…` (bloc 24), `is_verified_on_chain = true` |
| `verify_tx.py` sur ce `tx_hash` | **7 contrôles sur 7** (dont `groth16_proof_valid`, `commitment_matches_db`) ; 10 296 g de TSCO2 |
| `GET /zk-receipts/` | 200, le reçu est listé |
| `POST /darja-intent/` « 7arrek el pompe fi Sfax » | 403, agent non lancé |
| `POST /darja-intent/` « chnowa el wadh3iya fi Tozeur tawa ? » | 201, `STATUS_QUERY`, rapport d’état (pointe prévue 98,3 %) |

**Tests** : 27 nouveaux : `test_api_week3.py` (24 : darja-intent avec un faux agent qui respecte le contrat 2.6, reçus, règlements, plannings, visibilité des exécutions) et `test_billing.py` (3 : montants du règlement écrits en base), plus le test des anomalies adapté.

**Laissé pour la Semaine 4** (secondaire) : validation d’un planning par l’auditeur, recalcul des règlements `PENDING`, tests automatiques du serveur MCP, `darja-intent` asynchrone, limite de débit (`docs/notes_role2.md`).

**Fichiers :** `api_rest.py`, `permissions.py`, `billing.py`, `config/urls.py`, `test_api_week3.py`, `test_billing.py`, `test_permissions.py`, `mcp_server/solargrid_mcp.py`, `docs/api_rest.md`, `docs/mcp_tools.md`, `docs/notes_role2.md`.

### 4.3 Rôle 3 — Adem : GraphQL, dashboard, n8n

| Élément | Détail |
|---|---|
| GraphQL | Nouveaux types `AgentRunType`, `ReceiptType`, `CarbonCreditType`, `SettlementType`, `CarbonSummaryRowType`. Un membre de coopérative voit ses nœuds, règlements, crédits et reçus, mais ni la courbe de charge d’un feeder ni la trace de l’agent |
| Prévention N+1 | Utilisateur mis en cache pour la requête ; nœuds des feeders préchargés en une requête (`Prefetch`), règlements avec `select_related`. Remplace le DataLoader de Strawberry, conçu pour l’asynchrone alors que la vue Django est synchrone |
| Dashboard (`dashboard/streamlit_command_center.py`) | 6 onglets : carte et feeders, charge d’un feeder (seuil 92 %), anomalies, agent, transactions on-chain (avec `verify_settlement_tx`, « Non vérifiable » si Anvil a été réinitialisé), console de l’agent (activée par `DARJA_INTENT_URL`) |
| n8n (`workflows/solarsouk_n8n_critical_alert.json`) | Webhook → filtre `severity == "CRITICAL"` → Telegram. Testé : alerte CRITICAL reçue, alerte LOW filtrée. Aucun secret dans le JSON exporté |
| Tests | 27 tests GraphQL (`test_graphql.py`, `test_graphql_week3.py`, `test_graphql_nplus1.py`) |

`dashboard/check_graphql.py` est conservé comme page d’essai du Rôle 3 (connexion JWT + GraphQL), hors démonstration.

**Vérification on-chain dans le dashboard.** L’onglet « Transactions on-chain » relit directement Anvil avec `verify_settlement_tx`. Si aucun contrôle n’est possible (Anvil injoignable, contrat absent ou `tx_hash` introuvable après un redémarrage), le dashboard affiche « Non vérifiable » au lieu d’une fausse validation.

**Difficultés et choix.** Le DataLoader de Strawberry est asynchrone, alors que notre vue `GraphQLView` est synchrone. Nous avons donc évité le N+1 avec les outils de Django : l’utilisateur est mis en cache sur la requête (`request._graphql_user`) et les nœuds visibles sont préchargés en une seule requête (`Prefetch(..., to_attr="prefetched_visible_nodes")`). Le jeton du bot Telegram reste dans les identifiants de n8n, jamais dans le JSON exporté.

**Pas encore fait :**
- l’auditeur ne voit pas dans GraphQL les exécutions lancées en darija (sans anomalie liée). La fonction `agent_runs_visible_to` du Rôle 2 est prête à être réutilisée ;
- la console de l’agent n’est pas branchée par défaut : `DARJA_INTENT_URL` est vide dans `.env.example`, et le délai d’attente est de 30 s alors que l’agent répond en 20 s à 1 min ;
- l’alerte Telegram n’a pas encore été testée de bout en bout depuis `agent_trigger.py` (testée avec `curl`) ;
- le temps réel n’est pas fait.

### 4.4 Rôle 4 — Mouin : l’agent réel

| Élément | Détail |
|---|---|
| Optimiseur (`PumpPeakShavingOptimizerSkill`) | Glouton « min-max » : retire les pompes des heures au-dessus de 92 % et les replace dans la fenêtre solaire 09 h–14 h UTC, la plus puissante d’abord ; 12 tests |
| Graphe LangGraph | Charger l’anomalie → plan (LLM) → prévoir → optimiser → vérifier ≤ 92 % → preuve ZK → règlement on-chain → expliquer (LLM). Auto-correction : horizon 24, 36 puis 48 h ; après 3 échecs ou quota dépassé : `ESCALATED` |
| MCP | L’agent appelle les 4 outils par le serveur SolarGridMCP (stdio) ; repli en appel direct si le serveur ne répond pas ; le mode est tracé dans `mcp_tools_invoked` |
| LLM Groq | Rédige le plan et l’explication ; ne décide rien ; une explication qui perd les chiffres calculés est rejetée ; sans clé, texte déterministe |
| Darja (`DarjaDialectParserSkill`) | Arabizi, arabe et français ; intentions `SHIFT_PUMPS`, `OVERLOAD_ALERT`, `STATUS_QUERY` ; le LLM ne complète qu’avec des valeurs autorisées |
| Checkpointing | `PostgresSaver` : état sauvegardé après chaque nœud (clé `thread_id`) ; `agent_history(thread_id)` pour rejouer |
| Règlement et crédit carbone (`write_settlement`) | Après le reçu on-chain, écrit `NetMeteringSettlement` et `CarbonCredit` (détail ci-dessous) |
| Tests | 58 tests sans base ni réseau (dont 6 pour `write_settlement`, `agent/test_write_settlement.py`) |

**Règlement net-metering et crédit carbone (8 décembre).** Après un reçu on-chain, la fonction `write_settlement` (`agent/langgraph_agent.py`) écrit, dans un point de sauvegarde de transaction :

| Élément | Détail |
|---|---|
| `NetMeteringSettlement` | Une ligne par nœud et par période (`update_or_create` sur nœud + `period_start` + `period_end`, en UTC) : relancer l’agent sur la même période ne crée pas de doublon. Montants en millimes entiers calculés par `billing.settlement_amounts` (Rôle 2) ; l’agent ne refait aucun calcul de facture. La période est celle de la preuve ZK (créneau de pompage planifié) |
| Statut | `PENDING` tant que `billing.period_is_complete` indique que les mesures de la période ne sont pas toutes arrivées (montants à 0) ; une exécution ultérieure sur la même période recalcule les montants et passe la ligne en `SETTLED` |
| `CarbonCredit` | Valeurs `carbon_credit` renvoyées par la preuve ZK (Rôle 5) : kWh verts × facteur d’émission (0,468 kgCO₂/kWh) ; une ligne par règlement (`get_or_create`). Aucun crédit inventé si la preuve vient d’un stub |
| Reçu réutilisé | Même période → même commitment → le reçu existant est réutilisé, et son `tx_hash` est recopié dans `parsed_intent_json` de la nouvelle exécution |
| En cas d’erreur | L’exécution reste `COMPLETED` (le reçu est valide) et la recommandation l’indique : « Règlement net-metering non écrit (…) » |

**Tests réels du Rôle 4.**

| Entrée | Résultat |
|---|---|
| Anomalie sur Feeder-TOZ-01 | `COMPLETED` du premier coup, pointe 98,3 % → 40,5 %, 2 `PumpSchedule` PROPOSED |
| « ya khouya fi Tozeur el pompe t9ass el courant fil lil, 7arrakha lil 9ayla » | `SHIFT_PUMPS` / `TOZEUR`, `COMPLETED` ; 6 skills dans l’ordre (darja, plan, prévision, optimiseur, preuve ZK, explication) |
| « 7arrek el pompe TOZ-002 fi Tozeur lil 9ayla » | `COMPLETED`, confiance 0,9 ; 4 outils via MCP, aucun stub ; preuve Groth16 pour TOZ-002 ; transaction sur Anvil, `is_verified_on_chain = True` |
| « chnowa el wadh3iya fi Tozeur tawa ? » | `STATUS_QUERY`, `COMPLETED` ; `checkpointer = postgres`, 7 sauvegardes (`parse_darja`, `plan`, `forecast`, `report_status`, `explain`…) |
| « 7arrek el pompe TOZ-001 fi Tozeur lil 9ayla » (8 décembre, machine du Rôle 4) | `COMPLETED`, confiance 0,9 ; reçu au bloc 114, vérifié ; règlement TOZ-001 `PENDING` ; crédit carbone 30,0 kWh → 14,04 kg de CO₂ |
| Même commande, après fusion sur `Alibranch` (8 décembre, machine du Rôle 1, exécution 15) | `COMPLETED`, confiance 0,9 ; 4 outils en `mode = mcp` ; reçu au bloc 2798 ; **règlement n° 8** TOZ-001 (09/12, 10 h–12 h UTC) `PENDING`, relié au reçu ; crédit carbone 14,04 kg ; `verify_tx.py` **7/7** ; règlement listé par `GET /api/v1/settlements/` |
| « el pompe ma te5demch » (cas `ESCALATED`) | `ESCALATED`, confiance 0,2 : « Commande darija non comprise : le gouvernorat (…) n’a pas été reconnu. Transmise à un opérateur humain. » Aucun reçu ni règlement |

**Difficultés et choix.**
- Le graphe LangGraph est synchrone, le client MCP asynchrone : `agent/mcp_bridge.py` ouvre une session MCP dans un thread dédié, réutilisée pour tous les appels d’une exécution. Si le serveur ne répond pas, l’agent repasse en appel direct, et le mode (`mcp`, `direct`, `direct-secours`) est tracé.
- Une erreur de preuve ou de blockchain ne fait plus échouer l’exécution : elle passe en `ESCALATED` avec la raison, et le planning reste enregistré pour l’auditeur.
- Limite assumée de l’optimiseur : il suppose que la surcharge vient des pompes ; sinon il répond `feasible = false` et l’agent escalade.
- Le modèle Groq prévu (`llama-3.3-70b-versatile`) renvoyait 404 : passage à `openai/gpt-oss-20b`, réglable par `GROQ_MODEL`. Le LLM écrivait « 40,5 » au lieu de « 40.5 » et le garde-fou rejetait l’explication : les nombres sont normalisés avant la comparaison.
- Deux versions de `billing.py` ont coexisté pendant la semaine : l’agent utilise `settlement_amounts` s’il existe, sinon il adapte `compute_bill` ; testé avec les deux.
- Une table, un seul écrivain : l’agent écrit le règlement, mais le calcul reste au Rôle 2 (facture) et au Rôle 5 (carbone).

### 4.5 Rôle 5 — Mahdi : blockchain intégrée à l’agent

La preuve Groth16 et le règlement on-chain de la Semaine 2 sont maintenant appelés par l’agent via MCP. Le reçu est écrit avec `get_or_create` sur `tx_hash` (pas de doublon) ; le secret `private_opening` n’est jamais stocké. Si la preuve ou la transaction échoue (Anvil arrêté, snarkjs absent, facteur manquant), l’exécution passe en `ESCALATED` avec la raison, et le planning reste proposé à l’auditeur.

La vérification indépendante d’un `tx_hash` (`contracts/verify_tx.py`, Semaine 2) est utilisée par le dashboard (§ 4.3) et a validé les transactions de la chaîne complète : **7 contrôles sur 7** (§ 4.1 et 4.2). La persistance d’Anvil (`--state`), proposée par le Rôle 5, a été ajoutée par le Rôle 1 dans `docker-compose.yml`.

**Choix d’équipe : cérémonie locale, sans plusieurs participants.** La mise en place de Groth16 (*trusted setup*) reste faite en local, par une seule personne, et toute l’exécution (preuve, Anvil, vérification) reste locale et simple. En production, on ferait une cérémonie à plusieurs participants (chacun ajoute son propre secret, puis l’efface) pour qu’aucun membre seul ne puisse forger de preuve. Pour une démo locale sur Anvil, sans valeur réelle, ce n’était pas nécessaire. Cette limite est assumée et documentée (`contracts/ZK_DESIGN.md`, § 4) : celui qui a fait la cérémonie pourrait en théorie forger des preuves.

**Non retenu pour ce projet** (pistes documentées dans `docs/notes_role5.md`) : émission de tokens par tranches pour limiter ce que révèle le montant ; séparation de la clé du sel (`ZK_PROVER_PRIVATE_KEY`) et de la clé de l’operator.

---

## 5. Résultats de contrôle et tests

### 5.1 Chaîne complète (Rôle 1, 7 et 8 décembre)

Voir les tableaux des § 4.1 et 4.4 : chaîne exécutée de bout en bout avec le vrai agent, transaction vérifiée 7 contrôles sur 7, puis (8 décembre, après la fusion de `mouin-final`) règlement net-metering et crédit carbone écrits en base et lisibles par l’API REST.

### 5.2 Détection (inchangée, rejouée)

| Contrôle | Résultat |
|---|---|
| Surcharges feeder (règle > 92 %) | 42 détectées ; précision 1,0, rappel 1,0 |
| Anomalies de nœud (IsolationForest) | 202 ; précision 0,88, rappel 0,79, **F1 = 0,83** |
| Répartition par type | `PUMP_MISALIGNED` 130 · `INVERTER_FAILURE` 29 · `SOC_INCONSISTENT` 28 · `VOLTAGE_OUT_OF_RANGE` 15 |
| Incidents CRITICAL | 21 incidents regroupés à partir des 62 anomalies CRITICAL |

### 5.3 Tests automatisés

| Suite | Rôle | Tests | Résultat |
|---|---|---|---|
| `test_models_0002.py`, **`test_detection_trigger.py`**, **`test_grpc_service.py`**, **`test_seed.py`** | 1 | 13 + 23 + 12 + 4 | ✅ |
| **`grpc_service/test_telemetry_hmac.py`** | 1 | 7 | ✅ |
| `agent/skills/test_irradiance_forecaster.py` | 1 | 12 | ✅ |
| `test_auth.py`, `test_permissions.py`, `test_api_data.py`, `test_billing.py`, **`test_api_week3.py`** | 2 | 10 + 17 + 16 + 18 + 24 | ✅ |
| `test_graphql.py`, `test_graphql_week3.py`, `test_graphql_nplus1.py` | 3 | 27 | ✅ |
| `test_pump_optimizer.py`, `test_darja_parser.py`, `test_langgraph_agent.py`, `test_mcp_bridge.py`, **`test_write_settlement.py`** | 4 | 52 + 6 = 58 | ✅ |
| `contracts/test/TuniSovereignLedger.t.sol` (Foundry) | 5 | 19 | ✅ |
| `contracts/test_zk_pipeline.py` (dont 5 sur Anvil) | 5 | 16 | ✅ |
| **Total** | | **276** | **276 réussis, 0 échec** |

Toutes les suites ont été relancées le **8 décembre 2026** sur `Alibranch`, après la fusion de `mouin-final` (Windows, Python 3.14 ; PostgreSQL 16 et Anvil dans Docker) :
- `python manage.py test tunisovereign_core` : **164 tests** en 113 s ; base de test créée puis supprimée (données de démo intactes) ;
- tests sans base de l’agent, des skills et du HMAC : **77 tests** en 5 s ;
- `.\contracts\forge.ps1 test` : **19 tests** ; `python -m unittest contracts.test_zk_pipeline` : **16 tests** en 71 s.

En gras : nouveaux fichiers de la Semaine 3. Les 46 nouveaux tests du Rôle 1 couvrent ce qui n’était vérifié qu’à la main en Semaine 2. Total : 134 tests en Semaine 2, 276 en Semaine 3.

---

## 6. Couverture du barème

| Critère | Points | Fin de la Semaine 2 | Fin de la Semaine 3 |
|---|---|---|---|
| Backend REST + GraphQL + gRPC | 3,5 | 🟡 | ✅ gRPC complet (flux client + **HMAC**) ; GraphQL étendu avec prévention N+1 ; REST complet : `darja-intent`, `zk-receipts`, règlements, visibilité alignée sur GraphQL |
| Modèles, UML, authentification, rôles | 2,5 | 🟡 UML en cours | ✅ Modèles, JWT, permissions ; **UML de classes et de séquence** (`docs/uml.md`) |
| Simulateur + ML | 2 | ✅ | ✅ Détection désormais couverte par des tests automatisés |
| Agent, MCP, Skills | 4 | 🟡 | ✅ Agent LangGraph réel via MCP, checkpointing, Groq ; 4 skills réelles (prévision, optimiseur, preuve ZK, darja) |
| Blockchain + ZK | 1,5 | ✅ | ✅ `tx_hash` écrit en base par l’agent, vérifié de bout en bout ; règlement net-metering et crédit carbone écrits en base |
| Dashboard, n8n, Docker, README | 1,5 | 🟡 | 🟡 Dashboard 6 onglets, n8n Telegram, Docker complet ; temps réel à faire |
| Défense orale individuelle | 5 | 🟡 | 🟡 Journaux à jour ; questions de défense dans chaque `notes_roleN.md` |

---

## 7. Décisions, risques et dépendances

**Décisions prises en Semaine 3**

| Décision | Détail |
|---|---|
| **Facteur d’émission** | **0,468 kgCO₂/kWh** (moyenne IEA, rapport « EPIC Deploy: Tunisia Cooling assessment », 2026). Alternative écartée : 0,483 (Electricity Maps 2025). Dans `.env` ; copié dans chaque `CarbonCredit` |
| **Qui écrit quoi** | Rôle 4 écrit `NetMeteringSettlement` (calcul `billing.py`, Rôle 2) et `CarbonCredit` (calcul `carbon_credit`, Rôle 5), en plus d’`OnChainZKReceipt`. Une table, un seul écrivain (`docs/models.md`) |
| **Origine de `green_kwh` et `quota_kwh`** | `green_kwh` = énergie de pompage déplacée vers la fenêtre solaire ; `quota_kwh` = `daily_quota_limit` de la coopérative |
| **Modèle de langage** | Groq (offre gratuite, `openai/gpt-oss-20b`), clé partagée dans `.env` |
| **Cérémonie Groth16 locale** | Pas de cérémonie à plusieurs participants : la mise en place et toute l’exécution restent locales et simples (Anvil). Limite assumée, documentée dans `contracts/ZK_DESIGN.md`, § 4 |
| **Prévention N+1** | Préchargement Django (`Prefetch`, `select_related`) plutôt que DataLoader (vue synchrone) |
| **Ne pas fusionner `origin/mouin-role4`** | Ancienne copie compressée du travail du Rôle 4 : elle effacerait le dashboard, les tests GraphQL et le workflow n8n du Rôle 3 |

**Risques et dépendances**

| Risque | Parade |
|---|---|
| ~~`NetMeteringSettlement` et `CarbonCredit` ne sont pas encore écrits~~ | Résolu (Rôle 4, 8 décembre) : `write_settlement`, vérifié après fusion |
| Un règlement reste `PENDING` (montants à 0) tant que les mesures de la période ne sont pas arrivées | Comportement voulu ; une nouvelle exécution sur la même période le passe en `SETTLED`. Le recalcul automatique est prévu en Semaine 4 (Rôle 2, secondaire) |
| L’auditeur ne voit pas les exécutions lancées en darija (sans anomalie) dans GraphQL | Rôle 3 : filtrer aussi par `parsed_intent_json__governorate` |
| ~~REST et GraphQL ne donnent pas les mêmes anomalies à un membre de coopérative~~ | Résolu (Rôle 2) : ses nœuds uniquement, des deux côtés |
| La console du dashboard attend 30 s, l’agent environ 1 min | Rôle 3 : `DARJA_INTENT_URL=/api/v1/darja-intent/` et délai d’attente à 120 s |
| `TriggerUrgentAudit` sur une période déjà réglée renvoie un `tx_hash` vide | Le reçu reste rattaché à la première exécution (lien OneToOne). L’agent recopie désormais ce `tx_hash` dans `parsed_intent_json` ; le serveur gRPC doit le lire (Rôle 1, Semaine 4) |
| Quota gratuit Groq partagé | Sans réponse, l’agent garde son texte déterministe et termine normalement |
| Données simulées | F1, pointe de Tozeur et crédits carbone sont mesurés sur nos propres données : à présenter comme une démonstration |

---

## 8. Travail prévu en Semaine 4

**Objectif de la semaine : finaliser, démontrer et défendre.** La chaîne complète fonctionne ; la Semaine 4 sert à combler les derniers écarts avec l’énoncé (console, temps réel), à stabiliser `main` et à produire les livrables (slides, vidéo, archive), puis à préparer les soutenances individuelles.

**Déjà terminé en Semaine 3** (prévu au départ pour plus tard) : endpoints `darja-intent`, `zk-receipts`, `settlements` et `pump-schedules` (Rôle 2) ; écriture du règlement et du crédit carbone, cas `ESCALATED` démontré (Rôle 4) ; rejeu d’un `SHIFT_PUMPS` par l’API jusqu’au `tx_hash`, `verify_tx.py` 7/7 (Rôle 2).

### Toute l’équipe
- [ ] Chaîne complète stable sur `main` : fusion `Alibranch` → `testmain` → `main`, installation de zéro sur une seconde machine.
- [ ] Captures d’écran de sa partie ; segment de la vidéo ; relecture de son journal `docs/notes_roleN.md` et des questions de défense.

### Rôle 1 — Ali
- [ ] `TriggerUrgentAudit` : renvoyer le `tx_hash` d’un reçu réutilisé (lire `parsed_intent_json["tx_hash"]`), avec un test.
- [ ] Démonstration de zéro : `docker compose down -v`, `up -d --build`, `run --rm simulate`, puis vérification des reçus et des règlements.
- [ ] Slides (`.pptx` et `.pdf`) : UML de classes et de séquence et architecture (`docs/uml.md`), matrice des protocoles, tableaux de ce README, captures.
- [ ] Vidéo (`.mp4`, 5 à 10 min) : flux gRPC signé, détection, boucle de l’agent avec les outils MCP, règlement on-chain et crédit carbone, dashboard, alerte Telegram.
- [ ] Archive de remise (`.zip` ou `.rar`), objet `[DS22026-2027-Track#7]SolarSouk-STEG-[Section]-[GroupNumber&Members]`.

### Rôle 2 — Mohamed
- [ ] Captures de l’API pour les slides ; segment de la vidéo (`darja-intent` → `tx_hash`).
- [ ] *(Secondaire)* Validation d’un planning par l’auditeur ; recalcul des règlements `PENDING` ; tests automatiques du serveur MCP ; `darja-intent` asynchrone ; limite de débit.

### Rôle 3 — Adem
- [ ] GraphQL : exécutions darija visibles pour l’auditeur (réutiliser `agent_runs_visible_to`), avec un test.
- [ ] Console du dashboard branchée sur `darja-intent` : `DARJA_INTENT_URL=/api/v1/darja-intent/`, délai d’attente à 120 s.
- [ ] Alerte Telegram testée de bout en bout depuis `agent_trigger.py` (pas seulement avec `curl`).
- [ ] Temps réel (Django Channels : WebSockets ou SSE) : graphes de charge en direct.
- [ ] Captures des 6 onglets et de l’alerte Telegram.

### Rôle 4 — Mouin
- [ ] Enregistrer pour la vidéo un cas `COMPLETED` (jusqu’au crédit carbone) et un cas `ESCALATED`.
- [ ] Préparation de la défense : graphe, boucle d’auto-correction, rôle limité du LLM, pont MCP.

### Rôle 5 — Mahdi
- [ ] Démonstration du règlement on-chain pour la vidéo : preuve, transaction, tokens, vérification dans le dashboard.
- [ ] Partie blockchain et ZK des slides, avec le tableau « ce qui est zero-knowledge et ce qui ne l’est pas ».
- [ ] Préparer la réponse de défense sur la cérémonie locale (pourquoi elle suffit pour la démonstration, et sa limite).

---

## 9. Justification des principaux choix techniques

| Question | Réponse |
|---|---|
| Pourquoi signer chaque paquet gRPC en HMAC ? | Un paquet modifié en route (valeur, nœud, heure) change la signature : le serveur le rejette. HMAC-SHA256 est assez rapide pour 33 600 paquets. |
| Comment prouver que le ML ne lit pas la vérité terrain ? | Un test inverse l’étiquette `is_injected_anomaly` sur toutes les mesures : la détection donne exactement le même résultat. |
| Pourquoi une alerte n8n par incident et pas par anomalie ? | Pour ne pas envoyer 62 messages pour le même incident ; un incident n’est jamais relancé, donc jamais réalerté. |
| Que se passe-t-il si n8n, Groq ou Anvil est arrêté ? | n8n : l’alerte est perdue, rien ne bloque. Groq : texte déterministe. Anvil : l’exécution passe en `ESCALATED` avec la raison, le planning reste proposé. |
| Pourquoi l’agent passe-t-il par MCP plutôt que d’appeler les fonctions ? | L’énoncé l’exige (agent → MCP → skills) ; le même serveur d’outils peut servir un autre agent. Un repli direct évite de bloquer la démo. |
| Le LLM peut-il prendre une mauvaise décision ? | Non : seuil de 92 %, quota, nouvelles tentatives et escalade sont déterministes. Le LLM rédige seulement le plan et l’explication, contrôlée sur les chiffres. |
| Pourquoi Anvil avec `--state` ? | Sans lui, la chaîne locale est vide après un redémarrage : les reçus en base ne seraient plus vérifiables pendant la démo. |
| Pourquoi stocker l’argent en millimes entiers ? | Les entiers sont exacts ; les nombres à virgule s’arrondissent mal. |
| Pourquoi un règlement `PENDING` à 0 millime ? | Le créneau de pompage prouvé est à venir : ses mesures n’existent pas encore. On écrit la ligne tout de suite (reliée au reçu), puis on la recalcule et la passe en `SETTLED` quand la période est complète, sans doublon. |
| Pourquoi l’agent écrit-il le règlement sans le calculer ? | Une table, un seul écrivain : l’agent écrit, mais la facture vient de `billing.py` (Rôle 2) et le CO₂ de la preuve ZK (Rôle 5). Chacun reste responsable de son calcul. |
| Votre preuve est-elle vraiment zero-knowledge ? | La preuve Groth16 oui ; mais le montant public de tokens permet de recalculer les kWh verts, et la cérémonie est locale (`contracts/ZK_DESIGN.md`, § 4). |
| Pourquoi pas de cérémonie à plusieurs participants ? | La preuve est vraiment zero-knowledge, mais ses clés ont été générées par une seule personne. En production, on ferait une cérémonie à plusieurs participants pour qu’aucun membre seul ne puisse forger de preuve. Pour une démo locale sur Anvil, ce n’était pas nécessaire, et c’est documenté comme limite. |

---

## Annexes

### Annexe A — Démarrer et reproduire

**Prérequis :** Docker Desktop lancé ; `.env` à la racine (copie de `.env.example`, jamais commité) avec `GROQ_API_KEY`, `TELEMETRY_HMAC_KEY` et `GRID_EMISSION_FACTOR_KG_CO2_PER_KWH`.

**Tout dans Docker (démonstration).**

```bash
docker compose up -d --build          # db, redis, anvil, init (migrations + seed), web, grpc, dashboard, n8n
docker compose run --rm simulate      # 7 jours signés HMAC, détection, 1 exécution de l'agent réel
```

Puis : API `http://localhost:8000/api/v1/`, GraphQL `http://localhost:8000/graphql/`, dashboard `http://localhost:8501`, n8n `http://localhost:5678` (importer `workflows/solarsouk_n8n_critical_alert.json`, ajouter l’identifiant Telegram, activer).

**Mode développement (`.venv`).**

```powershell
pip install -r requirements.txt
.\contracts\zk\zk.ps1 npm ci                       # une fois : snarkjs pour les preuves ZK
docker compose up -d db anvil-blockchain
cd backend; python manage.py migrate; python manage.py seed_solarsouk; cd ..
python grpc_service\server.py                      # terminal 1
python simulator\tunisian_simulator.py --days 7 --clear
cd backend; python manage.py detect_anomalies --clear --max-agent-runs 1; cd ..
python grpc_service\test_audit_client.py           # TriggerUrgentAudit
python contracts\verify_tx.py 0x<tx_hash> --commitment 0x<commitment>
streamlit run dashboard/streamlit_command_center.py
```

**Tests.**

```powershell
cd backend; python manage.py test tunisovereign_core; cd ..
python -m unittest agent.skills.test_irradiance_forecaster agent.skills.test_pump_optimizer agent.skills.test_darja_parser agent.test_langgraph_agent agent.test_mcp_bridge agent.test_write_settlement grpc_service.test_telemetry_hmac
python -m unittest contracts.test_zk_pipeline
.\contracts\forge.ps1 test
```

**Avant d’enregistrer la démo, repartir d’un état propre :** `docker compose down -v` (⚠️ efface la base, l’état d’Anvil et les données n8n), puis les deux commandes Docker. La base et la chaîne repartent alors ensemble. Sinon, une base qui contient déjà des reçus d’une ancienne chaîne affichera « Non vérifiable », et un nouveau passage sur la même période réutilise le reçu existant (même commitment).

### Annexe B — Structure du dépôt

| Dossier ou fichier | Contenu | Propriétaire | État fin Semaine 3 |
|---|---|---|---|
| `backend/tunisovereign_core/` (`models.py`, `migrations/`, `ml_anomaly.py`, `agent_trigger.py`, commandes) | Modèles, ML, détection, déclenchement de l’agent, alerte n8n | Rôle 1 | ✅ |
| `backend/tunisovereign_core/api_rest.py`, `billing.py`, `permissions.py` | API REST (dont `darja-intent`, `zk-receipts`, `settlements`), facture, permissions | Rôle 2 | ✅ |
| `backend/tunisovereign_core/schema_graphql.py` | GraphQL | Rôle 3 | ✅ |
| `grpc_service/`, `protos/`, `simulator/` | gRPC (HMAC), simulateur | Rôle 1 | ✅ |
| `agent/langgraph_agent.py`, `agent/mcp_bridge.py`, `agent/llm.py` | Agent LangGraph, pont MCP, LLM, écriture du règlement et du crédit carbone (`write_settlement`) | Rôle 4 | ✅ |
| `agent/skills/` | Prévision (Rôle 1), optimiseur et darja (Rôle 4), preuve ZK (Rôle 5) | Rôles 1, 4, 5 | ✅ |
| `mcp_server/` | Serveur SolarGridMCP | Rôle 2 | ✅ |
| `contracts/` | Contrat, vérificateur, circuit ZK, client web3, vérification de `tx_hash` | Rôle 5 | ✅ |
| `dashboard/` | `streamlit_command_center.py` (6 onglets) ; `check_graphql.py` (page d’essai) | Rôle 3 | ✅ |
| `workflows/` | `solarsouk_n8n_critical_alert.json` (alerte Telegram sur CRITICAL) | Rôle 3 | ✅ |
| `Dockerfile`, `docker-compose.yml`, `.env.example` | Image (Python + Node), services, configuration | Rôle 1 | ✅ |
| `docs/` | `models.md`, `contrats_interfaces.md`, `mcp_tools.md`, `uml.md`, `notes_role1.md` à `notes_role5.md` | Tous | ✅ |

### Annexe C — Conformité à l’énoncé officiel (Track 7)

| Exigence de l’énoncé | Réf. | État | Situation |
|---|---|---|---|
| Skills `IrradianceAndLoadForecasterSkill`, `PumpPeakShavingOptimizerSkill`, `ZKGreenEnergyOriginProverSkill` et serveur `SolarGridMCP` | § 3 | ✅ | Les 3 skills sont réelles, appelées via MCP |
| Périmètre : 4 gouvernorats, surcharge > 92 %, pompes 10 h–15 h | § 3 | ✅ | Repris tels quels |
| REST (DRF) : cooperatives, telemetry, anomalies, zk-receipts, darja-intent ; inscription et connexion | 1.1 | ✅ | Tous livrés ; `darja-intent` vérifié avec l’agent réel |
| GraphQL (Strawberry) imbriqué avec DataLoader | 1.2 | 🟡 | Imbriqué et filtré par rôle ; N+1 évité par préchargement, sans DataLoader |
| gRPC (proto3) : flux client, signature HMAC | 1.3 | ✅ | 33 600 mesures signées ; paquets falsifiés rejetés |
| Temps réel (WebSockets ou SSE) | § 1, 6.1 | ⬜ | Rôle 3, si le temps le permet |
| Modèles Django fidèles aux UML de classes et de séquence | 2.1 | ✅ | 12 modèles ; `docs/uml.md` |
| JWT avec rôle, gouvernorat et portefeuille ; permissions ; secrets dans `.env` | 2.2 | ✅ | |
| Simulateur : motifs diurnes, injection d’anomalies reproductible | 3.1 | ✅ | |
| ML : IsolationForest intégré à Django, précision, rappel, F1 | 3.2 | ✅ | F1 = 0,83 ; tests automatisés |
| Agent LangGraph cyclique (ReAct + Plan-and-Solve), checkpointing PostgreSQL, Groq ou Ollama | 4.1 | ✅ | Boucle d’auto-correction (3 tours), `PostgresSaver`, Groq |
| Serveur MCP : au moins 2 ressources et 2 outils | 4.2 | ✅ | 2 ressources, 6 outils |
| Au moins 3 classes Skill réutilisables, testées | 4.3 | ✅ | 4 skills (+ darja) |
| Contrat Solidity déployé via Web3.py, `tx_hash` stocké dans Django | 5.1 | ✅ | Écrit par l’agent, vérifié de bout en bout ; règlement net-metering et crédit carbone reliés au reçu |
| Preuve de conformité au quota sans fuite de données | 5.2 | ✅ | Groth16 ; limites documentées |
| Dashboard : carte, graphes, trace de l’agent, console, vérificateur ; n8n | 6.1 | 🟡 | 6 onglets et n8n faits ; `darja-intent` livré, console à brancher (`DARJA_INTENT_URL`) ; graphes non temps réel |
| `docker compose up` seul ; README d’architecture | 6.2 | 🟡 | Tous les services démarrent avec `up` ; données de démo par `run --rm simulate` ; architecture dans `docs/uml.md` |
| Remise : code, slides, vidéo | § 7.1 | ⬜ | Semaine 4 (§ 8) |

### Annexe D — Lexique

| Terme | Définition |
|---|---|
| **Agent** | Programme qui enchaîne des étapes de décision en appelant des outils |
| **Anvil** | Blockchain de test locale, sans valeur réelle |
| **Checkpointing** | Sauvegarde de l’état de l’agent après chaque étape |
| **Commitment** | Empreinte d’une donnée secrète : elle engage son auteur sans la dévoiler |
| **Crédit / token carbone** | Certificat de CO₂ évité ; ici le token TSCO2, 1 unité = 1 g |
| **Darja** | Arabe dialectal tunisien, ici écrit en arabizi (3 = ع, 7 = ح, 9 = ق), en arabe ou mêlé de français |
| **Feeder** | Départ électrique qui alimente un groupe de clients, avec une capacité en kW |
| **Groth16** | Système de preuve ZK compact, vérifiable par un contrat Ethereum |
| **HMAC** | Signature calculée avec une clé partagée : elle prouve qu’un message n’a pas été modifié |
| **Idempotent** | Relancer une opération donne le même résultat, sans doublons |
| **Incident** | Anomalies CRITICAL d’un même nœud (ou feeder) le même jour ; l’agent est lancé une fois par incident |
| **MCP** | Protocole standard qui permet à un agent d’appeler des outils |
| **N+1** | Défaut où une liste de N objets déclenche N requêtes SQL supplémentaires |
| **Net-metering** | Règlement de la différence entre l’énergie injectée et l’énergie soutirée |
| **Plan-and-Solve** | L’agent rédige d’abord un plan, puis l’exécute étape par étape |
| **Stub** | Version provisoire d’une fonction qui respecte sa signature |
| **ZK (zero-knowledge)** | Preuve qu’une affirmation est vraie sans révéler la donnée secrète |
