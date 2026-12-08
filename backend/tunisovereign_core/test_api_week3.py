"""
Tests de la Semaine 3 du Rôle 2 : darja-intent, zk-receipts, settlements, visibilité des exécutions.

Lancer depuis le dossier backend :
    python manage.py test tunisovereign_core.test_api_week3 -v 2

L'agent réel (LLM, preuve ZK, Anvil) n'est jamais appelé : run_agent_from_text est remplacé
par un faux qui respecte le contrat 2.6 (crée une AgentLoopExecution sans anomalie, renvoie son id).
"""
from datetime import datetime, timezone
from unittest import mock

from django.core.cache import cache
from django.test import TestCase

from .api_rest import DarjaIntentView
from .models import (
    AgentLoopExecution,
    CarbonCredit,
    NetMeteringSettlement,
    OnChainZKReceipt,
    PumpSchedule,
)
from .permissions import agent_runs_visible_to, receipts_visible_to, settlements_visible_to
from .test_permissions import BaseCase


def utc(jour, heure):
    return datetime(2026, 12, jour, heure, tzinfo=timezone.utc)


def faux_agent(gouvernorat="TOZEUR", statut="COMPLETED"):
    """Faux run_agent_from_text : même contrat que celui du Rôle 4 (2.6)."""

    def run(text, trigger_source="Darja_Voice"):
        if not text.strip():
            raise ValueError("Commande vide")
        execution = AgentLoopExecution.objects.create(
            thread_id="darja-test",
            trigger_source=trigger_source,
            darja_transcript=text,
            status=statut,
            parsed_intent_json={"intent": "SHIFT_PUMPS", "governorate": gouvernorat, "node_code": None},
            mcp_tools_invoked=[{"tool": "forecast_peak_load", "mode": "mcp", "duration_ms": 12}],
            skills_executed=["DarjaDialectParserSkill"],
            confidence_score=0.9,
            final_recommendation="Décaler les pompes vers 10 h-14 h UTC.",
        )
        run.appels.append(text)
        return execution.id

    run.appels = []
    return run


