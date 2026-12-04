"""
Tests du graphe LangGraph du Rôle 4, SANS base de données : les fonctions des coéquipiers et les
accès à la base sont remplacés par des fausses fonctions dont on connaît le résultat.

Lancement depuis la racine du dépôt :
    python -m unittest agent.test_langgraph_agent -v
"""
import unittest

from agent import langgraph_agent as ag

SCHEDULE = [
    {"node_code": "TOZ-001", "start": "2026-12-05T10:00:00+00:00", "end": "2026-12-05T12:00:00+00:00", "planned_kw": 15.0},
    {"node_code": "TOZ-002", "start": "2026-12-05T12:00:00+00:00", "end": "2026-12-05T14:00:00+00:00", "planned_kw": 11.0},
]
GOOD_PLAN = {"feasible": True, "peak_pct_before": 98.3, "peak_pct_after": 40.5, "schedules": SCHEDULE}
BAD_PLAN = {"feasible": False, "peak_pct_before": 98.3, "peak_pct_after": 98.3, "schedules": []}
CALM_PLAN = {"feasible": True, "peak_pct_before": 60.0, "peak_pct_after": 60.0, "schedules": []}


def make_tools(plans, node_code=None, quota=400.0, real_zk=True, llm=None):
    """plans : liste des plans renvoyés à chaque tentative (le dernier est répété)."""
    calls = {"horizons": [], "prove": []}

    def forecast(feeder_id, horizon):
        calls["horizons"].append(horizon)
        return {"feeder_id": feeder_id, "horizon_hours": horizon, "hourly": [], "peak_pct": 98.3}

    def optimize(feeder_id, forecast):
        return plans[min(len(calls["horizons"]), len(plans)) - 1]

    def prove(node_code, start, end, green_kwh, quota_kwh):
        calls["prove"].append((node_code, green_kwh, quota_kwh))
        proof = {"commitment_hash": "0x" + "a" * 64, "public_inputs": {"node_code": node_code}}
        return proof if real_zk else {**proof, "stub": True}

    def settle(commitment_hash, public_inputs):
        return {"tx_hash": "0x" + "b" * 64, "block_number": 7, "network_name": "Foundry-Anvil-Local",
                "is_verified": True}

    tools = {
        "load_anomaly": lambda anomaly_id: {"feeder_id": 1, "node_code": node_code},
        "node_quota": lambda code: quota,
        "forecast_peak_load": forecast,
        "optimize_pump_schedule": optimize,
        "prove_green_origin": prove,
        "settle_on_chain": settle,
        "parse_darja": __import__("agent.skills.darja_parser", fromlist=["parse_darja"]).parse_darja,
        "feeder_of": lambda governorate: {"TOZEUR": 1, "SFAX": 4}.get(governorate),
        "llm": llm or (lambda system, user, max_tokens: None),   # sans LLM par défaut
        "llm_name": "groq/test-model" if llm else None,
    }
    return tools, calls


def run(tools):
    return ag.build_graph(tools).invoke({"anomaly_id": 42})


class HappyPathTests(unittest.TestCase):
    def setUp(self):
        tools, self.calls = make_tools([GOOD_PLAN])
        self.state = run(tools)

    def test_completed_first_try_with_receipt(self):
        self.assertEqual(self.state["status"], "COMPLETED")
        self.assertEqual(self.state["attempt"], 0)
        self.assertEqual(self.state["receipt"]["block_number"], 7)

    def test_chain_of_skills_and_tools(self):
        self.assertEqual(self.state["skills"], ["IrradianceAndLoadForecasterSkill", "PumpPeakShavingOptimizerSkill",
                                                "ZKGreenEnergyOriginProverSkill"])
        self.assertEqual([t["tool"] for t in self.state["tools_invoked"]],
                         ["forecast_peak_load", "optimize_pump_schedule", "prove_green_origin", "settle_on_chain"])

    def test_proof_on_biggest_pump_with_moved_energy(self):
        # Surcharge de feeder (pas de nœud) : pompe la plus puissante, 15 kW x 2 h = 30 kWh.
        self.assertEqual(self.calls["prove"], [("TOZ-001", 30.0, 400.0)])

    def test_recommendation_and_confidence(self):
        self.assertIn("98.3 % -> 40.5 %", self.state["recommendation"])
        self.assertEqual(ag.confidence(self.state), 0.9)


class ProofTargetTests(unittest.TestCase):
    def test_anomaly_node_is_proved_when_it_is_scheduled(self):
        tools, calls = make_tools([GOOD_PLAN], node_code="TOZ-002")
        run(tools)
        self.assertEqual(calls["prove"], [("TOZ-002", 22.0, 400.0)])

    def test_quota_too_small_escalates_without_proof(self):
        tools, calls = make_tools([GOOD_PLAN], quota=10.0)
        state = run(tools)
        self.assertEqual(state["status"], "ESCALATED")
        self.assertEqual(calls["prove"], [])
        self.assertIn("quota", state["recommendation"])


