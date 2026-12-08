"""
Agent LangGraph du Rôle 4 : point d'entrée `run_agent(anomaly_id) -> int` (contrat 2.5).

Graphe (StateGraph) :

    charger l'anomalie -> prévoir (Rôle 1) -> optimiser les pompes (Rôle 4) -> vérifier <= 92 %
             ^                                                                    |
             +---- réessayer avec un horizon plus long (3 tentatives au maximum) <-+ non faisable
                                                                                  | faisable
    preuve d'origine verte ZK (Rôle 5) -> règlement on-chain (Rôle 5) -> COMPLETED
    après 3 échecs, ou preuve impossible -> ESCALATED (vers l'auditeur)

Seconde entrée (darija) : run_agent_from_text(text) -> int. Le nœud d'entrée DarjaDialectParserSkill
transforme la commande en intention (SHIFT_PUMPS, OVERLOAD_ALERT, STATUS_QUERY) et trouve le feeder du
gouvernorat cité ; STATUS_QUERY s'arrête après la prévision (simple rapport) ; une commande non comprise
est escaladée à un opérateur humain.

Le graphe ne touche pas la base : les accès (lire l'anomalie, lire le quota) et les fonctions des
coéquipiers lui sont passés dans `tools`. On peut donc le tester sans base (test_langgraph_agent.py).
`run_agent` crée l'AgentLoopExecution liée à l'anomalie (RUNNING), exécute le graphe, puis
enregistre le résultat : statut, retry_count, outils et skills utilisés, confiance, recommandation,
plannings de pompes (PumpSchedule, PROPOSED), reçu on-chain (OnChainZKReceipt), règlement net-metering
(NetMeteringSettlement) et crédit carbone (CarbonCredit).

Choix validés avec l'équipe (étape 4, voir docs/notes_role4.md) :
  - green_kwh = énergie de pompage déplacée vers le solaire (puissance x durée) ; quota_kwh =
    plafond quotidien de la coopérative du nœud (daily_quota_limit).
  - Une seule preuve par exécution (un reçu par exécution) : nœud de l'anomalie s'il est planifié,
    sinon la pompe la plus puissante.
  - Après le reçu, write_settlement écrit NetMeteringSettlement (montants : billing.py, Rôle 2) et
    CarbonCredit (valeurs de la preuve, Rôle 5) : décision d'équipe du 8 décembre.

Appel des outils (étape 5) : par défaut, l'agent passe par le serveur MCP SolarGridMCP (Rôle 2), comme
le demande l'énoncé (agent -> MCP -> skills). Si le serveur ne démarre pas ou cesse de répondre, il
repasse en appel direct des fonctions ; chaque appel est noté dans mcp_tools_invoked avec son mode
("mcp", "direct" ou "direct-secours"). AGENT_MCP_MODE=direct (dans .env) force l'appel direct.
"""
import contextlib
import importlib
import hashlib
import re
import logging
import os
import sys
import uuid
from datetime import datetime
from pathlib import Path
from typing import Callable, TypedDict

from langgraph.graph import END, START, StateGraph

IS_STUB = False
PEAK_LIMIT_PCT = 92.0
HORIZONS_HOURS = (24, 36, 48)          # une tentative par horizon : 3 tentatives au maximum
MAX_ATTEMPTS = len(HORIZONS_HOURS)

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.append(str(ROOT))

log = logging.getLogger("agent")
MCP_TOOLS = ("forecast_peak_load", "optimize_pump_schedule", "prove_green_origin", "settle_on_chain")


class AgentState(TypedDict, total=False):
    anomaly_id: int
    darja_text: str           # commande en darija (seconde entrée de l'agent)
    intent: dict              # résultat de DarjaDialectParserSkill
    feeder_id: int
    node_code: str            # nœud de l'anomalie (None pour une surcharge de feeder)
    attempt: int              # 0, 1, 2
    forecast: dict
    plan: dict
    proof: dict
    receipt: dict
    proof_target: dict        # {"node_code", "green_kwh", "quota_kwh", "period_start", "period_end"}
    tools_invoked: list       # [{"tool", "mode", "stub"}]
    skills: list
    status: str               # COMPLETED / ESCALATED
    recommendation: str
    agent_plan: str           # plan écrit au début (LLM, sinon plan déterministe)
    llm_explanation: str      # explication finale du LLM (vide sans LLM)
    llm_model: str            # "groq/<modèle>" si le LLM a servi
    zk_error: str             # erreur de la preuve ZK ou du règlement on-chain (Rôle 5)


