# Diagrammes UML et architecture : SolarSouk-STEG (Track 7)

Mainteneur : Rôle 1. Diagrammes en Mermaid (rendus par GitHub et VS Code ; export PNG/SVG pour les slides sur https://mermaid.live).
Ils sont alignés sur le code au 7 décembre 2026 : `backend/tunisovereign_core/models.py`, `agent/langgraph_agent.py`, `grpc_service/server.py`, `docker-compose.yml`.

1. [Diagramme de classes](#1-diagramme-de-classes)
2. [Séquence : de l'anomalie au reçu on-chain](#2-séquence--de-lanomalie-au-reçu-on-chain)
3. [Séquence : commande en darija](#3-séquence--commande-en-darija)
4. [Graphe de l'agent LangGraph](#4-graphe-de-lagent-langgraph)
5. [Architecture](#5-architecture)

---

## 1. Diagramme de classes

12 modèles Django dans une seule application (`tunisovereign_core`). Les types sont ceux de la base (PostgreSQL). Argent en millimes entiers, horodatages en UTC.

```mermaid
classDiagram
    direction LR

    class StakeholderUser {
        <<AbstractUser>>
        +Role role
        +Governorate governorate
        +str wallet_address
        +str preferred_dialect
    }
    class Feeder {
        +str name «unique»
        +Governorate governorate
        +float capacity_kw «> 0»
        +datetime created_at
    }
    class CooperativeUnit {
        +UUID id «pk»
        +str name
        +Governorate governorate
        +str track_domain
        +float daily_quota_limit «kWh/jour»
        +str contract_address
    }
    class ResourceNodePlot {
        +str node_code «unique, ex. TOZ-001»
        +SiteType site_type
        +float installed_kwp
        +float battery_capacity_kwh
        +bool has_pump
        +float pump_rated_kw
        +bool is_pump_dispatch_active
    }
    class Tariff {
        +str name
        +TimeBand time_band
        +int start_hour
        +int end_hour
        +int buy_price_millimes_kwh
        +int sell_price_millimes_kwh
        +date valid_from
        +date valid_to
    }
    class TelemetryReading {
        +datetime timestamp «UTC, index»
        +MetricType metric_type
        +float value
        +Protocol ingestion_protocol
        +bool is_injected_anomaly «vérité terrain, jamais lue par le ML»
    }
    class AnomalyAndForecastEvent {
        +datetime reading_timestamp
        +datetime detected_at
        +AnomalyType anomaly_type
        +Severity severity
        +float isolation_forest_score «null pour la règle feeder»
        +float forecasted_deficit_24h
        +str model_version
    }
    class AgentLoopExecution {
        +str thread_id «clé du checkpointing»
        +str trigger_source
        +Status status
        +int retry_count «≤ 3»
        +str darja_transcript
        +JSON parsed_intent_json
        +JSON mcp_tools_invoked
        +JSON skills_executed
        +str final_recommendation
        +float confidence_score «0 à 1»
    }
    class PumpSchedule {
        +datetime start
        +datetime end «> start»
        +float planned_kw «≥ 0»
        +ScheduleStatus status
    }
    class OnChainZKReceipt {
        +str zk_commitment_hash «unique»
        +JSON public_inputs_json «preuve Groth16»
        +str tx_hash «unique»
        +int block_number
        +str network_name
        +bool is_verified_on_chain
    }
    class NetMeteringSettlement {
        +datetime period_start
        +datetime period_end
        +float imported_kwh
        +float exported_kwh
        +int import_cost_millimes
        +int export_credit_millimes
        +int net_amount_millimes «= import - export»
        +SettlementStatus status
    }
    class CarbonCredit {
        +float green_kwh
        +float co2_avoided_kg
        +float emission_factor_kg_per_kwh «copié : reproductible»
    }

    StakeholderUser "1" --> "*" ResourceNodePlot : owner
    CooperativeUnit "1" *-- "*" ResourceNodePlot : nodes
    Feeder "1" o-- "*" ResourceNodePlot : nodes (PROTECT)
    ResourceNodePlot "1" *-- "*" TelemetryReading : readings
    ResourceNodePlot "0..1" <-- "*" AnomalyAndForecastEvent : node
    Feeder "0..1" <-- "*" AnomalyAndForecastEvent : feeder
    AnomalyAndForecastEvent "0..1" <-- "*" AgentLoopExecution : anomaly (SET_NULL)
    AgentLoopExecution "1" -- "0..1" OnChainZKReceipt : zk_receipt
    AgentLoopExecution "0..1" <-- "*" PumpSchedule : agent_execution
    ResourceNodePlot "1" *-- "*" PumpSchedule : pump_schedules
    ResourceNodePlot "1" <-- "*" NetMeteringSettlement : node (PROTECT)
    NetMeteringSettlement "0..1" -- "0..1" OnChainZKReceipt : zk_receipt
    NetMeteringSettlement "1" -- "0..1" CarbonCredit : carbon_credit (PROTECT)
```

**Énumérations** (`TextChoices`) :

| Énumération | Valeurs |
|---|---|
| `Role` | `COOP_MEMBER`, `REGIONAL_AUDITOR`, `NATIONAL_ADMIN`, `AGENT_SERVICE` |
| `Governorate` | `TOZEUR`, `KEBILI`, `TATAOUINE`, `SFAX` |
| `MetricType` | `GENERATION_KW`, `BATTERY_SOC`, `PUMP_LOAD_KW`, `VOLTAGE_V`, `GRID_NET_KW` |
| `AnomalyType` | `FEEDER_OVERLOAD`, `VOLTAGE_OUT_OF_RANGE`, `INVERTER_FAILURE`, `PUMP_MISALIGNED`, `SOC_INCONSISTENT` |
| `Severity` | `LOW`, `MEDIUM`, `CRITICAL` |
| `Status` (agent) | `RUNNING`, `COMPLETED`, `ESCALATED`, `FAILED` |
| `TimeBand` | `OFFPEAK` (22 h → 6 h, passe minuit), `DAY`, `PEAK` |

**Règles d'intégrité en base** (contraintes PostgreSQL, pas seulement en Python) : une anomalie a un `node` ou un `feeder` ; un règlement est unique par `(node, period_start, period_end)` et vérifie `net = import - export` ; `end > start` pour un planning et un règlement ; `capacity_kw > 0` ; facteur d'émission > 0.

**Classes de service** (hors base, pour la soutenance) :

```mermaid
classDiagram
    class TunisianTelemetryAnomalyEngine {
        -IsolationForest model
        +fit_and_evaluate_from_db() dict
        +detect_node_anomalies_from_db() list
    }
    class TelemetryIngestServicer {
        -bytes hmac_key
        +StreamTelemetry(stream TelemetryPacket) IngestAck
        +TriggerUrgentAudit(AuditRequest) AuditResponse
    }
    class agent_trigger {
        <<module>>
        +pending_critical_incidents() list
        +trigger_agent_on_critical(max_runs, log, run_agent) int
        +notify_n8n_critical(event) bool
    }
    class SolarGridMCP {
        <<serveur MCP, stdio>>
        +get_feeder_status(feeder_id)
        +get_cooperative_quota(coop_id)
        +forecast_peak_load(feeder_id, horizon_hours)
        +optimize_pump_schedule(feeder_id, forecast)
        +prove_green_origin(node_code, start, end, green_kwh, quota_kwh)
        +settle_on_chain(commitment_hash, public_inputs)
    }
    class TuniSovereignLedger {
        <<Solidity>>
        +settleGreenOrigin(proof, publicSignals)
        +transfer(to, amount)
        +retire(amount)
    }
    TelemetryIngestServicer ..> agent_trigger : même règle d'incident
    agent_trigger ..> SolarGridMCP : run_agent → appels d'outils
    SolarGridMCP ..> TuniSovereignLedger : settle_on_chain (web3.py)
    TunisianTelemetryAnomalyEngine ..> agent_trigger : anomalies CRITICAL
```

---

## 2. Séquence : de l'anomalie au reçu on-chain

Chaîne vérifiée le 7 décembre 2026 (exécution 11 : `COMPLETED`, confiance 0,9, transaction au bloc 211, `verify_tx.py` 7 contrôles sur 7).

```mermaid
sequenceDiagram
    autonumber
    participant SIM as Simulateur
    participant GRPC as Serveur gRPC
    participant DB as PostgreSQL
    participant DET as detect_anomalies
    participant TRG as agent_trigger
    participant AG as Agent LangGraph
    participant LLM as Groq
    participant MCP as SolarGridMCP
    participant ZK as snarkjs (Groth16)
    participant CH as Anvil + TuniSovereignLedger
    participant N8N as n8n → Telegram
    participant DASH as Dashboard Streamlit

    SIM->>GRPC: StreamTelemetry(flux de TelemetryPacket signés HMAC)
    GRPC->>GRPC: vérifie chaque signature HMAC-SHA256
    GRPC->>DB: bulk_create TelemetryReading (33 600)
    GRPC-->>SIM: IngestAck(accepted_count)

    DET->>DB: charge du feeder = Σ GRID_NET_KW
    DET->>DB: FEEDER_OVERLOAD si > 92 % (42, CRITICAL)
    DET->>DET: IsolationForest (sans is_injected_anomaly)
    DET->>DB: anomalies de nœud typées et notées (202)
    DET->>TRG: trigger_agent_on_critical(max_runs)
    TRG->>DB: incidents CRITICAL non traités (nœud/feeder × jour)

    TRG->>AG: run_agent(anomaly_id)
    AG->>DB: AgentLoopExecution (RUNNING, anomaly)
    AG->>LLM: plan (Plan-and-Solve)
    AG->>MCP: forecast_peak_load(feeder)
    MCP-->>AG: pic 98,3 %
    loop au plus 3 tentatives (horizon 24, 36, 48 h)
        AG->>MCP: optimize_pump_schedule(feeder, prévision)
        MCP-->>AG: plannings, pointe après
        AG->>AG: pointe ≤ 92 % et énergie ≤ quota ?
    end
    alt planning faisable
        AG->>MCP: prove_green_origin(nœud, période, green_kwh, quota_kwh)
        MCP->>ZK: preuve Groth16 (~3 s)
        ZK-->>MCP: commitment + preuve + carbon_credit
        AG->>MCP: settle_on_chain(commitment, public_inputs)
        MCP->>CH: transaction (preuve vérifiée on-chain, tokens TSCO2)
        CH-->>MCP: tx_hash, bloc
        AG->>DB: PumpSchedule (PROPOSED), OnChainZKReceipt (vérifié)
        AG->>LLM: explication pour les agriculteurs (chiffres contrôlés)
        AG->>DB: COMPLETED + recommandation
    else 3 échecs, quota dépassé ou preuve impossible
        AG->>DB: ESCALATED (auditeur) + planning PROPOSED
    end
    AG-->>TRG: execution_id
    TRG->>N8N: POST webhook (anomalie, feeder, pic %)
    N8N-->>N8N: severity == CRITICAL → message Telegram

    DASH->>DB: GraphQL (JWT, filtré par rôle)
    DASH->>CH: verify_settlement_tx(tx_hash, commitment)
    CH-->>DASH: 7 contrôles (dont preuve Groth16)
```

**À la demande** : `TriggerUrgentAudit(node_code)` (gRPC) lance la même étape 11 sur la dernière anomalie CRITICAL du nœud ou de son feeder, et renvoie `status` et `tx_hash`. Si la période était déjà réglée, le reçu existant reste rattaché à sa première exécution (OneToOne) : le serveur lit alors le `tx_hash` que l'agent a recopié dans `parsed_intent_json["tx_hash"]` (Semaine 4).

---

## 3. Séquence : commande en darija

```mermaid
sequenceDiagram
    autonumber
    actor U as Agriculteur / opérateur
    participant API as /api/v1/darja-intent (Rôle 2)
    participant AG as Agent LangGraph
    participant P as DarjaDialectParserSkill
    participant LLM as Groq
    participant MCP as SolarGridMCP
    participant DB as PostgreSQL

    U->>API: « 7arrek el pompe TOZ-002 fi Tozeur lil 9ayla »
    API->>AG: run_agent_from_text(texte)
    AG->>DB: AgentLoopExecution (Darja_Voice, sans anomalie)
    AG->>P: règles (arabizi, arabe, français)
    opt intention ou gouvernorat manquant
        P->>LLM: compléter (valeurs de la liste autorisée uniquement)
    end
    P-->>AG: SHIFT_PUMPS, TOZEUR, TOZ-002
    alt commande non comprise
        AG->>DB: ESCALATED (opérateur humain)
    else STATUS_QUERY
        AG->>MCP: forecast_peak_load → rapport d'état
    else SHIFT_PUMPS / OVERLOAD_ALERT
        AG->>MCP: même chaîne que la séquence 2 (optimiser, prouver, régler)
    end
    AG-->>API: execution_id
```

---

## 4. Graphe de l'agent LangGraph

Nœuds et transitions de `build_graph` (`agent/langgraph_agent.py`). L'état est sauvegardé dans PostgreSQL après chaque nœud (`PostgresSaver`, clé `thread_id`).

```mermaid
flowchart TD
    S((START)) -->|anomaly_id| LA[load_anomaly]
    S -->|texte darija| PD[parse_darja]
    PD -->|compris| PL[plan · LLM]
    PD -->|non compris| NU[not_understood]
    LA --> PL
    PL --> FC[forecast]
    FC -->|STATUS_QUERY| RS[report_status]
    FC --> OP[optimize]
    OP -->|pointe ≤ 92 %, quota OK| PR[prove · ZK]
    OP -->|pas de surcharge| ND[nothing_to_do]
    OP -->|non faisable, tentative < 3| RT[retry · horizon +12 h]
    OP -->|3 échecs ou quota dépassé| ES[escalate]
    RT --> FC
    PR -->|preuve OK| SE[settle · on-chain]
    PR -->|erreur| ES
    SE -->|tx OK| EX[explain · LLM]
    SE -->|erreur| ES
    NU --> EX
    RS --> EX
    ND --> EX
    ES --> EX
    EX --> E((END))
```

Garde-fous déterministes : le LLM ne décide ni du seuil de 92 %, ni du quota, ni des nouvelles tentatives, ni de l'escalade ; une explication qui perd les chiffres calculés est rejetée.

---

## 5. Architecture

Un seul `docker compose up -d --build` démarre tous les services ; `docker compose run --rm simulate` charge 7 jours de données de démo.

```mermaid
flowchart LR
    subgraph Terrain["Terrain (simulé)"]
        SIM["Simulateur<br/>7 jours, 10 nœuds<br/>anomalies injectées"]
    end

    subgraph Backend["Backend Django 6 (image solarsouk-app)"]
        GRPC["gRPC :50051<br/>StreamTelemetry (HMAC)<br/>TriggerUrgentAudit"]
        WEB["web :8000<br/>REST /api/v1 (DRF, JWT)<br/>GraphQL /graphql (Strawberry)"]
        ML["detect_anomalies<br/>règle 92 % + IsolationForest"]
        TRG["agent_trigger"]
    end

    subgraph IA["Agent (Rôle 4)"]
        AG["LangGraph<br/>ReAct + Plan-and-Solve"]
        MCP["SolarGridMCP<br/>(stdio)"]
        SK["Skills : prévision · optimiseur<br/>preuve ZK · darja"]
    end

    subgraph Chain["Blockchain (Rôle 5)"]
        ANVIL["Anvil :8545<br/>--state (persistant)"]
        SC["TuniSovereignLedger<br/>+ Groth16Verifier<br/>token TSCO2"]
    end

    DB[("PostgreSQL 16<br/>données + checkpoints")]
    GROQ["Groq (LLM)"]
    N8N["n8n :5678"]
    TG["Telegram"]
    DASH["Streamlit :8501<br/>carte, charge, anomalies,<br/>agent, on-chain, console"]

    SIM -->|gRPC proto3, flux client| GRPC
    GRPC --> DB
    ML --> DB
    ML --> TRG
    GRPC -->|audit urgent| AG
    TRG -->|run_agent| AG
    AG <-->|outils MCP| MCP
    MCP --> SK
    SK -->|web3.py| ANVIL
    ANVIL --- SC
    AG --> DB
    AG -->|HTTPS| GROQ
    TRG -->|webhook JSON| N8N
    N8N --> TG
    DASH -->|GraphQL + JWT| WEB
    DASH -->|verify_settlement_tx| ANVIL
    WEB --> DB
```

**Choix des protocoles** (matrice pour les slides) :

| Échange | Protocole | Pourquoi |
|---|---|---|
| Compteurs → plateforme | gRPC (proto3), flux client | Débit élevé (33 600 mesures en un appel), contrat typé, signature HMAC par paquet |
| Applications → données | REST (DRF) | Ressources simples (nœuds, mesures paginées, facture), codes 401/403 clairs |
| Dashboard → données | GraphQL (Strawberry) | Une requête pour des données imbriquées (feeders → nœuds, charge + anomalies) |
| Agent → outils | MCP (stdio) | Protocole standard d'appel d'outils ; même serveur réutilisable par un autre agent |
| Agent → blockchain | JSON-RPC (web3.py) | Transaction signée, preuve vérifiée par le contrat |
| Plateforme → alertes | Webhook HTTP → n8n | Découple l'alerte (Telegram) du code Django |
