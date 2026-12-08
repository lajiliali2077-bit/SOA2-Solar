# Outils MCP : SolarGridMCP (Rôle 2)

Serveur : `mcp_server/solargrid_mcp.py`. SDK `mcp` 2.3.0 (classe `MCPServer`, qui remplace `FastMCP` de la version 1), transport **stdio**. **6 outils et 3 ressources** (Semaine 4).

## Lancer et appeler

- Le client lance le serveur lui-même en sous-processus. Exemple complet : `mcp_server/client_example.py` (liste les 6 outils et les 3 ressources, lit les ressources, enchaîne les outils sur les vraies fonctions jusqu'au règlement on-chain, puis montre une erreur claire).
- Test manuel depuis la racine, `.venv` actif et base lancée (`docker compose up -d db`) : `python mcp_server\client_example.py`
- Le serveur lit la base avec le `.env` de la racine (`DATABASE_URL`).
- **Jamais de `print()` dans le serveur** : stdout est le canal du protocole. Les messages passent par `logging` (stderr).

## Les 6 outils

| Outil | Entrées | Sortie | Source | Statut |
|---|---|---|---|---|
| `get_feeder_status` | `feeder_id: int` | `feeder_id`, `name`, `governorate`, `capacity_kw`, `node_count`, `load_kw`, `load_pct`, `is_overloaded` (> 92 %), `as_of` | base de données : dernière mesure `GRID_NET_KW` de chaque nœud | réel |
| `get_cooperative_quota` | `coop_id: str` (UUID) | `coop_id`, `name`, `governorate`, `daily_quota_limit_kwh`, `node_codes` | base de données | réel |
| `forecast_peak_load` | `feeder_id: int`, `horizon_hours: int = 24` | contrat 2.1 de `docs/contrats_interfaces.md` | `agent/skills/irradiance_forecaster.py` (Rôle 1) | réel |
| `optimize_pump_schedule` | `feeder_id: int`, `forecast: dict` | contrat 2.2 | `agent/skills/pump_optimizer.py` (Rôle 4) | réel (glouton min-max, Semaine 3) |
| `prove_green_origin` | `node_code`, `period_start`, `period_end`, `green_kwh`, `quota_kwh` | contrat 2.3 | `agent/skills/zk_origin_prover.py` (Rôle 5) | réel (preuve Groth16, ~3 s) |
| `settle_on_chain` | `commitment_hash: str`, `public_inputs: dict` | contrat 2.4 | `contracts/web3_zk_client.py` (Rôle 5) | réel (TuniSovereignLedger sur Anvil) |

Les 6 outils sont réels depuis la Semaine 3 : plus aucun stub n'est utilisé. Le serveur n'a pas changé : il importait déjà les bonnes fonctions, et les vraies versions ont gardé la signature.

Notes :
- `get_feeder_status` donne la charge **actuelle** (dernière mesure), pas le pic. Le pic vient de `forecast_peak_load`.
- `get_cooperative_quota` donne le plafond, pas encore l'énergie déjà consommée dans la journée.
- Vérifié le 7 décembre (Rôle 1) : l'agent appelle les 4 outils métier par ce serveur (`mode = mcp` dans `AgentLoopExecution.mcp_tools_invoked`), en local et dans Docker.
- Dans Docker, le pont de l'agent (`agent/mcp_bridge.py`) transmet tout l'environnement au serveur (`env=dict(os.environ)`) : sans `DATABASE_URL`, Django ne démarre pas et l'agent repasse en appel direct.

## Les 3 ressources (Semaine 4)

L'énoncé (§ 4.2) demande au moins 2 ressources et 2 outils. Un **outil** fait un calcul ou une action ; une **ressource** est un document que l'agent lit pour connaître le contexte, sans rien déclencher. Toutes renvoient du JSON (`application/json`).

| URI | Contenu | Source |
|---|---|---|
| `solargrid://network/feeders` | Feeders (nom, gouvernorat, capacité, seuil 92 %) et leurs nœuds (pompe, puissance, kWc) | base de données |
| `solargrid://tariffs` | Grille net-metering en millimes/kWh, tranches en heure locale UTC+1 | base de données |
| `solargrid://anomalies/critical/{governorate}` | Les 20 dernières anomalies CRITICAL d'un gouvernorat (modèle d'URI) | base de données |

Lecture depuis un client : `await client.read_resource("solargrid://tariffs")`, puis `json.loads(resultat.contents[0].text)`. Gouvernorat inconnu dans le modèle d'URI : erreur avec la liste des valeurs possibles.

