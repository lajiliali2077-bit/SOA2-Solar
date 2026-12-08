# Rapport TRACK7 SolarSouk-STEG - WEEK 4

**Rapport Week 1 : https://docs.google.com/document/d/19hsMd_d3huIhSc0m-YV214YjhwfgOZEejylqkyDge6k/edit?usp=sharing**

**Rapport Week 2 : https://docs.google.com/document/d/18-YcGbNMvcsnZCtecL9I-uLF3qEXBgRv4iEamIIV43M/edit?usp=drive_link**

**Rapport Week 3 : https://docs.google.com/document/d/1MJCtoTI56yHpVhVJV2Wmswta8NVkbs3zBsTnhNsbRGc/edit?usp=sharing**

**Vidéo démonstration : https://drive.google.com/drive/folders/1xuftMGPijVMyIQvIxS17iq7Jz3wmdzZu?usp=sharing**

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
| **Livrables** | Code (ce dépôt) · présentation `livrables/SolarSouk-STEG_Track7_slides.pdf` (22 slides) · vidéo `.mp4` · archive `[DS22026-2027-Track#7]SolarSouk-STEG-[Section]-[GroupNumber&Members]` |

**Légende :** ✅ fait · 🟡 partiel · ⬜ à faire

## Sommaire

1. [Présentation du projet](#1-présentation-du-projet)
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

## 1. Présentation du projet

> Cette section reprend la description détaillée du rapport de la Semaine 1, mise à jour avec l’état final du projet.

SolarSouk-STEG est une plateforme de micro-réseau solaire destinée aux fermes et PME de quatre gouvernorats (**Tozeur, Kébili, Tataouine, Sfax**). Elle poursuit trois objectifs :

- éviter les **coupures d’été** causées par le pompage d’irrigation du soir ;
- régler automatiquement l’énergie échangée avec le réseau de la STEG (le **net-metering**) ;
- produire des **crédits carbone vérifiables**.

### 1.1 Le problème

En été, les fermes des zones arides démarrent leurs pompes d’irrigation aux mêmes heures. Le **feeder** (le départ électrique qui alimente un groupe de clients) dépasse alors sa capacité et la coupure survient. Dans nos données simulées, la pointe de Tozeur a lieu chaque jour entre **19 h et 20 h 15, heure de Tunis** (18 h – 19 h 15 UTC). Trois manques sont visés :

- des coupures dues à la pointe du soir ;
- aucun règlement automatique du net-metering : le producteur injecte son surplus dans le réseau, et il faut comparer, à la fin de chaque période, les kWh importés et exportés ;
- aucun crédit carbone dont l’origine « énergie verte » soit vérifiée.

**En clair.** Imaginons une route à capacité limitée : si tous les camions partent en même temps, c’est l’embouteillage. La solution est d’étaler les départs vers le milieu de journée, quand le soleil produit le plus, puis de comptabiliser proprement ce qui a été échangé.

### 1.2 La solution : une chaîne en six étapes

```mermaid
flowchart LR
    A[1. Collecte<br/>gRPC signé HMAC] --> B[2. Détection<br/>et prévision] --> C[3. Optimisation<br/>des pompes] --> D[4. Preuve ZK<br/>d'origine verte] --> E[5. Règlement<br/>et token carbone] --> F[6. Supervision<br/>REST, GraphQL, dashboard, n8n]
```

| Étape | Ce qui se passe | Image simple | Où dans le projet |
|---|---|---|---|
| 1. Collecte | Les onduleurs (appareils des panneaux solaires) envoient leurs mesures, signées HMAC | Un relevé de compteur automatique | Serveur gRPC, simulateur |
| 2. Détection et prévision | Repérer les surcharges et anomalies ; estimer la charge et la production des prochaines heures | La météo du réseau électrique | `detect_anomalies`, `forecast_peak_load` |
| 3. Optimisation | Décaler les démarrages de pompes vers la fenêtre solaire 10 h – 15 h (heure locale) | Un chef de chantier qui étale les départs | `optimize_pump_schedule`, serveur MCP |
| 4. Preuve d’origine | Prouver que les kWh « verts » respectent le quota sans révéler le chiffre exact | Prouver qu’on est majeur sans montrer sa carte d’identité | Preuve Groth16 (`prove_green_origin`) |
| 5. Règlement et token | Enregistrer le règlement et émettre un token carbone sur la blockchain | Un reçu infalsifiable | Contrat Solidity, Web3.py (`settle_on_chain`) |
| 6. Supervision | Voir, auditer, être alerté | Un tableau de bord | REST, GraphQL, Streamlit, n8n |

**L’agent.** Un agent **LangGraph** orchestre les étapes 2 à 5 en appelant les outils du serveur **SolarGridMCP**. À chaque passage, il vérifie deux garde-fous déterministes : la charge du feeder reste **sous 92 %** de sa capacité, et le **quota** de la coopérative est respecté. Si l’un échoue, il réessaie avec des paramètres ajustés (3 tours au maximum), puis passe le dossier à un auditeur humain (statut `ESCALATED`). Le modèle de langage (Groq, offre gratuite) rédige le plan (schéma ReAct + Plan-and-Solve) et l’explication finale, mais ne prend aucune décision. L’état de l’agent est sauvegardé à chaque étape dans PostgreSQL (checkpointing).

**Entrée en darija.** Une commande en texte darija (arabizi, arabe ou mêlée de français) peut aussi déclencher l’agent, par le point d’accès `/api/v1/darja-intent/` : la skill `DarjaDialectParserSkill` la transforme en intention structurée, utilisée comme nœud d’entrée de l’agent.

### 1.3 Les skills et le serveur MCP

Une **skill** est une fonction spécialisée que l’agent peut appeler. Les trois premières sont imposées par l’énoncé ; la quatrième répond au critère d’analyse du langage.

| Skill | Fonction correspondante | Responsable |
|---|---|---|
| `IrradianceAndLoadForecasterSkill` | `forecast_peak_load` | Rôle 1 (Ali) |
| `PumpPeakShavingOptimizerSkill` | `optimize_pump_schedule` | Rôle 4 (Mouin) |
| `ZKGreenEnergyOriginProverSkill` | `prove_green_origin`, `settle_on_chain` | Rôle 5 (Mahdi) |
| `DarjaDialectParserSkill` (ajoutée) | Analyse d’une commande en darija, point d’entrée de l’agent | Rôle 4 (Mouin) |

Le serveur **SolarGridMCP** (Rôle 2, Mohamed), construit avec le SDK Python officiel `mcp`, expose **6 outils** (actions ou calculs, dont les 4 de la chaîne : `forecast_peak_load`, `optimize_pump_schedule`, `prove_green_origin`, `settle_on_chain`) et **3 ressources** (données en lecture : `solargrid://network/feeders`, `solargrid://tariffs`, `solargrid://anomalies/critical/{governorate}`). L’énoncé en exige au moins 2 de chaque. MCP est un protocole standard qui permet à un agent d’appeler des outils, comme une prise normalisée. Détail : `docs/mcp_tools.md`.

### 1.4 Périmètre simulé

| Gouvernorat | Feeder (capacité) | Nœuds solaires |
|---|---|---|
| Tozeur | Feeder-TOZ-01 (45 kW) | TOZ-001 à TOZ-003 |
| Kébili | Feeder-KEB-01 (47 kW) | KEB-001 à KEB-003 |
| Tataouine | Feeder-TAT-01 (29 kW) | TAT-001, TAT-002 |
| Sfax | Feeder-SFX-01 (36 kW) | SFX-001, SFX-002 |

### 1.5 Organisation de l’équipe

| Rôle | Membre | Domaine |
|---|---|---|
| 1 | Ali | Données, ML, gRPC, infrastructure, intégration, documentation ; seul à modifier `models.py` et `migrations/` |
| 2 | Mohamed | API REST, authentification JWT, permissions, facturation, serveur MCP |
| 3 | Adem | GraphQL, tableau de bord Streamlit, n8n, temps réel |
| 4 | Mouin | Agent LangGraph, optimiseur des pompes, skill darija |
| 5 | Mahdi | Contrat Solidity, preuve zero-knowledge, crédits carbone |

Règles de travail adoptées :

- **Un seul propriétaire par fichier** : deux personnes ne modifient jamais le même fichier, ce qui évite les conflits.
- **Git** : une branche par personne et une branche commune `testmain` (tests avant fusion dans `main`) ; petits commits ; mise à jour depuis `main` avant chaque envoi.
- **Aucun secret dans le dépôt** : mots de passe et clés restent dans le fichier `.env`, jamais commité.
- **Annonce préalable** : tout changement de modèle ou de signature de fonction est annoncé au groupe avant d’être codé.
- **Un journal par rôle** (`docs/notes_roleN.md`) : à chaque commit, on note ce qui a été fait et pourquoi, pour préparer la défense orale individuelle.

### 1.6 Architecture en couches

Le projet suit une architecture en couches, du centre vers l’extérieur. Chaque couche ne communique avec les autres que par des interfaces écrites (§ 1.15), ce qui permet aux cinq rôles de travailler en parallèle. Schéma détaillé et matrice des protocoles : `docs/uml.md`, § 5.

| Couche | Contenu | Rôles |
|---|---|---|
| 1. Données | PostgreSQL, modèles Django 6 | 1 |
| 2. Services de données | Simulateur, serveur gRPC, détection d’anomalies, prévision | 1 |
| 3. Logique intelligente | Agent, serveur MCP, optimiseur de pompes, preuve ZK, blockchain | 2, 4, 5 |
| 4. Interfaces de consultation | API REST, GraphQL, tableau de bord, n8n | 2, 3 |

### 1.7 Conventions de données

| Convention | Pourquoi ce choix |
|---|---|
| Argent en **millimes, en nombres entiers** | Le dinar se divise en 1 000 millimes. Les nombres à virgule font des erreurs d’arrondi (0,1 + 0,2 ne donne pas exactement 0,3) : inacceptable sur des factures. |
| Horodatages en **UTC** | Une seule heure de référence évite toute confusion de fuseau. La Tunisie étant à UTC+1, 19 h locale = 18 h UTC. La conversion se fait à l’affichage. |
| `GRID_NET_KW` positif = import, négatif = export | Un seul champ dit si un nœud consomme ou injecte. La charge d’un feeder est la somme des `GRID_NET_KW` de ses nœuds. |
| Le ML ne lit **jamais** `is_injected_anomaly` | Cette étiquette marque les anomalies ajoutées volontairement par le simulateur ; elle ne sert qu’à évaluer le modèle, comme le corrigé d’un examen qu’on ne montre pas à l’élève. |
| Aucun secret en dur | Tout ce qui est sensible vit dans `.env` et n’est jamais publié. |

### 1.8 Modèle de données

Le contrat de données est le couple `docs/models.md` (description) et `models.py` (code). La migration 0001 a créé 9 modèles, la migration 0002 en a ajouté 3 : la base compte **12 modèles**. UML de classes : `docs/uml.md`, § 1.

| Modèle | Rôle dans le système | Migration |
|---|---|---|
| `StakeholderUser` | Utilisateur, avec l’un des 4 rôles d’accès | 0001 |
| `Feeder` | Départ électrique et sa capacité (kW) | 0001 |
| `CooperativeUnit` | Coopérative, avec son quota | 0001 |
| `ResourceNodePlot` | Nœud solaire (une parcelle équipée) | 0001 |
| `Tariff` | Tarif d’électricité (3 tarifs, illustratifs et non officiels) | 0001 |
| `TelemetryReading` | Une mesure d’un nœud à un instant donné | 0001 |
| `AnomalyAndForecastEvent` | Anomalie détectée ou prévision de déficit | 0001 |
| `AgentLoopExecution` | Trace d’un passage de l’agent (statut, outils appelés, recommandation) | 0001 |
| `OnChainZKReceipt` | Reçu d’une transaction blockchain | 0001 |
| `PumpSchedule` | Planning de pompes proposé par l’agent, lié à un nœud et à une exécution | 0002 |
| `NetMeteringSettlement` | Règlement d’un nœud sur une période : kWh importés et exportés, montants en millimes | 0002 |
| `CarbonCredit` | Crédit carbone lié à un règlement : kWh verts, kg de CO₂ évités, facteur d’émission utilisé | 0002 |

**En clair.** Une migration est le journal des modifications de la structure de la base : elle permet à chaque ordinateur de reconstruire la même base à l’identique.

### 1.9 Utilisateurs et rôles d’accès

Quatre rôles d’accès et sept comptes de test, créés automatiquement par le seed. Le mot de passe de développement est défini dans l’environnement de l’équipe ; il n’est volontairement pas reproduit ici.

| Rôle d’accès | Droit principal | Comptes de test |
|---|---|---|
| `COOP_MEMBER` | Ne voit que ses propres nœuds (et leurs anomalies, règlements, plannings) | `coop_tozeur`, `coop_kebili`, `coop_tataouine`, `coop_sfax` |
| `REGIONAL_AUDITOR` | Lit tout son gouvernorat ; peut commander l’agent et valider les plannings de son gouvernorat | `auditeur_tozeur` |
| `NATIONAL_ADMIN` | Accès à tout, y compris l’administration Django | `admin_national` |
| `AGENT_SERVICE` | Compte technique de l’agent IA et du serveur MCP (écrit événements, plannings, règlements) | `agent_service` |

**Pourquoi ces quatre rôles ?** Un agriculteur ne doit pas voir les données de son voisin (confidentialité), un auditeur contrôle sa région, un administrateur gère l’ensemble, et l’agent a un compte à part pour que ses actions soient traçables. Ces droits sont appliqués de la même façon par REST et GraphQL (fonctions `xxx_visible_to` de `permissions.py`), avec des jetons JWT portant le rôle, le gouvernorat et le portefeuille.

### 1.10 Ingestion par gRPC

Les mesures arrivent par un serveur gRPC, défini par `protos/tunisovereign.proto` (flux client `StreamTelemetry`). Ce choix convient à un flux continu de petits messages et impose un format strict : un message mal formé est refusé. Chaque paquet est **signé HMAC-SHA256** par le simulateur ; un paquet non signé, mal signé ou modifié en route est rejeté. Le serveur enregistre chaque mesure en `TelemetryReading` et confirme le nombre de mesures acceptées.

Il expose aussi la méthode `TriggerUrgentAudit`, qui lance l’agent (`run_agent`) sur la dernière anomalie critique d’un nœud et renvoie le statut et le `tx_hash` de la preuve on-chain.

### 1.11 Simulateur de données (7 jours)

Faute d’accès aux mesures réelles des onduleurs, le simulateur (`simulator/tunisian_simulator.py`) génère des données plausibles : **33 600 mesures** sur 7 jours pour 10 nœuds, dont une partie porte volontairement une anomalie injectée (pour évaluer le ML). Il reproduit le phénomène étudié : chaque jour, le feeder de Tozeur dépasse 92 % de sa capacité le soir, tandis que les autres restent sous environ 73 %. La commande est rejouable (`--clear`) : les démonstrations sont reproductibles.

### 1.12 Détection d’anomalies : deux méthodes complémentaires

| Méthode | Principe | Résultat |
|---|---|---|
| Règle de surcharge | Un feeder au-delà de **92 %** de sa capacité (seuil fixé par l’énoncé pour le Track 7) déclenche un événement `FEEDER_OVERLOAD` de sévérité CRITICAL. Transparente et facile à justifier. | 42 événements sur le feeder de Tozeur ; précision et rappel 1,0 |
| IsolationForest (scikit-learn) | Repère les mesures de nœud « inhabituelles » sans qu’on lui dise ce qu’est une anomalie. Le type vient de règles lisibles, la sévérité du rang du score. | 202 anomalies ; précision 0,88, rappel 0,79, **F1 = 0,83** (données simulées) |

**En clair.** L’IsolationForest fonctionne comme un jeu de « Où est Charlie ? » : un point atypique est isolé en très peu de questions, un point normal en demande beaucoup. Le score F1 (de 0 à 1) mesure à la fois les anomalies trouvées et le peu de fausses alertes.

**Pourquoi deux méthodes ?** La règle couvre le risque métier central (la surcharge) de façon explicable ; le ML couvre les comportements anormaux que personne n’avait prévus. Les anomalies CRITICAL sont regroupées en **incidents** (un nœud ou feeder, un jour) : l’agent est lancé une fois par incident, et une alerte n8n part à ce moment.

### 1.13 Prévision de pointe de charge

`forecast_peak_load(feeder_id, horizon_hours)` calcule un **profil médian au pas de 15 minutes** à partir des jours précédents. Elle renvoie la charge et la production prévues, le pic (en kW et en % de la capacité) et le déficit prévu sur 24 h (en kWh). Sur nos données, elle isole bien le feeder problématique : Feeder-TOZ-01 ≈ 98 % de pic, les trois autres sous 72 %.

**Pourquoi une méthode simple ?** Elle est déterministe (même entrée, même sortie), s’exécute sans clé API, convient à une semaine d’historique et reste facile à expliquer. La médiane résiste aux valeurs aberrantes ; le pas de 15 minutes évite de noyer le pic de Tozeur dans une moyenne horaire.

### 1.14 Environnement Docker

Docker exécute chaque composant dans un conteneur identique sur tous les ordinateurs, ce qui évite le classique « ça marche chez moi ». `docker compose up -d --build` démarre les 8 services ; les données de démonstration sont chargées à la demande.

| Service | Fonction |
|---|---|
| `db` | Base PostgreSQL 16 |
| `redis` | Redis 7 : démarré, mais pas encore utilisé par le code (prévu pour un cache partagé ou le temps réel) |
| `anvil-blockchain` | Blockchain de test locale, état persistant (`--state`) |
| `init` | Applique les migrations et le seed, puis s’arrête (`Exited (0)` : normal) |
| `web` | API REST, GraphQL (Django) |
| `grpc` | Serveur d’ingestion et `TriggerUrgentAudit` |
| `dashboard` | Tableau de bord Streamlit |
| `n8n-boundary` | Workflows d’alerte (Telegram) |
| `simulate` | Génère les 7 jours de données, détecte les anomalies et lance l’agent ; à la demande (`run --rm simulate`) |

### 1.15 Contrats d’interface et « stubs »

Les cinq rôles s’appellent mutuellement : l’agent utilise la prévision, l’optimiseur, la preuve ZK et le règlement ; le serveur MCP les expose. La signature exacte de chaque fonction partagée est fixée par écrit dans `docs/contrats_interfaces.md`.

| Fonction | Propriétaire | Entrée | Sortie |
|---|---|---|---|
| `forecast_peak_load` | Rôle 1 | `feeder_id`, `horizon_hours` | Charge et production par pas de temps, pic en kW et en %, déficit 24 h |
| `optimize_pump_schedule` | Rôle 4 | `feeder_id`, prévision | Faisabilité, pic avant/après, plannings par nœud |
| `prove_green_origin` | Rôle 5 | Nœud, période, kWh verts, quota | Commitment, entrées publiques (dont la preuve), crédit carbone |
| `settle_on_chain` | Rôle 5 | Commitment, entrées publiques | `tx_hash`, bloc, réseau, statut de vérification, reçu |
| `run_agent` / `run_agent_from_text` | Rôle 4 | Identifiant d’anomalie / texte darija | Identifiant de l’exécution de l’agent |

**En clair.** C’est comme construire un pont depuis deux rives : on s’accorde d’abord sur la position exacte des piliers. Un « stub » est une maquette de fonction qui respecte la signature et renvoie des données plausibles : les autres ont pu brancher leur travail avant que la vraie version existe. Aucun stub ne reste dans la version finale.

### 1.16 Place de n8n dans l’architecture

n8n (outil d’automatisation de workflows) n’intervient qu’aux **frontières** du système ; le cœur reste en Python.

- **Pas dans le cœur** : l’ingestion gRPC, le raisonnement de l’agent (LangGraph + MCP) et les preuves ZK passent directement par Django et Python. Les faire transiter par n8n ajouterait de la latence et des étapes non vérifiées.
- **En sortie** : quand l’agent prend en charge un incident CRITICAL, Django envoie un webhook à n8n, qui diffuse l’alerte sur Telegram (`workflows/solarsouk_n8n_critical_alert.json`). L’alerte n’est jamais bloquante.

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
- **Rôle 2 :** 3 ressources MCP (exigence § 4.2 de l’énoncé) ; validation humaine des plannings (`approve` / `cancel`) ; `darja-intent` asynchrone (202 puis adresse d’état) avec limite de débit (10 commandes par minute, puis 429) ; gouvernorat obligatoire pour l’auditeur ; commande `refresh_settlements` ; audit final : portefeuille dans le JWT, `/api/v1/telemetry/`, matrice 401/403/200 sur tous les points d’accès ; 37 tests ; capture de l’API (`livrables/captures/role2_api_demo.txt`).
- **Rôle 3 :** GraphQL branché sur les règles de `permissions.py` (exécutions darija et plannings visibles pour l’auditeur) ; **temps réel** par Server-Sent Events (`/api/v1/stream/events/`, filtré par rôle) et mode temps réel du dashboard ; console darija asynchrone (202, puis suivi jusqu’à 120 s) ; 10 tests ; **alerte n8n → Telegram vérifiée de bout en bout** (bot « SolarSouk STEG Alerts »).
- **Rôle 4 :** cas `COMPLETED` (jusqu’au règlement et au crédit carbone) et `ESCALATED` rejoués par l’API réelle et enregistrés (`livrables/captures/role4_agent_cases.txt`) ; préparation de la défense.
- **Rôle 5 :** démonstration on-chain prête à filmer (`contracts/demo_onchain.py` : reçu de l'agent vérifié 7/7, fraude refusée par `InvalidProof` sans émission, nouvel essai sans double émission) ; slide 13 refaite (« ce qui est ZK et ce qui ne l'est pas ») et nouvelle slide 14 (règlement on-chain) ; réponse de défense sur la cérémonie locale ; 3 tests ; Foundry et pipeline ZK relancés.

**Tests : 328 automatisés, 0 échec** (276 en Semaine 3, plus 52 en Semaine 4 ; détail au § 5.2), tous relancés le 8 décembre au soir sur le code final.

**Reste à faire avant la remise (§ 8) :** enregistrement de la vidéo, construction et envoi de l’archive.

---

## 3. Avancement par rôle

| Rôle | Fait en Semaine 4 | Reste |
|---|---|---|
| **1 — Ali** | Fusion dans `testmain` puis `main` ; `TriggerUrgentAudit` : `tx_hash` d’un reçu réutilisé (lu dans `parsed_intent_json`), avec un test ; démonstration de zéro dans Docker, vérifiée de la détection jusqu’à l’API REST ; correctif du mot de passe du dashboard dans `docker-compose.yml` ; slides (19, avec notes de l’orateur) ; captures du dashboard et diagrammes UML en PNG ; `livrables/script_video.md` ; `livrables/make_archive.ps1` ; `.env` partagé aligné sur `.env.example` | Enregistrer la vidéo avec l’équipe ; exporter le PDF des slides ; construire et envoyer l’archive |
| **2 — Mohamed** | Ressources MCP (3) et tests du serveur MCP ; `approve` / `cancel` des plannings ; `darja-intent` asynchrone et limite de débit ; gouvernorat obligatoire pour l’auditeur ; `refresh_settlements` ; portefeuille dans le JWT ; `/api/v1/telemetry/` ; `test_api_matrix.py` ; client MCP de démonstration sur les vraies fonctions ; capture de l’API | Enregistrer sa voix sur le segment `darja-intent` → `tx_hash` |
| **3 — Adem** | GraphQL sur `permissions.py` (exécutions darija et plannings visibles pour l’auditeur), 7 tests ; flux SSE `/api/v1/stream/events/` filtré par rôle, 3 tests ; dashboard : mode temps réel, console darija asynchrone (202 puis suivi jusqu’à 120 s, refus 403 affichés) ; workflow n8n publié et alerte Telegram reçue (anomalies n° 37 et 42 de la démo) | Enregistrer sa voix sur son segment |
| **4 — Mouin** | Cas `COMPLETED` et `ESCALATED` rejoués par l’API réelle et enregistrés (`role4_agent_cases.txt`) ; questions de défense (`notes_role4.md`) | Enregistrer sa voix sur le segment de l’agent |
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
| `SolarSouk-STEG_Track7_slides.pdf` | Présentation finale, 22 slides : problème, chaîne, rôles, architecture, matrice des protocoles (dont SSE), UML de classes, séquence, graphe de l’agent, ML (précision, rappel, F1), sécurité gRPC, démonstration de zéro, preuve ZK et règlement on-chain, dashboard, supervision (darija, validation humaine, temps réel), alerte n8n → Telegram, tests, barème, limites. Seul format conservé (le `.pptx` de travail a été retiré) |
| `captures/` | 6 onglets du dashboard ; diagrammes UML rendus depuis `docs/uml.md` |
| `script_video.md` | Déroulé de la vidéo (8 à 9 minutes) : segment et texte de chaque rôle, commandes prêtes à copier |
| `make_archive.ps1` | Construit l’archive de remise : fichiers suivis par git et nouveaux fichiers non ignorés (jamais `.env`, `node_modules`, `.venv`), vérifie les slides, prévient si la vidéo manque. Essai à blanc : 127 fichiers, aucun secret |

**Documentation.** `docs/uml.md` (comportement de `TriggerUrgentAudit` sur une période déjà réglée) ; `docs/notes_role1.md` (journal de la Semaine 4, questions de défense).

**Fichiers :** `grpc_service/server.py`, `backend/tunisovereign_core/test_grpc_service.py`, `docker-compose.yml`, `docs/uml.md`, `docs/notes_role1.md`, `livrables/`, `README.md`.

**Finalisation (8 décembre au soir, après les dernières fusions des Rôles 3 et 5).**

| Point | Ce qui a été fait | Résultat vérifié |
|---|---|---|
| Image Docker en retard sur le code | Les conteneurs `web`, `grpc` et `dashboard` tournaient sur une image antérieure aux fusions (pas de flux SSE, ancienne API) : reconstruits sans toucher à la base ni à Anvil | Code des conteneurs identique au dépôt |
| **`darja-intent` et reçu réutilisé** | Même défaut que `TriggerUrgentAudit` (§ ci-dessus), côté REST : sur une période déjà réglée, la réponse donnait `tx_hash: null`. `execution_summary` (`api_rest.py`) lit maintenant `parsed_intent_json["tx_hash"]` quand aucun reçu n’est rattaché. Test `test_recu_reutilise_sur_periode_deja_reglee` | Agent réel : « 7arrek el pompe TOZ-001 fi Tozeur lil 9ayla » → `COMPLETED`, `tx_hash = 0x42cc0a26…`, `is_verified_on_chain = true` |
| Dernier commit du Rôle 2 | `client_example.py`, journal (« Incrément 5 ») et `docs/mcp_tools.md` repris de la branche `Mohamed` (le code de l’API était déjà fusionné) | — |
| Captures | `role2_api_demo.txt` (JWT, filtrage par rôle, règlement et reçu, refus darija, mode asynchrone, `approve` / `cancel`) et `role4_agent_cases.txt` (`COMPLETED` et `ESCALATED`), obtenues par l’API réelle dans Docker | Voir `livrables/captures/` |
| Tests | Toutes les suites relancées sur le code final | **328 / 328** (§ 5.2) |
| n8n et Telegram | Message du workflow amélioré (`workflows/solarsouk_n8n_critical_alert.json`) : un champ par ligne, code du nœud ajouté, `parse_mode` HTML (le Markdown mangeait les `_` de `FEEDER_OVERLOAD`), sans pied de page n8n. Nouveau script `workflows/configurer_telegram.ps1` : identifiant « Telegram account », import et publication du workflow, essais LOW et CRITICAL | **Exécutable sur la machine du Rôle 1** : workflow publié, bot @solarsouk_bot ; alerte de test et alerte réelle envoyée depuis le conteneur `web` (`notify_n8n_critical`, anomalie n° 1, Feeder-TOZ-01) acceptées par Telegram |
| Rapport | § 1 complété par la description détaillée du rapport de la Semaine 1 ; parties des Rôles 2 à 4 rédigées à partir des commits, du code et des captures ; rapport de la Semaine 3 référencé par son lien Google Docs en tête du README | — |

### 4.2 Rôle 2 — Mohamed : API REST, permissions, MCP

Tout le programme prévu au § 8 de la Semaine 3 est livré, plus un audit final de conformité à l’énoncé. Détail : `docs/notes_role2.md` (incréments 4 et 5) et `docs/api_rest.md`.

| Point | Ce qui a été fait | Vérification |
|---|---|---|
| **Ressources MCP** (énoncé § 4.2) | Le serveur n’avait que des outils. Ajout de 3 ressources JSON : `solargrid://network/feeders`, `solargrid://tariffs`, `solargrid://anomalies/critical/{governorate}` | Lues par le vrai protocole stdio ; `test_mcp_server.py` (11 tests) |
| **Validation humaine des plannings** | `POST /api/v1/pump-schedules/<id>/approve/` (`PROPOSED` → `APPLIED`) et `/cancel/`. Auditeur (son gouvernorat) et admin ; ni le membre, ni l’agent (il ne valide pas ses propres propositions). 409 si déjà décidé ; verrou `select_for_update` | Capture : membre 403, auditeur 200 `APPLIED`, nouvelle décision 409 |
| **`darja-intent` asynchrone** | `?async=true` → 202 avec `request_id` et `status_url` ; l’agent tourne dans un thread ; résultat gardé 1 h, lisible par son auteur, l’admin et l’agent | Capture : 202 en 3,8 s, puis `COMPLETED` après 7 s (`forecast_peak_load` en `mode = mcp`) |
| **Limite de débit** | 10 commandes par minute et par utilisateur, puis 429 avec `Retry-After` (chaque commande consomme le quota Groq partagé et peut écrire une transaction) | `test_api_week4.py` |
| **Gouvernorat obligatoire pour l’auditeur** | Sans gouvernorat ni code de nœud : 400 « Précisez le gouvernorat ». Le LLM ne peut plus choisir un autre gouvernorat que le sien | Capture : 400 ; Sfax demandé par l’auditeur de Tozeur : 403 sans lancer l’agent |
| **`refresh_settlements`** | Recalcule les règlements `PENDING` dont la période est terminée, `SETTLED` quand toutes les mesures sont là ; `--dry-run` ; ne crée jamais de règlement | `test_api_week4.py` |
| **Audit final** | Portefeuille (`wallet_address`) dans le JWT ; `/api/v1/telemetry/` (nom de l’énoncé) ; `test_api_matrix.py` : 401/403/200 sur tous les points d’accès et pour chaque rôle ; `client_example.py` enchaîne les vraies fonctions jusqu’au règlement on-chain | 10 tests |

**Tests :** 37 nouveaux (`test_api_week4.py` 16, `test_mcp_server.py` 11, `test_api_matrix.py` 10). **Capture :** `livrables/captures/role2_api_demo.txt`.

**Limites :** le résultat asynchrone est gardé dans le cache mémoire du processus `web` (perdu au redémarrage ; Redis serait nécessaire avec plusieurs processus) ; un planning `APPLIED` n’envoie aucun ordre réel à une pompe (pas de matériel) ; deux exceptions limitées à la règle « une table, un seul écrivain » (statut d’un `PumpSchedule`, montants d’un `NetMeteringSettlement`), sans création de ligne.

### 4.3 Rôle 3 — Adem : GraphQL, dashboard, n8n, temps réel

| Prévu (§ 8 de la Semaine 3) | État | Ce qui a été fait |
|---|---|---|
| GraphQL : exécutions darija visibles pour l’auditeur | ✅ | `schema_graphql.py` réutilise les règles uniques de `permissions.py` (`agent_runs_visible_to`, `receipts_visible_to`, plannings) : l’auditeur voit les exécutions sans anomalie (darija) de son gouvernorat. `test_graphql_permissions.py` (7 tests) |
| Console du dashboard branchée sur `darja-intent` | ✅ | Appel asynchrone (`?async=true`), puis suivi de l’adresse d’état jusqu’à 120 s avec barre de progression ; refus 403 et erreurs 400 affichés clairement |
| **Temps réel** | ✅ | **Server-Sent Events** : `GET /api/v1/stream/events/` (`sse_realtime.py`), authentifié (JWT ou session), filtré par rôle : nombre d’anomalies et d’exécutions visibles, dernière anomalie, dernière exécution ; un événement `update` à chaque changement. Case « Mode temps réel (SSE) » du dashboard. `test_sse_realtime.py` (3 tests) |
| Alerte Telegram de bout en bout depuis `agent_trigger.py` | ✅ | Workflow `SolarSouk-STEG - Alerte CRITICAL Telegram` publié dans n8n (Webhook `POST /webhook/solarsouk-critical-alert` → `If` `severity == CRITICAL` → Telegram). Le 8 décembre, le bot « SolarSouk STEG Alerts » a reçu les alertes des anomalies n° 42 (21 h 31) et n° 37 (21 h 33, Feeder-TOZ-01, 97,3 %, celle de la démo), envoyées par `agent_trigger.py` ; l’alerte n° 999 est un essai manuel |
| Captures | ✅ | 6 onglets du dashboard ; alertes reçues et workflow publié : `livrables/captures/role3_telegram_alertes.png` et `role3_n8n_workflow.png` |

**Choix :** SSE plutôt que WebSockets (Django Channels) : le flux ne va que du serveur vers le navigateur, SSE passe par HTTP simple avec la même authentification que l’API, et fonctionne dans la vue Django synchrone. Le flux est borné (~30 s) pour ne pas bloquer un worker ; le dashboard Streamlit, qui ne garde pas de connexion ouverte, lit un instantané (`?once=1`) toutes les 3 s en mode temps réel.

**Tests :** 10 nouveaux (Rôle 3 : 37 au total).

**Limites :** pas de `DataLoader` (le N+1 est évité par préchargement, `Prefetch` et `select_related`, la vue GraphQL étant synchrone) ; SSE par interrogation de la base toutes les 2 s, pas par diffusion d’événements.

### 4.4 Rôle 4 — Mouin : l’agent

L’agent était complet à la fin de la Semaine 3 (graphe LangGraph, MCP, Groq, darija, checkpointing PostgreSQL, écriture du règlement et du crédit carbone). En Semaine 4, il a été rejoué sur le code final pour la vidéo et la défense.

**Deux cas enregistrés** (8 décembre, 22 h 36 UTC, par l’API REST réelle dans Docker ; sortie complète : `livrables/captures/role4_agent_cases.txt`) :

| Cas | Commande | Résultat |
|---|---|---|
| `COMPLETED` | « 7arrek el pompe TOZ-001 fi Tozeur lil 9ayla » (auditeur de Tozeur) | 201 en 12 s ; `SHIFT_PUMPS` / TOZEUR / TOZ-001 ; confiance 0,9 ; 6 skills (parseur darija, plan, prévision, optimiseur, preuve ZK, explication) ; **4 outils en `mode = mcp`** ; pointe 98,3 % → 40,5 % ; TOZ-001 10 h–12 h et TOZ-002 12 h–14 h UTC `PROPOSED` ; période déjà réglée : reçu réutilisé, `tx_hash = 0x42cc0a26…` vérifié |
| `ESCALATED` | « el pompe ma te5demch » (admin national) | 201 en 6 s ; confiance 0,2 ; gouvernorat non reconnu → transmis à un opérateur humain ; aucun outil appelé, aucun reçu ni règlement écrit |

**Lien avec les correctifs du Rôle 1.** La clé `parsed_intent_json["tx_hash"]`, écrite par l’agent quand il réutilise un reçu, est maintenant lue par `TriggerUrgentAudit` (gRPC) et par `darja-intent` (REST) : l’auditeur obtient toujours la preuve on-chain.

**Défense :** questions probables et réponses courtes dans `docs/notes_role4.md` (graphe, boucle d’auto-correction, rôle limité du LLM, pont MCP, replis).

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

**Slides** (`livrables/SolarSouk-STEG_Track7_slides.pdf`, 19 → 20 slides ; 22 dans la présentation finale, où les slides des tests et du barème deviennent 19 et 20) :
- **Slide 13** refaite : tableau Propriété / Statut / Pourquoi (green ≤ quota et montant de tokens **prouvés** ; kWh verts et sel **cachés** dans la preuve ; kWh verts **déductibles** des tokens publics ; nœud, période, quota, facteur **publics** ; cérémonie locale = **limite**). La première version classait la preuve parmi « ce qui reste privé » : elle est maintenant présentée comme ce qu’elle est, une propriété prouvée.
- **Slide 14** (nouvelle) : « Règlement on-chain : le contrat ne croit que la preuve » (3 contrôles avant émission, idempotence, 0 token pour une preuve falsifiée, 38 tests).
- **Slides 17 et 18** : 280 tests, barre du Rôle 5 à 38 ; ligne Blockchain + ZK du barème. Les numéros de page sont automatiques ; le script de la vidéo renvoie aux nouveaux numéros.

**Réponse de défense sur la cérémonie locale** (notes de la slide 13 et `docs/notes_role5.md`) : la cérémonie ne change rien au caractère zero-knowledge ; elle protège contre la **fabrication** de fausses preuves par celui qui a généré les clés. Pour la démo, cela suffit : Anvil est local, les tokens n’ont pas de valeur, l’operator est le seul acteur de confiance, et le contrat borne de toute façon les tokens (CO₂ ≤ quota × facteur). En production : *Powers of Tau* public pour la phase 1, puis `snarkjs zkey contribute` par la STEG, les coopératives et l’auditeur ; un seul participant honnête suffit.

**Tests.** 3 nouveaux tests dans `contracts/test_zk_pipeline.py` (démonstration complète sur Anvil, `tx_hash` inconnu jamais présenté comme vérifié, kWh verts déduits des tokens publics). Relancés le 8 décembre : pipeline ZK **19 / 19**, Foundry **19 / 19**.

**Fichiers :** `contracts/demo_onchain.py` (nouveau), `contracts/test_zk_pipeline.py`, `livrables/SolarSouk-STEG_Track7_slides.pdf`, `livrables/script_video.md`, `livrables/captures/role5_demo_*.txt`, `docs/notes_role5.md`, `README.md`.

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
| `test_auth.py`, `test_permissions.py`, `test_api_data.py`, `test_billing.py`, `test_api_week3.py`, `test_api_week4.py`, `test_api_matrix.py`, `test_mcp_server.py` | 2 | 10 + 17 + 16 + 18 + **25** + **16** + **10** + **11** = 123 | ✅ |
| `test_graphql.py`, `test_graphql_week3.py`, `test_graphql_nplus1.py`, `test_graphql_permissions.py`, `test_sse_realtime.py` | 3 | 16 + 9 + 2 + **7** + **3** = 37 | ✅ |
| `test_pump_optimizer.py`, `test_darja_parser.py`, `test_langgraph_agent.py`, `test_mcp_bridge.py`, `test_write_settlement.py` | 4 | 58 | ✅ |
| `contracts/test/TuniSovereignLedger.t.sol` (Foundry) | 5 | 19 | ✅ |
| `contracts/test_zk_pipeline.py` (dont 9 sur Anvil) | 5 | **19** | ✅ |
| **Total** | | **328** | **0 échec** |

En gras : tests ajoutés en Semaine 4 (dont, dans `test_api_week3.py`, le test du reçu réutilisé par `darja-intent`, § 4.1).

Tous relancés le **9 décembre 2026**, sur le code final (Windows, Python 3.14 ; PostgreSQL 16 et Anvil dans Docker) :
- `python manage.py test tunisovereign_core` : **213 tests**, OK ;
- tests sans base de l’agent, des skills et du HMAC : **77 tests** en 6 s, OK ;
- pipeline ZK : **19 tests** en 113 s, OK ; Foundry : **19 tests**, OK (dont le fuzz de 512 essais).

---

## 6. Couverture du barème

| Critère | Points | Fin de la Semaine 3 | Fin de la Semaine 4 |
|---|---|---|---|
| Backend REST + GraphQL + gRPC | 3,5 | ✅ | ✅ `tx_hash` d’un reçu réutilisé renvoyé par gRPC et par REST ; GraphQL sur les règles de `permissions.py` (darija visible pour l’auditeur) ; `/telemetry/` ; matrice 401/403/200 testée |
| Modèles, UML, authentification, rôles | 2,5 | ✅ | ✅ UML repris dans les slides ; portefeuille dans le JWT (exigence § 2.2) |
| Simulateur + ML | 2 | ✅ | ✅ Détection identique après une installation de zéro |
| Agent, MCP, Skills | 4 | ✅ | ✅ Agent réel via MCP dans Docker ; **3 ressources** et 6 outils MCP ; cas `COMPLETED` et `ESCALATED` enregistrés |
| Blockchain + ZK | 1,5 | ✅ | ✅ Reçu vérifié 7/7, règlement et crédit carbone lus par l’API REST ; démonstration on-chain (fraude refusée par la preuve, sans émission) ; slides 13 et 14 |
| Dashboard, n8n, Docker, README | 1,5 | 🟡 | ✅ **Temps réel (SSE)**, console darija asynchrone, **alerte n8n → Telegram vérifiée**, Docker vérifié de zéro, README final |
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
| **L’humain valide, l’IA propose** (Rôle 2) | L’agent écrit des plannings `PROPOSED` ; seuls l’auditeur (son gouvernorat) et l’admin les passent en `APPLIED` ou `CANCELLED`. Le compte agent ne valide pas ses propres propositions |
| **`darja-intent` synchrone et asynchrone** (Rôle 2) | Synchrone pour la démo (le `tx_hash` est dans la réponse) ; `?async=true` pour le dashboard (202, puis adresse d’état), avec 10 commandes par minute et par utilisateur |
| **Gouvernorat obligatoire pour l’auditeur** (Rôle 2) | Contrôle de sécurité fait par les règles déterministes du parseur, avant l’agent : le LLM ne décide jamais du périmètre |
| **SSE plutôt que WebSockets** (Rôle 3) | Flux à sens unique, HTTP simple, même authentification JWT que l’API, compatible avec la vue Django synchrone ; pas de Django Channels à déployer |
| **Une seule source de règles d’accès** (Rôles 2 et 3) | REST, GraphQL et SSE appellent les mêmes fonctions `xxx_visible_to` de `permissions.py` : mêmes réponses partout |
| **`tx_hash` réutilisé, aussi côté REST** (Rôle 1) | `darja-intent` lit `parsed_intent_json["tx_hash"]` comme `TriggerUrgentAudit` ; pas de changement de modèle |

**Risques et limites**

| Risque | Parade |
|---|---|
| Vidéo pas encore enregistrée | Script prêt (`livrables/script_video.md`) ; l’archive prévient si le `.mp4` manque |
| Alerte Telegram liée à l’identifiant du bot configuré dans n8n | Le jeton du bot n’est jamais dans le dépôt : sur une nouvelle machine (ou après `down -v`), lancer `.\workflows\configurer_telegram.ps1 -Token "<jeton du bot>"`, qui crée l’identifiant, publie le workflow et envoie une alerte de test. Sans lui, l’alerte est perdue mais la détection n’est pas bloquée |
| Résultat asynchrone de `darja-intent` en cache mémoire | Perdu au redémarrage de `web` ; le client relance la commande. Redis serait nécessaire avec plusieurs processus |
| Pas de `DataLoader` GraphQL | N+1 évité par préchargement ; à justifier à l’oral (vue synchrone) |
| `docker compose down -v` efface aussi les données n8n | Réimporter le workflow et l’identifiant Telegram avant d’enregistrer (voir le script de la vidéo) |
| Installation de zéro vérifiée sur une seule machine | Refaite sur la machine du Rôle 5 (8 décembre) : chaîne complète et 7/7. Un PostgreSQL Windows qui occupe déjà le port 5432 empêche `db` de démarrer : arrêter ce service, ou exposer `db` sur un autre port par un fichier d’override |
| Données simulées | F1, pointe de Tozeur et crédits carbone sont mesurés sur nos propres données : à présenter comme une démonstration |

---

## 8. Livrables et remise

| Livrable | Responsable | État |
|---|---|---|
| Code (dernières fusions des Rôles 2 à 5 et correctifs de la finalisation) | Tous | ✅ 328 tests, 0 échec ; à fusionner dans `main` après relecture |
| Présentation `SolarSouk-STEG_Track7_slides.pdf` (`livrables/`) | Rôle 1 (assemblage), chaque rôle pour sa partie | ✅ 22 slides, à jour (328 tests, supervision, alerte Telegram) |
| Captures (`livrables/captures/`) | Rôle 1 (dashboard, UML, API, agent) ; Rôle 5 (démo on-chain) ; Rôle 3 (Telegram, n8n) | ✅ |
| Vidéo `.mp4`, 5 à 10 min | Tous, d’après `livrables/script_video.md` | ⬜ |
| Archive de remise | Rôle 1 : `.\livrables\make_archive.ps1 -Section "3BI1" -Group "<numéro>"` | ⬜ après la vidéo |
| Rapport de la Semaine 4 (ce README) | Rôle 1 (assemblage), parties de chaque rôle | ✅ |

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
| Pourquoi un membre de coopérative ne peut-il pas commander l’agent ? (Rôle 2) | Une commande peut produire une preuve et une transaction on-chain : ce pouvoir est réservé aux rôles de supervision ; le membre consulte ses données. |
| Quelle différence entre un outil et une ressource MCP ? (Rôle 2) | Un outil calcule ou agit (prévoir, optimiser, prouver, régler) ; une ressource est un document que l’agent lit pour connaître le contexte (réseau, tarifs, anomalies), sans rien déclencher. |
| Pourquoi 409 quand on approuve un planning déjà annulé ? (Rôle 2) | La demande est bien formée ; c’est l’état de la ressource qui l’empêche : 409 Conflict décrit exactement ce cas. |
| Pourquoi limiter le débit de `darja-intent` ? (Rôle 2) | Chaque commande consomme le quota Groq partagé et peut écrire une transaction : sans limite, un utilisateur épuiserait le quota de tous. |
| Pourquoi SSE et pas WebSockets ? (Rôle 3) | Les données ne vont que du serveur vers le client ; SSE reste du HTTP simple, avec la même authentification JWT et le même filtrage par rôle que l’API. |
| Pourquoi pas de DataLoader ? (Rôle 3) | Le DataLoader de Strawberry est asynchrone et notre vue est synchrone ; le N+1 est évité par `Prefetch` et `select_related`, vérifié par un test qui compte les requêtes SQL. |
| REST, GraphQL et SSE peuvent-ils donner des réponses différentes ? (Rôles 2 et 3) | Non : les trois appellent les mêmes fonctions `xxx_visible_to` de `permissions.py`. |
| Que fait l’agent si la commande darija n’est pas comprise ? (Rôle 4) | Il s’arrête en `ESCALATED` (confiance 0,2), sans appeler d’outil ni écrire de reçu, et transmet à un opérateur humain : montré dans `role4_agent_cases.txt`. |
| Le LLM peut-il inventer un gouvernorat ou une intention ? (Rôle 4) | Non : les règles déterministes passent d’abord ; le LLM ne complète que par des valeurs de la liste autorisée. |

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

Puis : API `http://localhost:8000/api/v1/`, GraphQL `http://localhost:8000/graphql/`, dashboard `http://localhost:8501`, n8n `http://localhost:5678`.

**Alerte n8n → Telegram (une fois, et après chaque `down -v`)** : `.\workflows\configurer_telegram.ps1 -Token "<jeton du bot>"`. Le script crée l’identifiant « Telegram account » attendu par le workflow, importe et publie `workflows/solarsouk_n8n_critical_alert.json`, puis envoie une alerte LOW (filtrée) et une alerte CRITICAL de test ; code de sortie 1 si Telegram refuse (jeton invalide, destinataire sans `/start`).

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
| `backend/tunisovereign_core/api_rest.py`, `billing.py`, `permissions.py`, commande `refresh_settlements` | API REST (dont `darja-intent` asynchrone, validation des plannings), facture, permissions | Rôle 2 | ✅ |
| `backend/tunisovereign_core/schema_graphql.py`, `sse_realtime.py` | GraphQL ; flux temps réel SSE | Rôle 3 | ✅ |
| `grpc_service/`, `protos/`, `simulator/` | gRPC (HMAC, audit urgent), simulateur | Rôle 1 | ✅ |
| `agent/langgraph_agent.py`, `agent/mcp_bridge.py`, `agent/llm.py` | Agent LangGraph, pont MCP, LLM, règlement et crédit carbone | Rôle 4 | ✅ |
| `agent/skills/` | Prévision (Rôle 1), optimiseur et darja (Rôle 4), preuve ZK (Rôle 5) | Rôles 1, 4, 5 | ✅ |
| `mcp_server/` | Serveur SolarGridMCP (6 outils, 3 ressources), client de démonstration | Rôle 2 | ✅ |
| `contracts/` | Contrat, vérificateur, circuit ZK, client web3, vérification de `tx_hash`, démonstration on-chain (`demo_onchain.py`) | Rôle 5 | ✅ |
| `dashboard/` | `streamlit_command_center.py` (6 onglets, mode temps réel, console darija) ; `check_graphql.py` (page d’essai) | Rôle 3 | ✅ |
| `workflows/` | `solarsouk_n8n_critical_alert.json` (alerte Telegram sur CRITICAL) | Rôle 3 | ✅ |
| `Dockerfile`, `docker-compose.yml`, `.env.example` | Image (Python + Node), services, configuration | Rôle 1 | ✅ |
| `livrables/` | Présentation PDF, captures (dashboard, UML, API, agent, démo on-chain), script de la vidéo, script de l’archive | Rôle 1 (assemblage), tous | 🟡 vidéo à ajouter |
| `docs/` | `models.md`, `contrats_interfaces.md`, `api_rest.md`, `mcp_tools.md`, `uml.md`, `notes_role1.md` à `notes_role5.md` | Tous | ✅ |

### Annexe C — Conformité à l’énoncé officiel (Track 7)

| Exigence de l’énoncé | Réf. | État | Situation |
|---|---|---|---|
| Skills `IrradianceAndLoadForecasterSkill`, `PumpPeakShavingOptimizerSkill`, `ZKGreenEnergyOriginProverSkill` et serveur `SolarGridMCP` | § 3 | ✅ | Les 3 skills sont réelles, appelées via MCP |
| Périmètre : 4 gouvernorats, surcharge > 92 %, pompes 10 h–15 h | § 3 | ✅ | Repris tels quels |
| REST (DRF) : cooperatives, telemetry, anomalies, zk-receipts, darja-intent ; inscription et connexion | 1.1 | ✅ | Tous livrés ; règlements et reçus relus après la démonstration de zéro |
| GraphQL (Strawberry) imbriqué avec DataLoader | 1.2 | 🟡 | Imbriqué et filtré par rôle (règles de `permissions.py`) ; N+1 évité par préchargement, sans DataLoader |
| gRPC (proto3) : flux client, signature HMAC | 1.3 | ✅ | 33 600 mesures signées ; paquets falsifiés rejetés ; `TriggerUrgentAudit` renvoie toujours le `tx_hash` |
| Temps réel (WebSockets ou SSE) | § 1, 6.1 | ✅ | SSE `/api/v1/stream/events/`, filtré par rôle ; mode temps réel du dashboard |
| Modèles Django fidèles aux UML de classes et de séquence | 2.1 | ✅ | 12 modèles ; `docs/uml.md` et slides |
| JWT avec rôle, gouvernorat et portefeuille ; permissions ; secrets dans `.env` | 2.2 | ✅ | |
| Simulateur : motifs diurnes, injection d’anomalies reproductible | 3.1 | ✅ | Même détection après une installation de zéro |
| ML : IsolationForest intégré à Django, précision, rappel, F1 | 3.2 | ✅ | F1 = 0,83 ; tests automatisés |
| Agent LangGraph cyclique (ReAct + Plan-and-Solve), checkpointing PostgreSQL, Groq ou Ollama | 4.1 | ✅ | Boucle d’auto-correction (3 tours), `PostgresSaver`, Groq |
| Serveur MCP : au moins 2 ressources et 2 outils | 4.2 | ✅ | 3 ressources, 6 outils |
| Au moins 3 classes Skill réutilisables, testées | 4.3 | ✅ | 4 skills (+ darja) |
| Contrat Solidity déployé via Web3.py, `tx_hash` stocké dans Django | 5.1 | ✅ | Déployé automatiquement sur un Anvil neuf ; vérifié 7/7 |
| Preuve de conformité au quota sans fuite de données | 5.2 | ✅ | Groth16 ; limites documentées |
| Dashboard : carte, graphes, trace de l’agent, console, vérificateur ; n8n | 6.1 | ✅ | 6 onglets, mode temps réel (SSE), console darija asynchrone, vérification on-chain ; workflow n8n et alerte Telegram vérifiés de bout en bout |
| `docker compose up` seul ; README d’architecture | 6.2 | ✅ | Tous les services démarrent avec `up`, vérifié de zéro ; données de démo par `run --rm simulate` ; architecture dans `docs/uml.md` |
| Remise : code, slides, vidéo | § 7.1 | 🟡 | Code prêt (328 tests) ; présentation PDF finale ; vidéo et archive à faire (§ 8) |

### Annexe D — Lexique

| Terme | Définition |
|---|---|
| **Agent** | Programme qui enchaîne des étapes de décision en appelant des outils |
| **Anvil** | Blockchain de test locale, sans valeur réelle |
| **API** | Interface par laquelle un programme en utilise un autre ou lit ses données |
| **Blockchain** | Registre partagé et infalsifiable : chaque enregistrement est lié aux précédents |
| **Checkpointing** | Sauvegarde de l’état de l’agent après chaque étape |
| **Commitment** | Empreinte d’une donnée secrète : elle engage son auteur sans la dévoiler |
| **Crédit / token carbone** | Certificat de CO₂ évité ; ici le token TSCO2, 1 unité = 1 g |
| **Darja** | Arabe dialectal tunisien, ici écrit en arabizi (3 = ع, 7 = ح, 9 = ق), en arabe ou mêlé de français |
| **DataLoader** | Technique de GraphQL qui regroupe les requêtes SQL pour éviter le problème N+1 |
| **Docker** | Outil qui exécute chaque composant dans un conteneur identique sur toutes les machines |
| **F1** | Note de 0 à 1 combinant anomalies retrouvées (rappel) et peu de fausses alertes (précision) |
| **Feeder** | Départ électrique qui alimente un groupe de clients, avec une capacité en kW |
| **gRPC** | Technologie de communication rapide entre programmes, avec un format de message strict |
| **Groth16** | Système de preuve ZK compact, vérifiable par un contrat Ethereum |
| **HMAC** | Signature calculée avec une clé partagée : elle prouve qu’un message n’a pas été modifié |
| **Idempotent** | Relancer une opération donne le même résultat, sans doublons |
| **Incident** | Anomalies CRITICAL d’un même nœud (ou feeder) le même jour ; l’agent est lancé une fois par incident |
| **IsolationForest** | Algorithme de ML qui détecte les points atypiques sans exemples d’anomalies |
| **JWT** | Jeton signé qui prouve l’identité d’un utilisateur après sa connexion |
| **kW / kWh** | Puissance à un instant (kW) ; énergie consommée ou produite sur une durée (kWh) |
| **LangGraph** | Bibliothèque pour décrire le déroulement d’un agent comme un graphe d’étapes |
| **MCP** | Protocole standard qui permet à un agent d’appeler des outils |
| **Migration** | Journal des modifications de la structure de la base de données |
| **Millime** | Millième de dinar ; unité de stockage des montants |
| **N+1** | Défaut où une liste de N objets déclenche N requêtes SQL supplémentaires |
| **Net-metering** | Règlement de la différence entre l’énergie injectée et l’énergie soutirée |
| **Nœud solaire** | Parcelle équipée d’un onduleur, qui envoie ses mesures |
| **OneToOne** | Lien où un objet en désigne exactement un autre (ici : un reçu, une exécution) |
| **Onduleur** | Appareil qui convertit le courant des panneaux et en mesure la production |
| **Plan-and-Solve** | L’agent rédige d’abord un plan, puis l’exécute étape par étape |
| **Précision / rappel** | Précision : part des alertes qui sont justifiées. Rappel : part des vraies anomalies retrouvées |
| **Prosumer** | Client qui produit et consomme de l’électricité |
| **Quota** | Limite fixée à une coopérative ; la preuve ZK vérifie que les kWh verts déclarés ne la dépassent pas |
| **Ressource (MCP)** | Donnée que le serveur MCP met à disposition de l’agent en lecture ; un outil, lui, exécute une action ou un calcul |
| **REST / GraphQL** | Deux façons d’exposer les données : adresses fixes (REST) ou requêtes sur mesure (GraphQL) |
| **Skill** | Fonction spécialisée que l’agent peut appeler |
| **SSE / WebSocket** | Deux techniques qui permettent au serveur d’envoyer des données au navigateur en continu |
| **STEG** | Société tunisienne de l’électricité et du gaz, opérateur national du réseau |
| **Stub** | Version provisoire d’une fonction qui respecte sa signature |
| **UTC** | Heure universelle de référence, sans changement saisonnier |
| **ZK (zero-knowledge)** | Preuve qu’une affirmation est vraie sans révéler la donnée secrète |
