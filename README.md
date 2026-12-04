# SolarSouk-STEG — Rapport d’avancement, Semaine 2

**Lien vers Rapport Week1 : https://docs.google.com/document/d/19hsMd_d3huIhSc0m-YV214YjhwfgOZEejylqkyDge6k/edit?usp=sharing**

> **Projet DS2 · SOA · Track 7 · 3 BI 1 · ISGT**
> Plateforme de micro-réseau solaire pour fermes et PME en zones arides.

| Information | Détail |
|---|---|
| **Projet** | SolarSouk-STEG (Track 7), plateforme de micro-réseau solaire pour fermes et PME |
| **Cours** | SOA — DS2, Track 7 |
| **Classe** | 3 BI 1 · ISGT |
| **Période couverte** | Semaine 2 (sur 4), du 22 novembre au 4 décembre 2026 |
| **Équipe** | Ali Lajili (Rôle 1) · Mohamed Mahmoudi (Rôle 2) · Adem Ouerfelli (Rôle 3) · Mouin Ziadi (Rôle 4) · Mahdi Hamrouni (Rôle 5) |
| **Branches Git** | Rôle 1 `Alibranch` · Rôle 2 `origin/Mohamed` · Rôle 3 `role3-graphql` et `Adem` · Rôle 4 `origin/mouin-agent` et `origin/mouin-branch` · Rôle 5 `hamrou` ; branche commune de test `testmain`, puis `main` |
| **Énoncé officiel** | DS2 2026–2027 « TuniSovereign-AI », Chaouki Bayoudhi (ISG Tunis) |
| **Remise et soutenances** | Fin de la Semaine 4 ; soutenances individuelles en classe ensuite |

**Légende :** ✅ fait · 🟡 partiel · ⬜ à faire

## Sommaire

