# Notes du Rôle 1 (Ali) : données, ML, infra et documentation

Journal de travail pour les slides et la défense orale individuelle.
**À mettre à jour à chaque push** : ajouter une entrée en haut de « Journal », cocher la liste d'avancement, et commiter ce fichier avec le reste du travail.

## Comment mettre à jour ce fichier (30 secondes)

1. Copier le modèle d'entrée ci-dessous en tête de la section « Journal ».
2. Le remplir : ce qui a été fait, pourquoi ce choix, ce qui n'est pas vérifié.
3. Cocher l'objectif concerné dans « Avancement ».
4. Ajouter dans « Pour la défense » une question probable et sa réponse en une phrase, si l'incrément en suggère une.
5. Commiter ce fichier avec le reste (même commit, même push).

### Modèle d'entrée

```
### Incrément N : titre court (AAAA-MM-JJ, branche xxx)
- Fait : ...
- Pourquoi : ...
```

## Avancement des objectifs du Rôle 1

- [x] 1a. Spec de la migration 0002 dans `docs/models.md`
- [x] 1b. `models.py` et migration 0002 (appliquée et testée en local)
- [x] 2a. Stub de `forecast_peak_load` (contrat d'interface respecté, tests automatisés)
- [x] 2b. Vrai modèle de prévision (profil horaire moyen des jours précédents + ajustement)
- [x] 3. Anomalies de nœud (IsolationForest) : type, sévérité, enregistrement dans `detect_anomalies` (Semaine 2)
- [x] 4. gRPC : `run_agent` sur anomalie CRITICAL, branchement de `TriggerUrgentAudit`
- [x] 4b. Déclenchement automatique de l'agent sur les incidents CRITICAL après la détection, `agent_trigger.py` (Semaine 2)
- [x] 5. Docker (Dockerfile, compose, démarrage vérifié) et README (facteur d'émission sourcé, tarifs signalés non officiels) (Semaine 2)
- [x] 5b. Évaluation du ML documentée : précision 0,88, rappel 0,79, F1 0,83 ; règle feeder F1 1,0 (Semaine 2)
- [x] 5c. Rapport et README présentés par semaine (Semaine 2 en tête) (Semaine 2)
- [x] 6a. UML de classes (`docs/uml.md`, § 1) (Semaine 3)
- [x] 6b. Diagrammes de séquence : chaîne complète et commande darija ; graphe de l'agent (`docs/uml.md`, § 2 à 4) (Semaine 3)
- [x] 6c. Schéma d'architecture et matrice des protocoles (`docs/uml.md`, § 5) (Semaine 3)
- [x] 6d. Slides `.pptx` et `.pdf` (`livrables/`, Semaine 4) ; script de la vidéo (`livrables/script_video.md`)
- [ ] 6d-bis. Enregistrement de la vidéo `.mp4` (écran + voix, avec les Rôles 2 à 5)
- [x] 6e. Fusion des branches : `Alibranch` → `testmain` → `main` (vérifié le 8 décembre : les deux sont dans `origin/main`, branche `WEEK4-Build_(same_as_main)`)
- [x] 7. Test de bout en bout avec l'agent réel du Rôle 4 et `TriggerUrgentAudit` (Semaine 3)
- [x] 7b. gRPC : signature HMAC-SHA256 des paquets (simulateur → serveur) (Semaine 3)
- [x] 7c. Tests automatisés : `detect_anomalies`, `agent_trigger.py`, serveur gRPC, seed (Semaine 3)
- [x] 7d. Alerte n8n (webhook du Rôle 3) depuis `agent_trigger.py` (Semaine 3)
- [x] 7e. Docker : Node + snarkjs dans l'image, Anvil persistant (`--state`) (Semaine 3)
- [x] 8. Démarrage en une commande `docker compose up` (critère 6.2 de l'énoncé) : tous les services démarrés par `up` ; les données de démo restent chargées par `docker compose run --rm simulate` (choix assumé et documenté : ~1 min d'agent réel, pas à chaque démarrage)
- [x] 9. `TriggerUrgentAudit` renvoie le `tx_hash` d'un reçu réutilisé, avec un test (Semaine 4)
- [x] 10. Démonstration de zéro dans Docker (`down -v`, `up -d --build`, `run --rm simulate`), reçus et règlements vérifiés (Semaine 4)
- [x] 11. Script de l'archive de remise (`livrables/make_archive.ps1`), essayé à blanc (Semaine 4)
- [x] 12. Finalisation : conteneurs reconstruits sur le code final, `tx_hash` réutilisé aussi dans `darja-intent` (REST), 328 tests relancés, captures API et agent, README final (Semaine 4)

## Prochaines étapes

### Semaine 3 (Rôle 1)

- Je vous envoie le .env commun du projet (il contient la clé Groq de l'agent).

Mettez-le à la racine du dépôt, nommé exactement .env.
Ne le commitez jamais : il est déjà dans le .gitignore.
Relancez avec docker compose up -d --build. La clé est partagée, donc on partage aussi le quota gratuit Groq. Si l'agent affiche seulement le texte déterministe, le quota est peut-être atteint : ça repart tout seul après quelques minutes.

- [x] **Diagrammes** : UML de classes (6a), séquences (6b), architecture (6c) : `docs/uml.md`.
- [x] **Test de bout en bout avec l'agent de Mouin** (7) et `TriggerUrgentAudit` : voir le journal du 7 décembre.
- [x] **Contrat gRPC de l'énoncé** : flux client conforme ; signature HMAC implémentée.
- [x] **Tests automatisés** pour `detect_anomalies`, `agent_trigger.py`, le serveur gRPC et le seed.
- [x] **Trancher « qui écrit quoi »** : décision écrite dans `docs/models.md`.
- [x] **Facteur d'émission** : 0,468 retenu, dans `.env.example` et le brouillon `docs/READMEWEEK3.md` (source IEA à revérifier).
- [x] **Rapport de la Semaine 3** : brouillon `docs/READMEWEEK3.md` (parties du Rôle 1 rédigées, repères « À compléter » pour les autres rôles) ; il remplacera `README.md` à la fin de la Semaine 3.
- [ ] **Intégration** : toutes les branches sont réunies dans `Alibranch` et l'image Docker est reconstruite ; restent la fusion dans `testmain` et l'installation de zéro sur une machine propre. Ne **pas** fusionner `origin/mouin-role4` (ancienne copie qui effacerait le travail du Rôle 3).
- [x] **Docker** : Node dans l'image, Anvil persistant, alerte n8n.
- [ ] *(Optionnel, avec le Rôle 3)* Météo réelle via n8n et Open-Meteo : abandonné faute de temps (limite assumée).

### Semaine 4 (Rôle 1)

- [x] **Fusion** `Alibranch` → `testmain` → `main` : faite (branche `WEEK4-Build_(same_as_main)`).
- [x] **`TriggerUrgentAudit`** : `tx_hash` d'un reçu réutilisé lu dans `parsed_intent_json["tx_hash"]`, test ajouté, vérifié en réel (voir le journal).
- [x] **Démonstration de zéro** dans Docker : chaîne complète, `verify_tx.py` 7/7, règlement et crédit carbone lus par l'API REST.
- [x] **Slides** (`livrables/SolarSouk-STEG_Track7_slides.pptx` et `.pdf`, 19 slides avec notes de l'orateur) : architecture, UML de classes, séquence, graphe de l'agent, matrice des protocoles, métriques ML, résultats de la démo, captures du dashboard, tests, barème, limites.
- [x] **Captures** : 6 onglets du dashboard et diagrammes UML en PNG (`livrables/captures/`).
- [x] **Script de la vidéo** (`livrables/script_video.md`) : déroulé minuté par rôle, commandes prêtes à copier.
- [ ] **Vidéo** (`.mp4`, 5 à 10 minutes) : à enregistrer (écran + voix) en suivant le script ; la déposer dans `livrables/`.
- [ ] **Remise** : lancer `.\livrables\make_archive.ps1 -Section "<section>" -Group "<numéro>"` une fois la vidéo ajoutée ; il donne l'archive et l'objet du message `[DS22026-2027-Track#7]SolarSouk-STEG-[Section]-[GroupNumber&Members]`.
- [x] **Installation de zéro sur une seconde machine** : refaite par le Rôle 5 sur sa machine (8 décembre), chaîne complète et 7/7.
- [x] **README de la Semaine 4** : rédigé ; rapport de la Semaine 3 référencé par son lien Google Docs en tête du README (`docs/README_WEEK3.md` retiré).
- [x] **README final** : description détaillée du projet (reprise du rapport de la Semaine 1), parties des Rôles 2 à 5 intégrées, 328 tests.
- [x] **Présentation finale en PDF seulement** (`livrables/SolarSouk-STEG_Track7_slides.pdf`, 22 slides) : SSE ajouté à la chaîne et à la matrice des protocoles, nouvelles slides « Supervision » (17) et « Alerte n8n → Telegram » (18), 328 tests, barème à jour. PDF rendu par LibreOffice dans un conteneur Docker temporaire ; le `.pptx` de travail est retiré du dépôt, `make_archive.ps1` n'exige plus que le PDF.
- [ ] **README** : passer la vidéo et l'archive en ✅ après la remise.
- [ ] **Préparation de la défense orale** : relire ce journal, répéter les réponses de « Pour la défense ».

## Journal (le plus récent en haut)

### Semaine 4 — Finalisation (2026-12-08, soir, branche Alibranch, non commité)
- **Conteneurs en retard sur le code** : `web`, `grpc` et `dashboard` tournaient sur une image antérieure aux fusions des Rôles 3 et 5 (pas de `sse_realtime.py`, ancienne API). Reconstruits avec `docker compose up -d --build --no-deps web grpc dashboard`, sans toucher à `db` ni à Anvil.
- **Défaut trouvé en capturant l'API** : sur une période déjà réglée, `darja-intent` répondait `tx_hash: null` alors que la recommandation de l'agent citait `0x42cc0a26…`. Même cause que `TriggerUrgentAudit` (reçu OneToOne lié à la 1re exécution). Correctif dans `execution_summary` (`api_rest.py`) : lecture de `parsed_intent_json["tx_hash"]` ; test `test_recu_reutilise_sur_periode_deja_reglee`. Vérifié avec l'agent réel : `tx_hash` renvoyé, `is_verified_on_chain = true`.
- **Dernier commit du Rôle 2** (`5de73ef`) : le code était déjà fusionné ; repris `client_example.py`, l'incrément 5 de `notes_role2.md` et une ligne de `mcp_tools.md`.
- **Captures** : `livrables/captures/role2_api_demo.txt` (JWT, filtrage par rôle, règlement et reçu, refus darija 403/400, asynchrone 202 → `COMPLETED`, `approve` 403/200/409) ; `role4_agent_cases.txt` (`COMPLETED` 4 outils en `mode = mcp`, `ESCALATED` confiance 0,2).
- **Tests relancés** : Django **213** ; sans base **77** ; pipeline ZK **19** ; Foundry **19**. **Total : 328, 0 échec.**
- **n8n** : workflow importé dans le n8n local ; n8n refuse l'activation sans l'identifiant « Telegram account ».
- **Rapport** : § 1 du README complété par la description du rapport de la Semaine 1 ; parties des Rôles 2 à 4 rédigées à partir des commits, du code et des captures ; rapport de la Semaine 3 remplacé par son lien Google Docs (`docs/README_WEEK3.md` supprimé).
- Puis : présentation finale en PDF (22 slides) et `.pptx` retiré ; alerte Telegram vérifiée par le Rôle 3 (captures), message du workflow amélioré.
- Non fait : vidéo ; archive (numéro de groupe à confirmer).

### Semaine 4 — `tx_hash` réutilisé, démo de zéro, slides, remise (2026-12-08, branche main)
- **`TriggerUrgentAudit`** (`grpc_service/server.py`) : si aucun reçu n'est rattaché à l'exécution, le serveur lit le `tx_hash` que l'agent (Rôle 4) recopie dans `parsed_intent_json["tx_hash"]` quand il réutilise le reçu d'une période déjà réglée. Nouveau test `test_reused_receipt_tx_hash_is_read_from_parsed_intent` (deux exécutions, un seul reçu, même `tx_hash` renvoyé deux fois). `docs/uml.md` § 2 précisé.
- **Démonstration de zéro dans Docker** : `docker compose down -v`, `up -d --build` (8 services ; `init` applique les migrations et le seed), `run --rm simulate` :
  - 33 600 / 33 600 paquets signés HMAC ; 42 surcharges + 202 anomalies de nœud = 244 événements (identique aux Semaines 2 et 3) ;
  - contrat déployé automatiquement à `0xe7f1725E…` (adresse attendue, celle de `.env.example`) ;
  - exécution 1 (anomalie 37, Feeder-TOZ-01) : `COMPLETED`, confiance 0,9, 4 outils en `mode = mcp`, aucun stub ; 2 `PumpSchedule` PROPOSED (TOZ-001 10 h–12 h, TOZ-002 12 h–14 h UTC, le 9 décembre) ;
  - reçu au bloc 36 ; `verify_tx.py` **7/7** ; règlement n° 1 TOZ-001 `PENDING` relié au reçu ; crédit carbone 30 kWh × 0,468 = **14,04 kg** ;
  - `GET /api/v1/settlements/` et `/zk-receipts/` en `auditeur_tozeur` : 200, le règlement porte son `tx_hash` et son crédit carbone.
- **Correctif vérifié en réel** : `test_audit_client.py` dans le conteneur `grpc` → TOZ-001 lance l'exécution 2 sur la même période ; 1 seul reçu en base, et `TriggerUrgentAudit` renvoie `COMPLETED` **avec** `tx_hash = 0x42cc0a26…` (vide en Semaine 3) ; KEB-001 → `NO_CRITICAL_ANOMALY` ; XXX-999 → `UNKNOWN_NODE`.
- **Défaut trouvé pendant la démo** : dans Docker, le dashboard s'arrêtait sur « DASHBOARD_PASSWORD est absent du fichier .env » (le `.env` partagé n'a pas cette clé). Correctif dans `docker-compose.yml` : `DASHBOARD_PASSWORD` prend par défaut `SEED_USER_PASSWORD`, puis le mot de passe de démo du seed. Après correction, les 6 onglets s'affichent (captures dans `livrables/captures/`).
- **Tests rejoués** : Django **165/165** (164 + le nouveau test) ; sans base **77/77**. Foundry (19) et pipeline ZK (16) inchangés depuis la Semaine 3. **Total : 277 tests.**
- **Slides** : `livrables/SolarSouk-STEG_Track7_slides.pptx` et `.pdf`, 19 slides avec notes de l'orateur. Diagrammes rendus depuis le Mermaid de `docs/uml.md` (séquence simplifiée à 6 participants pour la slide, la version détaillée reste dans `docs/uml.md`). Vérifiées : validation du fichier et relecture visuelle de chaque slide.
- **Vidéo** : `livrables/script_video.md` (déroulé de 8 à 9 minutes, segment de chaque rôle, commandes). L'enregistrement (écran + voix) reste à faire.
- **Remise** : `livrables/make_archive.ps1` prend les fichiers suivis par git et les nouveaux fichiers non ignorés (jamais `.env`, `node_modules`, `.venv`), vérifie la présence des slides, prévient si la vidéo manque. Essai à blanc : 127 fichiers, aucun secret.
- Non fait / limites : vidéo à enregistrer ; numéro de groupe et section à confirmer pour le nom de l'archive ; installation sur une seconde machine ; alerte Telegram non testée sur cette machine (workflow n8n non importé : HTTP 404, détection non bloquée) ; `down -v` a effacé les données n8n locales (rien n'y était configuré).

### Semaine 3 — Fusion de `mouin-final` et validation finale (2026-12-08, branche Alibranch)
- Fait : fusion de `mouin-final` (Rôle 4) dans `Alibranch` (commit `15a138b`), sans conflit. Apporte `write_settlement` dans `agent/langgraph_agent.py` (écriture de `NetMeteringSettlement` et `CarbonCredit`), 6 tests (`agent/test_write_settlement.py`) et ses mises à jour de `docs/notes_role4.md` et `docs/READMEWEEK3.md`.
- Revue du code fusionné : `write_settlement` utilise `billing.settlement_amounts` et `billing.period_is_complete` (présents dans `billing.py`), `update_or_create` sur `(node, period_start, period_end)`, `get_or_create` sur le crédit ; point de sauvegarde `transaction.atomic` (une erreur n'annule ni le planning ni le reçu).
- Tests relancés (Docker Desktop, `db` et `anvil-blockchain`) : Django **164/164** ; sans base **77/77** (71 + 6 nouveaux) ; Foundry **19/19** ; `contracts.test_zk_pipeline` **16/16** en 71 s. **Total : 276 tests, 0 échec.**
- Exécution réelle 15 : « 7arrek el pompe TOZ-001 fi Tozeur lil 9ayla » → `COMPLETED`, confiance 0,9, 0 nouvelle tentative, 4 outils en `mode = mcp`, `checkpointer = postgres`, Groq `openai/gpt-oss-20b` ; pointe 98,3 % → 40,5 % ; reçu au bloc 2798 ; **règlement n° 8** TOZ-001 (09/12 10 h–12 h UTC) `PENDING`, net 0 millime (mesures de la période pas encore arrivées), relié au reçu ; **crédit carbone 30 kWh × 0,468 = 14,04 kg**. `verify_tx.py` : 7 contrôles sur 7. `GET /api/v1/settlements/` en `auditeur_tozeur` : 200, règlement listé avec son `tx_hash`.
- Reste (mon code) : `TriggerUrgentAudit` cherche le `tx_hash` par `OnChainZKReceipt.agent_execution` ; Mouin recopie désormais le `tx_hash` dans `parsed_intent_json["tx_hash"]`, que le serveur gRPC ne lit pas encore.

### Semaine 3 — Validation de la chaîne dans Docker (2026-12-07, branche Alibranch)
- Fait : image reconstruite (Python + Node), `docker compose up -d` (tous les services en une commande), puis `docker compose run --rm simulate` : 33 600 paquets signés acceptés, 244 événements, agent `COMPLETED`, confiance 0,9, preuve ZK générée **dans le conteneur**.
- Défaut 1 trouvé : dans Docker, le serveur MCP ne démarrait pas et l'agent repassait en appel direct (`mode = direct`). Cause : le client MCP stdio ne transmet au sous-processus que `PATH`, `HOME`... ; sans `DATABASE_URL`, Django s'arrête. Sous Windows le défaut était masqué parce que `settings.py` relit le `.env` à la racine, absent de l'image. Correctif d'une ligne dans `agent/mcp_bridge.py` (`env=dict(os.environ)`), signalé à Mouin. Après correction : les 4 outils en `mode = mcp` dans Docker.
- Défaut 2 trouvé : `CONTRACT_ADDRESS` (`.env.example`) contenait l'adresse du **vérificateur** (nonce 0), pas celle du ledger (nonce 1) : chaque conteneur redéployait un contrat. Corrigé (`0xe7f1725E…`) ; avec `--state`, le ledger reste à cette adresse. Persistance vérifiée en redémarrant Anvil.
- Limite : un nouveau passage de l'agent sur la même période produit le même commitment et réutilise le reçu existant. Pour la démo, partir de `docker compose down -v` pour que base et chaîne repartent ensemble.
- Non vérifié : alerte Telegram (workflow non importé dans le n8n de cette machine : réponse 404, détection non bloquée).

### Semaine 3 — Test de bout en bout avec l'agent réel (2026-12-07, branche Alibranch)
- Fait : base relancée de zéro côté données (simulateur `--clear`, `detect_anomalies --clear --max-agent-runs 1`) avec le vrai agent de Mouin, Anvil et Groq.
- Résultat :
  - 33 600 / 33 600 paquets **signés HMAC** acceptés ; 42 surcharges + 202 anomalies de nœud = 244 événements (identique à la Semaine 2 : la détection est reproductible) ;
  - exécution 11 (anomalie 860, Feeder-TOZ-01, 6 décembre 18 h UTC) : `COMPLETED`, confiance 0,9, aucune nouvelle tentative ; 4 outils appelés **via MCP** ; skills `LLMPlanner`, prévision, optimiseur, preuve ZK, `LLMExplainer` ;
  - pointe prévue 98,3 % → 40,5 % ; 2 `PumpSchedule` PROPOSED (TOZ-001 10 h–12 h UTC, TOZ-002 12 h–14 h UTC) ;
  - preuve Groth16 pour TOZ-001, transaction au bloc 211, `OnChainZKReceipt` vérifié ; `verify_tx.py` : **7 contrôles sur 7** (dont `groth16_proof_valid` et `commitment_matches_db`), 14 040 g de TSCO2 émis (facteur 0,468) ;
  - n8n arrêté pendant le test : le message « Alerte n8n non envoyée » s'affiche et la détection se termine normalement (comportement voulu).
- `TriggerUrgentAudit` (client `grpc_service/test_audit_client.py`) : TOZ-001 → `COMPLETED` ; KEB-001 → `NO_CRITICAL_ANOMALY` ; XXX-999 → `UNKNOWN_NODE`.
- Limite constatée : pour TOZ-001, `tx_hash` est vide. La période venait d'être réglée par l'exécution 11 ; le contrat refuse un second règlement (`already_settled`), et le reçu reste rattaché à la première exécution (`OnChainZKReceipt.agent_execution` est un OneToOne). Ce n'est pas une erreur, mais l'auditeur doit consulter l'exécution d'origine.
- Non vérifié : `NetMeteringSettlement` et `CarbonCredit` restent vides (écriture à faire par le Rôle 4, décision écrite dans `docs/models.md`) ; alerte Telegram réelle (n8n configuré chez Adem uniquement).

### Semaine 3 — HMAC gRPC, alerte n8n, tests, Docker, UML (2026-12-07, branche Alibranch)
- **gRPC, signature HMAC-SHA256** (`grpc_service/telemetry_hmac.py`) : le champ `signature_hmac` du `.proto` existait mais n'était ni rempli ni vérifié. Le simulateur signe chaque paquet avec `TELEMETRY_HMAC_KEY` ; le serveur rejette tout paquet non signé, mal signé ou modifié. Message signé : `node_code|governorate|metric_type|repr(value)|iso_timestamp|0/1`. `repr(float)` est exact et identique des deux côtés (protobuf transporte un double). Comparaison à temps constant (`hmac.compare_digest`). Sans clé, le serveur accepte et le dit au démarrage (mode développement). Le flux client `StreamTelemetry` (`stream TelemetryPacket`) était déjà conforme à l'énoncé.
- **Alerte n8n** dans `agent_trigger.py` (proposition d'Adem, corrigée) : une alerte par incident **lancé** (donc jamais deux fois grâce à l'idempotence des incidents), tout le calcul dans le `try` (un horodatage vide ne plante plus), délai 5 s, jamais bloquant. Le corps JSON correspond aux champs lus par le workflow d'Adem, avec en plus `node_code`.
- **Tests automatisés** (46 nouveaux) :
  - `test_detection_trigger.py` (23) : règle « strictement > 92 % », idempotence, `--clear`, IsolationForest (valeur aberrante → `VOLTAGE_OUT_OF_RANGE` CRITICAL), et **la vérité terrain n'est jamais lue** (inverser `is_injected_anomaly` ne change rien) ; regroupement par incident, ordre et limite, idempotence, agent en panne, agent absent ; alerte n8n (corps, pas d'URL, n8n injoignable, une seule alerte par incident) ;
  - `test_grpc_service.py` (12) : HMAC valide, absent, falsifié, mauvaise clé ; nœud, métrique ou horodatage invalides ; `TriggerUrgentAudit` (4 statuts, dernière anomalie du feeder, `tx_hash`, agent en panne) ;
  - `grpc_service/test_telemetry_hmac.py` (7, sans base) et `test_seed.py` (4).
- **Seed** : `update_or_create` sur les comptes. Explication du `is_staff=True` signalé par Adem : le seed a toujours mis `False` pour ces comptes, mais `get_or_create` ne corrige jamais un compte existant (ancienne base ou modification à la main). Le mot de passe n'est toujours fixé qu'à la création.
- **Docker** : Node + `npm ci` dans l'image (preuve ZK possible dans un conteneur) ; `.dockerignore` corrigé (`node_modules/` n'excluait que la racine : le build échouait sur `contracts/zk/node_modules/.bin`) ; Anvil `--state` dans un volume (reçus vérifiables après redémarrage) ; `N8N_WEBHOOK_URL` et `API_BASE_URL` pour les conteneurs ; `simulate` limité à 1 exécution de l'agent (~1 min chacune).
- **Documentation** : `docs/uml.md` (classes, 2 séquences, graphe de l'agent, architecture, matrice des protocoles) ; `docs/contrats_interfaces.md` (statuts réels, fenêtre 09 h–14 h UTC, clés de retour du Rôle 5, contrats 2.6 à 2.8) ; `docs/models.md` (décision « qui écrit quoi » et facteur d'émission) ; `.env.example` complet.
- **Décisions prises** : facteur d'émission 0,468 kgCO₂/kWh (IEA) retenu ; écriture de `NetMeteringSettlement` et `CarbonCredit` par le Rôle 4.

### Semaine 2 — Objectif 5c : rapport et README par semaine (2026-11-22)
- Fait : le README est reconstruit à partir de l'ancienne version, avec une section « Avancement de la Semaine 2 » en tête (tableau par rôle, détail, résultats, barème, décisions) ; ajout du § 4.12, des compléments du § 4.7, de l'étape 4 de l'annexe C et de questions de défense. Le rapport (version 3) a la même forme : Partie A (Semaine 2) puis Partie B (rapport complet, Semaine 1 conservée).
- Pourquoi : l'équipe doit présenter son avancement semaine par semaine. Les tableaux de la Semaine 1 gardent leur état d'origine, avec une note qui renvoie vers la Semaine 2, pour que chaque semaine reste lisible séparément.
- Recherches : facteur d'émission proposé 0,468 kgCO₂/kWh (moyenne IEA citée par le rapport EPIC Deploy sur la Tunisie, 2026) ; alternative 0,483 (Electricity Maps 2025, citée par le rapport carbone 2025 du groupe Qair). Aucune norme externe ne fixe le seuil de 92 % : il vient de l'énoncé.
- Corrigé au passage : la pointe de Tozeur est à 19 h–20 h 15 **heure de Tunis** (le simulateur travaille en heure locale), soit 18 h–19 h 15 UTC ; l'ancien README disait « UTC ».
- Non vérifié / limite : la page IEA d'origine n'a pas pu être ouverte, le facteur d'émission est à revérifier à la source. Les lignes des Rôles 2 à 5 restent à compléter par leurs auteurs. Le message réel de l'agent (S2.4) est à coller après exécution.

### Semaine 2 — Objectif 4b : déclenchement automatique de l'agent (2026-11-22)
- Fait : nouveau module `agent_trigger.py` dans `tunisovereign_core`, appelé en dernière étape de `detect_anomalies`. Il lance `run_agent(anomaly_id)` sur les incidents CRITICAL. `server.py` est inchangé : `TriggerUrgentAudit` continue de fonctionner à la demande.
- Pourquoi ce choix :
  - Un **incident** = les anomalies CRITICAL d'un même nœud (ou feeder) le même jour ; l'agent est lancé une fois par incident, sur sa première anomalie. 62 anomalies CRITICAL (42 surcharges feeder et 20 anomalies de nœud) ne donnent donc pas 62 exécutions.
  - **Idempotent** : un incident dont une anomalie a déjà une `AgentLoopExecution` n'est jamais relancé.
  - **Borné** : 5 exécutions par lancement, les plus récentes d'abord (`--max-agent-runs`) ; `--no-agent` désactive le déclenchement.
  - **Sans plantage** : si `agent.langgraph_agent.run_agent` n'existe pas (`ImportError`), un message indique le nombre d'incidents en attente. Pas d'exécution factice, comme pour `TriggerUrgentAudit` (même raison : ne pas polluer le tableau de bord).
  - Logique placée dans un module à part plutôt que dans `server.py`, pour la réutiliser depuis la commande sans importer le serveur gRPC.
- Testé : la commande `detect_anomalies --clear` s'exécute sans erreur (après correction de l'emplacement du fichier : `agent_trigger.py` va dans `tunisovereign_core/`, pas dans `management/commands/`).
- Non vérifié / limite : aucun appel réel de `run_agent` (l'agent n'existe pas encore) ; pas de test automatisé. L'idempotence suppose que l'agent enregistre l'anomalie dans `AgentLoopExecution.anomaly` : sinon l'incident serait relancé à chaque exécution.
- Impact sur les autres rôles : **Rôle 4 (Mouin)** : `run_agent(anomaly_id)` doit retourner l'identifiant de l'`AgentLoopExecution` créée et renseigner son champ `anomaly`.