Vérifié le 8 décembre par le vrai protocole stdio, sur les données de démo : 4 feeders, 3 tranches tarifaires, 20 anomalies CRITICAL pour Tozeur.

## Stubs (Semaines 1 et 2)

Mécanisme conservé dans le code, mais plus utilisé. Si le fichier d'un coéquipier n'existe pas, l'outil répond avec une fausse réponse plausible, au même format que le contrat, avec en plus `"stub": true`. Un avertissement `STUB utilisé` est écrit sur stderr.
- Le stub de `settle_on_chain` renvoie `network_name = "STUB-no-chain"` : un reçu portant ce nom n'a jamais touché une blockchain.
- Ne jamais présenter un résultat de stub comme réel en démonstration.
- Dès que le vrai fichier est poussé, le serveur l'utilise sans modification (la signature ne change pas).

## Erreurs

- Erreurs prévues (feeder ou coopérative introuvable, `coop_id` invalide, `green_kwh > quota_kwh`) : le client reçoit `is_error = True` avec un message clair.
- Plantage imprévu : le client reçoit seulement `Error executing tool <nom>` ; le détail est dans les logs du serveur (stderr).
- Erreurs des vraies versions du Rôle 5 : depuis la Semaine 3, le serveur les renvoie avec `is_error = True` et le message `NomDeLErreur: détail` (avant : seulement `Error executing tool <nom>`, sans la raison). L'agent reçoit ce message dans `McpToolError` :

| Outil | Erreur | Cause |
|---|---|---|
| `prove_green_origin` | `EmissionFactorError` | `GRID_EMISSION_FACTOR_KG_CO2_PER_KWH` absent ou invalide (valeur d'équipe : 0,468) |
| `prove_green_origin` | `BoundViolationError` | `green_kwh > quota_kwh` |
| `prove_green_origin` | `ZKProverUnavailable`, `ZKProofError` | ni Node ni Docker, snarkjs non installé (`.\contracts\zk\zk.ps1 npm ci`), ou échec de la preuve |
| `settle_on_chain` | `ConnectionError` | Anvil arrêté |
| `settle_on_chain` | `PeriodAlreadySettledError`, `LedgerError` | période déjà réglée avec une autre valeur, ou contrat refusé |

Dans tous ces cas, l'agent passe l'exécution en `ESCALATED` avec la raison, et garde le planning proposé. `prove_green_origin` prend environ 3 s : le délai d'attente du client doit être plus long.

## Appeler le serveur depuis l'agent (Rôle 4)

```python
import sys
from mcp import Client, StdioServerParameters

parametres = StdioServerParameters(command=sys.executable, args=["mcp_server/solargrid_mcp.py"])
async with Client(parametres) as client:
    resultat = await client.call_tool("forecast_peak_load", {"feeder_id": 1})
    donnees = resultat.structured_content   # un dict ; resultat.is_error vaut True en cas d'erreur
```

## Tests

- **Tests automatiques du serveur** (Semaine 4) : `backend/tunisovereign_core/test_mcp_server.py`, 11 tests sur base de test : inventaire (6 outils, 2 ressources, 1 modèle d'URI), `get_feeder_status` (dernière mesure, surcharge > 92 %, feeder sans mesure, introuvable), `get_cooperative_quota` (UUID invalide, introuvable), erreur prévue renvoyée par le protocole avec son message, conversion des erreurs du Rôle 5, contenu des 3 ressources. Lancer : `python manage.py test tunisovereign_core.test_mcp_server`.
- Vérification de bout en bout avec `client_example.py` (7 jours de télémétrie simulée : `Feeder-TOZ-01` donne `peak_pct` d'environ 98 %).
- Le protocole stdio lui-même est exercé par les tests du pont MCP du Rôle 4 (`agent/test_mcp_bridge.py`) et par la chaîne complète du 7 décembre.

## Point d'accès lié : `POST /api/v1/darja-intent/` (Semaine 3)

Une commande en darija envoyée à l'API REST lance l'agent (`run_agent_from_text`), qui appelle ensuite ce serveur MCP. Essai réel (7 décembre, `auditeur_tozeur`) : « chnowa el wadh3iya fi Tozeur tawa ? » → `STATUS_QUERY` / `TOZEUR`, `COMPLETED`, `forecast_peak_load` en `mode = mcp`, pointe prévue 98,3 %.