# ---------------------------------------------------------------------------
# Les noeuds du graphe
# ---------------------------------------------------------------------------
def build_graph(tools: dict, checkpointer=None):
    """Construit le graphe. `tools` : load_anomaly, node_quota, forecast_peak_load,
    optimize_pump_schedule, prove_green_origin, settle_on_chain (fonctions)."""

    def call(state, name, *args):
        tool = tools[name]
        result = tool(*args)
        stub = bool(isinstance(result, dict) and result.get("stub"))
        mode = getattr(tool, "last_mode", "direct")
        state["tools_invoked"] = state.get("tools_invoked", []) + [{"tool": name, "mode": mode, "stub": stub}]
        return result

    def load_anomaly(state):
        info = tools["load_anomaly"](state["anomaly_id"])
        return {"feeder_id": info["feeder_id"], "node_code": info.get("node_code"),
                "attempt": 0, "tools_invoked": [], "skills": []}

    def parse_darja(state):
        """Entrée darija : intention structurée, puis feeder du gouvernorat cité."""
        intent = tools["parse_darja"](state["darja_text"])
        update = {"intent": intent, "attempt": 0, "tools_invoked": [], "skills": ["DarjaDialectParserSkill"],
                  "node_code": intent.get("node_code")}
        if intent["intent"] != "UNKNOWN" and intent["governorate"]:
            update["feeder_id"] = tools["feeder_of"](intent["governorate"])
        return update

    def route_entry(state):
        return "parse_darja" if state.get("darja_text") else "load_anomaly"

    def route_after_parse(state):
        return "plan" if state.get("feeder_id") else "not_understood"

    def not_understood(state):
        intent = state["intent"]
        missing = "l'intention" if intent["intent"] == "UNKNOWN" else "le gouvernorat (Tozeur, Kébili, Tataouine, Sfax)"
        return {"status": "ESCALATED",
                "recommendation": f"Commande darija non comprise : {missing} n'a pas été reconnu. "
                                  f"Transmise à un opérateur humain."}

    def route_after_forecast(state):
        return "report_status" if (state.get("intent") or {}).get("intent") == "STATUS_QUERY" else "optimize"

    def report_status(state):
        fc = state["forecast"]
        over = fc["peak_pct"] > PEAK_LIMIT_PCT
        return {"status": "COMPLETED",
                "recommendation": (f"État du feeder {state['feeder_id']} : pointe prévue {fc['peak_pct']} % sur "
                                   f"{fc['horizon_hours']} h (seuil {PEAK_LIMIT_PCT} %), déficit prévu "
                                   f"{fc.get('forecasted_deficit_24h_kwh', 0)} kWh. "
                                   + ("Surcharge prévue : demandez « 7arrek el pompe lil 9ayla » pour décaler les pompes."
                                      if over else "Aucune surcharge prévue."))}

    def llm(state, system, user, max_tokens=350):
        """Appel du LLM (outil "llm") ; None si le LLM est indisponible."""
        return tools["llm"](system, user, max_tokens)

    def plan(state):
        """Plan-and-Solve : le LLM rédige le plan ; à défaut, plan déterministe identique au graphe."""
        default = ("1. Prévoir la charge du feeder sur 24 h. 2. Décaler les pompes vers la fenêtre solaire "
                   "09h-14h UTC. 3. Vérifier la pointe <= 92 % (3 tentatives au plus, sinon escalade). "
                   "4. Prouver l'origine verte (ZK) et ancrer le reçu on-chain.")
        origin = (f"Commande darija « {state['darja_text'][:200]} » (intention {state['intent']['intent']})"
                  if state.get("darja_text") else f"Anomalie {state.get('anomaly_id')}")
        text = llm(state, PLAN_SYSTEM,
                   f"{origin} sur le feeder {state['feeder_id']}"
                   f"{' (nœud ' + state['node_code'] + ')' if state.get('node_code') else ''}. "
                   f"Outils : forecast_peak_load, optimize_pump_schedule, prove_green_origin, settle_on_chain.",
                   200)
        update = {"agent_plan": text or default}
        if text:
            update["llm_model"] = tools["llm_name"]
            update["skills"] = state["skills"] + ["LLMPlanner"]
        return update

    def explain(state):
        """Explication finale par le LLM, à partir des seuls faits calculés (aucun chiffre inventé)."""
        text = llm(state, EXPLAIN_SYSTEM, f"Statut : {state['status']}. Faits : {state['recommendation']}")
        plan_ = state.get("plan") or {}
        numbers = [str(plan_.get("peak_pct_after"))] if state["status"] == "COMPLETED" and plan_.get("schedules") else []
        normalized = re.sub(r"(\d),(\d)", r"\1.\2", text or "")  # "40,5" (français) = "40.5"
        if not text or any(n not in normalized for n in numbers):
            return {}  # LLM absent ou réponse qui perd les chiffres : on garde le texte déterministe
        return {"llm_explanation": text, "llm_model": tools["llm_name"],
                "skills": state["skills"] + ["LLMExplainer"]}

    def forecast(state):
        horizon = HORIZONS_HOURS[state["attempt"]]
        result = call(state, "forecast_peak_load", state["feeder_id"], horizon)
        return {"forecast": result, "tools_invoked": state["tools_invoked"],
                "skills": state["skills"] + ["IrradianceAndLoadForecasterSkill"]}

    def optimize(state):
        result = call(state, "optimize_pump_schedule", state["feeder_id"], state["forecast"])
        return {"plan": result, "tools_invoked": state["tools_invoked"],
                "skills": state["skills"] + ["PumpPeakShavingOptimizerSkill"]}

    def route_after_check(state):
        plan = state["plan"]
        if plan["feasible"]:
            return "prove" if plan["schedules"] else "nothing_to_do"
        return "retry" if state["attempt"] + 1 < MAX_ATTEMPTS else "escalate"

    def retry(state):
        return {"attempt": state["attempt"] + 1}

    def prove(state):
        plan, schedules = state["plan"], state["plan"]["schedules"]
        target = next((s for s in schedules if s["node_code"] == state.get("node_code")), None)
        target = target or max(schedules, key=lambda s: (s["planned_kw"], s["node_code"]))
        hours = (datetime.fromisoformat(target["end"]) - datetime.fromisoformat(target["start"])).total_seconds() / 3600
        proof_target = {
            "node_code": target["node_code"],
            "green_kwh": round(target["planned_kw"] * hours, 3),
            "quota_kwh": float(tools["node_quota"](target["node_code"])),
            "period_start": target["start"],
            "period_end": target["end"],
        }
        update = {"proof_target": proof_target,
                  "skills": state["skills"] + ["ZKGreenEnergyOriginProverSkill"]}
        if proof_target["green_kwh"] > proof_target["quota_kwh"]:
            return update  # pas de preuve possible : route_after_prove escalade
        try:
            proof = call(state, "prove_green_origin", proof_target["node_code"], proof_target["period_start"],
                         proof_target["period_end"], proof_target["green_kwh"], proof_target["quota_kwh"])
        except Exception as exc:  # prouveur ZK absent ou en erreur : on escalade sans perdre le planning
            return {**update, "tools_invoked": state["tools_invoked"],
                    "zk_error": f"preuve ZK : {type(exc).__name__}: {str(exc)[:200]}"}
        return {**update, "proof": proof, "tools_invoked": state["tools_invoked"]}

    def route_after_settle(state):
        return "explain" if state.get("receipt") else "escalate"

    def route_after_prove(state):
        return "settle" if state.get("proof") else "escalate"

    def settle(state):
        proof = state["proof"]
        try:
            receipt = call(state, "settle_on_chain", proof["commitment_hash"], proof["public_inputs"])
        except Exception as exc:  # blockchain injoignable, règlement refusé... : on escalade
            return {"tools_invoked": state["tools_invoked"],
                    "zk_error": f"règlement on-chain : {type(exc).__name__}: {str(exc)[:200]}"}
        plan = state["plan"]
        return {"receipt": receipt, "tools_invoked": state["tools_invoked"], "status": "COMPLETED",
                "recommendation": (
                    f"Décaler {len(plan['schedules'])} pompe(s) dans la fenêtre solaire : pointe prévue "
                    f"{plan['peak_pct_before']} % -> {plan['peak_pct_after']} % (seuil {PEAK_LIMIT_PCT} %). "
                    + "; ".join(f"{s['node_code']} {s['start'][11:16]}-{s['end'][11:16]} UTC ({s['planned_kw']} kW)"
                                for s in plan["schedules"])
                    + f". Origine verte prouvée pour {state['proof_target']['node_code']}, "
                      f"transaction {receipt['tx_hash'][:12]}… sur {receipt['network_name']}.")}

    def nothing_to_do(state):
        return {"status": "COMPLETED",
                "recommendation": f"Aucune surcharge prévue (pointe {state['plan']['peak_pct_before']} % "
                                  f"<= {PEAK_LIMIT_PCT} %) : aucune pompe à décaler."}

    def escalate(state):
        plan = state.get("plan") or {}
        if state.get("zk_error"):
            reason = (f"{state['zk_error']}. Le planning des pompes est proposé (pointe {plan.get('peak_pct_before')} % "
                      f"-> {plan.get('peak_pct_after')} %), mais l'origine verte n'a pas pu être ancrée : "
                      f"l'auditeur doit valider")
        elif state.get("proof_target") and not state.get("proof"):
            reason = (f"énergie déplacée ({state['proof_target']['green_kwh']} kWh) supérieure au quota "
                      f"({state['proof_target']['quota_kwh']} kWh) : preuve d'origine verte impossible")
        else:
            reason = (f"aucun planning ne ramène la pointe sous {PEAK_LIMIT_PCT} % après {state['attempt'] + 1} "
                      f"tentative(s) (meilleur résultat : {plan.get('peak_pct_after')} %)")
        return {"status": "ESCALATED", "recommendation": f"Escalade vers l'auditeur : {reason}."}

    graph = StateGraph(AgentState)
    for name, fn in [("load_anomaly", load_anomaly), ("parse_darja", parse_darja),
                     ("not_understood", not_understood), ("report_status", report_status), ("plan", plan), ("forecast", forecast), ("optimize", optimize),
                     ("explain", explain),
                     ("retry", retry), ("prove", prove), ("settle", settle),
                     ("nothing_to_do", nothing_to_do), ("escalate", escalate)]:
        graph.add_node(name, fn)
    graph.add_conditional_edges(START, route_entry, {"load_anomaly": "load_anomaly", "parse_darja": "parse_darja"})
    graph.add_edge("load_anomaly", "plan")
    graph.add_conditional_edges("parse_darja", route_after_parse, {"plan": "plan", "not_understood": "not_understood"})
    graph.add_edge("plan", "forecast")
    graph.add_conditional_edges("forecast", route_after_forecast,
                                {"report_status": "report_status", "optimize": "optimize"})
    graph.add_conditional_edges("optimize", route_after_check,
                                {"prove": "prove", "nothing_to_do": "nothing_to_do",
                                 "retry": "retry", "escalate": "escalate"})
    graph.add_edge("retry", "forecast")
    graph.add_conditional_edges("prove", route_after_prove, {"settle": "settle", "escalate": "escalate"})
    graph.add_conditional_edges("settle", route_after_settle, {"explain": "explain", "escalate": "escalate"})
    for name in ("nothing_to_do", "escalate", "not_understood", "report_status"):
        graph.add_edge(name, "explain")
    graph.add_edge("explain", END)
    return graph.compile(checkpointer=checkpointer)


