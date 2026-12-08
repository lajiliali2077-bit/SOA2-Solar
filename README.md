# Rapport TRACK7 SolarSouk-STEG - WEEK 4

**Rapport Week 1 : https://docs.google.com/document/d/19hsMd_d3huIhSc0m-YV214YjhwfgOZEejylqkyDge6k/edit?usp=sharing**

**Rapport Week 2 : https://docs.google.com/document/d/18-YcGbNMvcsnZCtecL9I-uLF3qEXBgRv4iEamIIV43M/edit?usp=drive_link**

**Rapport Week 3 :** [`docs/README_WEEK3.md`](docs/README_WEEK3.md) (copie du README de la branche `WEEK3-Build`)

> Chaque rapport décrit l’état du code sur la branche Git de sa semaine : Rapport Week 1 → `WEEK1-Build`, Rapport Week 2 → `WEEK2-Build`, Rapport Week 3 → `WEEK3-Build`, Rapport Week 4 (ce document) → `main` (copie : `WEEK4-Build_(same_as_main)`).

> **Projet DS2 · SOA · Track 7 · 3 BI 1 · ISGT**
> Plateforme de micro-réseau solaire pour fermes et PME en zones arides.

| Information | Détail |
|---|---|
| **Projet** | SolarSouk-STEG (Track 7), plateforme de micro-réseau solaire pour fermes et PME |
| **Cours** | SOA — DS2, Track 7 |
| **Classe** | 3 BI 1 · ISGT |
| **Période couverte** | Semaine 4 (sur 4) : finalisation, démonstration et remise, 8 décembre 2026 |
| **Équipe** | Ali Lajili (Rôle 1) · Mohamed Mahmoudi (Rôle 2) · Adem Ouerfelli (Rôle 3) · Mouin Ziadi (Rôle 4) · Mahdi Hamrouni (Rôle 5) |
| **Branches Git** | **Une branche par membre** : Rôle 1 `Alibranch` · Rôle 2 `Mohamed` · Rôle 3 `Adem` et `role3-graphql` · Rôle 4 `mouin-final` · Rôle 5 `hamrou`.<br>**Branche commune** : `testmain`, puis `main` après validation de l’équipe.<br>**Une branche par semaine** : `WEEK1-Build` · `WEEK2-Build` · `WEEK3-Build` · `WEEK4-Build_(same_as_main)` |
| **Énoncé officiel** | DS2 2026–2027 « TuniSovereign-AI », Chaouki Bayoudhi (ISG Tunis) |
| **Remise et soutenances** | Remise le mardi 8 décembre 2026 (23 h 59) ; soutenances individuelles du 9 au 11 décembre |
| **Livrables** | Code (ce dépôt) · slides `livrables/SolarSouk-STEG_Track7_slides.pptx` et `.pdf` · vidéo `.mp4` · archive `[DS22026-2027-Track#7]SolarSouk-STEG-[Section]-[GroupNumber&Members]` |

**Légende :** ✅ fait · 🟡 partiel · ⬜ à faire · ✍️ partie à compléter par le membre concerné

## Sommaire