class DarjaIntentTests(BaseCase):
    URL = "/api/v1/darja-intent/"

    def setUp(self):
        cache.clear()  # la limite de débit (Semaine 4) compte les requêtes dans le cache

    def poster(self, user, corps, agent=None):
        agent = agent or faux_agent()
        with mock.patch.object(DarjaIntentView, "run_agent_from_text", agent):
            return self.client_de(user).post(self.URL, corps, format="json")

    def test_admin_lance_l_agent_et_recoit_le_resume(self):
        agent = faux_agent()
        r = self.poster(self.admin, {"text": "7arrek el pompe fi Tozeur lil 9ayla"}, agent)
        self.assertEqual(r.status_code, 201)
        self.assertEqual(agent.appels, ["7arrek el pompe fi Tozeur lil 9ayla"])
        execution = AgentLoopExecution.objects.get(pk=r.data["execution_id"])
        self.assertIsNone(execution.anomaly)
        self.assertEqual(r.data["status"], "COMPLETED")
        self.assertEqual(r.data["intent"], "SHIFT_PUMPS")
        self.assertEqual(r.data["governorate"], "TOZEUR")
        self.assertEqual(r.data["trigger_source"], "Darja_Voice")
        self.assertEqual(r.data["mcp_tools_invoked"], [{"tool": "forecast_peak_load", "mode": "mcp"}])
        self.assertIsNone(r.data["tx_hash"])

    def test_format_de_la_console_du_dashboard(self):
        """La console du Rôle 3 envoie {"message": ...}."""
        r = self.poster(self.agent, {"message": "chnowa el wadh3iya fi Tozeur ?"})
        self.assertEqual(r.status_code, 201)
        self.assertEqual(r.data["transcript"], "chnowa el wadh3iya fi Tozeur ?")

    def test_resume_avec_planning_et_recu(self):
        def run(text, trigger_source="Darja_Voice"):
            execution_id = faux_agent()(text)
            execution = AgentLoopExecution.objects.get(pk=execution_id)
            PumpSchedule.objects.create(node=self.n1, agent_execution=execution, start=utc(8, 10),
                                        end=utc(8, 12), planned_kw=15)
            OnChainZKReceipt.objects.create(agent_execution=execution, zk_commitment_hash="0x" + "a" * 64,
                                            tx_hash="0x" + "b" * 64, block_number=211, is_verified_on_chain=True)
            return execution_id

        r = self.poster(self.admin, {"text": "7arrek el pompe TOZ-001"}, run)
        self.assertEqual(r.status_code, 201)
        self.assertEqual(r.data["tx_hash"], "0x" + "b" * 64)
        self.assertTrue(r.data["is_verified_on_chain"])
        self.assertEqual(r.data["pump_schedules"][0]["node_code"], "TOZ-001")

    def test_recu_reutilise_sur_periode_deja_reglee(self):
        """Période déjà réglée : le reçu reste lié à la 1re exécution (OneToOne) ; la nouvelle
        exécution porte son tx_hash dans parsed_intent_json, et l'API le renvoie (Semaine 4)."""
        premiere = AgentLoopExecution.objects.create(thread_id="t1", status="COMPLETED")
        OnChainZKReceipt.objects.create(agent_execution=premiere, zk_commitment_hash="0x" + "c" * 64,
                                        tx_hash="0x" + "d" * 64, block_number=36, is_verified_on_chain=True)

        def run(text, trigger_source="Darja_Voice"):
            execution_id = faux_agent()(text)
            AgentLoopExecution.objects.filter(pk=execution_id).update(parsed_intent_json={
                "intent": "SHIFT_PUMPS", "governorate": "TOZEUR", "node_code": "TOZ-001",
                "tx_hash": "0x" + "d" * 64,
            })
            return execution_id

        r = self.poster(self.admin, {"text": "7arrek el pompe TOZ-001 fi Tozeur"}, run)
        self.assertEqual(r.status_code, 201)
        self.assertEqual(OnChainZKReceipt.objects.count(), 1)
        self.assertEqual(r.data["tx_hash"], "0x" + "d" * 64)
        self.assertTrue(r.data["is_verified_on_chain"])

    def test_commande_vide_ou_trop_longue(self):
        for corps in ({}, {"text": ""}, {"text": "   "}, {"message": ""}):
            self.assertEqual(self.poster(self.admin, corps).status_code, 400, corps)
        self.assertEqual(self.poster(self.admin, {"text": "a" * 2001}).status_code, 400)

    def test_roles(self):
        self.assertEqual(self.poster(None, {"text": "Tozeur"}).status_code, 401)
        self.assertEqual(self.poster(self.coop_toz, {"text": "7arrek el pompe fi Tozeur"}).status_code, 403)
        self.assertEqual(self.poster(self.auditeur, {"text": "7arrek el pompe fi Tozeur"}).status_code, 201)
        # pas de lecture par GET : 403 (rôle connecté, méthode non prévue pour lui)
        self.assertEqual(self.client_de(self.admin).get(self.URL).status_code, 403)

    def test_auditeur_limite_a_son_gouvernorat(self):
        agent = faux_agent()
        r = self.poster(self.auditeur, {"text": "7arrek el pompe fi Sfax lil 9ayla"}, agent)
        self.assertEqual(r.status_code, 403)
        self.assertEqual(agent.appels, [])  # l'agent n'a pas été lancé
        # même gouvernorat cité par un code de nœud
        self.assertEqual(self.poster(self.auditeur, {"text": "7arrek SFX-001"}).status_code, 403)
        # l'admin peut commander partout
        self.assertEqual(self.poster(self.admin, {"text": "7arrek el pompe fi Sfax"}).status_code, 201)

    def test_agent_absent_ou_en_panne(self):
        with mock.patch.object(DarjaIntentView, "run_agent_from_text", None), \
                mock.patch("tunisovereign_core.api_rest._import_agent_from_text", side_effect=ImportError("x")):
            r = self.client_de(self.admin).post(self.URL, {"text": "Tozeur"}, format="json")
        self.assertEqual(r.status_code, 503)

        def en_panne(text, trigger_source="Darja_Voice"):
            raise RuntimeError("base injoignable")

        self.assertEqual(self.poster(self.admin, {"text": "Tozeur"}, en_panne).status_code, 503)

    def test_erreur_de_l_agent_sur_la_commande(self):
        def refuse(text, trigger_source="Darja_Voice"):
            raise ValueError("Commande vide")

        self.assertEqual(self.poster(self.admin, {"text": "x"}, refuse).status_code, 400)