class RetryTests(unittest.TestCase):
    def test_retries_with_longer_horizon_then_succeeds(self):
        tools, calls = make_tools([BAD_PLAN, GOOD_PLAN])
        state = run(tools)
        self.assertEqual(calls["horizons"], [24, 36])
        self.assertEqual(state["status"], "COMPLETED")
        self.assertEqual(state["attempt"], 1)
        self.assertEqual(ag.confidence(state), 0.8)

    def test_escalates_after_three_attempts(self):
        tools, calls = make_tools([BAD_PLAN])
        state = run(tools)
        self.assertEqual(calls["horizons"], [24, 36, 48])
        self.assertEqual(state["status"], "ESCALATED")
        self.assertEqual(state["attempt"], 2)
        self.assertEqual(calls["prove"], [])
        self.assertEqual(ag.confidence(state), 0.2)


class OtherCasesTests(unittest.TestCase):
    def test_no_overload_means_nothing_to_do(self):
        tools, calls = make_tools([CALM_PLAN])
        state = run(tools)
        self.assertEqual(state["status"], "COMPLETED")
        self.assertNotIn("receipt", state)
        self.assertIn("Aucune surcharge", state["recommendation"])

    def test_stub_lowers_confidence(self):
        tools, _ = make_tools([GOOD_PLAN], real_zk=False)
        state = run(tools)
        self.assertTrue(state["tools_invoked"][2]["stub"])
        self.assertEqual(ag.confidence(state), 0.7)

    def test_fallback_stubs_follow_role5_contract(self):
        proof = ag._stub_prove("TOZ-001", "a", "b", 30.0, 400.0)
        self.assertEqual(len(proof["commitment_hash"]), 66)
        self.assertNotIn("green_kwh", proof["public_inputs"])  # green_kwh reste privé
        receipt = ag._stub_settle(proof["commitment_hash"], proof["public_inputs"])
        self.assertFalse(receipt["is_verified"])
        self.assertEqual(len(receipt["tx_hash"]), 66)


class FakeSession:
    """Remplace la session MCP : enregistre les appels, ou simule un serveur en panne."""

    def __init__(self, tools, broken=False):
        self.tools, self.broken, self.calls = tools, broken, []

    def call(self, name, arguments):
        from agent.mcp_bridge import McpUnavailable

        if self.broken:
            raise McpUnavailable("serveur arrêté")
        self.calls.append((name, arguments))
        return self.tools[name](*arguments.values())


class McpModeTests(unittest.TestCase):
    def test_contract_tools_go_through_mcp_with_named_arguments(self):
        direct, _ = make_tools([GOOD_PLAN])
        session = FakeSession(direct)
        state = run(ag.mcp_tools(session, direct))
        self.assertEqual(state["status"], "COMPLETED")
        self.assertEqual([t["mode"] for t in state["tools_invoked"]], ["mcp"] * 4)
        self.assertEqual(session.calls[0], ("forecast_peak_load", {"feeder_id": 1, "horizon_hours": 24}))
        self.assertEqual(set(session.calls[2][1]),
                         {"node_code", "period_start", "period_end", "green_kwh", "quota_kwh"})

    def test_falls_back_to_direct_call_when_server_breaks(self):
        direct, _ = make_tools([GOOD_PLAN])
        state = run(ag.mcp_tools(FakeSession(direct, broken=True), direct))
        self.assertEqual(state["status"], "COMPLETED")
        self.assertEqual([t["mode"] for t in state["tools_invoked"]], ["direct-secours"] * 4)


class LlmTests(unittest.TestCase):
    def test_without_llm_plan_is_deterministic_and_no_explanation(self):
        tools, _ = make_tools([GOOD_PLAN])
        state = run(tools)
        self.assertTrue(state["agent_plan"].startswith("1. Prévoir"))
        self.assertNotIn("llm_explanation", state)
        self.assertNotIn("LLMPlanner", state["skills"])

    def test_llm_writes_plan_and_explanation_but_not_decisions(self):
        def fake_llm(system, user, max_tokens):
            if "plan" in system:
                return "1. Prévoir. 2. Optimiser. 3. Vérifier. 4. Prouver."
            return "Vos pompes tourneront à midi ; la pointe passe à 40.5 %."
        tools, _ = make_tools([GOOD_PLAN], llm=fake_llm)
        state = run(tools)
        self.assertEqual(state["status"], "COMPLETED")             # la décision ne vient pas du LLM
        self.assertEqual(state["agent_plan"], "1. Prévoir. 2. Optimiser. 3. Vérifier. 4. Prouver.")
        self.assertIn("40.5 %", state["llm_explanation"])
        self.assertEqual(state["llm_model"], "groq/test-model")
        self.assertIn("LLMExplainer", state["skills"])

    def test_explanation_with_french_decimal_comma_is_accepted(self):
        tools, _ = make_tools([GOOD_PLAN], llm=lambda system, user, max_tokens: "La pointe passe à 40,5 %.")
        state = run(tools)
        self.assertIn("40,5 %", state["llm_explanation"])

    def test_explanation_that_loses_the_figures_is_rejected(self):
        tools, _ = make_tools([GOOD_PLAN], llm=lambda system, user, max_tokens: "Tout va bien, ne vous inquiétez pas.")
        state = run(tools)
        self.assertNotIn("llm_explanation", state)