### Semaine 2 — Objectif 3 : anomalies de nœud en base (2026-11-22)
- Fait : dans `ml_anomaly.py`, nouvelle méthode `detect_node_anomalies_from_db` et fonction `classify_node_anomaly` ; dans `detect_anomalies.py`, enregistrement des anomalies de nœud (score, version `isoforest-v1`) et options `--skip-ml`, `--no-agent`, `--max-agent-runs`. Résultat : 202 anomalies de nœud, plus 42 surcharges feeder, soit **244 événements**.
- Pourquoi ce choix :
  - **Type par règles** : l'IsolationForest dit qu'une mesure est inhabituelle, pas pourquoi. Le type vient de règles lisibles : tension hors 220 V ± 6 % (`VOLTAGE_OUT_OF_RANGE`), batterie sous 10 % (`SOC_INCONSISTENT`), production quasi nulle entre 10 h et 15 h (`INVERTER_FAILURE`), pompe hors fenêtre 10 h–15 h (`PUMP_MISALIGNED`), sinon la mesure la plus atypique décide.
  - **Sévérité par rang** : le score d'un IsolationForest n'a pas d'échelle absolue. Les 10 % les plus extrêmes sont CRITICAL, les 30 % suivants MEDIUM, le reste LOW.
  - **Rattachée au nœud, feeder vide** : le feeder reste réservé aux surcharges de niveau feeder.
  - **Idempotent** : `update_or_create` sur (nœud, horodatage, type) ; relancer la commande ne crée pas de doublons.
  - Seuil de batterie corrigé après lecture du simulateur : l'anomalie injectée met la batterie à 1–4 % (et non hors de 0–100 %) ; la règle teste donc « sous 10 % ».