PLAN_SYSTEM = ("Tu es l'agent SolarSouk-STEG qui équilibre les micro-réseaux solaires tunisiens. "
               "Écris en français un plan court (4 étapes numérotées, une phrase chacune) pour traiter "
               "l'anomalie, avec les outils donnés. Pas d'introduction.")
EXPLAIN_SYSTEM = ("Tu expliques à des agriculteurs d'une coopérative tunisienne, en français simple, la décision "
                  "de l'agent énergétique. Utilise UNIQUEMENT les faits fournis, recopie les chiffres exactement, "
                  "n'invente rien. 3 phrases au maximum.")


def confidence(state: dict) -> float:
    """Score lisible : 0,9 si tout est réel et réussi du premier coup, -0,1 par nouvelle tentative,
    -0,2 si une fonction de secours (stub) a servi ; 0,2 pour une escalade."""
    if state.get("status") != "COMPLETED":
        return 0.2
    score = 0.9 - 0.1 * state.get("attempt", 0)
    if any(t["stub"] for t in state.get("tools_invoked", [])):
        score -= 0.2
    return round(max(0.0, min(1.0, score)), 2)


# ---------------------------------------------------------------------------
# Accès aux fonctions des coéquipiers et à la base
# ---------------------------------------------------------------------------
def _stub_prove(node_code, period_start, period_end, green_kwh, quota_kwh):
    """Secours si le Rôle 5 n'est pas encore sur la branche (même comportement que son stub)."""
    digest = hashlib.sha256(f"stub|{node_code}|{period_start}|{period_end}|{green_kwh}".encode()).hexdigest()
    return {"commitment_hash": "0x" + digest,
            "public_inputs": {"node_code": node_code, "period_start": period_start,
                              "period_end": period_end, "quota_kwh": quota_kwh, "bound_ok": True},
            "stub": True}