class DonneesOnChain(BaseCase):
    """Deux exécutions (Tozeur par anomalie, Sfax par darija), deux reçus, deux règlements."""

    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        cls.run_toz = AgentLoopExecution.objects.create(thread_id="a-1", trigger_source="gRPC_Anomaly",
                                                        anomaly=cls.anomalie_toz, status="COMPLETED")
        cls.run_darja_toz = AgentLoopExecution.objects.create(
            thread_id="d-1", trigger_source="Darja_Voice", status="COMPLETED",
            parsed_intent_json={"intent": "STATUS_QUERY", "governorate": "TOZEUR"})
        cls.run_sfx = AgentLoopExecution.objects.create(
            thread_id="d-2", trigger_source="Darja_Voice", status="COMPLETED",
            parsed_intent_json={"intent": "SHIFT_PUMPS", "governorate": "SFAX"})
        cls.run_orphelin = AgentLoopExecution.objects.create(  # anomalie effacée par detect_anomalies --clear
            thread_id="a-2", trigger_source="gRPC_Anomaly", status="COMPLETED")
        PumpSchedule.objects.create(node=cls.n2, agent_execution=cls.run_orphelin, start=utc(8, 10),
                                    end=utc(8, 12), planned_kw=11)

        def recu(run, lettre, verifie=True):
            return OnChainZKReceipt.objects.create(
                agent_execution=run, zk_commitment_hash="0x" + lettre * 64, tx_hash="0x" + lettre.upper() * 64,
                block_number=200, is_verified_on_chain=verifie,
                public_inputs_json={"proof": {"pi_a": ["1", "2"]}})

        cls.recu_toz = recu(cls.run_toz, "a")
        cls.recu_sfx = recu(cls.run_sfx, "b", verifie=False)

        cls.reglement_toz = NetMeteringSettlement.objects.create(
            node=cls.n1, period_start=utc(8, 10), period_end=utc(8, 12), imported_kwh=2.0, exported_kwh=1.0,
            import_cost_millimes=400, export_credit_millimes=130, net_amount_millimes=270,
            status="SETTLED", zk_receipt=cls.recu_toz)
        CarbonCredit.objects.create(settlement=cls.reglement_toz, green_kwh=30.0, co2_avoided_kg=14.04,
                                    emission_factor_kg_per_kwh=0.468)
        cls.reglement_sfx = NetMeteringSettlement.objects.create(
            node=cls.n3, period_start=utc(8, 10), period_end=utc(8, 12), imported_kwh=0, exported_kwh=0,
            import_cost_millimes=0, export_credit_millimes=0, net_amount_millimes=0, zk_receipt=cls.recu_sfx)


class VisibiliteExecutionsTests(DonneesOnChain):
    def test_auditeur_voit_les_executions_darja_et_orphelines_de_son_gouvernorat(self):
        self.assertEqual(
            set(agent_runs_visible_to(self.auditeur)), {self.run_toz, self.run_darja_toz, self.run_orphelin}
        )

    def test_membre_ne_voit_pas_la_trace_de_l_agent(self):
        self.assertEqual(agent_runs_visible_to(self.coop_toz).count(), 0)

    def test_admin_voit_tout(self):
        self.assertEqual(agent_runs_visible_to(self.admin).count(), 4)