- Testé : exécution locale de `detect_anomalies --clear` : 42 surcharges, 202 anomalies de nœud, 244 au total. Évaluation : IsolationForest précision 0,88, rappel 0,79, F1 0,83 (224 anomalies injectées, 202 signalées, 177 correctes, 25 fausses alertes, 47 manquées) ; règle feeder précision 1,0, rappel 1,0. Répartition par type : `PUMP_MISALIGNED` 130, `INVERTER_FAILURE` 29, `SOC_INCONSISTENT` 28, `VOLTAGE_OUT_OF_RANGE` 15 ; par sévérité : LOW 121, MEDIUM 61, CRITICAL 20.
- Non vérifié / limite : les règles de type sont écrites d'après ce que le simulateur injecte, le F1 mesure la détection et non l'exactitude du type. `PUMP_MISALIGNED` domine car les pompes de Tozeur tournent le soir pendant la surcharge. Pas de test automatisé de la commande. Le F1 mesuré est 0,83 ; l'estimation de la Semaine 1 (≈ 0,85) est abandonnée.
- Impact sur les autres rôles : la base contient désormais 244 événements et non plus 42. **Rôle 3 (Adem)** : le contrôle « 42 anomalies attendues » doit filtrer `anomaly_type = FEEDER_OVERLOAD` ; les graphes et la carte peuvent exploiter les 202 anomalies de nœud (types et sévérités). **Rôle 2 (Mohamed)** : `/api/v1/anomalies` renvoie aussi ces événements.