1. [Rappel du projet](#1-rappel-du-projet)
2. [Résumé de la Semaine 2](#2-résumé-de-la-semaine-2)
3. [Avancement par rôle](#3-avancement-par-rôle)
4. [Détail des changements de la Semaine 2](#4-détail-des-changements-de-la-semaine-2)
5. [Résultats de contrôle et tests](#5-résultats-de-contrôle-et-tests)
6. [Couverture du barème](#6-couverture-du-barème)
7. [Décisions, risques et dépendances](#7-décisions-risques-et-dépendances)
8. [Travail à faire en Semaine 3](#8-travail-à-faire-en-semaine-3)
9. [Travail à faire en Semaine 4](#9-travail-à-faire-en-semaine-4)
10. [Justification des principaux choix techniques](#10-justification-des-principaux-choix-techniques)
11. [Annexes](#annexes)

---

## 1. Rappel du projet

SolarSouk-STEG vise les fermes et PME de quatre gouvernorats (**Tozeur, Kébili, Tataouine, Sfax**) avec trois objectifs : éviter les **coupures d’été** dues au pompage d’irrigation du soir, régler automatiquement le **net-metering** avec la STEG et produire des **crédits carbone vérifiables**.

```mermaid
flowchart LR
    A[1. Collecte<br/>gRPC] --> B[2. Prévision] --> C[3. Optimisation<br/>des pompes] --> D[4. Preuve ZK<br/>d'origine verte] --> E[5. Règlement<br/>et token carbone] --> F[6. Supervision<br/>REST, GraphQL, dashboard]
```

Un agent **LangGraph** orchestre les étapes 2 à 5 en appelant les outils du serveur **SolarGridMCP**, avec deux garde-fous déterministes : charge du feeder **sous 92 %** et **quota** de la coopérative respecté (3 tours maximum, puis `ESCALATED`).

| Rôle | Membre | Domaine |
|---|---|---|
| 1 | Ali | Données, ML, infrastructure, documentation ; seul à modifier `models.py` et `migrations/` |
| 2 | Mohamed | API REST, authentification JWT, permissions, facturation, serveur MCP |
| 3 | Adem | GraphQL, tableau de bord Streamlit, n8n, temps réel |
| 4 | Mouin | Agent LangGraph, optimiseur des pompes, skill darija |
| 5 | Mahdi | Contrat Solidity, preuve zero-knowledge, crédits carbone |

> Le contexte complet (problème, choix de conception, modèle de données, conventions, Docker, contrats d’interface) est dans le **[Rapport de la Semaine 1](https://docs.google.com/document/d/19hsMd_d3huIhSc0m-YV214YjhwfgOZEejylqkyDge6k/edit?usp=sharing)**. Les références techniques permanentes sont `docs/models.md`, `docs/contrats_interfaces.md`, `docs/mcp_tools.md` et les journaux `docs/notes_roleN.md`.

---

## 2. Résumé de la Semaine 2

La Semaine 2 a rattrapé le retard de la Semaine 1 sur les couches visibles (REST, GraphQL, JWT) et livré deux briques de la fin de la chaîne.

- **Rôle 1 :** la détection est terminée. Les anomalies de nœud sont en base avec un type et une sévérité (**244 événements**), le ML est évalué (**F1 = 0,83**) et l’agent est déclenché automatiquement sur les incidents `CRITICAL`.
- **Rôle 2 :** l’API REST couvre les mesures (filtres, pagination), les tarifs et la **facture en millimes** (tranches passant minuit comprises), avec 31 nouveaux tests.
- **Rôle 3 :** GraphQL est filtré par rôle et testé (16 tests), et un **premier dashboard Streamlit** lit tout par GraphQL avec un jeton JWT : carte des gouvernorats, courbe de charge, anomalies.
- **Rôle 4 :** les stubs de `optimize_pump_schedule` et de `run_agent` sont publiés, ce qui débloque le serveur MCP et le déclenchement automatique.
- **Rôle 5 :** la partie blockchain est livrée.
  - Le contrat `TuniSovereignLedger` est réécrit pour le Track 7 et vérifie une **vraie preuve zero-knowledge Groth16** (circuit circom) avant d’émettre des tokens carbone.
  - `prove_green_origin` et `settle_on_chain` sont réels (stubs d’abord, puis vraies versions), et un script vérifie un `tx_hash` pour le dashboard.
  - Les tests passent : 19 tests Foundry et 16 tests Python.

**Ce qui manque le plus pour la suite :**
- le vrai agent LangGraph (Rôle 4) ;
- l’écriture en base des règlements, crédits carbone et reçus ;
- le dashboard final avec console de l’agent et vérification des transactions ;
- n8n et le temps réel ;
- les diagrammes UML ;
- le démarrage en une commande.

---

## 3. Avancement par rôle

| Rôle | Fait en Semaine 2 | En cours | Prévu en Semaine 3 |
|---|---|---|---|
| **1 — Ali** | 202 anomalies de nœud en base avec type et sévérité ; F1 mesuré à 0,83 ; déclenchement automatique de l’agent (`agent_trigger.py`) ; README par semaine | Diagrammes UML de classes et de séquence, schéma d’architecture | Test de bout en bout avec l’agent ; tests automatisés de la détection ; intégration des branches |
| **2 — Mohamed** | Mesures de compteur (filtres, pagination), tarifs, facture en millimes (`billing.py`), 31 tests ; serveur MCP branché sur les vraies fonctions dès qu’elles existent | Endpoints de règlement et de planning | Règlement net-metering, `zk-receipts`, `darja-intent` |
| **3 — Adem** | GraphQL : filtrage par rôle, graphe de charge avec anomalies, exemption CSRF, 16 tests ; dashboard d’essai (login JWT, feeders, courbe, anomalies, carte) | Réécriture du dashboard principal | DataLoader, crédits carbone dans GraphQL, vérification des transactions, n8n |
| **4 — Mouin** | Stubs `optimize_pump_schedule` et `run_agent` (crée l’`AgentLoopExecution` et renvoie son id) ; journal de rôle | Agent LangGraph | Graphe LangGraph, checkpointing, modèle de langage, écriture des reçus |
| **5 — Mahdi** | Anvil via Docker ; stubs puis vraies versions de `prove_green_origin` et `settle_on_chain` ; contrat réécrit ; **circuit ZK Groth16** ; crédits carbone ; script de vérification de `tx_hash` ; 35 tests | Documentation du circuit et du contrat (`ZK_DESIGN.md`) | Cérémonie à plusieurs participants, intégration avec l’agent, persistance d’Anvil |

---

## 4. Détail des changements de la Semaine 2

### 4.1 Rôle 1 — Ali : détection terminée et déclenchement de l’agent

**Anomalies de nœud en base.** L’IsolationForest signale les mesures de nœud inhabituelles. Chacune est enregistrée dans `AnomalyAndForecastEvent` avec le nœud, l’horodatage, le score et la version du modèle (`isoforest-v1`). La commande `detect_anomalies` est **idempotente** : la relancer ne crée pas de doublons. Le type est donné par des règles lisibles :

| Type | Règle |
|---|---|
| `VOLTAGE_OUT_OF_RANGE` | Tension hors de 220 V ± 6 % |
| `SOC_INCONSISTENT` | Batterie sous 10 % (le simulateur ne descend jamais plus bas) |
| `INVERTER_FAILURE` | Production quasi nulle entre 10 h et 15 h |
| `PUMP_MISALIGNED` | Pompe en marche hors de la fenêtre solaire 10 h–15 h |

Si aucune règle ne s’applique, la mesure la plus éloignée de la normale décide. **Sévérité :** les 10 % de scores les plus extrêmes sont `CRITICAL`, les 30 % suivants `MEDIUM`, le reste `LOW`. Toutes les surcharges feeder sont `CRITICAL`.

**Évaluation mesurée.** Sur 6 720 lignes « nœud × instant », le simulateur a injecté 224 anomalies. L’IsolationForest en signale 202, dont 177 correctes : précision 0,88, rappel 0,79, **F1 = 0,83**. La règle de surcharge retrouve les 42 instants injectés, sans fausse alerte.

> **Pourquoi tant de `PUMP_MISALIGNED` ?** Pendant la surcharge de Tozeur, les pompes tournent le soir, hors de la fenêtre solaire : la règle les étiquette ainsi. Ce n’est pas une erreur.

**Déclenchement automatique de l’agent** (`agent_trigger.py`). Après la détection, `run_agent(anomaly_id)` est lancé sur les anomalies `CRITICAL` :

| Règle | Effet |
|---|---|
| Un lancement par incident | Un incident regroupe les anomalies `CRITICAL` d’un même nœud (ou feeder) le même jour : 62 anomalies ne donnent pas 62 exécutions |
| Idempotent | Un incident déjà traité n’est jamais relancé |
| Borné | Les incidents les plus récents d’abord, 5 exécutions au plus par lancement (`--max-agent-runs`) ; `--no-agent` désactive |
| Sans plantage | Sans agent, un message indique le nombre d’incidents en attente |

**Fichiers :** `ml_anomaly.py`, `detect_anomalies.py` (modifiés), `agent_trigger.py` (nouveau), `README.md`.

### 4.2 Rôle 2 — Mohamed : données de compteur, tarifs et facture

| Élément | Détail |
|---|---|
| Points d’accès REST (`/api/v1/`) | `nodes`, `cooperatives`, `readings` (filtres et pagination), `tariffs`, `anomalies`, plus `nodes/{id}/bill/` (facture d’un nœud sur une période). Chaque liste est filtrée selon le rôle de l’utilisateur (`permissions.py`) |
| Facturation (`billing.py`) | Chaque mesure `GRID_NET_KW` (pas de 15 min) devient une énergie en kWh (× 0,25 h). Positif = import, acheté au prix d’achat ; négatif = export, racheté au prix de rachat. Tranche choisie selon l’**heure locale** (UTC+1), y compris `OFFPEAK` qui passe minuit (22 h → 6 h) |
| Argent exact | Calcul en `Decimal`, montants en **millimes entiers**, un seul arrondi par ligne : la facture « tombe juste ». Aucun tarif applicable : erreur explicite, jamais un 0 silencieux |
| Tests | `test_api_data.py` (16 tests) et `test_billing.py` (15 tests), en plus des tests JWT (10) et permissions (17) de la Semaine 1 |
| Serveur MCP | Les outils utilisent automatiquement la vraie fonction d’un coéquipier dès qu’elle existe, sinon un stub marqué `"stub": True` : `forecast_peak_load`, `prove_green_origin` et `settle_on_chain` sont désormais réels |

**Difficultés et choix.** La principale difficulté a été la tranche `OFFPEAK`, qui commence un jour et se termine le lendemain : une simple comparaison « début ≤ heure < fin » ne fonctionne pas, il a fallu traiter le cas où la fin est inférieure au début. Les mesures étant stockées en UTC, la tranche est déterminée après conversion en heure locale. Nous avons aussi choisi de refuser explicitement une facture sans tarif applicable plutôt que de renvoyer un montant nul, qui serait passé inaperçu.

### 4.3 Rôle 3 — Adem : GraphQL sécurisé et premier dashboard

| Élément | Détail |
|---|---|
| GraphQL (strawberry-django) | Feeders, nœuds, mesures, anomalies et graphe de charge d’un feeder (somme des `GRID_NET_KW`, en % de la capacité), avec les anomalies associées. Une seule requête au lieu de plusieurs appels REST |
| Filtrage par rôle | Session Django ou jeton JWT : admin et agent voient tout, l’auditeur son gouvernorat, un membre de coopérative ses seuls nœuds ; sans jeton, listes vides |
| Sécurité | `is_injected_anomaly` (vérité terrain) n’est pas exposé ; listes plafonnées à 1 000 ; `/graphql/` exemptée de CSRF pour l’accès par jeton (le schéma n’a que des lectures) |
| Dashboard d’essai (`dashboard/check_graphql.py`) | Connexion JWT en tant qu’`auditeur_tozeur`, puis tout via GraphQL : feeders visibles, courbe de charge avec seuil à 92 %, anomalies filtrables, carte des 4 gouvernorats (rouge > 92 %, vert sinon, gris si non accessible avec ce rôle) |
| Tests | `test_graphql.py` : 16 tests (filtrage par rôle, courbe, anomalies, plafond, absence de la vérité terrain, CSRF), sur une base temporaire |
| Résultat | Feeder-TOZ-01 atteint **98,8 %** de sa capacité, avec 42 mesures au-dessus de 92 % |

**Difficultés et choix.** Le dashboard Streamlit s’authentifie par jeton JWT et non par session : les appels à `/graphql/` étaient donc rejetés par la protection CSRF de Django. Nous avons exempté cette route de CSRF, ce qui est sans risque tant que le schéma ne contient que des lectures ; ce choix sera réexaminé si des mutations sont ajoutées. La carte grise les gouvernorats non accessibles, ce qui rend le filtrage par rôle directement visible.

### 4.4 Rôle 4 — Mouin : stubs de l’agent

- **`optimize_pump_schedule`** (`agent/skills/pump_optimizer.py`) : stub conforme au contrat 2.2, marqué `"stub": True`, utilisé par le serveur MCP.
- **`run_agent(anomaly_id) -> int`** (`agent/langgraph_agent.py`) : stub qui crée l’`AgentLoopExecution` liée à l’anomalie (`RUNNING` puis `COMPLETED`) et renvoie son id. `agent_trigger.py` et le serveur gRPC peuvent maintenant l’importer.
- **Écarts signalés :** la fenêtre solaire 10 h–15 h locale correspond à 9 h–14 h UTC, alors que l’exemple 2.2 du contrat indique 10 h–14 h UTC (à corriger dans le contrat). Le dashboard principal `streamlit_command_center.py` importe encore une fonction de la version Track 1 qui n’existe plus.

**Difficultés et choix.** L’ancien `agent/langgraph_agent.py`, issu du starter, ne s’importait pas car il dépendait d’un module `mcp_server.tunisovereign_mcp` inexistant, ce qui bloquait le déclenchement automatique et le serveur gRPC. Publier d’abord des stubs respectant les signatures a permis aux Rôles 1 et 2 d’avancer pendant que le graphe LangGraph réel est développé (Semaine 3).

### 4.5 Rôle 5 — Mahdi : blockchain, preuve zero-knowledge et crédits carbone

**Chaîne livrée.**

```
prove_green_origin(nœud, début, fin, green_kwh, quota_kwh)        → preuve Groth16 + commitment
settle_on_chain(commitment_hash, public_inputs)                   → transaction sur TuniSovereignLedger
verify_settlement_tx(tx_hash, expected_commitment)                → vérification indépendante (dashboard)
```

| Élément | Détail |
|---|---|
| Anvil | Lancé par `docker compose up -d anvil-blockchain`, sans installation sous Windows ; `forge`, circom et snarkjs tournent aussi dans des conteneurs |
| Stubs | Publiés d’abord pour débloquer les Rôles 2 et 4 (commit `7af72c3`), puis remplacés par les vraies versions **sans changer les signatures** |
| Circuit ZK (`contracts/zk/green_origin.circom`, 1 226 contraintes) | Prouve, **sans révéler les kWh verts ni le sel** : `commitment = Poseidon(green_wh, nœud, début, fin, sel)` ; `green_wh ≤ quota_wh` ; `co2_grams = floor(green_wh × facteur / 10⁶)`. Valeurs bornées en bits contre les débordements modulo p |
| Contrat `TuniSovereignLedger.sol` | Vérifie la preuve avec le vérificateur généré par snarkjs (`Groth16Verifier.sol`, adresse figée) ; une seule fois par commitment et par période ; émet les tokens **TSCO2** (1 unité = 1 g de CO₂, 1 token = 1 kg) seulement si la preuve est valide ; événements `GreenOriginSettled` et `CarbonCreditMinted` ; transfert et retrait des crédits |
| Crédits carbone | CO₂ évité = kWh verts × `GRID_EMISSION_FACTOR_KG_CO2_PER_KWH`, lu dans `.env`. **Calcul refusé** si la variable manque ou est invalide. Les valeurs écrites en base sortent du circuit : base et blockchain concordent |
| Pour le Rôle 4 | `settle_on_chain` renvoie exactement les champs d’`OnChainZKReceipt`, et `prove_green_origin` ceux de `CarbonCredit`. Un nouvel essai ne crée ni double règlement ni double émission |
| Pour le Rôle 3 | `contracts/verify_tx.py` relit la chaîne et revérifie la preuve avec le vérificateur on-chain (sans Node) |
| Tests | 19 tests Foundry avec de vraies preuves (dont un fuzz de 512 essais) ; 16 tests Python (circuit, prouveur, chaîne complète sur Anvil) |

**Ce qui est zero-knowledge, et ce qui ne l’est pas** (détail dans `contracts/ZK_DESIGN.md`) :
- **Prouvé** : la borne `green_kwh ≤ quota_kwh`, la bonne formation du commitment et le montant exact de CO₂. La preuve ne révèle ni les kWh verts ni le sel.
- **Limite 1** : le montant de tokens carbone est public, ce qui révèle les kWh verts à ~2 Wh près (CO₂ ÷ facteur).
- **Limite 2** : la cérémonie de mise en place (*trusted setup*) a été faite en local par une seule personne.

**Fichiers :** tout `contracts/` (contrat, vérificateur, circuit, tests, client web3, scripts) et `agent/skills/zk_origin_prover.py`. Journal : `docs/notes_role5.md`.

---

## 5. Résultats de contrôle et tests

### 5.1 Détection (Rôle 1)

| Contrôle | Résultat obtenu |
|---|---|
| Surcharges feeder (règle > 92 %) | 42 détectées ; précision 1,0, rappel 1,0 |
| Anomalies de nœud (IsolationForest) | 202 détectées ; précision 0,88, rappel 0,79, F1 = 0,83 |
| Répartition par type | `PUMP_MISALIGNED` 130 · `INVERTER_FAILURE` 29 · `SOC_INCONSISTENT` 28 · `VOLTAGE_OUT_OF_RANGE` 15 |
| Répartition par sévérité (nœuds) | `LOW` 121 · `MEDIUM` 61 · `CRITICAL` 20 (plus 42 `CRITICAL` de surcharge feeder) |
| Total d’événements en base | 244 (42 + 202) |
| Déclenchement de l’agent (avec le stub `run_agent`) | 21 incidents `CRITICAL` regroupés à partir des 62 anomalies `CRITICAL`. Premier lancement : 5 exécutions de l’agent créées, toutes `COMPLETED`, 16 incidents restants. Second lancement : les 5 incidents suivants sont traités et aucun incident déjà traité n’est relancé (idempotence vérifiée) |

### 5.2 Blockchain et ZK (Rôle 5)

| Contrôle | Résultat obtenu |
|---|---|
| Connexion web3.py à Anvil | Connecté, chain 31337 |
| Règlement réel sur Anvil | 25,5 kWh verts × 0,468 = **11 934 g** de TSCO2 émis ; `verify_tx.py` : 7 contrôles sur 7 réussis, dont la preuve Groth16 |
| Preuve falsifiée (CO₂ ou quota modifié) | Refusée par le contrat (`InvalidProof`), aucun token émis |
| `green_kwh > quota_kwh` | Aucune preuve possible, même en contournant le contrôle Python (circuit insatisfiable) |
| Facteur d’émission absent | Calcul refusé (`EmissionFactorError`) |

### 5.3 Tests automatisés

| Fichier | Rôle | Nombre de tests | Résultat |
|---|---|---|---|
| `test_models_0002.py` | 1 | 13 | ✅ |
| `agent/skills/test_irradiance_forecaster.py` | 1 | 12 | ✅ |
| `test_auth.py`, `test_permissions.py`, `test_api_data.py`, `test_billing.py` | 2 | 10 + 17 + 16 + 15 | ✅ |
| `test_graphql.py` | 3 | 16 | ✅ |
| `contracts/test/TuniSovereignLedger.t.sol` (Foundry) | 5 | 19, dont un fuzz de 512 essais | ✅ |
| `contracts/test_zk_pipeline.py` | 5 | 16, dont 5 sur Anvil | ✅ |
| **Total** | | **134** | **134 réussis, 0 échec** |

Les tests ont été exécutés le 4 décembre 2026 sur la branche `Alibranch`, qui regroupe le travail des cinq rôles :
- `python manage.py test tunisovereign_core` : 87 tests en 38 s, tous réussis (base PostgreSQL de test créée puis supprimée, données de démonstration intactes) ;
- `python -m unittest agent.skills.test_irradiance_forecaster` : 12 tests réussis ;
- `.\contracts\forge.ps1 test` : 19 tests réussis ;
- `python -m unittest contracts.test_zk_pipeline` : 16 tests réussis en 73 s.

---

## 6. Couverture du barème

| Critère | Points | Fin de la Semaine 1 | Fin de la Semaine 2 |
|---|---|---|---|
| Backend REST + GraphQL + gRPC | 3,5 | 🟡 gRPC fait ; REST et GraphQL à réécrire | 🟡 gRPC fait ; REST : JWT, nœuds, coopératives, mesures, tarifs, anomalies, facture ; GraphQL filtré par rôle et testé. Reste : `zk-receipts`, `darja-intent`, règlement et planning, DataLoader |
| Modèles, UML, authentification, rôles | 2,5 | 🟡 Modèles et comptes faits | 🟡 Modèles, JWT et permissions faits et testés ; UML en cours |
| Simulateur + ML | 2 | 🟡 Fait ; évaluation à documenter | ✅ Évaluation documentée (F1 = 0,83 ; règle feeder F1 = 1,0) ; anomalies en base avec type et sévérité |
| Agent, MCP, Skills | 4 | 🟡 1 skill sur 3 | 🟡 Serveur MCP fait ; 2 skills imposées réelles sur 3 (prévision, preuve ZK) ; optimiseur et agent en stub ; skill darija à faire |
| Blockchain + ZK | 1,5 | ⬜ À faire | ✅ Contrat déployé via Web3.py, preuve Groth16 vérifiée on-chain, crédits carbone, tests. Reste : `tx_hash` écrit en base par l’agent (Rôle 4) |
| Dashboard, n8n, Docker, README | 1,5 | 🟡 Docker fait | 🟡 Dashboard d’essai ; README par semaine ; n8n, temps réel et commande unique à faire |
| Défense orale individuelle | 5 | 🟡 Préparation en continu | 🟡 Journaux tenus par les 5 rôles (`docs/notes_roleN.md`) |

---

## 7. Décisions, risques et dépendances

**Décisions prises en Semaine 2**

- **Preuve zero-knowledge réelle** (Rôle 5). Le plan de la Semaine 1 visait « commitment + borne d’abord, vrai circuit si le temps le permet ». Le vrai circuit Groth16 est livré, avec ses deux limites documentées (montant public, cérémonie locale).
- **Qui écrit quoi en base.** Rôle 2 : calcul du règlement (`billing.py`). Rôle 5 : calcul du CO₂ et champs prêts à écrire. Rôle 4 : écriture de `NetMeteringSettlement`, `CarbonCredit` et `OnChainZKReceipt`. Cette répartition évite que deux rôles écrivent la même table.
- **Seuil de 92 %** : il vient de l’énoncé (tableau des seuils, Track 7).

**Décisions à prendre**

| Décision | Pourquoi elle compte |
|---|---|
| **Valider le facteur d’émission** | Proposé : **0,468 kgCO₂/kWh** (moyenne IEA, rapport « EPIC Deploy: Tunisia Cooling assessment », 2026) ; alternative 0,483 (Electricity Maps 2025). Tant qu’il n’est pas dans `.env`, `prove_green_origin` refuse de calculer |
| Origine de `green_kwh` et `quota_kwh` | Énergie exportée ou produite ? Quota quotidien de la coopérative ramené à la période ? (Rôles 2 et 4) |
| Limiter ce que révèle le montant des tokens | Émission par tranches (ex. 10 kg) ou agrégée par coopérative et par mois (Rôle 5 avec l’équipe) |
| Modèle de langage : Groq ou Ollama | Critère 4.1 de l’énoncé (Rôle 4) |

**Risques et dépendances**

| Risque | Parade |
|---|---|
| **L’agent réel n’existe pas encore** : `run_agent` est un stub, donc la chaîne complète n’a jamais tourné de bout en bout | Priorité de la Semaine 3 (Rôle 4), test d’intégration avec les Rôles 1, 2 et 5 |
| **L’image Docker n’a pas Node** : l’agent lancé dans Docker ne peut pas générer de preuve ZK | Ajouter Node et `npm ci` au `Dockerfile` (Rôle 1, lignes exactes dans `docs/notes_role5.md`) |
| **Installation à faire par chacun** : sans `.\contracts\zk\zk.ps1 npm ci`, la preuve échoue (`ZKProverUnavailable`) | Rappel dans chaque `docs/notes_roleN.md` |
| **Anvil perd son état à chaque redémarrage** : les anciens reçus ne sont plus vérifiables | Le client redéploie automatiquement ; option `--state` d’Anvil à ajouter pour la démo |
| **Fichiers du starter encore cassés** : `dashboard/streamlit_command_center.py`, `ZKContractSettlementSkill` dans `tunisovereign_skills.py` (faux `tx_hash`) | À réécrire ou supprimer par leurs propriétaires |
| **Branches non fusionnées** : le travail est réparti sur 7 branches (Rôle 1 `Alibranch` ; Rôle 2 `origin/Mohamed` ; Rôle 3 `role3-graphql` et `Adem` ; Rôle 4 `origin/mouin-agent` et `origin/mouin-branch` ; Rôle 5 `hamrou`) | Fusion dans `testmain` puis `main` en Semaine 3, avec installation de zéro |
| **Données simulées** : F1, pointe de Tozeur et crédits carbone sont mesurés sur nos propres données | Les présenter comme une démonstration |

---

## 8. Travail à faire en Semaine 3

**Objectif de la semaine : faire tourner la chaîne complète une première fois**, de l’anomalie détectée au reçu on-chain écrit en base.

### Rôle 1 — Ali
- [ ] Diagrammes : UML de classes (à partir du Mermaid de `docs/models.md`), séquence de la chaîne complète (simulateur → gRPC → détection → agent → optimiseur → preuve ZK → règlement), schéma d’architecture.
- [ ] Test de bout en bout avec l’agent réel (le déclenchement est déjà vérifié avec le stub : une `AgentLoopExecution` par incident) ; tester `TriggerUrgentAudit`.
- [ ] Vérifier le contrat gRPC de l’énoncé : flux client `StreamTelemetry` et champ de signature HMAC.
- [ ] Tests automatisés pour `detect_anomalies` et `agent_trigger.py`.
- [ ] Faire valider le facteur d’émission et l’ajouter (avec sa source) à `.env.example`.
- [ ] Ajouter Node et `npm ci` au `Dockerfile` (preuves ZK dans Docker).
- [ ] Mettre à jour `docs/contrats_interfaces.md` : statuts « réel » de `prove_green_origin` et `settle_on_chain`, clés ajoutées au retour, écart de fenêtre solaire signalé par le Rôle 4.
- [ ] Fusionner les branches dans `testmain`, résoudre les conflits, réinstaller de zéro sur une machine propre.
- [ ] *(Optionnel, avec le Rôle 3)* Météo réelle via n8n et Open-Meteo.

### Rôle 2 — Mohamed
- [ ] Endpoints de règlement net-metering (à partir de `billing.py`) et de planning des pompes.
- [ ] Points d’accès de l’énoncé encore manquants : `zk-receipts`, `darja-intent` (déclenchement de l’agent par une commande en texte ou en darija), nommage `telemetry` à vérifier.
- [ ] Serveur MCP : traiter les nouvelles erreurs (`EmissionFactorError`, `BoundViolationError`, `ZKProverUnavailable`, `PeriodAlreadySettledError`, `LedgerError`) et le délai de ~3 s de `prove_green_origin` ; passer les statuts à « réel » dans `docs/mcp_tools.md`.
- [ ] Rédiger `docs/notes_role2.md` (journal pour la défense).

### Rôle 3 — Adem
- [ ] GraphQL : DataLoader (pas de requêtes N+1), crédits carbone et reçus on-chain.
- [ ] Réécrire `dashboard/streamlit_command_center.py` à partir du dashboard d’essai : trace de l’agent, console interactive de l’agent (texte ou darija), **vérification des transactions** avec `verify_settlement_tx` (afficher « non vérifiable » après un redémarrage d’Anvil).
- [ ] Premier workflow n8n : alerte Telegram ou SMS sur anomalie `CRITICAL`, à partir d’un webhook Django.

### Rôle 4 — Mouin
- [ ] Graphe LangGraph réel (ReAct + Plan-and-Solve) : routage conditionnel, boucle d’auto-correction (3 tours maximum, puis `ESCALATED`), checkpointing PostgreSQL, modèle de langage Groq ou Ollama.
- [ ] Optimiseur réel des pompes (glouton ou linéaire) avec tests unitaires ; corriger la fenêtre solaire en UTC.
- [ ] Écrire en base `OnChainZKReceipt`, `CarbonCredit` et le lien `NetMeteringSettlement.zk_receipt`, avec `get_or_create` (exemple prêt dans `contracts/ZK_DESIGN.md`, § 3).
- [ ] Fixer avec le Rôle 2 l’origine de `green_kwh` et `quota_kwh`.

### Rôle 5 — Mahdi
- [ ] Test d’intégration avec l’agent : anomalie → `run_agent` → `prove_green_origin` → `settle_on_chain` → base → dashboard.
- [ ] Cérémonie Groth16 à plusieurs participants (une contribution par membre, *powers of tau* public pour la phase 1).
- [ ] Persistance d’Anvil pour la démo (`--state`), à proposer au Rôle 1 dans `docker-compose.yml`.
- [ ] Séparer les clés : secret du sel (`ZK_PROVER_PRIVATE_KEY`) distinct de l’operator.
- [ ] Décider avec l’équipe d’une émission par tranches ou agrégée, pour limiter ce que révèle le montant des tokens.

---

## 9. Travail à faire en Semaine 4

**Objectif de la semaine : finaliser, démontrer et remettre.**

### Toute l’équipe
- [ ] Chaîne complète stable sur la branche `main`, rejouée de zéro sur une machine propre.
- [ ] Chacun met à jour son journal `docs/notes_roleN.md` et prépare la défense de sa partie.
- [ ] Captures d’écran de sa partie pour les slides.

### Rôle 1 — Ali
- [ ] **`docker compose up` en une commande** (critère 6.2) : lever la règle provisoire « toujours nommer les services ».
- [ ] README final (rapport de la Semaine 4), annexe D mise à jour.
- [ ] Slides (`.pptx` et `.pdf`) : UML de classes et de séquence, architecture, matrices de comparaison des protocoles et de l’architecture, captures, tableau des métriques.
- [ ] Vidéo (`.mp4`, 5 à 10 minutes) : flux gRPC en direct, détection d’anomalie, boucle de l’agent avec les skills MCP, règlement on-chain, tableau de bord en temps réel.
- [ ] Remise : une archive (`.zip` ou `.rar`), objet `[DS22026-2027-Track#7]SolarSouk-STEG-[Section]-[GroupNumber&Members]`.

### Rôle 2 — Mohamed
- [ ] Tests 200/403 complets sur tous les points d’accès, documentation de l’API pour le README.
- [ ] Démonstration du serveur MCP avec le client d’exemple, sur les vraies fonctions.

### Rôle 3 — Adem
- [ ] Temps réel (Django Channels : WebSockets ou SSE) : graphes en direct dans le dashboard.
- [ ] Webhook sortant Django → n8n et reçu d’audit après chaque règlement on-chain.
- [ ] Dashboard final pour la vidéo : carte, charge face au seuil de 92 %, anomalies, trace et console de l’agent, crédits carbone, vérification des transactions.

### Rôle 4 — Mouin
- [ ] Skill d’analyse du darija (`DarjaDialectParserSkill`) comme nœud d’entrée de l’agent, avec tests unitaires.
- [ ] Démonstration de la boucle d’auto-correction (cas qui passe, cas `ESCALATED`) pour la vidéo.

### Rôle 5 — Mahdi
- [ ] Démonstration du règlement on-chain pour la vidéo : preuve, transaction, tokens, vérification dans le dashboard.
- [ ] Rédiger la partie blockchain et ZK des slides, avec le tableau « ce qui est zero-knowledge et ce qui ne l’est pas ».
- [ ] *(Si le temps le permet)* Émission de tokens par tranches dans le circuit.

---

## 10. Justification des principaux choix techniques

Le tableau ci-dessous résume les choix les plus importants de la Semaine 2 et leur raison. Le détail de chaque partie se trouve dans les journaux `docs/notes_roleN.md`.

| Question | Réponse |
|---|---|
| Pourquoi stocker l’argent en millimes entiers ? | Les nombres à virgule s’arrondissent mal (0,1 + 0,2 ≠ 0,3) ; les entiers sont exacts, indispensable pour des factures. |
| Comment la facture gère-t-elle la tranche qui passe minuit ? | La tranche est choisie selon l’heure locale (UTC+1) : `OFFPEAK` couvre 22 h à 5 h 59, de part et d’autre de minuit. |
| Pourquoi le ML ne lit-il jamais `is_injected_anomaly` ? | C’est le « corrigé » : l’utiliser fausserait l’évaluation. |
| Que mesure le score F1, et combien obtenez-vous ? | Les anomalies retrouvées et le peu de fausses alertes, de 0 à 1 : 0,83 pour l’IsolationForest, 1,0 pour la règle feeder. |
| Pourquoi une seule exécution de l’agent par incident ? | On regroupe par nœud ou feeder et par jour, pour ne pas lancer l’agent 62 fois pour le même incident. |
| Comment GraphQL protège-t-il les données d’un agriculteur ? | Chaque requête est filtrée selon le rôle du jeton : un membre de coopérative ne voit que ses nœuds. |
| Votre preuve est-elle vraiment zero-knowledge ? | La preuve Groth16 oui : elle établit `green ≤ quota` sans révéler la valeur. Mais le montant public de tokens carbone permet de la recalculer, et la cérémonie est locale. |
| Pourquoi Poseidon et pas keccak dans le circuit ? | Poseidon coûte quelques centaines de contraintes, keccak environ 150 000. |
| Qu’est-ce qui empêche d’émettre deux fois des crédits pour la même période ? | Le contrat refuse un commitment déjà utilisé et une période (nœud, début, fin) déjà réglée. |
| Pourquoi refuser de calculer sans facteur d’émission ? | Un crédit carbone calculé avec un facteur inventé serait pire qu’aucun crédit. |
| Pourquoi des stubs et des contrats d’interface ? | On fixe d’abord les signatures : chacun travaille en parallèle et branche le vrai code plus tard, sans rien casser. |

---

## Annexes

### Annexe A — Reproduire les résultats

**Prérequis :** Docker Desktop lancé ; `.venv` installé ; `.env` présent à la racine (jamais commité) ; une fois, `.\contracts\zk\zk.ps1 npm ci`.

**1. Base, initialisation et gRPC** (premier démarrage : 3 à 6 minutes).

```bash
docker compose up -d --build grpc
docker compose ps -a          # attendu : db healthy, init Exited (0), grpc healthy
```

**2. Données de démonstration** (rejouable).

```bash
docker compose run --rm simulate
```

Attendu : `accepted_count = 33600 / 33600`, puis « Total : 244 événement(s) en base, dont 42 surcharge(s) feeder ».

**3. Détection et évaluation du ML** (depuis le `.venv`).

```bash
cd backend
python manage.py detect_anomalies --clear
python -m tunisovereign_core.ml_anomaly
```

Attendu : 42 surcharges feeder, 202 anomalies de nœud ; F1 = 0,83 (IsolationForest) et 1,0 (règle feeder). Options : `--clear`, `--skip-ml`, `--no-agent`, `--max-agent-runs N`.

**4. Blockchain et preuve ZK** (depuis la racine, `.venv` activé).

```powershell
docker compose up -d anvil-blockchain
.\contracts\forge.ps1 test                       # 19 tests Solidity
python -m unittest contracts.test_zk_pipeline -v # 16 tests Python (~75 s)
python contracts\verify_tx.py 0x<tx_hash>        # vérifier un reçu
```

Le facteur d’émission doit être défini dans `.env` (`GRID_EMISSION_FACTOR_KG_CO2_PER_KWH`) pour un règlement réel ; les tests le fixent eux-mêmes.

**En cas de problème :** `docker compose down -v` (⚠️ efface la base et les données n8n), puis les étapes 1 et 2.

### Annexe B — Structure du dépôt

| Dossier ou fichier | Contenu | Propriétaire | État fin Semaine 2 |
|---|---|---|---|
| `backend/tunisovereign_core/` (`models.py`, `migrations/`, `ml_anomaly.py`, `agent_trigger.py`, commandes) | Modèles, ML, données de référence, détection | Rôle 1 | ✅ |
| `backend/tunisovereign_core/api_rest.py`, `billing.py`, `permissions.py` | API REST, facture, permissions | Rôle 2 | 🟡 Règlement, planning, `zk-receipts`, `darja-intent` à faire |
| `backend/tunisovereign_core/schema_graphql.py` | GraphQL | Rôle 3 | 🟡 DataLoader et crédits carbone à faire |
| `agent/skills/irradiance_forecaster.py` | Prévision de pointe | Rôle 1 | ✅ |
| `agent/langgraph_agent.py`, `agent/skills/pump_optimizer.py` | Agent et optimiseur | Rôle 4 | 🟡 Stubs |
| `agent/skills/zk_origin_prover.py` | Preuve ZK d’origine verte | Rôle 5 | ✅ |
| `agent/skills/tunisovereign_skills.py` | Fichier du starter (Track 1) | Rôle 4 | ⬜ À supprimer ou réécrire |
| `grpc_service/`, `protos/`, `simulator/` | gRPC, simulateur | Rôle 1 | ✅ |
| `mcp_server/` | Serveur SolarGridMCP | Rôle 2 | ✅ (branché sur les vraies fonctions) |
| `contracts/` | Contrat, vérificateur, circuit ZK, client web3, tests, vérification de `tx_hash` | Rôle 5 | ✅ |
| `dashboard/` | `check_graphql.py` (essai) ; `streamlit_command_center.py` (starter) | Rôle 3 | 🟡 Dashboard principal à réécrire |
| `workflows/` | Workflow n8n | Rôle 3 | ⬜ Starter à réécrire |
| `docs/` | `models.md`, `contrats_interfaces.md`, `mcp_tools.md`, `notes_role1.md` à `notes_role5.md` | Tous | ✅ |

### Annexe C — Conformité à l’énoncé officiel (Track 7)

| Exigence de l’énoncé | Réf. | État | Situation |
|---|---|---|---|
| Skills `IrradianceAndLoadForecasterSkill`, `PumpPeakShavingOptimizerSkill`, `ZKGreenEnergyOriginProverSkill` et serveur `SolarGridMCP` | § 3 | 🟡 | Prévision et preuve ZK réelles ; optimiseur en stub ; MCP fait |
| Périmètre : 4 gouvernorats, surcharge > 92 %, pompes 10 h–15 h | § 3 | ✅ | Repris tels quels |
| REST (DRF) : `/api/v1/` cooperatives, telemetry, anomalies, zk-receipts, darja-intent ; inscription et connexion | 1.1 | 🟡 | Auth, nœuds, coopératives, mesures, tarifs, anomalies, facture faits ; `zk-receipts` et `darja-intent` à faire |
| GraphQL (Strawberry) imbriqué avec DataLoader | 1.2 | 🟡 | Schéma filtré par rôle et testé ; DataLoader à faire |
| gRPC (proto3) : ingestion depuis le simulateur | 1.3 | ✅ | 33 600 mesures ; `StreamTelemetry` et signature HMAC à vérifier |
| Temps réel (WebSockets ou SSE) | § 1, 6.1 | ⬜ | Rôle 3, Semaine 4 |
| Modèles Django 6 fidèles aux UML de classes et de séquence | 2.1 | 🟡 | 12 modèles ; UML en cours |
| JWT avec rôle, gouvernorat et portefeuille ; permissions par rôle ; secrets dans `.env` | 2.2 | ✅ | Fait et testé (Rôle 2) |
| Simulateur : motifs diurnes, injection d’anomalies reproductible | 3.1 | ✅ | Fait |
| ML : IsolationForest intégré à Django, rapport précision, rappel, F1 | 3.2 | ✅ | Précision 0,88, rappel 0,79, F1 = 0,83 |
| Agent LangGraph cyclique (ReAct + Plan-and-Solve), checkpointing PostgreSQL, Groq ou Ollama | 4.1 | ⬜ | Stub `run_agent` ; agent réel en Semaine 3 |
| Serveur MCP : au moins 2 ressources et 2 outils | 4.2 | ✅ | 2 ressources, 4 outils |
| Au moins 3 classes Skill réutilisables, testées | 4.3 | 🟡 | 2 sur 3 réelles et testées ; skill darija à faire |
| Contrat Solidity déployé via Web3.py, `tx_hash` stocké dans Django | 5.1 | 🟡 | Déploiement et règlement faits et testés ; écriture du `tx_hash` en base par l’agent à faire |
| Preuve de conformité au quota sans fuite de données | 5.2 | ✅ | Preuve Groth16 vérifiée on-chain ; limites documentées (montant public, cérémonie locale) |
| Dashboard : carte, graphes en direct, trace de l’agent, console, vérificateur de transaction ; n8n | 6.1 | 🟡 | Dashboard d’essai (carte, courbe, anomalies) ; vérificateur prêt côté Rôle 5 ; reste à intégrer |
| `docker compose up` seul ; README d’architecture | 6.2 | 🟡 | Services nommés pour l’instant ; README par semaine |
| Remise : code, slides, vidéo, fin de la Semaine 4 | § 7.1 | ⬜ | § 9 |

### Annexe D — Lexique

| Terme | Définition |
|---|---|
| **Agent** | Programme qui enchaîne des étapes de décision en appelant des outils |
| **Anvil** | Blockchain de test locale, sans valeur réelle |
| **Blockchain** | Registre partagé et infalsifiable |
| **Cérémonie (trusted setup)** | Étape qui génère les clés de Groth16 ; si tous les participants trichent ensemble, ils peuvent forger des preuves |
| **Checkpointing** | Sauvegarde de l’état de l’agent à chaque étape |
| **Circuit (circom)** | Programme qui décrit, sous forme d’équations, ce qu’une preuve ZK doit établir |
| **Commitment** | Empreinte d’une donnée secrète : elle engage son auteur sans la dévoiler |
| **Crédit / token carbone** | Certificat de CO₂ évité ; ici le token TSCO2, 1 unité = 1 g |
| **DataLoader** | Technique GraphQL qui regroupe les requêtes SQL (évite le problème N+1) |
| **F1** | Note de 0 à 1 combinant anomalies retrouvées et peu de fausses alertes |
| **Feeder** | Départ électrique qui alimente un groupe de clients, avec une capacité en kW |
| **Groth16** | Système de preuve ZK compact (3 points de courbe), vérifiable par un contrat Ethereum |
| **JWT** | Jeton signé qui prouve l’identité d’un utilisateur |
| **MCP** | Protocole standard qui permet à un agent d’appeler des outils |
| **Millime** | Millième de dinar ; unité de stockage des montants |
| **Net-metering** | Règlement de la différence entre l’énergie injectée et l’énergie soutirée |
| **Poseidon** | Fonction de hachage conçue pour les circuits ZK |
| **Quota** | Limite fixée à une coopérative ; la preuve ZK vérifie `green_kwh ≤ quota_kwh` |
| **Skill** | Fonction spécialisée que l’agent peut appeler |
| **Stub** | Version provisoire d’une fonction qui respecte sa signature |
| **ZK (zero-knowledge)** | Preuve qu’une affirmation est vraie sans révéler la donnée secrète |