class ZkReceiptsTests(DonneesOnChain):
    URL = "/api/v1/zk-receipts/"

    def hashes(self, user, query=""):
        r = self.client_de(user).get(self.URL + query)
        self.assertEqual(r.status_code, 200)
        return sorted(x["tx_hash"] for x in r.data["results"])

    def test_liste_selon_le_role(self):
        self.assertEqual(self.client_de(None).get(self.URL).status_code, 401)
        self.assertEqual(self.hashes(self.admin), [self.recu_toz.tx_hash, self.recu_sfx.tx_hash])
        self.assertEqual(self.hashes(self.agent), [self.recu_toz.tx_hash, self.recu_sfx.tx_hash])
        self.assertEqual(self.hashes(self.auditeur), [self.recu_toz.tx_hash])
        self.assertEqual(self.hashes(self.coop_toz), [self.recu_toz.tx_hash])  # règlement de son nœud
        self.assertEqual(self.hashes(self.coop_toz2), [])
        self.assertEqual(self.hashes(self.coop_sfx), [self.recu_sfx.tx_hash])

    def test_detail_et_format(self):
        r = self.client_de(self.coop_toz).get(f"{self.URL}{self.recu_toz.id}/")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.data["settlement_id"], self.reglement_toz.id)
        self.assertEqual(r.data["agent_status"], "COMPLETED")
        self.assertIn("proof", r.data["public_inputs_json"])
        self.assertNotIn("private_opening", r.data["public_inputs_json"])
        self.assertEqual(self.client_de(self.coop_toz).get(f"{self.URL}{self.recu_sfx.id}/").status_code, 403)
        self.assertEqual(self.client_de(self.auditeur).get(f"{self.URL}{self.recu_sfx.id}/").status_code, 403)

    def test_filtres(self):
        self.assertEqual(self.hashes(self.admin, "?verified=true"), [self.recu_toz.tx_hash])
        self.assertEqual(self.hashes(self.admin, "?verified=false"), [self.recu_sfx.tx_hash])
        self.assertEqual(self.hashes(self.admin, "?tx_hash=" + self.recu_sfx.tx_hash.lower()),
                         [self.recu_sfx.tx_hash])
        self.assertEqual(self.hashes(self.admin, "?node=SFX-001"), [self.recu_sfx.tx_hash])
        self.assertEqual(self.client_de(self.admin).get(self.URL + "?verified=peut-etre").status_code, 400)

    def test_lecture_seule(self):
        r = self.client_de(self.admin).post(self.URL, {"tx_hash": "0x1"}, format="json")
        self.assertEqual(r.status_code, 403)

    def test_fonction_reutilisable_par_graphql(self):
        self.assertEqual(list(receipts_visible_to(self.coop_sfx)), [self.recu_sfx])


class SettlementsTests(DonneesOnChain):
    URL = "/api/v1/settlements/"

    def noeuds(self, user, query=""):
        r = self.client_de(user).get(self.URL + query)
        self.assertEqual(r.status_code, 200)
        return sorted(x["node_code"] for x in r.data["results"])

    def test_liste_selon_le_role(self):
        self.assertEqual(self.client_de(None).get(self.URL).status_code, 401)
        self.assertEqual(self.noeuds(self.admin), ["SFX-001", "TOZ-001"])
        self.assertEqual(self.noeuds(self.auditeur), ["TOZ-001"])
        self.assertEqual(self.noeuds(self.coop_toz), ["TOZ-001"])
        self.assertEqual(self.noeuds(self.coop_toz2), [])

    def test_detail_avec_credit_carbone_et_recu(self):
        r = self.client_de(self.coop_toz).get(f"{self.URL}{self.reglement_toz.id}/")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.data["net_amount_millimes"], 270)
        self.assertEqual(r.data["tx_hash"], self.recu_toz.tx_hash)
        self.assertEqual(r.data["carbon_credit"]["co2_avoided_kg"], 14.04)
        self.assertEqual(r.data["carbon_credit"]["emission_factor_kg_per_kwh"], 0.468)
        r = self.client_de(self.admin).get(f"{self.URL}{self.reglement_sfx.id}/")
        self.assertIsNone(r.data["carbon_credit"])
        self.assertEqual(self.client_de(self.coop_toz).get(f"{self.URL}{self.reglement_sfx.id}/").status_code, 403)

    def test_filtres(self):
        self.assertEqual(self.noeuds(self.admin, "?status=SETTLED"), ["TOZ-001"])
        self.assertEqual(self.noeuds(self.admin, "?status=PENDING"), ["SFX-001"])
        self.assertEqual(self.noeuds(self.admin, "?node=SFX-001"), ["SFX-001"])
        self.assertEqual(self.client_de(self.admin).get(self.URL + "?status=PAYE").status_code, 400)

    def test_fonction_reutilisable_par_graphql(self):
        self.assertEqual(list(settlements_visible_to(self.coop_toz)), [self.reglement_toz])