### Objectif 4 : gRPC et déclenchement de l'agent à la demande (Semaine 1)
- Fait : TriggerUrgentAudit appelle run_agent avec un repli propre.
- Pourquoi pas d’exécution factice en repli : on évite de polluer le tableau de bord avec de fausses exécutions.

### Objectif 2b : vrai modèle de prévision (Semaine 1)
- Fait : prévision par profil médian au pas de 15 minutes, avec 12 tests sans base de données.
- Pourquoi la médiane : elle résiste aux valeurs aberrantes. Pourquoi le pas de 15 minutes : la moyenne horaire noie le pic de Tozeur.
- Limite connue : pas d’ajustement de tendance, et pas de test sur la lecture de la base (feeder inconnu, nœud sans mesures).

### Incrément 3 : stub de forecast_peak_load (2026-11-14, branche role1-data)
- Fait : création de `agent/skills/irradiance_forecaster.py` avec la signature du contrat d'interface, et de ses 8 tests unittest. Le stub ne lit pas la base : il renvoie un profil déterministe sur 24 h (production solaire en cloche, pic de consommation en soirée à 96 % d'une capacité supposée de 100 kW).
- Pourquoi : les Rôles 2 et 4 attendent la signature pour brancher le serveur MCP et l'agent, et un stub sans accès à la base ne les bloque pas. Le pic à 96 % donne à l'agent une surcharge à corriger pour exercer sa boucle d'auto-correction. `load_kw` est la charge nette (somme des `GRID_NET_KW`) parce que c'est celle comparée au seuil de 92 % ; `forecasted_deficit_24h_kwh` est l'énergie au-dessus de ce seuil, ce que l'optimiseur doit déplacer.