def _stub_settle(commitment_hash, public_inputs):
    return {"tx_hash": "0x" + hashlib.sha256(f"stub-tx|{commitment_hash}".encode()).hexdigest(),
            "block_number": 0, "network_name": "STUB-no-chain", "is_verified": False, "stub": True}


def _function(module: str, name: str, fallback: Callable = None) -> Callable:
    try:
        return getattr(importlib.import_module(module), name)
    except (ImportError, AttributeError):
        if fallback is None:
            raise
        return fallback


def _load_anomaly(anomaly_id: int) -> dict:
    from tunisovereign_core.models import AnomalyAndForecastEvent

    event = AnomalyAndForecastEvent.objects.select_related("node").get(pk=anomaly_id)
    feeder_id = event.feeder_id or (event.node.feeder_id if event.node else None)
    return {"feeder_id": feeder_id, "node_code": event.node.node_code if event.node else None}


def _node_quota(node_code: str) -> float:
    from tunisovereign_core.models import ResourceNodePlot

    return ResourceNodePlot.objects.select_related("coop").get(node_code=node_code).coop.daily_quota_limit


class McpTool:
    """Appelle un outil par le serveur MCP ; en cas de panne du serveur, appelle la fonction directement."""

    PARAMS = {
        "forecast_peak_load": ("feeder_id", "horizon_hours"),
        "optimize_pump_schedule": ("feeder_id", "forecast"),
        "prove_green_origin": ("node_code", "period_start", "period_end", "green_kwh", "quota_kwh"),
        "settle_on_chain": ("commitment_hash", "public_inputs"),
    }

    def __init__(self, session, name, direct):
        self.session, self.name, self.direct = session, name, direct
        self.last_mode = "mcp"

    def __call__(self, *args):
        from agent.mcp_bridge import McpUnavailable

        try:
            result = self.session.call(self.name, dict(zip(self.PARAMS[self.name], args)))
            self.last_mode = "mcp"
            return result
        except McpUnavailable as exc:
            log.warning("MCP indisponible pour %s (%s) : appel direct", self.name, exc)
            self.last_mode = "direct-secours"
            return self.direct(*args)