class PumpSchedulesTests(DonneesOnChain):
    URL = "/api/v1/pump-schedules/"

    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        cls.creneau_toz1 = PumpSchedule.objects.create(node=cls.n1, agent_execution=cls.run_toz, start=utc(9, 10),
                                                       end=utc(9, 12), planned_kw=15)
        cls.creneau_sfx = PumpSchedule.objects.create(node=cls.n3, agent_execution=cls.run_sfx, start=utc(9, 12),
                                                      end=utc(9, 14), planned_kw=9, status="CANCELLED")

    def noeuds(self, user, query=""):
        r = self.client_de(user).get(self.URL + query)
        self.assertEqual(r.status_code, 200)
        return sorted(x["node_code"] for x in r.data["results"])

    def test_liste_selon_le_role(self):
        self.assertEqual(self.client_de(None).get(self.URL).status_code, 401)
        self.assertEqual(self.noeuds(self.admin), ["SFX-001", "TOZ-001", "TOZ-002"])
        self.assertEqual(self.noeuds(self.auditeur), ["TOZ-001", "TOZ-002"])
        self.assertEqual(self.noeuds(self.coop_toz), ["TOZ-001"])  # l'agriculteur voit le créneau de SA pompe
        self.assertEqual(self.noeuds(self.coop_toz2), ["TOZ-002"])

    def test_detail(self):
        r = self.client_de(self.coop_toz).get(f"{self.URL}{self.creneau_toz1.id}/")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.data["planned_kw"], 15)
        self.assertEqual(r.data["status"], "PROPOSED")
        self.assertEqual(self.client_de(self.coop_toz).get(f"{self.URL}{self.creneau_sfx.id}/").status_code, 403)

    def test_filtres(self):
        self.assertEqual(self.noeuds(self.admin, "?status=CANCELLED"), ["SFX-001"])
        self.assertEqual(self.noeuds(self.admin, f"?agent_execution={self.run_toz.id}"), ["TOZ-001"])
        self.assertEqual(self.noeuds(self.admin, "?node=TOZ-002"), ["TOZ-002"])
        self.assertEqual(self.noeuds(self.admin, "?from=2026-12-09T00:00:00Z&to=2026-12-10T00:00:00Z"),
                         ["SFX-001", "TOZ-001"])
        for mauvais in ("?status=FINI", "?agent_execution=abc", "?from=hier"):
            self.assertEqual(self.client_de(self.admin).get(self.URL + mauvais).status_code, 400, mauvais)

    def test_pas_de_creation_par_l_api(self):
        # Semaine 4 : l'admin peut décider d'un planning (approve/cancel) mais jamais en créer un
        self.assertEqual(self.client_de(self.admin).post(self.URL, {}, format="json").status_code, 405)
        self.assertEqual(self.client_de(self.coop_toz).post(self.URL, {}, format="json").status_code, 403)