### Incrément 2 : `models.py` et migration 0002 (2026-11-14, branche role1-data)
- Fait : ajout de `PumpSchedule`, `NetMeteringSettlement` et `CarbonCredit` dans `models.py`. `isolation_forest_score` devient nullable et `is_verified_on_chain` passe à `False` par défaut. Migration générée : `0002_pumpschedule_settlement_carboncredit`.
- Pourquoi ce choix :
  - Une seule migration pour tous les changements, afin que les autres n'aient à refaire leur base qu'une fois.
  - Les règles d'intégrité sont dans la base (contraintes), pas seulement dans le code Python : elles protègent aussi contre une écriture directe en SQL.
  - Un règlement est unique par (nœud, période) pour que l'agent puisse réessayer sans créer de doublon.
  - `CarbonCredit` copie le facteur d'émission utilisé, ce qui rend le calcul reproductible même si `.env` change.
  - Règlements en PROTECT sur le nœud pour ne pas perdre d'historique financier.
- Testé : `python manage.py check` sans erreur, `makemigrations` (fichier conforme à la spec), `migrate`. Essais volontairement invalides, annulés ensuite par une transaction : règlement incohérent refusé, fin avant début refusée, facteur d'émission nul refusé, planning avec puissance négative refusé, score ML vide accepté, défaut `is_verified_on_chain = False` confirmé.
- Non vérifié / limite : le test d'unicité (nœud, période) a échoué à cause d'une erreur de saisie dans la console, il est à refaire et à confirmer ici. Un passage d'agent produit au plus un reçu, car `OnChainZKReceipt.agent_execution` est un OneToOne : régler plusieurs nœuds demande plusieurs passages. Le point « qui écrit les lignes de règlement et de crédit en base » reste à confirmer avec le groupe.
- Impact sur les autres rôles : les Rôles 2, 3, 4 et 5 peuvent coder contre les nouveaux modèles après `git pull` puis `python manage.py migrate` dans `backend`.

