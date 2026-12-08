# Notes Rôle 4 : agent LangGraph, skills

## Semaine 2 : stubs de l'agent
- Un stub de optimize_pump_schedule est publié sur la branche mouin-agent (agent/skills/pump_optimizer.py). Il respecte le contrat et renvoie "stub": true, ce qui permet au serveur MCP (Mohamed) de l'utiliser dès la récupération de la branche. Son statut est à passer à « stub » dans contrats_interfaces.md (Ali).
- Fenêtre solaire : 10h-15h heure locale correspond à 09h-14h UTC, alors que l'exemple 2.2 du contrat indique 10h-14h UTC. L'écart est à corriger dans le contrat.
- La nouvelle entrée de l'agent est run_agent(anomaly_id) -> int, publiée en stub sur mouin-agent (agent/langgraph_agent.py). Elle crée l'AgentLoopExecution liée à l'anomalie (statut RUNNING puis COMPLETED) et renvoie son id.
- agent_trigger.py et le serveur gRPC peuvent désormais importer run_agent ; l'ancien fichier ne s'importait pas, car il dépendait d'un module mcp_server.tunisovereign_mcp inexistant.
- Le dashboard Streamlit importe encore run_sovereign_agent_loop (version piste 1, eau/Kasserine), qui n'existe plus dans agent/langgraph_agent.py. Il était déjà cassé avant ce changement. Son propriétaire doit le réécrire pour SolarSouk-STEG en appelant run_agent.

## Semaine 3 : vrai optimiseur de pompes (PumpPeakShavingOptimizerSkill)
- optimize_pump_schedule n'est plus un stub (IS_STUB = False) ; la signature du contrat 2.2 est inchangée.
- Méthode : repérer les heures de la prévision au-dessus de 92 % de la capacité, retirer la puissance des pompes de ces heures (cause de la surcharge du soir à Tozeur), puis replacer chaque pompe dans la fenêtre solaire 09h-14h UTC (10h-15h locale), la plus puissante d'abord, au créneau où la charge obtenue est la plus basse (glouton « min-max »). feasible = pointe après <= 92 %.
- Le calcul (plan_pump_schedule) est une fonction pure : 12 tests unitaires sans base (agent/skills/test_pump_optimizer.py), lancés par `python -m unittest agent.skills.test_pump_optimizer -v`.
- Test réel sur les données simulées (Feeder-TOZ-01) : pointe prévue 98,3 % ramenée à 40,5 % ; TOZ-001 (15 kW) de 10h à 12h UTC, TOZ-002 (11 kW) de 12h à 14h UTC : les pompes ne démarrent plus ensemble.
- Limite assumée : l'optimiseur suppose que la surcharge vient des pompes. Sinon il répond feasible = false et l'agent devra escalader vers l'auditeur.