def mcp_tools(session, direct: dict) -> dict:
    """Mêmes outils que default_tools, mais les 4 outils du contrat passent par la session MCP."""
    tools = dict(direct)
    for name in MCP_TOOLS:
        tools[name] = McpTool(session, name, direct[name])
    return tools


def _parse_darja(text):
    from agent.skills.darja_parser import parse_darja

    return parse_darja(text, llm=_llm_chat)


def _feeder_of(governorate: str):
    from tunisovereign_core.models import Feeder

    feeder = Feeder.objects.filter(governorate=governorate).order_by("id").first()
    return feeder.id if feeder else None


def _llm_chat(system, user, max_tokens=350):
    from agent import llm

    return llm.chat(system, user, max_tokens)


def _llm_name():
    from agent import llm

    return f"groq/{llm.model_name()}" if llm.is_configured() else None


def default_tools() -> dict:
    return {
        "load_anomaly": _load_anomaly,
        "node_quota": _node_quota,
        "forecast_peak_load": _function("agent.skills.irradiance_forecaster", "forecast_peak_load"),
        "optimize_pump_schedule": _function("agent.skills.pump_optimizer", "optimize_pump_schedule"),
        "prove_green_origin": _function("agent.skills.zk_origin_prover", "prove_green_origin", _stub_prove),
        "settle_on_chain": _function("contracts.web3_zk_client", "settle_on_chain", _stub_settle),
        "parse_darja": _parse_darja,
        "feeder_of": _feeder_of,
        "llm": _llm_chat,
        "llm_name": _llm_name(),
    }


