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
- **Essai de bout en bout par HTTP** (7 décembre, `runserver`, Anvil lancé, connexion JWT réelle en `auditeur_tozeur`) : « 7arrek el pompe TOZ-002 fi Tozeur lil 9ayla » → **201 en 18 s**, `SHIFT_PUMPS` / `TOZEUR` / `TOZ-002`, `COMPLETED`, confiance 0,9 ; les 4 outils en `mode = mcp` ; pointe prévue 98,3 % → 40,5 % (TOZ-001 10 h–12 h UTC, TOZ-002 12 h–14 h UTC) ; preuve Groth16 pour TOZ-002 ; `tx_hash` `0x7d103e56…16ecc0` (bloc 24), `is_verified_on_chain = true`. Le reçu apparaît dans `GET /api/v1/zk-receipts/`. Vérification indépendante `contracts\verify_tx.py ... --commitment ...` : **7 contrôles sur 7** (dont `groth16_proof_valid` et `commitment_matches_db`), 10 296 g de TSCO2 émis (facteur 0,468).
- **Limites** : si l'auditeur ne cite aucun gouvernorat, le LLM peut en compléter un autre : le contrôle ne porte que sur le gouvernorat cité dans le texte. Le règlement (`NetMeteringSettlement`) n'est pas encore écrit par l'agent (Rôle 4) : `GET /api/v1/settlements/` reste vide sur les données réelles. *(Résolu le 8 décembre, fusion de `mouin-final` par le Rôle 1 : après une exécution réelle, `GET /api/v1/settlements/` en `auditeur_tozeur` renvoie 200 avec le règlement TOZ-001 `PENDING`, son `tx_hash` et son crédit carbone.)*

## Incrément 3 bis : ce qui bloquait les autres rôles (Semaine 3, 7 décembre)

- **Pour le Rôle 4 (règlements)** : `compute_bill` renvoie `total_import_kwh`... alors que `NetMeteringSettlement` attend `imported_kwh`... : risque d'erreur au moment d'écrire la table. Nouvelle fonction `billing.settlement_amounts(node, start, end)` qui renvoie les montants avec les noms exacts des champs (comme `carbon_credit` du Rôle 5), et `billing.period_is_complete(...)` pour savoir quand passer de `PENDING` à `SETTLED`. 3 tests, dont une vraie écriture `update_or_create` (contrainte `net = import - export` respectée, recalcul sans doublon).
- **Plannings de pompes** (promis en Semaine 2) : `GET /api/v1/pump-schedules/` et `/<id>/`, en lecture seule ; filtres `node`, `status`, `agent_execution`, `from`, `to`. Le membre de coopérative voit les créneaux de **ses** pompes : c'est l'information utile à l'agriculteur. 4 tests.
- **Référence de l'API** : `docs/api_rest.md` (adresses, filtres, qui voit quoi, format de `darja-intent`, exemple PowerShell, code pour le Rôle 4).
- Suite Django : **164 tests, tous verts**.

## Semaine 4 : liste de départ (tout est fait, voir incrément 4)

