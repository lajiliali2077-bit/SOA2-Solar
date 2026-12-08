"""Tests unitaires du flux temps réel SSE (Rôle 3)."""
import json

from django.test import TestCase
from rest_framework_simplejwt.tokens import RefreshToken

from tunisovereign_core import models

User = models.StakeholderUser
Role = User.Role


class SSERealtimeTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.auditor = User.objects.create_user(
            "sse_auditor", password="x", role=Role.REGIONAL_AUDITOR, governorate="TOZEUR"
        )
        cls.coop = User.objects.create_user(
            "sse_coop", password="x", role=Role.COOP_MEMBER, governorate="TOZEUR"
        )
        feeder = models.Feeder.objects.create(
            name="SSE-Feeder-TOZ", governorate="TOZEUR", capacity_kw=100.0
        )
        models.AnomalyAndForecastEvent.objects.create(
            feeder=feeder,
            reading_timestamp="2026-12-01T12:00:00Z",
            anomaly_type="FEEDER_OVERLOAD",
            severity="CRITICAL",
        )

    def test_anonymous_rejected_with_401(self):
        r = self.client.get("/api/v1/stream/events/?once=1")
        self.assertEqual(r.status_code, 401)

    def test_auditor_receives_sse_snapshot_filtered_by_role(self):
        token = RefreshToken.for_user(self.auditor).access_token
        r = self.client.get(
            "/api/v1/stream/events/?once=1",
            HTTP_AUTHORIZATION=f"Bearer {token}",
        )
        self.assertEqual(r.status_code, 200)
        self.assertTrue(r["Content-Type"].startswith("text/event-stream"))
        body = b"".join(r.streaming_content).decode("utf-8")
        self.assertIn("event: snapshot\n", body)
        payload = json.loads(body.split("data: ", 1)[1].split("\n", 1)[0])
        self.assertEqual(payload["anomalies_count"], 1)
        self.assertEqual(payload["latest_anomaly_severity"], "CRITICAL")

    def test_coop_member_does_not_see_feeder_overload_in_sse(self):
        token = RefreshToken.for_user(self.coop).access_token
        r = self.client.get(
            "/api/v1/stream/events/?once=1",
            HTTP_AUTHORIZATION=f"Bearer {token}",
        )
        self.assertEqual(r.status_code, 200)
        body = b"".join(r.streaming_content).decode("utf-8")
        payload = json.loads(body.split("data: ", 1)[1].split("\n", 1)[0])
        self.assertEqual(payload["anomalies_count"], 0)