# ---------------------------------------------------------------------------
# Point d'entrée du contrat
# ---------------------------------------------------------------------------
def _database_url() -> str:
    url = os.environ.get("DATABASE_URL", "").strip()
    if url:
        return url
    env = os.environ.get
    return (f"postgresql://{env('POSTGRES_USER', 'postgres')}:{env('POSTGRES_PASSWORD', 'postgres')}@"
            f"{env('POSTGRES_HOST', 'localhost')}:{env('POSTGRES_PORT', '5432')}/{env('POSTGRES_DB', 'tunisovereign_db')}")


def open_checkpointer(stack):
    """Checkpointing PostgreSQL : l'état de l'agent est sauvegardé après chaque nœud du graphe.

    Renvoie un PostgresSaver (ouvert dans `stack`, un contextlib.ExitStack), ou None si le paquet
    langgraph-checkpoint-postgres n'est pas installé, si AGENT_CHECKPOINT=off, ou si la base est
    injoignable : l'agent fonctionne alors exactement pareil, sans sauvegarde.
    """
    if os.environ.get("AGENT_CHECKPOINT", "on").lower() == "off":
        return None
    try:
        from langgraph.checkpoint.postgres import PostgresSaver
    except ImportError:
        log.warning("langgraph-checkpoint-postgres absent : agent sans checkpointing")
        return None
    try:
        saver = stack.enter_context(PostgresSaver.from_conn_string(_database_url()))
        saver.setup()  # crée les tables checkpoints* si besoin (idempotent)
        return saver
    except Exception as exc:  # base injoignable... : on continue sans sauvegarde
        log.warning("Checkpointing PostgreSQL indisponible (%s) : agent sans checkpointing", type(exc).__name__)
        return None


def _invoke_graph(initial: dict, thread_id: str) -> dict:
    """Exécute le graphe (via MCP si possible), avec checkpointing PostgreSQL si disponible.

    thread_id = AgentLoopExecution.thread_id : c'est la clé des sauvegardes de cette exécution.
    """
    with contextlib.ExitStack() as stack:
        saver = open_checkpointer(stack)
        config = {"configurable": {"thread_id": thread_id}}
        direct = default_tools()
        tools = direct
        if os.environ.get("AGENT_MCP_MODE", "mcp").lower() != "direct":
            from agent.mcp_bridge import McpSession, McpUnavailable

            try:
                session = stack.enter_context(McpSession())
                tools = mcp_tools(session, direct)
            except McpUnavailable as exc:
                log.warning("Serveur MCP indisponible (%s) : l'agent appelle les fonctions directement", exc)
        state = build_graph(tools, checkpointer=saver).invoke(initial, config)
        return {**state, "checkpointer": "postgres" if saver else None}


def agent_history(thread_id: str) -> list:
    """Relit les sauvegardes d'une exécution : une ligne par étape, de la première à la dernière.

    Exemple : agent_history(execution.thread_id) -> [{"step": 0, "next": ["load_anomaly"], ...}, ...]
    """
    with contextlib.ExitStack() as stack:
        saver = open_checkpointer(stack)
        if saver is None:
            return []
        graph = build_graph({}, checkpointer=saver)  # les nœuds ne sont pas exécutés : simple lecture
        steps = []
        for snap in graph.get_state_history({"configurable": {"thread_id": thread_id}}):
            values = snap.values or {}
            steps.append({
                "step": snap.metadata.get("step") if snap.metadata else None,
                "next": list(snap.next),
                "status": values.get("status"),
                "attempt": values.get("attempt"),
                "skills": list(values.get("skills") or []),
            })
        return sorted(steps, key=lambda s: (s["step"] is None, s["step"]))


def run_agent(anomaly_id: int, trigger_source: str = "gRPC_Anomaly") -> int:
    """Contrat 2.5 : lance l'agent sur une anomalie et renvoie l'id de l'AgentLoopExecution."""
    from tunisovereign_core.models import AgentLoopExecution, AnomalyAndForecastEvent

    if not AnomalyAndForecastEvent.objects.filter(pk=anomaly_id).exists():
        raise ValueError(f"Anomalie introuvable : {anomaly_id}")

    execution = AgentLoopExecution.objects.create(
        thread_id=f"anomaly-{anomaly_id}-{uuid.uuid4().hex[:8]}",   # <= 64 caractères
        trigger_source=trigger_source,
        anomaly_id=anomaly_id,
        status="RUNNING",
    )
    return _execute(execution, {"anomaly_id": anomaly_id})