- [x] Validation d'un planning par l'auditeur : `approve` et `cancel`.
- [x] Commande `refresh_settlements`.
- [x] Tests automatiques du serveur MCP.
- [x] `darja-intent` asynchrone.
- [x] Limite de débit sur `darja-intent`.
- [x] Auditeur : gouvernorat obligatoire dans la commande.
- [x] Trouvé en plus : **ressources MCP** (exigées par l'énoncé, absentes du serveur).

## Incrément 4 (Semaine 4, 8 décembre 2026, branche Mohamed)

- **Ressources MCP (exigence de l'énoncé § 4.2)** : le serveur n'avait que des outils, alors que l'énoncé demande au moins 2 ressources (et le rapport annonçait « 2 ressources »). Ajout de 3 ressources en JSON : `solargrid://network/feeders` (réseau, capacités, seuil 92 %, pompes), `solargrid://tariffs` (grille tarifaire) et le modèle `solargrid://anomalies/critical/{governorate}` (20 dernières anomalies CRITICAL). Vérifié par le vrai protocole stdio : 4 feeders, 3 tranches, 20 anomalies pour Tozeur.
- **Tests du serveur MCP** : `test_mcp_server.py`, 11 tests (inventaire, outils, erreurs, ressources).
- **Validation humaine des plannings** : `POST /api/v1/pump-schedules/<id>/approve/` (`PROPOSED` → `APPLIED`) et `/cancel/` (`PROPOSED` → `CANCELLED`). Auditeur (son gouvernorat) et admin ; ni le membre, ni le compte agent (il ne valide pas ses propres propositions). 409 si le planning est déjà décidé ou si le créneau est terminé (on ne peut plus l'appliquer, mais on peut l'annuler). Verrou `select_for_update` : deux validations simultanées ne peuvent pas se contredire. Seul le statut change ; la ligne reste créée par l'agent.
- **`darja-intent` asynchrone** : `?async=true` → 202 immédiat avec `request_id` et `status_url` ; `GET /api/v1/darja-intent/<request_id>/` donne `RUNNING`, puis le résumé complet, ou `REJECTED` / `ERROR`. L'agent tourne dans un thread qui ferme sa connexion PostgreSQL à la fin. Résultat gardé 1 h dans le cache Django ; seuls l'auteur, l'admin et l'agent peuvent le lire (404 pour les autres, pour ne pas révéler qu'il existe).
- **Limite de débit** : 10 commandes par minute et par utilisateur (`DARJA_INTENT_RATE`), puis 429 avec `Retry-After`. Chaque commande consomme le quota Groq partagé et peut produire une transaction.
- **Gouvernorat obligatoire pour l'auditeur** : sans gouvernorat ni code de nœud dans la commande, 400 « Précisez le gouvernorat ». Avant, le LLM pouvait compléter un autre gouvernorat que le sien.
- **Commande `refresh_settlements`** (`--dry-run`) : recalcule les règlements `PENDING` dont la période est terminée ; `SETTLED` quand toutes les mesures sont arrivées, sinon reste `PENDING` avec les montants à jour ; aucun tarif → reste `PENDING` et l'erreur est affichée. Ne crée jamais de règlement. Idempotente.
- **Tests** : 27 nouveaux (`test_api_week4.py` : 16 ; `test_mcp_server.py` : 11). Suite Django : **191 tests, tous verts**.
- **Essais réels** (8 décembre, `runserver`, vrai agent) : asynchrone 202 en 3 s puis `COMPLETED` après 8 s (outil en `mode = mcp`) ; commande sans gouvernorat → 400 ; annulation d'un planning réel → 200, puis `approve` → 409 ; `approve` par `coop_tozeur` → 403 ; 12 commandes de suite → 8 refusées en 400, puis 429 avec `Retry-After = 15`. `refresh_settlements --dry-run` sur la base de démo : 0 règlement (le Rôle 4 n'en écrit pas encore).
- **À faire valider par l'équipe** : la règle « une table, un seul écrivain » (`docs/models.md`, Rôle 1) a deux exceptions limitées : l'auditeur change le **statut** d'un `PumpSchedule` (approve/cancel) et `refresh_settlements` met à jour les **montants et le statut** d'un `NetMeteringSettlement`. Aucune des deux ne crée de ligne : la création reste au Rôle 4.
- **Limites** : le résultat asynchrone est dans le cache mémoire du processus `web` : il serait perdu après un redémarrage, et il faudrait Redis (déjà dans `docker-compose.yml`) avec plusieurs processus. Un planning `APPLIED` n'envoie encore aucun ordre réel à la pompe (pas de matériel) : c'est une décision enregistrée.

## Incrément 5 (audit final, 8 décembre 2026)

Relecture de l'énoncé exigence par exigence ; trois écarts trouvés et corrigés :

- **JWT (§ 2.2)** : le jeton portait le rôle et le gouvernorat, mais pas le **portefeuille**. Ajout de `wallet_address` (`null` si absent). À l'inscription, le portefeuille est facultatif et son format est vérifié (`0x` + 40 caractères hexadécimaux ; vide → `null`).
- **Nom `telemetry` (§ 1.1)** : l'énoncé nomme `telemetry` ; l'API n'avait que `/readings/`. Ajout de `/api/v1/telemetry/` (même ressource, mêmes règles) ; `/readings/` reste pour le dashboard.
- **Tests 200/403 sur tous les points d'accès (tâche Semaine 4 du README)** : `test_api_matrix.py`, 10 tests : 401 sans jeton partout, liste par rôle, objet de Sfax (403 pour Tozeur, 200 pour admin et agent), écritures refusées, `darja-intent` par rôle, contenu du jeton et inscription avec portefeuille.
- **Démonstration du client MCP sur les vraies fonctions** : `client_example.py` liste 6 outils et 3 ressources, lit les ressources, puis enchaîne état du feeder → prévision (98.3 %) → optimisation (40.5 %) → preuve Groth16 → règlement on-chain (transaction vérifiée), et finit par une erreur claire (feeder 99999).
- **Bilan** : suite Django **201 tests, tous verts** ; tests de l'agent (parseur, pont MCP, graphe) 40 verts.

## Pour la défense : questions probables

- Pourquoi `darja-intent` est-il synchrone ? Pour la démo, la réponse contient directement le résultat et le `tx_hash`. En production, on renverrait 202 avec l'id de l'exécution, puis on lirait son état (le checkpointing PostgreSQL du Rôle 4 le permet).
- Pourquoi un membre de coopérative ne peut-il pas commander l'agent ? Une commande peut déclencher une preuve et une transaction on-chain. On réserve ce pouvoir aux rôles de supervision ; le membre consulte ses données.
- Comment empêchez-vous un auditeur de commander un autre gouvernorat ? On lit le gouvernorat cité avec les règles déterministes du parseur, avant de lancer l'agent : pas de LLM dans ce contrôle de sécurité.
- Pourquoi exposer la preuve Groth16 dans `zk-receipts` ? Elle est publique par nature et sert à revérifier le reçu ; seul `private_opening` est secret, et il n'est jamais stocké.
- Pourquoi `settlement_amounts` alors que `compute_bill` existe déjà ? `compute_bill` sert la facture détaillée de l'API ; `settlement_amounts` donne les champs exacts du modèle : le Rôle 4 écrit la table sans traduire les noms, donc sans risque d'erreur. Le calcul reste à un seul endroit.
- Quelle différence entre un outil et une ressource MCP ? Un outil fait un calcul ou une action (prévoir, optimiser, prouver, régler) ; une ressource est un document que l'agent lit pour connaître le contexte (réseau, tarifs, anomalies), sans rien déclencher.
- Pourquoi l'agent ne valide-t-il pas ses propres plannings ? Séparation des pouvoirs : l'IA propose, un humain responsable (auditeur ou admin) décide. C'est aussi pour cela que le LLM ne prend aucune décision dans le graphe.
- Pourquoi 409 et pas 400 quand on approuve un planning déjà annulé ? La demande est bien formée ; c'est l'état de la ressource qui l'empêche : 409 Conflict décrit exactement ce cas.
- Pourquoi une version asynchrone de `darja-intent` ? L'agent peut prendre une minute ; un client qui attend aussi longtemps risque un délai dépassé. Avec 202 et une adresse d'état, le dashboard reste réactif.
- Pourquoi limiter le débit ? Chaque commande appelle Groq (quota gratuit partagé par l'équipe) et peut écrire une transaction : sans limite, un seul utilisateur pourrait épuiser le quota pour tous.
- Pourquoi REST et GraphQL donnent-ils les mêmes réponses ? Les règles de visibilité sont des fonctions uniques de `permissions.py` (`xxx_visible_to`), réutilisables par le schéma GraphQL.
