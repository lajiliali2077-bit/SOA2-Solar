# Notes Rôle 4 : agent LangGraph, skills

## Semaine 2 : stubs de l'agent
- Un stub de optimize_pump_schedule est publié sur la branche mouin-agent (agent/skills/pump_optimizer.py). Il respecte le contrat et renvoie "stub": true, ce qui permet au serveur MCP (Mohamed) de l'utiliser dès la récupération de la branche. Son statut est à passer à « stub » dans contrats_interfaces.md (Ali).
- Fenêtre solaire : 10h-15h heure locale correspond à 09h-14h UTC, alors que l'exemple 2.2 du contrat indique 10h-14h UTC. L'écart est à corriger dans le contrat.
- La nouvelle entrée de l'agent est run_agent(anomaly_id) -> int, publiée en stub sur mouin-agent (agent/langgraph_agent.py). Elle crée l'AgentLoopExecution liée à l'anomalie (statut RUNNING puis COMPLETED) et renvoie son id.
- agent_trigger.py et le serveur gRPC peuvent désormais importer run_agent ; l'ancien fichier ne s'importait pas, car il dépendait d'un module mcp_server.tunisovereign_mcp inexistant.
- Le dashboard Streamlit importe encore run_sovereign_agent_loop (version piste 1, eau/Kasserine), qui n'existe plus dans agent/langgraph_agent.py. Il était déjà cassé avant ce changement. Son propriétaire doit le réécrire pour SolarSouk-STEG en appelant run_agent.

## À faire une fois, après récupération de la branche du Rôle 5
- Lancer `.\contracts\zk\zk.ps1 npm ci` depuis la racine du dépôt, avec Docker Desktop démarré. Cette commande installe snarkjs dans `contracts/zk/node_modules`. Sans elle, `prove_green_origin` échoue avec `ZKProverUnavailable`.
- Détails : `docs/notes_role5.md` et `contracts/ZK_DESIGN.md`, §2.