def run_agent_from_text(text: str, trigger_source: str = "Darja_Voice") -> int:
    """Seconde entrée de l'agent : une commande en darija (texte). Renvoie l'id de l'AgentLoopExecution.

    Destinée au point d'accès /api/v1/darja-intent/ (Rôle 2). L'exécution n'est liée à aucune anomalie.
    """
    from tunisovereign_core.models import AgentLoopExecution

    if not text or not text.strip():
        raise ValueError("Commande vide")
    execution = AgentLoopExecution.objects.create(
        thread_id=f"darja-{uuid.uuid4().hex[:12]}",
        trigger_source=trigger_source,
        darja_transcript=text.strip()[:2000],
        status="RUNNING",
    )
    return _execute(execution, {"darja_text": text.strip()})


def _settlement_amounts(node, start, end) -> dict:
    """Montants du règlement avec les noms des champs du modèle (billing.py, Rôle 2)."""
    from tunisovereign_core import billing

    if hasattr(billing, "settlement_amounts"):
        return billing.settlement_amounts(node, start, end)
    bill = billing.compute_bill(node, start, end)  # même calcul, avant l'ajout de settlement_amounts
    return {
        "imported_kwh": bill["total_import_kwh"],
        "exported_kwh": bill["total_export_kwh"],
        "import_cost_millimes": bill["total_import_cost_millimes"],
        "export_credit_millimes": bill["total_export_credit_millimes"],
        "net_amount_millimes": bill["net_amount_millimes"],
    }


def _period_is_complete(node, start, end) -> bool:
    from tunisovereign_core import billing

    return bool(getattr(billing, "period_is_complete", lambda *args: False)(node, start, end))


def write_settlement(state: dict, proof: dict, recu) -> str:
    """Écrit le NetMeteringSettlement de la période prouvée, le relie au reçu, puis le CarbonCredit.

    Décision d'équipe (Rôles 2, 4 et 5) : le Rôle 4 écrit la table ; la période est celle de la preuve
    (créneau de pompage planifié) ; les montants viennent de billing.settlement_amounts (Rôle 2) ; tant que
    les mesures de la période ne sont pas toutes arrivées, le règlement reste PENDING (montants à 0, recalculés
    plus tard sans doublon) ; le crédit carbone vient de proof["carbon_credit"] (Rôle 5).
    Idempotent : update_or_create et get_or_create, aucun doublon si l'agent est relancé.
    Renvoie une phrase pour la recommandation ; une erreur ici n'annule pas le reste de l'exécution.
    """
    from django.db import transaction
    from tunisovereign_core.models import CarbonCredit, NetMeteringSettlement, ResourceNodePlot

    target = state.get("proof_target") or {}
    try:
        with transaction.atomic():  # point de sauvegarde : en cas d'erreur, seul le règlement est annulé
            node = ResourceNodePlot.objects.get(node_code=target["node_code"])
            start = datetime.fromisoformat(target["period_start"])
            end = datetime.fromisoformat(target["period_end"])
            status = (NetMeteringSettlement.Status.SETTLED if _period_is_complete(node, start, end)
                      else NetMeteringSettlement.Status.PENDING)
            settlement, _ = NetMeteringSettlement.objects.update_or_create(
                node=node, period_start=start, period_end=end,
                defaults={**_settlement_amounts(node, start, end), "status": status},
            )
            if settlement.zk_receipt_id is None:
                settlement.zk_receipt = recu
                settlement.save(update_fields=["zk_receipt"])
            credit = None
            if proof.get("carbon_credit"):  # absent avec un stub : pas de crédit carbone inventé
                credit, _ = CarbonCredit.objects.get_or_create(settlement=settlement,
                                                               defaults=proof["carbon_credit"])
    except Exception as exc:
        log.warning("Règlement non écrit : %s", exc)
        return f"Règlement net-metering non écrit ({type(exc).__name__}: {str(exc)[:150]})."
    text = f"Règlement {settlement.status} enregistré pour {node.node_code} (n° {settlement.id})"
    if credit:
        text += f", crédit carbone : {credit.co2_avoided_kg:.2f} kg de CO2 évités"
    return text + "."


