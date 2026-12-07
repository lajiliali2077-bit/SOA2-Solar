# Notes Rôle 2 (Mohamed), incrément 1

- **Authentification** : JWT (simplejwt) avec 3 routes (register, login, refresh). Le rôle et le gouvernorat sont dans le jeton. L'inscription force toujours COOP_MEMBER, pour que personne ne puisse s'attribuer un rôle administrateur.
- **Permissions** : deux niveaux dans permissions.py. Les classes DRF refusent un rôle sur une adresse (403). Les fonctions xxx_visible_to(user) définissent ce que chacun a le droit de voir : une seule source de vérité, utilisée par les listes, les détails et réutilisable par GraphQL.
- **Choix** : un objet hors du périmètre de la personne donne 403, une personne non connectée donne 401. Un membre accède à sa coopérative et à son feeder uniquement à travers les nœuds qu'il possède, car les modèles n'ont pas de lien direct utilisateur-coopérative.
- **Tests** : 27 tests automatiques (10 d'authentification, 17 de permissions), exécutés sur PostgreSQL.
- **MCP** : serveur SolarGridMCP (SDK mcp 2.3.0, classe MCPServer, transport stdio) avec 6 outils. Tant qu'un coéquipier n'a pas livré sa fonction, un stub marqué "stub": true prend le relais. Aucun print() dans le serveur, car stdout est le canal du protocole.


## Incrément 2

- **Mesures de compteur** : GET /api/v1/readings/ avec filtres (node, metric_type, from, to), pagination (50 par page, page_size jusqu'à 500), tri du plus récent au plus ancien, et seulement les mesures des nœuds que la personne a le droit de voir. L'étiquette is_injected_anomaly du simulateur n'est pas exposée : c'est une vérité terrain qui ne doit pas sortir.
- **Tarifs** : GET /api/v1/tariffs/ en lecture seule pour tout utilisateur connecté (données de référence, pas des données personnelles).
- **Facture** : GET /api/v1/nodes/<id>/bill/?start=...&end=... Chaque mesure (puissance en kW sur 15 minutes) devient une énergie (x 0,25 h), classée import ou export, puis rangée dans sa tranche selon l'heure locale (UTC+1). La tranche de nuit 22h-6h est gérée par la règle « heure >= début OU heure < fin ».
- **Argent** : calcul en Decimal, arrondi une seule fois par ligne (demi vers le haut) en millimes entiers ; le total est la somme des lignes, donc la facture tombe juste. Un net négatif signifie que la personne est créditée.
- **Robustesse** : aucun tarif applicable donne une erreur 422 explicite (jamais un 0 silencieux) ; dates invalides ou période de plus d'un an donnent 400 ; nœud d'un autre donne 403. 31 tests automatiques (calcul et adresses).


## Incrément 3 (Semaine 3, 7 décembre 2026, branche Mohamed)

- **Commande en darija** : `POST /api/v1/darja-intent/` avec `{"text": "..."}` (ou `{"message": "..."}`, le format de la console du dashboard d'Adem). La vue appelle `run_agent_from_text(text)` du Rôle 4 et renvoie (201) un résumé de l'exécution : `execution_id`, `status`, `intent`, `governorate`, `node_code`, `confidence_score`, `skills_executed`, `mcp_tools_invoked` (outil et mode), `final_recommendation`, `pump_schedules`, `tx_hash`, `is_verified_on_chain`.
- **Qui peut commander l'agent** : auditeur régional, admin national, compte agent. Pas le membre de coopérative, car une commande peut aboutir à une transaction on-chain. L'auditeur ne commande que pour son gouvernorat : le gouvernorat cité est lu par les règles déterministes du parseur darija (`parse_rules`, sans LLM) **avant** de lancer l'agent, donc une commande « Sfax » d'un auditeur de Tozeur donne 403 sans aucune exécution.
- **Erreurs** : 400 commande vide ou plus de 2000 caractères (la limite de `darja_transcript`) ; 401 non connecté ; 403 rôle ou gouvernorat interdit ; 503 agent introuvable ou en panne avant de créer l'exécution. Une fois l'exécution créée, l'agent ne lève plus d'erreur : un échec donne `FAILED` ou `ESCALATED` dans la réponse 201.
- **Appel synchrone** : l'agent prévoit, optimise, prouve et règle on-chain avant de répondre (environ 1 minute pour une commande `SHIFT_PUMPS`, moins pour `STATUS_QUERY` qui s'arrête après la prévision). Choix assumé pour la démo : la réponse contient directement le `tx_hash`. Le client doit prévoir un délai d'attente d'au moins 120 s.
- **Reçus on-chain** : `GET /api/v1/zk-receipts/` et `/<id>/`, en lecture seule. Filtres `verified=true|false`, `tx_hash`, `node`. La preuve Groth16 (`public_inputs_json`) est exposée car elle est publique et revérifiable ; le secret `private_opening` n'est jamais stocké.
- **Règlements** : `GET /api/v1/settlements/` et `/<id>/`, en lecture seule, avec le crédit carbone et le `tx_hash` du reçu. Filtres `node`, `status`. Les lignes sont écrites par le Rôle 4 : vides tant qu'il ne les a pas livrées.
- **Alignement avec GraphQL** : `anomalies_visible_to` donne désormais au membre les anomalies de **ses** nœuds (avant : aucune, et 403 sur `/anomalies/`). Les surcharges de feeder restent réservées à l'auditeur et à l'admin. Nouvelles fonctions réutilisables par GraphQL : `agent_runs_visible_to`, `settlements_visible_to`, `receipts_visible_to`. `agent_runs_visible_to` corrige le défaut signalé au Rôle 3 : l'auditeur voit aussi les exécutions darija (sans anomalie, gouvernorat dans `parsed_intent_json`) et celles dont l'anomalie a été effacée par `detect_anomalies --clear` (via les pompes planifiées de son gouvernorat).
- **Serveur MCP** : les erreurs du Rôle 5 (`ConnectionError`, `EmissionFactorError`, `ZKProverUnavailable`...) arrivaient à l'agent sous la forme « Error executing tool », sans la raison. Elles sont maintenant converties en `ToolError` avec le nom et le message de l'erreur : l'agent peut écrire la vraie cause de l'escalade. `docs/mcp_tools.md` est à jour (6 outils réels, tableau des erreurs).
- **Tests** : 20 nouveaux tests (`test_api_week3.py`), plus le test des anomalies adapté. Le faux `run_agent_from_text` respecte le contrat 2.6, sans LLM, sans preuve et sans Anvil. Suite Django complète : **157 tests, tous verts** (137 avant). Tests du pont MCP et de l'agent (Rôle 4) : 29, tous verts.
- **Essai réel** (base de développement, vrai agent, `auditeur_tozeur`) : « chnowa el wadh3iya fi Tozeur tawa ? » → 201, `STATUS_QUERY` / `TOZEUR`, `COMPLETED`, confiance 0,9, `forecast_peak_load` en `mode = mcp`, pointe prévue 98,3 %. « 7arrek el pompe fi Sfax » → 403. Par MCP, `settle_on_chain` avec des entrées incomplètes renvoie maintenant `ValueError: public_inputs incomplet...`.
- **Non vérifié / limites** : `SHIFT_PUMPS` jusqu'au `tx_hash` n'a pas été rejoué par l'API (Anvil arrêté pendant l'essai ; la chaîne a été vérifiée par le Rôle 1 avec la même fonction). Si l'auditeur ne cite aucun gouvernorat, le LLM peut en compléter un autre : le contrôle ne porte que sur le gouvernorat cité dans le texte.

## Pour la défense : questions probables

- Pourquoi `darja-intent` est-il synchrone ? Pour la démo, la réponse contient directement le résultat et le `tx_hash`. En production, on renverrait 202 avec l'id de l'exécution, puis on lirait son état (le checkpointing PostgreSQL du Rôle 4 le permet).
- Pourquoi un membre de coopérative ne peut-il pas commander l'agent ? Une commande peut déclencher une preuve et une transaction on-chain. On réserve ce pouvoir aux rôles de supervision ; le membre consulte ses données.
- Comment empêchez-vous un auditeur de commander un autre gouvernorat ? On lit le gouvernorat cité avec les règles déterministes du parseur, avant de lancer l'agent : pas de LLM dans ce contrôle de sécurité.
- Pourquoi exposer la preuve Groth16 dans `zk-receipts` ? Elle est publique par nature et sert à revérifier le reçu ; seul `private_opening` est secret, et il n'est jamais stocké.
- Pourquoi REST et GraphQL donnent-ils les mêmes réponses ? Les règles de visibilité sont des fonctions uniques de `permissions.py` (`xxx_visible_to`), réutilisables par le schéma GraphQL.