1. [Rappel du projet](#1-rappel-du-projet)
2. [Résumé de la Semaine 4](#2-résumé-de-la-semaine-4)
3. [Avancement par rôle](#3-avancement-par-rôle)
4. [Détail des changements de la Semaine 4](#4-détail-des-changements-de-la-semaine-4)
5. [Résultats de contrôle et tests](#5-résultats-de-contrôle-et-tests)
6. [Couverture du barème](#6-couverture-du-barème)
7. [Décisions, risques et limites](#7-décisions-risques-et-limites)
8. [Livrables et remise](#8-livrables-et-remise)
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

> Références techniques permanentes : `docs/models.md` (modèles et « qui écrit quoi »), `docs/contrats_interfaces.md` (signatures entre rôles), `docs/api_rest.md`, `docs/mcp_tools.md`, **`docs/uml.md` (UML de classes, séquences, architecture)** et les journaux `docs/notes_roleN.md`.

---

## 2. Résumé de la Semaine 4

**Objectif de la semaine : finaliser, démontrer et défendre.** La chaîne complète fonctionnait depuis la Semaine 3. La Semaine 4 a servi à stabiliser `main`, à refaire la démonstration en partant de zéro et à produire les livrables.

**Démonstration refaite de zéro dans Docker** (8 décembre, base et blockchain vides) :

```
docker compose down -v → up -d --build (8 services) → run --rm simulate
→ 33 600 paquets signés HMAC → 244 événements → agent COMPLETED, 4 outils via MCP
→ pointe 98,3 % ramenée à 40,5 % → reçu au bloc 36, verify_tx 7/7
→ NetMeteringSettlement (PENDING) + CarbonCredit (14,04 kg de CO₂), lus par l’API REST
```

- **Rôle 1 :** `main` à jour (`Alibranch` → `testmain` → `main`) ; `TriggerUrgentAudit` renvoie le `tx_hash` d’un reçu réutilisé ; démonstration de zéro et défaut du dashboard dans Docker corrigé ; slides `.pptx` et `.pdf` ; captures ; script de la vidéo ; script de l’archive ; `.env` partagé complété.
- **Rôle 2 :** ✍️ *À compléter (Mohamed).*
- **Rôle 3 :** ✍️ *À compléter (Adem).*
- **Rôle 4 :** ✍️ *À compléter (Mouin).*
- **Rôle 5 :** démonstration on-chain prête à filmer (`contracts/demo_onchain.py` : reçu de l'agent vérifié 7/7, fraude refusée par `InvalidProof` sans émission, nouvel essai sans double émission) ; slide 13 refaite (« ce qui est ZK et ce qui ne l'est pas ») et nouvelle slide 14 (règlement on-chain) ; réponse de défense sur la cérémonie locale ; 3 tests ; Foundry et pipeline ZK relancés.

**Tests : 280 automatisés, 0 échec** (276 en Semaine 3, plus le test du reçu réutilisé et 3 tests de la démonstration on-chain ; détail au § 5.2).

**Reste à faire avant la remise (§ 8) :** enregistrement de la vidéo, construction de l’archive, parties des Rôles 2 à 4 de ce rapport.

---

## 3. Avancement par rôle

| Rôle | Fait en Semaine 4 | Reste |
|---|---|---|
| **1 — Ali** | Fusion dans `testmain` puis `main` ; `TriggerUrgentAudit` : `tx_hash` d’un reçu réutilisé (lu dans `parsed_intent_json`), avec un test ; démonstration de zéro dans Docker, vérifiée de la détection jusqu’à l’API REST ; correctif du mot de passe du dashboard dans `docker-compose.yml` ; slides (19, avec notes de l’orateur) ; captures du dashboard et diagrammes UML en PNG ; `livrables/script_video.md` ; `livrables/make_archive.ps1` ; `.env` partagé aligné sur `.env.example` | Enregistrer la vidéo avec l’équipe ; construire l’archive ; installation de zéro sur une seconde machine |
| **2 — Mohamed** | ✍️ *À compléter* (prévu : captures de l’API, segment vidéo `darja-intent` → `tx_hash` ; secondaire : validation d’un planning, recalcul des règlements `PENDING`, tests du serveur MCP) | ✍️ |
| **3 — Adem** | ✍️ *À compléter* (prévu : exécutions darija visibles pour l’auditeur dans GraphQL, console branchée sur `darja-intent` avec délai de 120 s, alerte Telegram de bout en bout, temps réel, captures) | ✍️ |
| **4 — Mouin** | ✍️ *À compléter* (prévu : cas `COMPLETED` et `ESCALATED` enregistrés pour la vidéo, préparation de la défense) | ✍️ |
| **5 — Mahdi** | `contracts/demo_onchain.py` (`--latest` : reçu de l’agent, de la base jusqu’à la chaîne ; `--full` : fraude refusée, règlement, 7/7, nouvel essai) ; vérifié dans Docker de zéro ; slides 13 et 14, mise à jour des slides 17 et 18, PDF régénéré ; réponse sur la cérémonie locale (notes de la slide 13, `notes_role5.md`) ; 3 tests ; 19 Foundry + 19 Python relancés | Enregistrer sa voix sur le segment 5:00–6:15 |

---

## 4. Détail des changements de la Semaine 4

### 4.1 Rôle 1 — Ali : stabilisation, démonstration, livrables

**Fusion.** `Alibranch` (toutes les branches réunies en Semaine 3, dont `mouin-final`) a été fusionnée dans `testmain`, puis dans `main`. La branche `WEEK4-Build_(same_as_main)` en est la copie.

**`TriggerUrgentAudit` et reçu réutilisé.** Un reçu on-chain est lié (OneToOne) à la première exécution qui l’a créé. Quand un audit urgent tombe sur une période déjà réglée, le contrat refuse un second règlement : l’agent réutilise le reçu existant et recopie son `tx_hash` dans `parsed_intent_json` de la nouvelle exécution. Le serveur gRPC ne lisait que le reçu rattaché et renvoyait un `tx_hash` vide. Il lit maintenant aussi `parsed_intent_json["tx_hash"]` (`grpc_service/server.py`).

| Vérification | Résultat |
|---|---|
| Nouveau test `test_reused_receipt_tx_hash_is_read_from_parsed_intent` | Deux exécutions, un seul reçu ; le même `tx_hash` est renvoyé les deux fois |
| En réel, dans Docker (`test_audit_client.py`) | TOZ-001 → exécution 2 sur la même période → `COMPLETED`, `tx_hash = 0x42cc0a26…` (vide en Semaine 3) ; KEB-001 → `NO_CRITICAL_ANOMALY` ; XXX-999 → `UNKNOWN_NODE` |

**Démonstration de zéro dans Docker** (8 décembre) : `docker compose down -v` (base, Anvil et n8n effacés), puis `up -d --build`, puis `run --rm simulate`.

| Étape | Résultat |
|---|---|
| `up -d --build` | 8 services démarrés ; le service `init` applique les migrations et le seed (4 feeders, 4 coopératives, 3 tarifs, 7 comptes, 10 nœuds) |
| Simulateur → gRPC | 33 600 / 33 600 paquets **signés HMAC** acceptés |
| Détection | 42 surcharges feeder + 202 anomalies de nœud = 244 événements (identique aux Semaines 2 et 3) |
| Contrat | Déployé automatiquement à `0xe7f1725E…`, l’adresse attendue par `.env.example` |
| Agent (anomalie 37, Feeder-TOZ-01) | `COMPLETED`, confiance 0,9 ; 4 outils en `mode = mcp`, aucun stub ; 2 `PumpSchedule` PROPOSED (TOZ-001 10 h–12 h, TOZ-002 12 h–14 h UTC) |
| Blockchain | Reçu au bloc 36 ; `verify_tx.py` **7 contrôles sur 7**, dont `groth16_proof_valid` et `commitment_matches_db` ; 14 040 g de TSCO2 |
| Règlement et crédit | Règlement n° 1 TOZ-001 `PENDING`, relié au reçu ; crédit carbone 30 kWh × 0,468 = **14,04 kg** de CO₂ |
| API REST (`auditeur_tozeur`) | `GET /api/v1/settlements/` et `/zk-receipts/` : 200 ; le règlement porte son `tx_hash` et son crédit carbone |
| Dashboard | Les 6 onglets s’affichent après le correctif ci-dessous (captures dans `livrables/captures/`) |

**Défaut trouvé pendant la démonstration.** Dans Docker, le dashboard s’arrêtait sur « DASHBOARD_PASSWORD est absent du fichier .env » : le `.env` partagé de l’équipe n’avait pas cette clé. Correctif dans `docker-compose.yml` : `DASHBOARD_PASSWORD` prend par défaut `SEED_USER_PASSWORD`, puis le mot de passe de démonstration du seed. Le `.env` partagé a aussi été complété avec les 7 clés qui manquaient par rapport à `.env.example` (`SEED_USER_PASSWORD`, `AGENT_MCP_MODE`, `AGENT_CHECKPOINT`, `API_BASE_URL`, `DASHBOARD_USER`, `DASHBOARD_PASSWORD`, `DARJA_INTENT_URL`).

**Livrables** (dossier `livrables/`) :

| Fichier | Contenu |
|---|---|
| `SolarSouk-STEG_Track7_slides.pptx` et `.pdf` | 19 slides avec notes de l’orateur (20 après l’ajout de la slide 14 par le Rôle 5, § 4.5) : problème, chaîne, rôles, architecture, matrice des protocoles, UML de classes, séquence, graphe de l’agent, ML (précision, rappel, F1), sécurité gRPC, résultats de la démonstration, blockchain et ZK, captures du dashboard, tests, barème, limites |
| `captures/` | 6 onglets du dashboard ; diagrammes UML rendus depuis `docs/uml.md` |
| `script_video.md` | Déroulé de la vidéo (8 à 9 minutes) : segment et texte de chaque rôle, commandes prêtes à copier |
| `make_archive.ps1` | Construit l’archive de remise : fichiers suivis par git et nouveaux fichiers non ignorés (jamais `.env`, `node_modules`, `.venv`), vérifie les slides, prévient si la vidéo manque. Essai à blanc : 127 fichiers, aucun secret |

**Documentation.** `docs/uml.md` (comportement de `TriggerUrgentAudit` sur une période déjà réglée) ; `docs/notes_role1.md` (journal de la Semaine 4, questions de défense) ; `docs/README_WEEK3.md` (rapport de la Semaine 3 conservé).

**Fichiers :** `grpc_service/server.py`, `backend/tunisovereign_core/test_grpc_service.py`, `docker-compose.yml`, `docs/uml.md`, `docs/notes_role1.md`, `docs/README_WEEK3.md`, `livrables/`, `README.md`.

### 4.2 Rôle 2 — Mohamed : API REST, permissions, MCP

> ✍️ **À compléter par Mohamed.** Prévu au § 8 de la Semaine 3 :
> - [ ] Captures de l’API pour les slides ; segment de la vidéo (`darja-intent` → `tx_hash`).
> - [ ] *(Secondaire)* Validation d’un planning par l’auditeur ; recalcul des règlements `PENDING` ; tests automatiques du serveur MCP ; `darja-intent` asynchrone ; limite de débit.
>
> Pour chaque point : ce qui a été fait, fichiers, tests, résultat vérifié, ce qui n’est pas fait.

### 4.3 Rôle 3 — Adem : GraphQL, dashboard, n8n, temps réel

> ✍️ **À compléter par Adem.** Prévu au § 8 de la Semaine 3 :
> - [ ] GraphQL : exécutions darija visibles pour l’auditeur (réutiliser `agent_runs_visible_to`), avec un test.
> - [ ] Console du dashboard branchée sur `darja-intent`. Côté `.env`, `DARJA_INTENT_URL=/api/v1/darja-intent/` est maintenant renseigné (Rôle 1) ; reste le délai d’attente, à passer de 30 s à 120 s (`dashboard/streamlit_command_center.py`, appel `requests.post` de la console).
> - [ ] Alerte Telegram testée de bout en bout depuis `agent_trigger.py` (pas seulement avec `curl`).
> - [ ] Temps réel (Django Channels : WebSockets ou SSE) : graphes de charge en direct.
> - [ ] Captures des 6 onglets et de l’alerte Telegram (les captures des onglets sont déjà dans `livrables/captures/`).

### 4.4 Rôle 4 — Mouin : l’agent

> ✍️ **À compléter par Mouin.** Prévu au § 8 de la Semaine 3 :
> - [ ] Enregistrer pour la vidéo un cas `COMPLETED` (jusqu’au crédit carbone) et un cas `ESCALATED`.
> - [ ] Préparation de la défense : graphe, boucle d’auto-correction, rôle limité du LLM, pont MCP.
>
> Le correctif gRPC du Rôle 1 (§ 4.1) utilise la clé `parsed_intent_json["tx_hash"]` écrite par l’agent : à mentionner si utile.

### 4.5 Rôle 5 — Mahdi : démonstration on-chain, slides, défense

**Démonstration pour la vidéo : `contracts/demo_onchain.py`.** Le script appelle les fonctions existantes (`prove_green_origin`, `settle_on_chain`, `verify_settlement_tx`, `verify_opening`) et raconte le résultat à l’écran. Il ne modifie ni le contrat, ni le circuit, ni les contrats d’interface.

| Commande (dans Docker) | Ce qu’elle montre |
|---|---|
| `docker compose exec web python contracts/demo_onchain.py --latest` | Dernier reçu écrit par l’agent : ce que contient la base (exécution, reçu, règlement, crédit carbone, aucun secret stocké), puis la vérification sur la chaîne, sans lire la base (7 contrôles), puis ce qui est ZK et ce qui ne l’est pas |
| `... demo_onchain.py --full` | Toute la chaîne du Rôle 5 sans l’agent : preuve ; **fraude** (CO₂ doublé avec la même preuve) refusée par `InvalidProof`, aucun token émis ; règlement ; 7/7 ; nouvel essai → même `tx_hash` ; ouverture sélective pour un auditeur ; green > quota refusé |
| `... demo_onchain.py --tx 0x<tx_hash> --commitment 0x<commitment>` | La vérification d’un reçu précis ; option `--json` pour le rapport complet |

**Vérifié dans Docker, de zéro** (8 décembre, base et Anvil neufs, puis `run --rm simulate`) :

| Vérification | Résultat |
|---|---|
| `--latest` | Exécution 1 `COMPLETED`, TOZ-001 ; reçu au bloc 139 ; règlement n° 1 `PENDING` ; crédit 30 kWh × 0,468 = 14,04 kg ; aucun secret dans `public_inputs_json` ; **7 contrôles sur 7** ; 14 040 g de TSCO2 ; les tokens publics redonnent 30,000 kWh (limite 1, chiffrée) |
| `--full` | Preuve en ~2 s ; CO₂ doublé → `InvalidProof()`, 0 token ; règlement de 14 040 g ; 7/7 ; nouvel essai → même `tx_hash`, pas de double émission ; ouverture sélective acceptée, valeur +1 kWh refusée ; 121 kWh pour un quota de 120 refusé |

Sorties complètes : `livrables/captures/role5_demo_latest.txt` et `role5_demo_full.txt`. Le segment 5:00–6:15 de `livrables/script_video.md` utilise `--latest` (et `--full` en option).

**Trouvé en testant.** Avec un CO₂ multiplié par 5, le contrat refusait par `BoundViolated` (borne publique quota × facteur, contrôlée avant la preuve), pas par la preuve. La démonstration double donc le CO₂ (sous la borne) pour montrer que c’est bien la preuve Groth16 qui refuse ; le script affiche la raison exacte du refus.

**Slides** (`livrables/SolarSouk-STEG_Track7_slides.pptx` et `.pdf`, 19 → 20 slides) :
- **Slide 13** refaite : tableau Propriété / Statut / Pourquoi (green ≤ quota et montant de tokens **prouvés** ; kWh verts et sel **cachés** dans la preuve ; kWh verts **déductibles** des tokens publics ; nœud, période, quota, facteur **publics** ; cérémonie locale = **limite**). La première version classait la preuve parmi « ce qui reste privé » : elle est maintenant présentée comme ce qu’elle est, une propriété prouvée.
- **Slide 14** (nouvelle) : « Règlement on-chain : le contrat ne croit que la preuve » (3 contrôles avant émission, idempotence, 0 token pour une preuve falsifiée, 38 tests).
- **Slides 17 et 18** : 280 tests, barre du Rôle 5 à 38 ; ligne Blockchain + ZK du barème. Les numéros de page sont automatiques ; le script de la vidéo renvoie aux nouveaux numéros.

**Réponse de défense sur la cérémonie locale** (notes de la slide 13 et `docs/notes_role5.md`) : la cérémonie ne change rien au caractère zero-knowledge ; elle protège contre la **fabrication** de fausses preuves par celui qui a généré les clés. Pour la démo, cela suffit : Anvil est local, les tokens n’ont pas de valeur, l’operator est le seul acteur de confiance, et le contrat borne de toute façon les tokens (CO₂ ≤ quota × facteur). En production : *Powers of Tau* public pour la phase 1, puis `snarkjs zkey contribute` par la STEG, les coopératives et l’auditeur ; un seul participant honnête suffit.

**Tests.** 3 nouveaux tests dans `contracts/test_zk_pipeline.py` (démonstration complète sur Anvil, `tx_hash` inconnu jamais présenté comme vérifié, kWh verts déduits des tokens publics). Relancés le 8 décembre : pipeline ZK **19 / 19**, Foundry **19 / 19**.

**Fichiers :** `contracts/demo_onchain.py` (nouveau), `contracts/test_zk_pipeline.py`, `livrables/SolarSouk-STEG_Track7_slides.pptx` et `.pdf`, `livrables/script_video.md`, `livrables/captures/role5_demo_*.txt`, `docs/notes_role5.md`, `README.md`.

---

## 5. Résultats de contrôle et tests

### 5.1 Chaîne complète

Voir le § 4.1 : chaîne refaite de zéro dans Docker le 8 décembre, de la télémétrie signée jusqu’au règlement et au crédit carbone lus par l’API REST, avec la transaction vérifiée 7 contrôles sur 7. La détection donne le même résultat qu’en Semaines 2 et 3.

| Contrôle | Résultat |
|---|---|
| Surcharges feeder (règle > 92 %) | 42 détectées ; précision 1,0, rappel 1,0 |
| Anomalies de nœud (IsolationForest) | 202 ; précision 0,88, rappel 0,79, **F1 = 0,83** |
| Répartition par type | `PUMP_MISALIGNED` 130 · `INVERTER_FAILURE` 29 · `SOC_INCONSISTENT` 28 · `VOLTAGE_OUT_OF_RANGE` 15 |
| Incidents CRITICAL | 21 incidents regroupés ; l’agent est lancé une fois par incident |

### 5.2 Tests automatisés

| Suite | Rôle | Tests | Résultat |
|---|---|---|---|
| `test_models_0002.py`, `test_detection_trigger.py`, `test_grpc_service.py`, `test_seed.py` | 1 | 13 + 23 + **13** + 4 | ✅ |
| `grpc_service/test_telemetry_hmac.py` | 1 | 7 | ✅ |
| `agent/skills/test_irradiance_forecaster.py` | 1 | 12 | ✅ |
| `test_auth.py`, `test_permissions.py`, `test_api_data.py`, `test_billing.py`, `test_api_week3.py` | 2 | 10 + 17 + 16 + 18 + 24 | ✅ |
| `test_graphql.py`, `test_graphql_week3.py`, `test_graphql_nplus1.py` | 3 | 27 | ✅ |
| `test_pump_optimizer.py`, `test_darja_parser.py`, `test_langgraph_agent.py`, `test_mcp_bridge.py`, `test_write_settlement.py` | 4 | 58 | ✅ |
| `contracts/test/TuniSovereignLedger.t.sol` (Foundry) | 5 | 19 | ✅ (relancés en Semaine 4) |
| `contracts/test_zk_pipeline.py` (dont 7 sur Anvil) | 5 | **19** | ✅ (relancés en Semaine 4) |
| **Total** | | **280** | **0 échec** |

Relancés le **8 décembre 2026** sur `main` (Windows, Python 3.14 ; PostgreSQL 16 et Anvil dans Docker) :
- `python manage.py test tunisovereign_core` : **165 tests** en 89 s ;
- tests sans base de l’agent, des skills et du HMAC : **77 tests** en 7 s ;
- Foundry : **19 tests** (Rôle 5, 8 décembre) ; pipeline ZK : **19 tests** en 167 s, dont les 3 nouveaux de la démonstration on-chain (Rôle 5, 8 décembre, Anvil).

> ✍️ Rôles 2 à 4 : ajouter ici les tests écrits en Semaine 4, puis mettre à jour le total.

---

## 6. Couverture du barème

| Critère | Points | Fin de la Semaine 3 | Fin de la Semaine 4 |
|---|---|---|---|
| Backend REST + GraphQL + gRPC | 3,5 | ✅ | ✅ `TriggerUrgentAudit` renvoie aussi le `tx_hash` d’un reçu réutilisé ; ✍️ GraphQL darija (Rôle 3) |
| Modèles, UML, authentification, rôles | 2,5 | ✅ | ✅ UML repris dans les slides (classes, séquence, architecture, graphe de l’agent) |
| Simulateur + ML | 2 | ✅ | ✅ Détection identique après une installation de zéro |
| Agent, MCP, Skills | 4 | ✅ | ✅ Agent réel via MCP dans Docker, de zéro ; ✍️ cas enregistrés (Rôle 4) |
| Blockchain + ZK | 1,5 | ✅ | ✅ Reçu vérifié 7/7, règlement et crédit carbone lus par l’API REST ; démonstration on-chain (fraude refusée par la preuve, sans émission) ; slides 13 et 14 |
| Dashboard, n8n, Docker, README | 1,5 | 🟡 | 🟡 Docker vérifié de zéro, dashboard corrigé dans Docker, README de la Semaine 4 ; ✍️ temps réel et console (Rôle 3) |
| Défense orale individuelle | 5 | 🟡 | 🟡 Slides avec notes de l’orateur ; questions de défense dans chaque `notes_roleN.md` |

---

## 7. Décisions, risques et limites

**Décisions prises en Semaine 4**

| Décision | Détail |
|---|---|
| **`tx_hash` d’un reçu réutilisé** | Le serveur gRPC lit `parsed_intent_json["tx_hash"]` quand l’exécution n’a pas de reçu rattaché. Pas de changement de modèle : le lien OneToOne entre reçu et première exécution est conservé |
| **Mot de passe du dashboard dans Docker** | Valeur par défaut dans `docker-compose.yml` (celle des comptes du seed) : un `.env` incomplet n’arrête plus la démonstration |
| **Données de démonstration hors de `up`** | `docker compose up` démarre tous les services ; les données viennent de `run --rm simulate`, qui lance l’agent réel (~1 min, une transaction). On évite ainsi une transaction à chaque démarrage |
| **Slides générées depuis le dépôt** | Diagrammes rendus depuis le Mermaid de `docs/uml.md`, captures prises sur la démonstration de zéro : les slides montrent l’état réel de `main` |
| **Démonstration on-chain par script** | `demo_onchain.py` plutôt que le JSON brut de `verify_tx.py` : lisible à l’écran, montre aussi la base, la fraude refusée et la limite ZK. Aucun changement du contrat ni du circuit avant la remise |
| **Fraude montrée : CO₂ doublé** | Sous la borne publique quota × facteur, c’est la preuve Groth16 qui refuse (`InvalidProof`) ; au-delà, c’est la borne (`BoundViolated`). Les deux refus sont présentés comme deux barrières |
| ✍️ *Décisions des Rôles 2 à 4* | *À compléter* |

**Risques et limites**

| Risque | Parade |
|---|---|
| Vidéo pas encore enregistrée | Script prêt (`livrables/script_video.md`) ; l’archive prévient si le `.mp4` manque |
| Alerte Telegram non vérifiée sur la machine du Rôle 1 (workflow n8n non importé : HTTP 404) | La détection n’est pas bloquée. ✍️ Rôle 3 : test de bout en bout depuis `agent_trigger.py` |
| La console du dashboard attend 30 s, l’agent répond en 20 s à 1 min | ✍️ Rôle 3 : délai à 120 s |
| Temps réel (WebSockets ou SSE) non fait | ✍️ Rôle 3 |
| `docker compose down -v` efface aussi les données n8n | Réimporter le workflow et l’identifiant Telegram avant d’enregistrer (voir le script de la vidéo) |
| Installation de zéro vérifiée sur une seule machine | Refaite sur la machine du Rôle 5 (8 décembre) : chaîne complète et 7/7. Un PostgreSQL Windows qui occupe déjà le port 5432 empêche `db` de démarrer : arrêter ce service, ou exposer `db` sur un autre port par un fichier d’override |
| Données simulées | F1, pointe de Tozeur et crédits carbone sont mesurés sur nos propres données : à présenter comme une démonstration |

---

## 8. Livrables et remise

| Livrable | Responsable | État |
|---|---|---|
| Code sur `main` (copie `WEEK4-Build_(same_as_main)`) | Tous | ✅ ; ✍️ derniers ajouts des Rôles 2 à 5 |
| Slides `.pptx` et `.pdf` (`livrables/`) | Rôle 1 (assemblage), chaque rôle pour sa partie | ✅ 20 slides ; Rôle 5 : slides 13 et 14 faites ; ✍️ relecture des Rôles 2 à 4 |
| Captures (`livrables/captures/`) | Rôle 1 (dashboard, UML) ; Rôle 5 (sorties de la démo on-chain) ; ✍️ API (Rôle 2), Telegram (Rôle 3) | 🟡 |
| Vidéo `.mp4`, 5 à 10 min | Tous, d’après `livrables/script_video.md` | ⬜ |
| Archive de remise | Rôle 1 : `.\livrables\make_archive.ps1 -Section "<section>" -Group "<numéro>"` | ⬜ après la vidéo |
| Rapport de la Semaine 4 (ce README) | Rôle 1 ; Rôle 5 fait ; ✍️ § 2 à 4 et 7 pour les Rôles 2 à 4 | 🟡 |

**Objet du message de remise :** `[DS22026-2027-Track#7]SolarSouk-STEG-[Section]-[GroupNumber&Members]` (affiché par `make_archive.ps1`).

**Après la remise :** soutenances individuelles du 9 au 11 décembre. Chaque membre relit son journal `docs/notes_roleN.md` et la section « Pour la défense ».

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
| Pourquoi l’agent écrit-il le règlement sans le calculer ? | Une table, un seul écrivain : l’agent écrit, mais la facture vient de `billing.py` (Rôle 2) et le CO₂ de la preuve ZK (Rôle 5). |
| Pourquoi `TriggerUrgentAudit` lit-il `parsed_intent_json` ? | Le reçu reste lié à sa première exécution (OneToOne) et le contrat refuse un second règlement de la même période ; l’agent recopie le `tx_hash` dans la nouvelle exécution, et l’auditeur obtient toujours la preuve on-chain. |
| Pourquoi refaire la démonstration avec `down -v` ? | Pour que la base et la blockchain repartent ensemble : un reçu d’une ancienne chaîne serait « Non vérifiable ». Cela a aussi révélé le défaut du mot de passe du dashboard, corrigé avant la remise. |
| Votre preuve est-elle vraiment zero-knowledge ? | La preuve Groth16 oui ; mais le montant public de tokens permet de recalculer les kWh verts, et la cérémonie est locale (`contracts/ZK_DESIGN.md`, § 4). |
| Pourquoi pas de cérémonie à plusieurs participants ? | La cérémonie ne touche pas au zero-knowledge, elle empêche de forger des preuves. Sur Anvil, sans valeur réelle et avec un operator unique de confiance, une cérémonie locale suffit ; le contrat borne de toute façon les tokens. En production : *Powers of Tau* public et contributions de la STEG, des coopératives et de l’auditeur (un seul honnête suffit). |
| Que se passe-t-il si on gonfle les crédits carbone ? | Au-delà de quota × facteur : `BoundViolated`. En dessous : le CO₂ est un signal public de la preuve, la changer l’invalide (`InvalidProof`). Aucun token n’est émis ; montré par `demo_onchain.py --full`. |
| Comment le dashboard sait-il qu’un reçu est vrai ? | `verify_tx.py` relit la transaction sur la chaîne, en extrait la preuve et la fait revérifier par le vérificateur du contrat (appel en lecture) : 7 contrôles, sans faire confiance à la base. |
| ✍️ *Questions propres aux Rôles 2 à 4* | *À compléter* |

---

## Annexes

### Annexe A — Démarrer et reproduire

**Prérequis :** Docker Desktop lancé ; `.env` à la racine (copie du `.env` partagé de l’équipe, ou de `.env.example`, jamais commité) avec au moins `GROQ_API_KEY`, `TELEMETRY_HMAC_KEY` et `GRID_EMISSION_FACTOR_KG_CO2_PER_KWH`.

**Tout dans Docker (démonstration).**

```bash
docker compose down -v                # optionnel : repartir d'un état propre (⚠️ efface base, Anvil et n8n)
docker compose up -d --build          # db, redis, anvil, init (migrations + seed), web, grpc, dashboard, n8n
docker compose run --rm simulate      # 7 jours signés HMAC, détection, 1 exécution de l'agent réel
```

Puis : API `http://localhost:8000/api/v1/`, GraphQL `http://localhost:8000/graphql/`, dashboard `http://localhost:8501`, n8n `http://localhost:5678` (importer `workflows/solarsouk_n8n_critical_alert.json`, ajouter l’identifiant Telegram, activer).

**Vérifier la chaîne (dans les conteneurs).**

```bash
docker compose exec grpc python grpc_service/test_audit_client.py                        # TriggerUrgentAudit
docker compose exec web python contracts/verify_tx.py 0x<tx_hash> --commitment 0x<commitment>
docker compose exec web python contracts/demo_onchain.py --latest                         # Rôle 5 : dernier reçu de l'agent, base puis chaîne
docker compose exec web python contracts/demo_onchain.py --full                           # Rôle 5 : fraude refusée, règlement, 7/7, nouvel essai
```

Sous Git Bash, préfixer par `MSYS_NO_PATHCONV=1` les commandes qui contiennent un chemin `/app/...`.

**Ports utilisés** (tous sur `127.0.0.1`) : PostgreSQL 5432 · Redis 6379 · API 8000 · dashboard 8501 · Anvil 8545 · n8n 5678 · gRPC 50051.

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

**Archive de remise.**

```powershell
.\livrables\make_archive.ps1 -Section "<section>" -Group "<numéro du groupe>"
```

### Annexe B — Structure du dépôt

| Dossier ou fichier | Contenu | Propriétaire | État fin Semaine 4 |
|---|---|---|---|
| `backend/tunisovereign_core/` (`models.py`, `migrations/`, `ml_anomaly.py`, `agent_trigger.py`, commandes) | Modèles, ML, détection, déclenchement de l’agent, alerte n8n | Rôle 1 | ✅ |
| `backend/tunisovereign_core/api_rest.py`, `billing.py`, `permissions.py` | API REST, facture, permissions | Rôle 2 | ✅ ✍️ |
| `backend/tunisovereign_core/schema_graphql.py` | GraphQL | Rôle 3 | ✅ ✍️ |
| `grpc_service/`, `protos/`, `simulator/` | gRPC (HMAC, audit urgent), simulateur | Rôle 1 | ✅ |
| `agent/langgraph_agent.py`, `agent/mcp_bridge.py`, `agent/llm.py` | Agent LangGraph, pont MCP, LLM, règlement et crédit carbone | Rôle 4 | ✅ ✍️ |
| `agent/skills/` | Prévision (Rôle 1), optimiseur et darja (Rôle 4), preuve ZK (Rôle 5) | Rôles 1, 4, 5 | ✅ |
| `mcp_server/` | Serveur SolarGridMCP | Rôle 2 | ✅ ✍️ |
| `contracts/` | Contrat, vérificateur, circuit ZK, client web3, vérification de `tx_hash`, démonstration on-chain (`demo_onchain.py`) | Rôle 5 | ✅ |
| `dashboard/` | `streamlit_command_center.py` (6 onglets) ; `check_graphql.py` (page d’essai) | Rôle 3 | ✅ ✍️ |
| `workflows/` | `solarsouk_n8n_critical_alert.json` (alerte Telegram sur CRITICAL) | Rôle 3 | ✅ |
| `Dockerfile`, `docker-compose.yml`, `.env.example` | Image (Python + Node), services, configuration | Rôle 1 | ✅ |
| `livrables/` | Slides, captures, script de la vidéo, script de l’archive | Rôle 1 (assemblage), tous | 🟡 vidéo à ajouter |
| `docs/` | `models.md`, `contrats_interfaces.md`, `api_rest.md`, `mcp_tools.md`, `uml.md`, `notes_role1.md` à `notes_role5.md`, `README_WEEK3.md` | Tous | ✅ |

### Annexe C — Conformité à l’énoncé officiel (Track 7)

| Exigence de l’énoncé | Réf. | État | Situation |
|---|---|---|---|
| Skills `IrradianceAndLoadForecasterSkill`, `PumpPeakShavingOptimizerSkill`, `ZKGreenEnergyOriginProverSkill` et serveur `SolarGridMCP` | § 3 | ✅ | Les 3 skills sont réelles, appelées via MCP |
| Périmètre : 4 gouvernorats, surcharge > 92 %, pompes 10 h–15 h | § 3 | ✅ | Repris tels quels |
| REST (DRF) : cooperatives, telemetry, anomalies, zk-receipts, darja-intent ; inscription et connexion | 1.1 | ✅ | Tous livrés ; règlements et reçus relus après la démonstration de zéro |
| GraphQL (Strawberry) imbriqué avec DataLoader | 1.2 | 🟡 | Imbriqué et filtré par rôle ; N+1 évité par préchargement, sans DataLoader |
| gRPC (proto3) : flux client, signature HMAC | 1.3 | ✅ | 33 600 mesures signées ; paquets falsifiés rejetés ; `TriggerUrgentAudit` renvoie toujours le `tx_hash` |
| Temps réel (WebSockets ou SSE) | § 1, 6.1 | ⬜ ✍️ | Rôle 3 |
| Modèles Django fidèles aux UML de classes et de séquence | 2.1 | ✅ | 12 modèles ; `docs/uml.md` et slides |
| JWT avec rôle, gouvernorat et portefeuille ; permissions ; secrets dans `.env` | 2.2 | ✅ | |
| Simulateur : motifs diurnes, injection d’anomalies reproductible | 3.1 | ✅ | Même détection après une installation de zéro |
| ML : IsolationForest intégré à Django, précision, rappel, F1 | 3.2 | ✅ | F1 = 0,83 ; tests automatisés |
| Agent LangGraph cyclique (ReAct + Plan-and-Solve), checkpointing PostgreSQL, Groq ou Ollama | 4.1 | ✅ | Boucle d’auto-correction (3 tours), `PostgresSaver`, Groq |
| Serveur MCP : au moins 2 ressources et 2 outils | 4.2 | ✅ | 2 ressources, 6 outils |
| Au moins 3 classes Skill réutilisables, testées | 4.3 | ✅ | 4 skills (+ darja) |
| Contrat Solidity déployé via Web3.py, `tx_hash` stocké dans Django | 5.1 | ✅ | Déployé automatiquement sur un Anvil neuf ; vérifié 7/7 |
| Preuve de conformité au quota sans fuite de données | 5.2 | ✅ | Groth16 ; limites documentées |
| Dashboard : carte, graphes, trace de l’agent, console, vérificateur ; n8n | 6.1 | 🟡 ✍️ | 6 onglets et n8n ; console à finaliser (délai) ; graphes non temps réel |
| `docker compose up` seul ; README d’architecture | 6.2 | ✅ | Tous les services démarrent avec `up`, vérifié de zéro ; données de démo par `run --rm simulate` ; architecture dans `docs/uml.md` |
| Remise : code, slides, vidéo | § 7.1 | 🟡 | Code et slides prêts ; vidéo et archive à faire (§ 8) |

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
| **OneToOne** | Lien où un objet en désigne exactement un autre (ici : un reçu, une exécution) |
| **Plan-and-Solve** | L’agent rédige d’abord un plan, puis l’exécute étape par étape |
| **Stub** | Version provisoire d’une fonction qui respecte sa signature |
| **ZK (zero-knowledge)** | Preuve qu’une affirmation est vraie sans révéler la donnée secrète |
