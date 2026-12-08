# Notes Rôle 3 : GraphQL, dashboard, n8n

## Semaine 1 : GraphQL
- GraphQL (strawberry-django) expose feeders, nœuds, mesures et anomalies, plus un graphe de charge d'un feeder (somme de GRID_NET_KW des nœuds, en pourcentage de capacity_kw). Intérêt : une seule requête au lieu de plusieurs appels REST.
- Chaque requête est filtrée selon le rôle de l'utilisateur (session Django ou jeton JWT) : admin et agent voient tout, l'auditeur son gouvernorat, un membre de coopérative ses seuls nœuds. Sans jeton, les listes sont vides.
- is_injected_anomaly n'est pas exposé : c'est la vérité terrain du simulateur, que le ML ne doit pas lire.
- Les listes sont plafonnées (limit max 1000) pour ne pas renvoyer des dizaines de milliers de mesures.
- La route /graphql/ est exemptée de CSRF pour permettre les appels par jeton JWT (Streamlit). Le schéma n'a que des lectures. L'authentification par session reste possible pour tester dans GraphiQL ; si des mutations sont ajoutées, ce choix devra être réexaminé.
- Test : Feeder-TOZ-01 atteint un pic de 98,8 % de sa capacité (45 kW), au-dessus du seuil de 92 %.
## Semaine 1 : dashboard Streamlit (essai)
- La page dashboard/check_graphql.py se connecte avec le login JWT du Rôle 2 (/api/auth/login/) en tant qu'auditeur_tozeur, puis lit toutes les données via GraphQL (aucun accès direct à la base).
- Trois panneaux : feeders visibles, courbe de charge (en % de la capacité, seuil à 92 %, heures en UTC) et liste des anomalies filtrable par sévérité.
- Sur les données de démo : Feeder-TOZ-01 atteint 98,8 % de sa capacité, avec 42 mesures au-dessus de 92 %.
- Configuration : DASHBOARD_PASSWORD (obligatoire), DASHBOARD_USER et API_BASE_URL (facultatives) dans le fichier .env, jamais dans le dépôt.

## Tests et carte
- 16 tests automatiques (backend/tunisovereign_core/test_graphql.py) vérifient le filtrage par rôle, la courbe de charge, les anomalies, le plafond des listes, l'absence du champ de vérité terrain et l'exemption CSRF. Chaque test crée ses données dans une base temporaire : les données de démo ne sont pas modifiées.
- Le dashboard affiche une carte des 4 gouvernorats : rouge si un feeder dépasse 92 %, vert sinon, gris si le gouvernorat n'est pas accessible avec le rôle connecté (démonstration visible du filtrage par rôle).

## À faire une fois, après récupération de la branche du Rôle 5
- Lancer `.\contracts\zk\zk.ps1 npm ci` depuis la racine du dépôt, avec Docker Desktop démarré. Cette commande installe snarkjs dans `contracts/zk/node_modules`. Sans elle, `prove_green_origin` échoue avec `ZKProverUnavailable`.
- Détails : `docs/notes_role5.md` et `contracts/ZK_DESIGN.md`, §2.

## Semaine 3 : workflow n8n (alerte Telegram)
- Workflow `workflows/solarsouk_n8n_critical_alert.json` : Webhook `POST /webhook/solarsouk-critical-alert`, filtre `If` (`severity == "CRITICAL"`), puis envoi Telegram (gouvernorat, feeder, type, pic %, heure UTC, `anomaly_id`).
- Le jeton du bot Telegram reste uniquement dans les identifiants n8n (aucun secret dans le JSON exporté).
- Testé avec `curl` sur l'URL de production : alerte `CRITICAL` reçue sur Telegram, alerte `LOW` filtrée.