### Incrément 1 : spec de la migration 0002 dans `docs/models.md` (2026-11-14, branche role1-data)
- Fait : spécification des trois nouveaux modèles, des deux champs modifiés, du diagramme Mermaid mis à jour, et d'une table de correspondance entre les dictionnaires des contrats d'interface et les champs de la base.
- Pourquoi ce choix : le `.md` est poussé avant le code, comme l'exige la règle d'équipe, pour que les autres puissent coder contre les noms de champs avant la migration. Aucun nouveau type d'anomalie n'était nécessaire : `AnomalyType` contenait déjà les types de nœud.
- Testé : relecture du diff (seules les lignes prévues changent). Le rendu du diagramme Mermaid n'a pas été vérifié sur mermaid.live.
- Non vérifié / limite : le point « qui crée quoi » (règlement, crédit carbone, reçu) est marqué « à confirmer par le groupe » dans le fichier.
- Impact sur les autres rôles : ils ont reçu le message de prévenance avant le code de `models.py`.

## Décisions de conception à pouvoir expliquer

- **Argent en millimes entiers** : pas d'erreurs d'arrondi sur les montants. Les kWh restent en nombres à virgule.
- **Horodatages en UTC** : une seule référence de temps pour la télémétrie, les plannings et les règlements. La conversion en heure de Tunis se fait à l'affichage.
- **Charge d'un feeder = somme des `GRID_NET_KW` de ses nœuds** : positif = import, négatif = export. Elle n'est pas stockée, elle se calcule à la demande.
- **Le ML ne lit jamais `is_injected_anomaly`** : cette étiquette sert uniquement à calculer précision, rappel et F1.
- **Un seul propriétaire par fichier** : évite les conflits de fusion. Les modèles et migrations ne passent que par le Rôle 1.
- **Type d'anomalie par règles, sévérité par rang** : le ML signale l'inhabituel, des règles lisibles le nomment, et le rang du score fixe la gravité (10 % CRITICAL, 30 % MEDIUM, 60 % LOW).
- **Un incident = un nœud (ou feeder) et un jour** : l'agent est lancé une fois par incident, jamais deux fois pour le même, et au plus 5 fois par lancement.
- **Détection idempotente** : relancer `detect_anomalies` donne le même résultat, sans doublons.