def _execute(execution, initial: dict) -> int:
    """Exécute le graphe pour une AgentLoopExecution déjà créée (RUNNING) et enregistre le résultat."""
    from django.db import transaction
    from tunisovereign_core.models import OnChainZKReceipt, PumpSchedule, ResourceNodePlot

    try:
        state = _invoke_graph(initial, execution.thread_id)
    except Exception as exc:  # l'agent ne doit jamais laisser une exécution bloquée en RUNNING
        execution.status = "FAILED"
        execution.final_recommendation = f"Échec de l'agent : {type(exc).__name__}: {exc}"
        execution.save(update_fields=["status", "final_recommendation"])
        return execution.id

    with transaction.atomic():
        execution.status = state["status"]
        execution.retry_count = state.get("attempt", 0)
        execution.mcp_tools_invoked = state.get("tools_invoked", [])
        execution.skills_executed = state.get("skills", [])
        execution.confidence_score = confidence(state)
        execution.final_recommendation = state["recommendation"] + (
            f"\n\nExplication ({state['llm_model']}) : {state['llm_explanation']}" if state.get("llm_explanation") else "")
        execution.parsed_intent_json = {**(execution.parsed_intent_json or {}), **(state.get("intent") or {}),
                                        "agent_plan": state.get("agent_plan"), "llm_model": state.get("llm_model"),
                                        "checkpointer": state.get("checkpointer")}
        execution.save()

        plan = state.get("plan") or {}
        # Planning faisable : enregistré (PROPOSED) même si la preuve ou le quota bloque ensuite (escalade).
        schedules = plan.get("schedules", []) if plan.get("feasible") else []
        if schedules:
            nodes = {n.node_code: n for n in ResourceNodePlot.objects.filter(
                node_code__in=[s["node_code"] for s in schedules])}
            PumpSchedule.objects.bulk_create([
                PumpSchedule(node=nodes[s["node_code"]], agent_execution=execution,
                             start=datetime.fromisoformat(s["start"]), end=datetime.fromisoformat(s["end"]),
                             planned_kw=s["planned_kw"], status="PROPOSED")
                for s in schedules
            ])

        proof, receipt = state.get("proof"), state.get("receipt")
        if proof and receipt:
            existing = OnChainZKReceipt.objects.filter(zk_commitment_hash=proof["commitment_hash"]).first()
            if existing:  # même planning déjà prouvé par une exécution précédente : pas de doublon
                recu = existing
                execution.final_recommendation += (f" Preuve identique déjà ancrée par l'exécution "
                                                   f"{existing.agent_execution_id} (transaction {existing.tx_hash}) : "
                                                   f"reçu non dupliqué.")
            else:
                # Vraie version du Rôle 5 : champs exacts de OnChainZKReceipt dans receipt["onchain_receipt"]
                # (la preuve est dans public_inputs ; private_opening n'est jamais stocké).
                fields = receipt.get("onchain_receipt") or {
                    "zk_commitment_hash": proof["commitment_hash"],
                    "public_inputs_json": proof["public_inputs"],
                    "tx_hash": receipt["tx_hash"],
                    "block_number": receipt["block_number"],
                    "network_name": receipt["network_name"],
                    "is_verified_on_chain": bool(receipt.get("is_verified")),
                }
                fields = {**fields, "network_name": str(fields["network_name"])[:32]}
                recu, _ = OnChainZKReceipt.objects.get_or_create(tx_hash=fields["tx_hash"],
                                                                 defaults={"agent_execution": execution, **fields})
            execution.final_recommendation += " " + write_settlement(state, proof, recu)
            # Le reçu est OneToOne avec sa PREMIÈRE exécution : on note aussi tx_hash ici, pour que
            # TriggerUrgentAudit (gRPC) ou le dashboard le retrouvent même quand le reçu est réutilisé.
            execution.parsed_intent_json = {**(execution.parsed_intent_json or {}), "tx_hash": recu.tx_hash,
                                            "receipt_execution_id": recu.agent_execution_id}
            execution.save(update_fields=["final_recommendation", "parsed_intent_json"])
    return execution.id