class LlmClientTests(unittest.TestCase):
    def test_no_key_means_no_llm(self):
        import os
        from unittest import mock

        from agent import llm
        with mock.patch.dict(os.environ, {"GROQ_API_KEY": "gsk_your_free_groq_api_key_here"}):
            self.assertFalse(llm.is_configured())
            self.assertIsNone(llm.chat("s", "u"))
        with mock.patch.dict(os.environ, {"GROQ_API_KEY": "gsk_abc", "AGENT_LLM": "off"}):
            self.assertIsNone(llm.chat("s", "u"))


class DarjaEntryTests(unittest.TestCase):
    def run_text(self, text, plans=(GOOD_PLAN,)):
        tools, calls = make_tools(list(plans))
        return ag.build_graph(tools).invoke({"darja_text": text}), calls

    def test_shift_pumps_command_runs_the_full_chain(self):
        state, calls = self.run_text("ya khouya fi Tozeur el pompe t9ass el courant fil lil, 7arrakha lil 9ayla")
        self.assertEqual(state["intent"]["intent"], "SHIFT_PUMPS")
        self.assertEqual(state["feeder_id"], 1)
        self.assertEqual(state["skills"][0], "DarjaDialectParserSkill")
        self.assertEqual(state["status"], "COMPLETED")
        self.assertIn("receipt", state)

    def test_node_cited_in_command_gets_the_proof(self):
        state, calls = self.run_text("décaler la pompe TOZ-002 vers midi")
        self.assertEqual(calls["prove"][0][0], "TOZ-002")

    def test_status_query_only_reports_the_forecast(self):
        state, calls = self.run_text("chnowa el wadh3iya fi Sfax tawa ?")
        self.assertEqual(state["status"], "COMPLETED")
        self.assertEqual(calls["horizons"], [24])
        self.assertNotIn("plan", state)          # pas d'optimisation
        self.assertNotIn("receipt", state)
        self.assertIn("pointe prévue 98.3 %", state["recommendation"])

    def test_command_without_governorate_is_escalated(self):
        state, calls = self.run_text("el pompe ma te5demch")
        self.assertEqual(state["status"], "ESCALATED")
        self.assertIn("gouvernorat", state["recommendation"])
        self.assertEqual(calls["horizons"], [])


class Role5FailureTests(unittest.TestCase):
    def test_prover_error_escalates_but_keeps_the_plan(self):
        tools, _ = make_tools([GOOD_PLAN])
        def broken(*args):
            raise RuntimeError("snarkjs introuvable")
        tools["prove_green_origin"] = broken
        state = run(tools)
        self.assertEqual(state["status"], "ESCALATED")
        self.assertIn("snarkjs introuvable", state["recommendation"])
        self.assertEqual(len(state["plan"]["schedules"]), 2)      # planning conservé
        self.assertNotIn("receipt", state)

    def test_blockchain_error_escalates(self):
        tools, _ = make_tools([GOOD_PLAN])
        def offline(*args):
            raise ConnectionError("Anvil injoignable")
        tools["settle_on_chain"] = offline
        state = run(tools)
        self.assertEqual(state["status"], "ESCALATED")
        self.assertIn("règlement on-chain", state["recommendation"])
        self.assertIn("Anvil injoignable", state["recommendation"])


class CheckpointingTests(unittest.TestCase):
    """Même mécanisme que PostgresSaver, mais en mémoire : pas besoin de base pour tester."""

    def run_with_saver(self, saver, thread_id, plans):
        tools, _ = make_tools(plans)
        config = {"configurable": {"thread_id": thread_id}}
        graph = ag.build_graph(tools, checkpointer=saver)
        return graph, graph.invoke({"anomaly_id": 42}, config), config

    def test_every_step_is_saved_including_the_retry(self):
        from langgraph.checkpoint.memory import InMemorySaver
        graph, state, config = self.run_with_saver(InMemorySaver(), "t-1", [BAD_PLAN, GOOD_PLAN])
        nodes = [snap.next[0] for snap in reversed(list(graph.get_state_history(config))) if snap.next]
        self.assertEqual(nodes[:8], ["__start__", "load_anomaly", "plan", "forecast", "optimize",
                                     "retry", "forecast", "optimize"])
        self.assertEqual(graph.get_state(config).values["status"], "COMPLETED")

    def test_threads_are_separated(self):
        from langgraph.checkpoint.memory import InMemorySaver
        saver = InMemorySaver()
        graph, _, _ = self.run_with_saver(saver, "t-a", [GOOD_PLAN])
        self.assertEqual(list(graph.get_state_history({"configurable": {"thread_id": "t-b"}})), [])

    def test_checkpointing_can_be_turned_off(self):
        import contextlib
        import os
        from unittest import mock
        with mock.patch.dict(os.environ, {"AGENT_CHECKPOINT": "off"}), contextlib.ExitStack() as stack:
            self.assertIsNone(ag.open_checkpointer(stack))


if __name__ == "__main__":
    unittest.main()