## Pour la défense : questions probables et réponses courtes

- Pourquoi des contraintes en base et pas seulement des validateurs Django ?
  Les validateurs ne s'exécutent que si on passe par les formulaires ou `full_clean()`. Les contraintes de la base protègent aussi contre une insertion directe ou un bug d'un autre module.
- Pourquoi stocker le facteur d'émission dans `CarbonCredit` ?
  Pour qu'un crédit calculé hier reste vérifiable même si la variable d'environnement change demain.
- Pourquoi `isolation_forest_score` peut-il être vide ?
  Parce que la surcharge de feeder (> 92 %) est détectée par une règle déterministe, qui ne produit pas de score ML.
- Que se passe-t-il si l'agent réessaie un règlement ?
  La contrainte d'unicité (nœud, période) refuse le doublon : l'agent doit mettre à jour la ligne existante.
- Comment le type et la sévérité d'une anomalie de nœud sont-ils décidés ?
  Le type vient de règles lisibles (tension, production, pompe, batterie) appliquées aux mesures que l'IsolationForest a jugées inhabituelles ; la sévérité vient du rang du score : 10 % CRITICAL, 30 % MEDIUM, le reste LOW.
- Pourquoi le F1 de l'IsolationForest est-il de 0,83 et pas 1 ?
  Sur 224 anomalies injectées, il en retrouve 177 (rappel 0,79) et fait 25 fausses alertes (précision 0,88) : le taux d'anomalies attendu (3 %) est une hypothèse de départ.
- Pourquoi la règle de surcharge a-t-elle un F1 de 1,0 ?
  Le simulateur injecte une surcharge nette au-dessus du seuil de 92 % ; la règle la retrouve exactement (42 sur 42). C'est le résultat sur données simulées, pas sur un vrai réseau.
- Pourquoi autant d'événements `PUMP_MISALIGNED` ?
  Pendant la surcharge de Tozeur, les pompes tournent le soir, hors de la fenêtre solaire 10 h–15 h : la règle les étiquette ainsi, ce n'est pas une erreur.
- Pourquoi lancer l'agent une seule fois par incident ?
  62 anomalies CRITICAL décrivent peu d'incidents distincts ; on regroupe par nœud ou feeder et par jour pour ne pas lancer l'agent 62 fois, et on ne relance jamais un incident déjà traité.
- Que veut dire « idempotent » ?
  Relancer la commande donne le même résultat sans créer de doublons : c'est ce qui rend les démonstrations reproductibles.
- À quoi sert la signature HMAC des paquets gRPC ?
  Elle prouve qu'un paquet vient d'un émetteur qui connaît la clé et qu'il n'a pas été modifié en route : une valeur, un nœud ou un horodatage changé donne une autre signature, et le serveur rejette le paquet.
- Pourquoi HMAC et pas une signature à clé publique ?
  Un compteur et le serveur partagent une clé : HMAC-SHA256 est rapide (33 600 paquets) et suffit pour l'intégrité. Une signature asymétrique servirait si l'on devait prouver l'origine à un tiers ; c'est le rôle de la preuve ZK et de la blockchain, plus loin dans la chaîne.
