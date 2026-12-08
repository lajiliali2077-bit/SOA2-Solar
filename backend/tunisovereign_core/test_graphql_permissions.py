"""
Tests d'intégration avec backend/tunisovereign_core/permissions.py (Rôle 2),
semaine 3 (Rôle 3) : vérifie le bug corrigé par Mohamed (exécutions de l'agent
déclenchées en darija, sans anomalie, et celles liées à un planning de pompes
dont l'anomalie a été effacée) et les plannings de pompes.

Chaque test crée ses propres données dans une base temporaire.

Lancement, depuis le dossier backend :
    python manage.py test tunisovereign_core.test_graphql_permissions
"""
import json
from datetime import datetime, timedelta, timezone

from django.test import TestCase
from rest_framework_simplejwt.tokens import RefreshToken

from tunisovereign_core import models

User = models.StakeholderUser
Role = User.Role

T1 = datetime(2026, 11, 20, 12, 0, tzinfo=timezone.utc)


class GraphQLPermissionsIntegrationTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.auditor = User.objects.create_user(
            "p_auditor", password="x", role=Role.REGIONAL_AUDITOR, governorate="TOZEUR"
        )
        cls.auditor_sfax = User.objects.create_user(
            "p_auditor_sfax", password="x", role=Role.REGIONAL_AUDITOR, governorate="SFAX"
        )
        cls.coop_a = User.objects.create_user(
            "p_coop_a", password="x", role=Role.COOP_MEMBER, governorate="TOZEUR"
        )

        feeder = models.Feeder.objects.create(
            name="P-Feeder-TOZ", governorate="TOZEUR", capacity_kw=100.0
        )
        coop = models.CooperativeUnit.objects.create(
            name="P-Coop-TOZ", governorate="TOZEUR", daily_quota_limit=100.0
        )
        cls.node = models.ResourceNodePlot.objects.create(
            coop=coop, owner=cls.coop_a, feeder=feeder,
            node_code="P-TOZ-1", installed_kwp=10.0,
        )

        # --- Exécution déclenchée par un message darija, sans anomalie liée ---
        cls.darija_run = models.AgentLoopExecution.objects.create(
            thread_id="darija-1",
            trigger_source="Darja_Voice",
            anomaly=None,
            status="COMPLETED",
            parsed_intent_json={"governorate": "TOZEUR", "intent": "pump_schedule_request"},
            darja_transcript="Ya khouya el sonda tele3et barcha",
        )

        # --- Exécution sans anomalie (ex. effacée par --clear), mais liée à un planning de pompes ---
        cls.cleared_run = models.AgentLoopExecution.objects.create(
            thread_id="cleared-1",
            trigger_source="gRPC_Anomaly",
            anomaly=None,
            status="COMPLETED",
        )
        models.PumpSchedule.objects.create(
            node=cls.node,
            agent_execution=cls.cleared_run,
            start=T1,
            end=T1 + timedelta(hours=4),
            planned_kw=5.0,
            status="APPLIED",
        )

    def gql(self, query, user=None):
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

    def run_thread_ids(self, user):
        data = self.gql("{ agentRuns { threadId } }", user)
        return {r["threadId"] for r in data["agentRuns"]}

    # ------------------------------------------------------------------
    # Le bug corrigé : exécutions sans anomalie désormais visibles à l'auditeur
    # ------------------------------------------------------------------
    def test_auditor_sees_darija_run_without_anomaly(self):
        self.assertIn("darija-1", self.run_thread_ids(self.auditor))

    def test_auditor_sees_run_via_pump_schedule_governorate(self):
        self.assertIn("cleared-1", self.run_thread_ids(self.auditor))

    def test_auditor_of_another_governorate_does_not_see_them(self):
        ids = self.run_thread_ids(self.auditor_sfax)
        self.assertNotIn("darija-1", ids)
        self.assertNotIn("cleared-1", ids)

    def test_coop_member_still_sees_no_agent_runs(self):
        self.assertEqual(self.run_thread_ids(self.coop_a), set())

    # ------------------------------------------------------------------
    # Plannings de pompes
    # ------------------------------------------------------------------
    def test_coop_member_sees_own_pump_schedule(self):
        data = self.gql("{ pumpSchedules { nodeCode plannedKw status agentRunId } }", self.coop_a)
        self.assertEqual(len(data["pumpSchedules"]), 1)
        row = data["pumpSchedules"][0]
        self.assertEqual(row["nodeCode"], "P-TOZ-1")
        self.assertEqual(row["status"], "APPLIED")
        self.assertAlmostEqual(row["plannedKw"], 5.0, places=6)

    def test_auditor_of_another_governorate_sees_no_pump_schedule(self):
        data = self.gql("{ pumpSchedules { nodeCode } }", self.auditor_sfax)
        self.assertEqual(data["pumpSchedules"], [])

    def test_anonymous_sees_no_pump_schedule(self):
        self.assertEqual(self.gql("{ pumpSchedules { nodeCode } }")["pumpSchedules"], [])