## Semaine 3 : GraphQL (agent, on-chain, N+1) et dashboard
- Nouveaux types GraphQL dans `backend/tunisovereign_core/schema_graphql.py` : `AgentRunType`, `ReceiptType`, `CarbonCreditType`, `SettlementType`, `CarbonSummaryRowType`. Un membre de coopérative voit ses nœuds, ses règlements, ses crédits et ses reçus, mais pas la courbe de charge d'un feeder ni la trace de l'agent.
- Prévention des requêtes N+1 : `current_user` met l'utilisateur en cache sur `request._graphql_user`, et `feeders_with_nodes` précharge les nœuds visibles en une seule requête via `Prefetch(..., to_attr="prefetched_visible_nodes")`. Ce mécanisme remplace le `DataLoader` asynchrone de Strawberry, notre vue Django `GraphQLView` étant synchrone.
- Tests : 27 tests passent (`test_graphql.py`, `test_graphql_week3.py`, `test_graphql_nplus1.py`).
- Dashboard `dashboard/streamlit_command_center.py` à 6 onglets : Carte et feeders, Charge d'un feeder, Anomalies, Agent, Transactions on-chain et Console de l'agent (en attente de l'endpoint `darja-intent` du Rôle 2 via `DARJA_INTENT_URL`).
- Vérification on-chain : `verify_settlement_tx` relit directement Anvil ; si `checks` est vide (Anvil injoignable, contrat absent ou `tx_hash` introuvable après redémarrage), le dashboard affiche « Non vérifiable ».

## Semaine 4 : temps réel, console asynchrone, GraphQL sur permissions.py (8 décembre)
> Section rédigée par le Rôle 1 à partir des commits du Rôle 3 (`f15d06f`, `3262b19`, `9c756f8`, `3a07bf2`, `1b62265`, `11eb6fa`, `7c9b5a5`) et du code ; à relire par Adem.

- **GraphQL branché sur `permissions.py`** : `schema_graphql.py` appelle les fonctions uniques du Rôle 2 (`agent_runs_visible_to`, `receipts_visible_to`, plannings). L'auditeur voit maintenant les exécutions lancées en darija (sans anomalie) de son gouvernorat, et celles dont l'anomalie a été effacée par `detect_anomalies --clear`. `test_graphql_permissions.py` : 7 tests.
- **Temps réel (SSE)** : `GET /api/v1/stream/events/` (`sse_realtime.py`), authentifié par JWT ou session, filtré par rôle. Premier événement `snapshot` (nombre d'anomalies et d'exécutions visibles, dernière anomalie, dernière exécution et son statut), puis un événement `update` à chaque changement, contrôle toutes les 2 s, flux borné à ~30 s pour ne pas bloquer un worker synchrone ; `?once=1` renvoie un seul instantané. Sans authentification : 401. `test_sse_realtime.py` : 3 tests.
- **Dashboard** : case « Mode temps réel (SSE) » dans la barre latérale (instantané toutes les 3 s) ; console darija en mode asynchrone (`?async=true` → 202, puis suivi de l'adresse d'état jusqu'à 120 s avec barre de progression) ; refus 403 et erreurs 400 affichés clairement.
- **Pourquoi SSE et pas WebSockets** : les données ne vont que du serveur vers le client ; SSE reste du HTTP, avec la même authentification et les mêmes règles d'accès que l'API ; pas de Django Channels ni de serveur ASGI à ajouter.
- **Alerte Telegram de bout en bout : vérifiée** (8 décembre). Workflow `SolarSouk-STEG - Alerte CRITICAL Telegram` publié dans n8n : Webhook `POST /webhook/solarsouk-critical-alert` → `If` (`severity == "CRITICAL"`) → « Send a text message » (identifiant « Telegram account »). Le bot « SolarSouk STEG Alerts » a reçu les alertes des anomalies n° 42 (21 h 31) et n° 37 (21 h 33 ; Feeder-TOZ-01, `FEEDER_OVERLOAD`, 97,3 %, l'anomalie prise en charge par l'agent dans la démo), envoyées par `agent_trigger.py` ; l'alerte n° 999 est un essai manuel. Captures : `livrables/captures/role3_telegram_alertes.png`, `role3_n8n_workflow.png`.
- **Message amélioré** (Rôle 1, finalisation) : les alertes reçues affichaient « FEEDER*OVERLOAD* » en italique (le Markdown de Telegram lisait les `_`) et un long pied de page publicitaire n8n. Dans le JSON : un champ par ligne, code du nœud ajouté, `parse_mode` HTML, `appendAttribution` désactivé. Script `workflows/configurer_telegram.ps1 -Token "<jeton>"` (Rôle 1) : crée l'identifiant « Telegram account » (id attendu par le workflow), importe et publie le workflow, envoie une alerte LOW (filtrée) et une alerte CRITICAL de test. Exécuté sur la machine du Rôle 1 le 9 décembre : alerte de test et alerte réelle depuis le conteneur `web` acceptées par Telegram.

## Pour la défense : questions probables
- **Pourquoi pas de DataLoader ?** Le DataLoader de Strawberry est asynchrone, notre vue `GraphQLView` est synchrone. Le N+1 est évité par `Prefetch(..., to_attr=...)` et `select_related`, et un test compte les requêtes SQL (`test_graphql_nplus1.py`).
- **Pourquoi SSE plutôt que WebSockets ?** Flux à sens unique, HTTP simple, même JWT et même filtrage par rôle que REST ; suffisant pour des compteurs et des statuts.
- **REST et GraphQL peuvent-ils donner des réponses différentes ?** Non : les deux (et le flux SSE) appellent les mêmes fonctions `xxx_visible_to` de `permissions.py`.
- **Pourquoi `/graphql/` est-il exempté de CSRF ?** Le dashboard s'authentifie par jeton JWT (pas de cookie) ; le schéma ne contient que des lectures.
- **Comment le dashboard sait-il qu'un reçu est vrai ?** Il appelle `verify_settlement_tx` (Rôle 5), qui relit la chaîne et revérifie la preuve Groth16 ; « Non vérifiable » si la chaîne a été réinitialisée.
- **Pourquoi une alerte par incident ?** Pour ne pas envoyer 62 messages pour le même incident ; le filtre `If` du workflow ne laisse passer que `severity == "CRITICAL"`.