- Pourquoi comparer les signatures avec `hmac.compare_digest` ?
  La comparaison prend le même temps que les chaînes diffèrent tôt ou tard : un attaquant ne peut pas deviner la signature octet par octet en mesurant le temps de réponse.
- Comment prouvez-vous que le ML ne lit pas la vérité terrain ?
  Un test inverse l'étiquette `is_injected_anomaly` sur toutes les mesures et vérifie que la détection donne exactement le même résultat.
- Que se passe-t-il si n8n est arrêté ?
  L'alerte échoue après 5 s au plus, un message est écrit dans le journal, et la détection comme l'agent continuent : l'alerte est un à-côté, jamais un point de blocage.
- Pourquoi une alerte par incident et pas par anomalie ?
  Pour ne pas envoyer 62 messages Telegram pour le même incident ; l'alerte part quand l'agent prend l'incident en charge, et un incident n'est jamais relancé.
- La chaîne complète a-t-elle vraiment tourné ?
  Oui, le 7 décembre : anomalie de surcharge → agent (4 outils via MCP) → pointe 98,3 % ramenée à 40,5 % → preuve Groth16 → transaction sur Anvil → reçu en base → vérification indépendante 7 contrôles sur 7.
- Pourquoi `--state` pour Anvil ?
  Sans lui, la blockchain locale est vide à chaque redémarrage : les reçus en base ne seraient plus vérifiables pendant la démo.
- Pourquoi `TriggerUrgentAudit` lit-il `parsed_intent_json` en plus du reçu ?
  Un reçu est lié en OneToOne à sa première exécution ; si l'audit tombe sur une période déjà réglée, le contrat refuse un second règlement et l'agent réutilise le reçu existant. L'agent recopie son `tx_hash` dans la nouvelle exécution, et le serveur le renvoie : l'auditeur obtient toujours la preuve on-chain.
- Pourquoi les données de démo ne sont-elles pas chargées par `docker compose up` ?
  Le chargement lance l'agent réel (Groq, preuve ZK, transaction : environ 1 min) ; on le garde dans un service à part (`run --rm simulate`) pour que `up` reste rapide et ne crée pas de transaction à chaque démarrage.
- Comment être sûr que la démo marche sur une machine neuve ?
  Elle a été refaite de zéro (`down -v`, `up -d --build`, `run --rm simulate`) : base et blockchain vides, puis chaîne complète vérifiée 7/7. Cela a révélé un défaut (mot de passe du dashboard absent du `.env`), corrigé dans `docker-compose.yml`.

## Points ouverts

- ~~Qui écrit `NetMeteringSettlement` et `CarbonCredit` ?~~ Décidé (Semaine 3) : le Rôle 4, avec `billing.py` (Rôle 2) et `carbon_credit` (Rôle 5). ~~Écriture encore à faire par Mouin~~ : faite (`write_settlement`, branche `mouin-final`, fusionnée et vérifiée le 8 décembre).
- ~~Tarifs de seed : illustratifs, à signaler comme non officiels dans le README.~~ Résolu (Semaine 2).
- ~~Facteur d'émission~~ : 0,468 kgCO₂/kWh retenu (Semaine 3), dans `.env.example` avec sa source. La page IEA d'origine reste à revérifier.
- ~~`run_agent` doit renseigner `anomaly`~~ : vérifié sur une exécution réelle (Semaine 3).
- ~~Contrat gRPC : flux client et HMAC~~ : flux client conforme ; HMAC implémenté et testé (Semaine 3).
- Types d'anomalie de nœud : règles écrites d'après le simulateur ; à revoir si le simulateur change.
- ~~`TriggerUrgentAudit` sur une période déjà réglée : `tx_hash` vide~~ : résolu (Semaine 4), le serveur lit `parsed_intent_json["tx_hash"]` ; testé et vérifié en réel.
- `.env` partagé de l'équipe : ajouter `DASHBOARD_USER` et `DASHBOARD_PASSWORD` (voir `.env.example`) pour le dashboard lancé hors Docker ; dans Docker, une valeur par défaut existe désormais.
- ~~Visibilité GraphQL (Rôle 3) : exécutions darija invisibles pour l'auditeur~~ : résolu par le Rôle 3 (Semaine 4), GraphQL utilise `agent_runs_visible_to` de `permissions.py`, avec tests.
- ~~`darja-intent` renvoie `tx_hash: null` sur une période déjà réglée~~ : résolu (Semaine 4, finalisation), même lecture de `parsed_intent_json["tx_hash"]` que `TriggerUrgentAudit` ; correctif dans un fichier du Rôle 2 (`api_rest.py`), à signaler à Mohamed.
- ~~Alerte Telegram de bout en bout~~ : vérifiée par le Rôle 3 (alertes n° 37 et 42 reçues le 8 décembre). Sur ma machine aussi depuis le 9 décembre : `workflows/configurer_telegram.ps1` (identifiant, workflow publié, essais LOW et CRITICAL), puis alerte réelle depuis le conteneur `web` acceptée par Telegram. À relancer après chaque `down -v`. Message du workflow amélioré (un champ par ligne, `parse_mode` HTML, sans pied de page n8n).
- ~~Incohérence REST / GraphQL pour `COOP_MEMBER` et les anomalies (Rôles 2 et 3)~~ : résolue par le Rôle 2 (Semaine 3), ses nœuds uniquement des deux côtés.

## À faire une fois, après récupération de la branche du Rôle 5
- Lancer `.\contracts\zk\zk.ps1 npm ci` depuis la racine du dépôt, avec Docker Desktop démarré. Cette commande installe snarkjs dans `contracts/zk/node_modules`. Sans elle, `prove_green_origin` échoue avec `ZKProverUnavailable`.
- Détails : `docs/notes_role5.md` et `contracts/ZK_DESIGN.md`, §2.
