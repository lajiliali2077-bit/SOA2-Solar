"""
Tests automatiques GraphQL, semaine 3 (Rôle 3) : exécutions de l'agent, reçus on-chain,
règlements net-metering et crédits carbone.

Chaque test crée ses propres données dans une base temporaire : les données de démo
ne sont pas touchées.

Lancement, depuis le dossier backend :
    python manage.py test tunisovereign_core.test_graphql_week3
"""
import json
from datetime import datetime, timedelta, timezone

from django.test import TestCase
from rest_framework_simplejwt.tokens import RefreshToken

from tunisovereign_core import models

User = models.StakeholderUser
Role = User.Role

T1 = datetime(2026, 11, 20, 12, 0, tzinfo=timezone.utc)


class GraphQLWeek3Tests(TestCase):
    @classmethod
    def setUpTestData(cls):
        # --- Utilisateurs ---
        cls.admin = User.objects.create_user(
            "w_admin", password="x", role=Role.NATIONAL_ADMIN, governorate="TOZEUR"
        )
        cls.auditor = User.objects.create_user(
            "w_auditor", password="x", role=Role.REGIONAL_AUDITOR, governorate="TOZEUR"
        )
        cls.coop_a = User.objects.create_user(
            "w_coop_a", password="x", role=Role.COOP_MEMBER, governorate="TOZEUR"
        )
        cls.coop_b = User.objects.create_user(
            "w_coop_b", password="x", role=Role.COOP_MEMBER, governorate="TOZEUR"
        )
        cls.coop_sfax = User.objects.create_user(
            "w_coop_sfax", password="x", role=Role.COOP_MEMBER, governorate="SFAX"
        )

        # --- Réseau ---
        feeder_toz = models.Feeder.objects.create(
            name="W-Feeder-TOZ", governorate="TOZEUR", capacity_kw=100.0
        )
        feeder_sfx = models.Feeder.objects.create(
            name="W-Feeder-SFX", governorate="SFAX", capacity_kw=50.0
        )
        coop_toz = models.CooperativeUnit.objects.create(
            name="W-Coop-TOZ", governorate="TOZEUR", daily_quota_limit=100.0
        )
        coop_sfx = models.CooperativeUnit.objects.create(
            name="W-Coop-SFX", governorate="SFAX", daily_quota_limit=100.0
        )
        node1 = models.ResourceNodePlot.objects.create(
            coop=coop_toz, owner=cls.coop_a, feeder=feeder_toz,
            node_code="W-TOZ-1", installed_kwp=10.0,
        )
        models.ResourceNodePlot.objects.create(
            coop=coop_toz, owner=cls.coop_b, feeder=feeder_toz,
            node_code="W-TOZ-2", installed_kwp=10.0,
        )
        node3 = models.ResourceNodePlot.objects.create(
            coop=coop_sfx, owner=cls.coop_sfax, feeder=feeder_sfx,
            node_code="W-SFX-1", installed_kwp=10.0,
        )

        # --- Une anomalie de surcharge sur le feeder de Tozeur ---
        anomaly = models.AnomalyAndForecastEvent.objects.create(
            feeder=feeder_toz,
            reading_timestamp=T1,
            anomaly_type="FEEDER_OVERLOAD",
            severity="CRITICAL",
        )

        # --- Deux exécutions de l'agent : une liée à l'anomalie de Tozeur, une sans anomalie ---
        run1 = models.AgentLoopExecution.objects.create(
            thread_id="t1",
            trigger_source="gRPC_Anomaly",
            anomaly=anomaly,
            status="COMPLETED",
            mcp_tools_invoked=["forecast_peak_load"],
            skills_executed=["PumpPeakShavingOptimizerSkill"],
            final_recommendation="Décaler les pompes vers 10h-15h",
            confidence_score=0.9,
        )
        run2 = models.AgentLoopExecution.objects.create(
            thread_id="t2",
            trigger_source="Scheduled_Audit",
            status="ESCALATED",
            retry_count=3,
        )

        # --- Reçus on-chain ---
        receipt1 = models.OnChainZKReceipt.objects.create(
            agent_execution=run1,
            zk_commitment_hash="0x" + "a" * 64,
            tx_hash="0x" + "b" * 64,
            block_number=10,
        )
        receipt2 = models.OnChainZKReceipt.objects.create(
            agent_execution=run2,
            zk_commitment_hash="0x" + "c" * 64,
            tx_hash="0x" + "d" * 64,
            block_number=11,
        )

        # --- Règlements et crédits carbone : un à Tozeur (node1), un à Sfax (node3) ---
        settlement1 = models.NetMeteringSettlement.objects.create(
            node=node1,
            period_start=T1,
            period_end=T1 + timedelta(days=1),
            imported_kwh=5.0,
            exported_kwh=20.0,
            import_cost_millimes=1000,
            export_credit_millimes=4000,
            net_amount_millimes=-3000,  # = import - export
            status="SETTLED",
            zk_receipt=receipt1,
        )
        settlement2 = models.NetMeteringSettlement.objects.create(
            node=node3,
            period_start=T1,
            period_end=T1 + timedelta(days=1),
            imported_kwh=2.0,
            exported_kwh=10.0,
            import_cost_millimes=400,
            export_credit_millimes=2000,
            net_amount_millimes=-1600,
            status="SETTLED",
            zk_receipt=receipt2,
        )
        models.CarbonCredit.objects.create(
            settlement=settlement1,
            green_kwh=20.0,
            co2_avoided_kg=9.36,
            emission_factor_kg_per_kwh=0.468,
        )
        models.CarbonCredit.objects.create(
            settlement=settlement2,
            green_kwh=10.0,
            co2_avoided_kg=4.68,
            emission_factor_kg_per_kwh=0.468,
        )

    # ------------------------------------------------------------------
    # Outil
    # ------------------------------------------------------------------
    def gql(self, query, user=None):
        """Envoie une requête GraphQL, avec un jeton JWT si un utilisateur est donné."""
        extra = {}
        if user is not None:
            token = RefreshToken.for_user(user).access_token
            extra["HTTP_AUTHORIZATION"] = f"Bearer {token}"
        response = self.client.post(
            "/graphql/",
            data=json.dumps({"query": query}),
            content_type="application/json",
            **extra,
        )
        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertNotIn("errors", payload)
        return payload["data"]

    def counts(self, user=None):
        data = self.gql(
            "{ agentRuns { id } receipts { id } settlements { id } carbonCredits { id } }",
            user,
        )
        return (
            len(data["agentRuns"]),
            len(data["receipts"]),
            len(data["settlements"]),
            len(data["carbonCredits"]),
        )

    # ------------------------------------------------------------------
    # Visibilité par rôle : (exécutions de l'agent, reçus, règlements, crédits carbone)
    # ------------------------------------------------------------------
    def test_anonymous_sees_nothing(self):
        self.assertEqual(self.counts(), (0, 0, 0, 0))

    def test_admin_sees_everything(self):
        self.assertEqual(self.counts(self.admin), (2, 2, 2, 2))

    def test_auditor_sees_only_own_governorate(self):
        # Seule l'exécution liée à l'anomalie de Tozeur, et le règlement de Tozeur
        self.assertEqual(self.counts(self.auditor), (1, 1, 1, 1))

    def test_coop_member_sees_own_settlements_but_no_agent_runs(self):
        # coop_a possède le nœud réglé : elle voit son règlement, son crédit et son reçu,
        # mais pas la trace de l'agent
        self.assertEqual(self.counts(self.coop_a), (0, 1, 1, 1))

    def test_coop_member_without_settlement_sees_nothing(self):
        self.assertEqual(self.counts(self.coop_b), (0, 0, 0, 0))

    def test_coop_member_of_another_governorate_sees_only_own_data(self):
        self.assertEqual(self.counts(self.coop_sfax), (0, 1, 1, 1))
        data = self.gql("{ settlements { nodeCode } }", self.coop_sfax)
        self.assertEqual([s["nodeCode"] for s in data["settlements"]], ["W-SFX-1"])

    # ------------------------------------------------------------------
    # Contenu des champs
    # ------------------------------------------------------------------
    def test_settlement_nested_fields(self):
        data = self.gql(
            "{ settlements { nodeCode netAmountMillimes status "
            "carbonCredit { co2AvoidedKg emissionFactorKgPerKwh } "
            "receipt { txHash blockNumber isVerifiedOnChain } } }",
            self.admin,
        )
        by_node = {s["nodeCode"]: s for s in data["settlements"]}
        s = by_node["W-TOZ-1"]
        self.assertEqual(s["netAmountMillimes"], -3000)
        self.assertEqual(s["status"], "SETTLED")
        self.assertAlmostEqual(s["carbonCredit"]["co2AvoidedKg"], 9.36, places=6)
        self.assertAlmostEqual(s["carbonCredit"]["emissionFactorKgPerKwh"], 0.468, places=6)
        self.assertEqual(s["receipt"]["txHash"], "0x" + "b" * 64)
        self.assertEqual(s["receipt"]["blockNumber"], 10)
        # Par défaut, un reçu n'est pas vérifié tant que le contrat ne l'a pas confirmé
        self.assertFalse(s["receipt"]["isVerifiedOnChain"])

    def test_agent_run_json_fields_and_status_filter(self):
        data = self.gql(
            "{ agentRuns { threadId status mcpToolsInvoked skillsExecuted } }", self.admin
        )
        by_thread = {r["threadId"]: r for r in data["agentRuns"]}
        self.assertEqual(by_thread["t1"]["mcpToolsInvoked"], ["forecast_peak_load"])
        self.assertEqual(by_thread["t1"]["skillsExecuted"], ["PumpPeakShavingOptimizerSkill"])

        escalated = self.gql('{ agentRuns(status: "ESCALATED") { threadId } }', self.admin)
        self.assertEqual([r["threadId"] for r in escalated["agentRuns"]], ["t2"])

    def test_carbon_summary_by_cooperative_and_month(self):
        data = self.gql(
            "{ carbonCreditSummary { cooperative month greenKwh co2AvoidedKg } }", self.auditor
        )
        rows = data["carbonCreditSummary"]
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["cooperative"], "W-Coop-TOZ")
        self.assertEqual(rows[0]["month"], "2026-11-01")
        self.assertAlmostEqual(rows[0]["greenKwh"], 20.0, places=6)
        self.assertAlmostEqual(rows[0]["co2AvoidedKg"], 9.36, places=6)

        admin_rows = self.gql(
            "{ carbonCreditSummary { cooperative } }", self.admin
        )["carbonCreditSummary"]
        self.assertEqual({r["cooperative"] for r in admin_rows}, {"W-Coop-TOZ", "W-Coop-SFX"})
