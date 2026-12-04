"""
Tests automatiques de l'API GraphQL (Rôle 3).

Chaque test crée ses propres données dans une base temporaire : les données de démo
(33 600 mesures, 42 anomalies) ne sont pas touchées.

Lancement, depuis le dossier backend :
    python manage.py test tunisovereign_core.test_graphql
"""
import json
from datetime import datetime, timezone

from django.test import Client, TestCase
from rest_framework_simplejwt.tokens import RefreshToken

from tunisovereign_core import models

User = models.StakeholderUser
Role = User.Role

T1 = datetime(2026, 11, 20, 18, 0, tzinfo=timezone.utc)
T2 = datetime(2026, 11, 20, 12, 0, tzinfo=timezone.utc)


class GraphQLRoleTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        # --- Utilisateurs ---
        cls.admin = User.objects.create_user(
            "t_admin", password="x", role=Role.NATIONAL_ADMIN, governorate="TOZEUR"
        )
        cls.auditor = User.objects.create_user(
            "t_auditor", password="x", role=Role.REGIONAL_AUDITOR, governorate="TOZEUR"
        )
        cls.coop_a = User.objects.create_user(
            "t_coop_a", password="x", role=Role.COOP_MEMBER, governorate="TOZEUR"
        )
        cls.coop_b = User.objects.create_user(
            "t_coop_b", password="x", role=Role.COOP_MEMBER, governorate="TOZEUR"
        )
        cls.coop_sfax = User.objects.create_user(
            "t_coop_sfax", password="x", role=Role.COOP_MEMBER, governorate="SFAX"
        )

        # --- Réseau : un feeder à Tozeur (100 kW), un à Sfax (50 kW) ---
        cls.feeder_toz = models.Feeder.objects.create(
            name="T-Feeder-TOZ", governorate="TOZEUR", capacity_kw=100.0
        )
        cls.feeder_sfx = models.Feeder.objects.create(
            name="T-Feeder-SFX", governorate="SFAX", capacity_kw=50.0
        )
        coop_toz = models.CooperativeUnit.objects.create(
            name="T-Coop-TOZ", governorate="TOZEUR", daily_quota_limit=100.0
        )
        coop_sfx = models.CooperativeUnit.objects.create(
            name="T-Coop-SFX", governorate="SFAX", daily_quota_limit=100.0
        )
        cls.node1 = models.ResourceNodePlot.objects.create(
            coop=coop_toz, owner=cls.coop_a, feeder=cls.feeder_toz,
            node_code="T-TOZ-1", installed_kwp=10.0,
        )
        cls.node2 = models.ResourceNodePlot.objects.create(
            coop=coop_toz, owner=cls.coop_b, feeder=cls.feeder_toz,
            node_code="T-TOZ-2", installed_kwp=10.0,
        )
        cls.node3 = models.ResourceNodePlot.objects.create(
            coop=coop_sfx, owner=cls.coop_sfax, feeder=cls.feeder_sfx,
            node_code="T-SFX-1", installed_kwp=10.0,
        )

        # --- Mesures : à T1 le feeder de Tozeur charge 60 + 35 = 95 kW (95 %), à T2 20 + 10 = 30 kW ---
        for node, ts, value in [
            (cls.node1, T1, 60.0), (cls.node2, T1, 35.0),
            (cls.node1, T2, 20.0), (cls.node2, T2, 10.0),
            (cls.node3, T1, 10.0),
        ]:
            models.TelemetryReading.objects.create(
                node=node, timestamp=ts, metric_type="GRID_NET_KW", value=value
            )

        # --- Une anomalie de surcharge au niveau du feeder de Tozeur ---
        models.AnomalyAndForecastEvent.objects.create(
            feeder=cls.feeder_toz,
            reading_timestamp=T1,
            anomaly_type="FEEDER_OVERLOAD",
            severity="CRITICAL",
        )

    # ------------------------------------------------------------------
    # Outils
    # ------------------------------------------------------------------
    def gql(self, query, user=None, authorization=None):
        """Envoie une requête GraphQL, avec un jeton JWT si un utilisateur est donné."""
        extra = {}
        if user is not None:
            token = RefreshToken.for_user(user).access_token
            extra["HTTP_AUTHORIZATION"] = f"Bearer {token}"
        elif authorization is not None:
            extra["HTTP_AUTHORIZATION"] = authorization
        response = self.client.post(
            "/graphql/",
            data=json.dumps({"query": query}),
            content_type="application/json",
            **extra,
        )
        self.assertEqual(response.status_code, 200)
        return response.json()

    # ------------------------------------------------------------------
    # Filtrage par rôle : feeders, nœuds, mesures
    # ------------------------------------------------------------------
    def test_anonymous_sees_nothing(self):
        data = self.gql("{ feeders { name } resourceNodePlots { nodeCode } anomalies { id } }")["data"]
        self.assertEqual(data["feeders"], [])
        self.assertEqual(data["resourceNodePlots"], [])
        self.assertEqual(data["anomalies"], [])

    def test_invalid_token_is_treated_as_anonymous(self):
        data = self.gql("{ feeders { name } }", authorization="Bearer abc")["data"]
        self.assertEqual(data["feeders"], [])

    def test_admin_sees_everything(self):
        data = self.gql("{ feeders { name } resourceNodePlots { nodeCode } }", self.admin)["data"]
        self.assertEqual({f["name"] for f in data["feeders"]}, {"T-Feeder-TOZ", "T-Feeder-SFX"})
        self.assertEqual(len(data["resourceNodePlots"]), 3)

    def test_auditor_sees_only_own_governorate(self):
        data = self.gql("{ feeders { name } resourceNodePlots { nodeCode } }", self.auditor)["data"]
        self.assertEqual({f["name"] for f in data["feeders"]}, {"T-Feeder-TOZ"})
        self.assertEqual({n["nodeCode"] for n in data["resourceNodePlots"]}, {"T-TOZ-1", "T-TOZ-2"})

    def test_coop_member_sees_only_own_nodes(self):
        data = self.gql(
            "{ resourceNodePlots { nodeCode } feeders { name nodes { nodeCode } } }", self.coop_a
        )["data"]
        self.assertEqual({n["nodeCode"] for n in data["resourceNodePlots"]}, {"T-TOZ-1"})
        self.assertEqual(len(data["feeders"]), 1)
        # Dans le feeder, seuls les nœuds de ce membre sont visibles
        self.assertEqual({n["nodeCode"] for n in data["feeders"][0]["nodes"]}, {"T-TOZ-1"})

    def test_coop_member_of_another_governorate_sees_only_own_feeder(self):
        data = self.gql("{ feeders { name } }", self.coop_sfax)["data"]
        self.assertEqual({f["name"] for f in data["feeders"]}, {"T-Feeder-SFX"})

    def test_readings_are_filtered_by_role(self):
        # coop_a possède node1, qui a 2 mesures
        data = self.gql("{ telemetryReadings(limit: 100) { id } }", self.coop_a)["data"]
        self.assertEqual(len(data["telemetryReadings"]), 2)
        # l'administrateur voit les 5 mesures
        data = self.gql("{ telemetryReadings(limit: 100) { id } }", self.admin)["data"]
        self.assertEqual(len(data["telemetryReadings"]), 5)

    def test_limit_is_clamped(self):
        # une limite de 0 est ramenée à 1 (la limite maximale est 1000)
        data = self.gql("{ telemetryReadings(limit: 0) { id } }", self.admin)["data"]
        self.assertEqual(len(data["telemetryReadings"]), 1)

    def test_ground_truth_field_is_not_exposed(self):
        payload = self.gql("{ telemetryReadings(limit: 1) { isInjectedAnomaly } }", self.admin)
        self.assertIn("errors", payload)

    # ------------------------------------------------------------------
    # Courbe de charge d'un feeder
    # ------------------------------------------------------------------
    def test_load_graph_for_auditor(self):
        query = (
            "{ feederLoadGraph(feederId: %d) { capacityKw points { percentageCapacity } "
            "anomalies { anomalyType severity } } }" % self.feeder_toz.id
        )
        graph = self.gql(query, self.auditor)["data"]["feederLoadGraph"]
        self.assertEqual(graph["capacityKw"], 100.0)
        self.assertEqual(len(graph["points"]), 2)
        peak = max(p["percentageCapacity"] for p in graph["points"])
        self.assertAlmostEqual(peak, 95.0, places=6)
        self.assertEqual(len(graph["anomalies"]), 1)
        self.assertEqual(graph["anomalies"][0]["anomalyType"], "FEEDER_OVERLOAD")
        self.assertEqual(graph["anomalies"][0]["severity"], "CRITICAL")

    def test_load_graph_hidden_from_coop_member(self):
        query = "{ feederLoadGraph(feederId: %d) { capacityKw } }" % self.feeder_toz.id
        self.assertIsNone(self.gql(query, self.coop_a)["data"]["feederLoadGraph"])

    def test_load_graph_of_another_governorate_is_hidden(self):
        query = "{ feederLoadGraph(feederId: %d) { capacityKw } }" % self.feeder_sfx.id
        self.assertIsNone(self.gql(query, self.auditor)["data"]["feederLoadGraph"])

    def test_load_graph_requires_authentication(self):
        query = "{ feederLoadGraph(feederId: %d) { capacityKw } }" % self.feeder_toz.id
        self.assertIsNone(self.gql(query)["data"]["feederLoadGraph"])

    # ------------------------------------------------------------------
    # Anomalies
    # ------------------------------------------------------------------
    def test_anomalies_visibility_by_role(self):
        query = "{ anomalies { id } }"
        self.assertEqual(len(self.gql(query)["data"]["anomalies"]), 0)
        self.assertEqual(len(self.gql(query, self.coop_a)["data"]["anomalies"]), 0)
        self.assertEqual(len(self.gql(query, self.auditor)["data"]["anomalies"]), 1)
        self.assertEqual(len(self.gql(query, self.admin)["data"]["anomalies"]), 1)

    def test_anomalies_severity_filter(self):
        critical = self.gql('{ anomalies(severity: "CRITICAL") { id } }', self.admin)["data"]
        low = self.gql('{ anomalies(severity: "LOW") { id } }', self.admin)["data"]
        self.assertEqual(len(critical["anomalies"]), 1)
        self.assertEqual(len(low["anomalies"]), 0)

    # ------------------------------------------------------------------
    # CSRF : la route accepte les POST sans cookie CSRF (appels par jeton JWT)
    # ------------------------------------------------------------------
    def test_post_without_csrf_cookie_is_accepted(self):
        strict_client = Client(enforce_csrf_checks=True)
        response = strict_client.post(
            "/graphql/",
            data=json.dumps({"query": "{ feeders { name } }"}),
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 200)