## Semaine 3 : graphe LangGraph de l'agent (run_agent réel)
- run_agent(anomaly_id) -> int exécute un vrai StateGraph LangGraph : charger l'anomalie -> prévoir (Rôle 1) -> optimiser les pompes -> vérifier <= 92 % -> preuve d'origine verte ZK (Rôle 5) -> règlement on-chain (Rôle 5) -> COMPLETED.
- Boucle d'auto-correction : si le planning n'est pas faisable, nouvelle tentative avec un horizon de prévision plus long (24 h, 36 h, 48 h). Après 3 échecs, ou si l'énergie déplacée dépasse le quota, statut ESCALATED (auditeur).
- Choix validés : green_kwh = énergie de pompage déplacée vers le solaire (kW x h) ; quota_kwh = daily_quota_limit de la coopérative ; une preuve par exécution (nœud de l'anomalie, sinon pompe la plus puissante). NetMeteringSettlement et CarbonCredit ne sont pas écrits : répartition entre rôles à valider.
- Le graphe reçoit ses outils en paramètre : 11 tests sans base (agent/test_langgraph_agent.py). Confiance lisible : 0,9, moins 0,1 par nouvelle tentative, moins 0,2 si un stub a servi ; 0,2 en cas d'escalade.
- Test réel (anomalie 43, Feeder-TOZ-01) : COMPLETED du premier coup, pointe 98,3 % -> 40,5 %, 2 PumpSchedule PROPOSED (TOZ-001 10h-12h UTC, TOZ-002 12h-14h UTC), reçu OnChainZKReceipt créé sur « STUB-no-chain » (non vérifié, car le Rôle 5 n'a que des stubs), confiance 0,7.

## Semaine 3 : l'agent passe par le serveur MCP (SolarGridMCP)
- Comme le demande l'énoncé (agent -> MCP -> skills), l'agent appelle les 4 outils du contrat (forecast_peak_load, optimize_pump_schedule, prove_green_origin, settle_on_chain) par le serveur MCP du Rôle 2, en transport stdio.
- agent/mcp_bridge.py fait le pont : le graphe LangGraph est synchrone, le client MCP est asynchrone. Une session MCP est ouverte dans un thread dédié (sa propre boucle asyncio) et réutilisée pour tous les appels d'une exécution, puis fermée.
- Robustesse : si le serveur ne démarre pas ou cesse de répondre, l'agent repasse en appel direct des fonctions. Chaque appel est tracé dans mcp_tools_invoked avec son mode (mcp, direct, direct-secours). AGENT_MCP_MODE=direct force l'appel direct.
- 27 tests passent sous Windows, dont un vrai serveur MCP stdio de test (agent/test_mcp_bridge.py). Le démarrage d'un sous-processus Python est lent sous Windows (environ 30 s pour la suite de tests).
- Test réel : COMPLETED via MCP, les 4 outils avec mode = mcp ; pointe 98,3 % -> 40,5 % ; preuve et reçu encore en stub (Rôle 5).

## Semaine 3 : modèle de langage Groq dans l'agent (Plan-and-Solve)
- Le LLM (Groq, offre gratuite, modèle openai/gpt-oss-20b, agent/llm.py) intervient à deux endroits : le nœud « plan » rédige le plan de l'agent au début (Plan-and-Solve), le nœud « explain » rédige l'explication finale pour les agriculteurs.
- Le LLM ne décide rien : seuil de 92 %, quota, nouvelles tentatives et escalade restent déterministes. Garde-fou : une explication qui perd les chiffres calculés est rejetée (« 40,5 » et « 40.5 » sont acceptés).
- Sans clé, sans réseau ou en cas d'erreur HTTP, l'agent garde un plan et un texte déterministes et termine normalement (testé : erreur 404 sur un modèle non disponible pour le compte, exécution COMPLETED quand même).
- Clé dans .env (GROQ_API_KEY, jamais commitée) ; GROQ_MODEL permet de changer de modèle ; AGENT_LLM=off coupe le LLM. Le plan et le modèle utilisé sont enregistrés dans parsed_intent_json.
- Test réel : skills LLMPlanner et LLMExplainer présents, plan en 4 étapes rédigé par Groq, explication finale fidèle aux chiffres (98,3 % -> 40,5 %). 30 tests sans réseau.

## Semaine 3 : entrée en darija (DarjaDialectParserSkill)
- Seconde entrée de l'agent : run_agent_from_text(text) -> int (trigger_source « Darja_Voice », texte dans darja_transcript, intention dans parsed_intent_json). Le point d'accès /api/v1/darja-intent/ (Rôle 2) n'a qu'à l'appeler.
- agent/skills/darja_parser.py reconnaît la darija écrite en arabizi (3 = ع, 7 = ح, 9 = ق : « 7arrakha lil 9ayla »), en arabe (« الضو يقص ») et en français : 3 intentions (SHIFT_PUMPS, OVERLOAD_ALERT, STATUS_QUERY), le gouvernorat (orthographes locales : gbeli, touzer...), un code de nœud (TOZ-002), l'urgence et le moment évoqué (soir ou fenêtre solaire).
- Règles déterministes d'abord ; si l'intention ou le gouvernorat manque, Groq complète, mais seules les valeurs de la liste autorisée sont acceptées (le LLM ne peut rien inventer).
- Dans le graphe, le parseur est le nœud d'entrée : intention -> feeder du gouvernorat -> même chaîne que pour une anomalie. STATUS_QUERY s'arrête après la prévision (rapport d'état) ; une commande non comprise est ESCALATED vers un opérateur humain.
- Test réel : « ya khouya fi Tozeur el pompe t9ass el courant fil lil, 7arrakha lil 9ayla » -> SHIFT_PUMPS / TOZEUR, COMPLETED, pointe 98,3 % -> 40,5 %, 6 skills dans l'ordre (DarjaDialectParserSkill, LLMPlanner, prévision, optimisation, preuve ZK, LLMExplainer). 45 tests sans base ni réseau.

## À faire une fois, après récupération de la branche du Rôle 5
- Lancer `.\contracts\zk\zk.ps1 npm ci` depuis la racine du dépôt, avec Docker Desktop démarré. Cette commande installe snarkjs dans `contracts/zk/node_modules`. Sans elle, `prove_green_origin` échoue avec `ZKProverUnavailable`.
- Détails : `docs/notes_role5.md` et `contracts/ZK_DESIGN.md`, §2.

## Semaine 3 : chaîne complète avec la vraie preuve ZK et la blockchain (Rôle 5)
- Si la preuve ZK ou le règlement on-chain échoue (snarkjs absent, Anvil arrêté, facteur d'émission manquant...), l'exécution passe en ESCALATED avec la raison, et le planning des pompes est quand même enregistré (PROPOSED) pour l'auditeur. Elle n'est plus marquée FAILED.
- Le reçu est écrit à partir de onchain_receipt renvoyé par settle_on_chain (champs exacts de OnChainZKReceipt), avec get_or_create sur tx_hash : un nouvel essai ne crée pas de doublon. private_opening (secret) n'est jamais stocké.
- Préparation (une fois) : GRID_EMISSION_FACTOR_KG_CO2_PER_KWH=0.468 dans .env (valeur IEA proposée par le Rôle 1, à valider), `.\contracts\zk\zk.ps1 npm ci`, `docker compose up -d anvil-blockchain`.
- Test réel de bout en bout : commande darija « 7arrek el pompe TOZ-002 fi Tozeur lil 9ayla » -> COMPLETED, confiance 0,9 ; les 4 outils appelés via MCP, aucun stub ; preuve Groth16 pour TOZ-002 (nœud cité dans la commande) ; transaction ancrée sur Foundry-Anvil-Local, bloc 38, is_verified_on_chain = True.
- Reste à faire avec l'équipe : NetMeteringSettlement et CarbonCredit (répartition entre Rôles 2, 4 et 5 à valider) ; checkpointing PostgreSQL (paquet langgraph-checkpoint-postgres à ajouter par le Rôle 1).

## Semaine 3 : checkpointing PostgreSQL de l'agent
- Le graphe est compilé avec un PostgresSaver (paquet langgraph-checkpoint-postgres) : l'état complet de l'agent est sauvegardé dans PostgreSQL après chaque nœud, avec AgentLoopExecution.thread_id comme clé. Utile pour savoir où un agent s'est arrêté et pour rejouer une exécution en démo.
- agent_history(thread_id) relit les sauvegardes, une ligne par étape. parsed_intent_json["checkpointer"] vaut « postgres » quand la sauvegarde est active.
- Repli : sans le paquet, avec AGENT_CHECKPOINT=off ou si la base est injoignable, l'agent fonctionne pareil, sans sauvegarde. LangGraph crée lui-même 4 tables checkpoint* (hors migrations Django).
- 3 tests sans base (InMemorySaver, même mécanisme) : chaque étape est sauvegardée, y compris la nouvelle tentative ; les exécutions ne se mélangent pas ; le checkpointing se coupe. 52 tests au total.
- Test réel : « chnowa el wadh3iya fi Tozeur tawa ? » -> COMPLETED, checkpointer = postgres, 7 sauvegardes : __start__, parse_darja, plan, forecast, report_status, explain, fin.
- En attente (Rôle 1) : ajouter langgraph-checkpoint-postgres à requirements.txt et reconstruire l'image Docker.

## Journal de séance : 4 décembre 2026 (soir)
- **Fait** : vrai optimiseur des pompes ; graphe LangGraph réel (routage conditionnel, auto-correction en 3 tours puis ESCALATED) ; appel des outils via le serveur MCP ; Groq (plan et explication) ; entrée en darija (DarjaDialectParserSkill, run_agent_from_text) ; reçu on-chain du Rôle 5 écrit en base ; checkpointing PostgreSQL ; suppression de tunisovereign_skills.py (starter Track 1, faux tx_hash). 52 tests unitaires.
- **Résultat clé** : chaîne complète réelle, sans aucun stub : commande darija -> agent -> MCP -> optimiseur (98,3 % -> 40,5 %) -> preuve Groth16 -> règlement sur Anvil (bloc 38, is_verified_on_chain = True), confiance 0,9.
- **Choix** : le LLM rédige mais ne décide pas (92 %, quota et escalade restent déterministes) ; chaque dépendance externe a un repli (MCP -> appel direct, Groq -> texte déterministe, checkpointing -> sans sauvegarde, erreur ZK -> ESCALATED avec le planning conservé).
- **Problèmes rencontrés** : modèle Groq llama-3.3-70b-versatile indisponible sur notre compte (passage à openai/gpt-oss-20b) ; Groq écrit « 40,5 » et non « 40.5 » (garde-fou adapté) ; main réécrit pendant la séance, d'où une branche propre mouin-role4 (un seul commit, validée par le Rôle 1).
- **Exception à la règle des fichiers** : une ligne ajoutée dans requirements.txt (langgraph-checkpoint-postgres), faute de pouvoir joindre le Rôle 1 ; il a été prévenu.
- **Reste** : écrire NetMeteringSettlement et CarbonCredit (décision demandée aux Rôles 2 et 5 : option A = règlement de la veille, green_kwh = énergie exportée) ; fusion de mouin-role4 dans testmain par le Rôle 1 ; préparation de l'oral.

## Semaine 3 : règlement net-metering et crédit carbone écrits par l'agent (8 décembre)
- Décision d'équipe (Rôles 2, 4 et 5) : le Rôle 4 écrit les tables ; la période du règlement est celle de la preuve ZK (créneau de pompage planifié) ; montants par billing.settlement_amounts (Rôle 2) ; crédit carbone par proof["carbon_credit"] (Rôle 5).
- Après le reçu on-chain, write_settlement() fait NetMeteringSettlement.update_or_create(nœud, période), relie le règlement au reçu (zk_receipt), puis CarbonCredit.get_or_create(settlement). Statut PENDING tant que les mesures de la période ne sont pas toutes arrivées (billing.period_is_complete), SETTLED ensuite ; les montants se recalculent sans doublon.
- Pas de crédit carbone inventé : avec un stub du Rôle 5 (sans carbon_credit), aucun CarbonCredit n'est écrit. Une erreur pendant l'écriture du règlement (point de sauvegarde transaction.atomic) n'annule ni le planning ni le reçu : elle est notée dans la recommandation.
- Testé sur une vraie base PostgreSQL avec les migrations du projet, avec billing.py de main et celui de la branche Mohamed : règlement PENDING relié au reçu, 10,30 kg de CO2 (22 kWh x 0,468), relance sans doublon, nœud inconnu signalé sans planter.
- Période déjà réglée (même commitment, demande du Rôle 1) : le reçu reste lié à sa première exécution (OneToOne), mais la nouvelle exécution note son tx_hash dans la recommandation et dans parsed_intent_json["tx_hash"] (utile à TriggerUrgentAudit et au dashboard). Testé : 2 exécutions sur la même période -> 1 reçu, 1 règlement, 1 crédit carbone, tx_hash présent sur les 2.

## Test réel après le nouveau .env d'Ali (8 décembre, 17 h 25)
- Préparation : .env remplacé (nouveau CONTRACT_ADDRESS 0xe7f1…0512, TELEMETRY_HMAC_KEY, N8N_WEBHOOK_URL ; clé Groq, GROQ_MODEL et AGENT_LLM conservés), puis `docker compose up -d --build`. Dans `python manage.py shell` lancé depuis backend, il faut d'abord `import sys; sys.path.insert(0, "..")` pour trouver le paquet agent.
- Test A, « 7arrek el pompe TOZ-001 fi Tozeur lil 9ayla » -> COMPLETED, confiance 0,9, 0 retry ; 2 pompes décalées, pointe 98,3 % -> 40,5 % ; explication Groq (openai/gpt-oss-20b) ; reçu 0xc68b21d8… au bloc 114, vérifié ; règlement TOZ-001 (période 2026-12-09 10:00 UTC) PENDING, net 0 millime ; crédit carbone 30,0 kWh -> 14,04 kg CO2 (30 x 0,468).
- Test B, « el pompe ma te5demch » -> ESCALATED, confiance 0,2 : gouvernorat non reconnu, transmis à un opérateur humain ; aucun reçu ni règlement écrit.
- Nouveaux tests : agent/test_write_settlement.py, 6 tests sans base (faux modèles en mémoire) : PENDING relié au reçu avec carbone, SETTLED quand la période est complète, relance sans doublon (PENDING -> SETTLED, premier reçu conservé), pas de crédit carbone sans carbon_credit, nœud inconnu non bloquant, ancienne version de billing.py (compute_bill). 58 tests au total.
- Rapport : parties du Rôle 4 remplies dans docs/READMEWEEK3.md (§ 3, § 4.4, § 8). Branche mouin-final poussée, à fusionner par le Rôle 1.
- Fusion (Rôle 1, 8 décembre) : mouin-final fusionnée dans Alibranch (commit 15a138b), sans conflit. Vérifié sur la machine du Rôle 1 : 77 tests sans base et 164 tests Django verts ; exécution réelle 15 (« 7arrek el pompe TOZ-001 fi Tozeur lil 9ayla ») COMPLETED, 4 outils en mode mcp, checkpointer postgres ; règlement n° 8 TOZ-001 PENDING relié au reçu (bloc 2798), crédit carbone 30 kWh -> 14,04 kg ; verify_tx.py 7/7 ; le règlement sort par GET /api/v1/settlements/.
- Point restant signalé : le serveur gRPC (TriggerUrgentAudit) cherche encore le tx_hash par OnChainZKReceipt.agent_execution et ne lit pas parsed_intent_json["tx_hash"] : pour une période déjà réglée, tx_hash reste vide (correctif côté Rôle 1).

## Semaine 4 : cas enregistrés pour la vidéo (8 décembre, 22 h 36 UTC)
> Rejoués par le Rôle 1 lors de la finalisation, par l'API REST réelle dans Docker (code final) ; sortie complète : `livrables/captures/role4_agent_cases.txt`.

- **COMPLETED** : « 7arrek el pompe TOZ-001 fi Tozeur lil 9ayla » (auditeur de Tozeur) → 201 en 12 s ; `SHIFT_PUMPS` / TOZEUR / TOZ-001, confiance 0,9 ; 6 skills (DarjaDialectParserSkill, LLMPlanner, prévision, optimiseur, preuve ZK, LLMExplainer) ; 4 outils en `mode = mcp` ; pointe 98,3 % → 40,5 % ; TOZ-001 10 h–12 h et TOZ-002 12 h–14 h UTC `PROPOSED`. La période était déjà réglée : reçu réutilisé, son `tx_hash` (`0x42cc0a26…`) est dans `parsed_intent_json["tx_hash"]`, et l'API le renvoie maintenant (correctif du Rôle 1 dans `darja-intent`, comme pour `TriggerUrgentAudit`).
- **ESCALATED** : « el pompe ma te5demch » (admin national) → 201 en 6 s ; confiance 0,2 ; gouvernorat non reconnu, transmis à un opérateur humain ; aucun outil appelé, aucun reçu ni règlement.

## Pour la défense : questions probables
- **Pourquoi un graphe cyclique ?** Si le planning n'est pas faisable (pointe > 92 %), le graphe revient à la prévision avec un horizon plus long (24, 36, 48 h) : c'est la boucle d'auto-correction. Après 3 échecs, ou si l'énergie déplacée dépasse le quota : `ESCALATED`.
- **Le LLM peut-il prendre une mauvaise décision ?** Non : seuil de 92 %, quota, nouvelles tentatives et escalade sont déterministes. Le LLM rédige le plan et l'explication ; une explication qui perd les chiffres calculés est rejetée.
- **Le LLM peut-il inventer un gouvernorat ?** Non : le parseur applique d'abord des règles déterministes ; Groq ne complète que par des valeurs de la liste autorisée.
- **Pourquoi passer par MCP ?** L'énoncé l'exige (agent → MCP → skills) et le même serveur peut servir un autre agent. Le pont (`mcp_bridge.py`) ouvre une session stdio dans un thread dédié, car le graphe est synchrone et le client MCP asynchrone. Si MCP tombe, repli en appel direct, tracé (`mode = direct-secours`).
- **À quoi sert le checkpointing PostgreSQL ?** L'état complet est sauvegardé après chaque nœud (clé `thread_id`) : on sait où une exécution s'est arrêtée et on peut la rejouer.
- **Que se passe-t-il si Groq, Anvil ou snarkjs est indisponible ?** Groq : plan et texte déterministes, exécution normale. Preuve ou transaction en échec : `ESCALATED` avec la raison, le planning reste proposé à l'auditeur.
- **Pourquoi l'agent écrit-il le règlement sans le calculer ?** Une table, un seul écrivain : l'agent écrit, mais les montants viennent de `billing.py` (Rôle 2) et le CO₂ de la preuve (Rôle 5). Statut `PENDING` tant que la période n'est pas complète.
- **Que fait l'agent sur une période déjà réglée ?** Le commitment est identique (sel déterministe), le contrat refuse un second règlement : l'agent réutilise le reçu, recopie son `tx_hash` dans `parsed_intent_json`, sans doublon de règlement ni de crédit.
