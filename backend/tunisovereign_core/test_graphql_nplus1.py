"""
Tests de prévention des requêtes N+1 (Rôle 3).

On compte les requêtes SQL d'une requête GraphQL imbriquée (feeders puis leurs nœuds),
d'abord avec 2 feeders, puis avec 6. Le nombre de requêtes doit rester le même :
sans préchargement, il augmenterait avec le nombre de feeders.

Lancement, depuis le dossier backend :
    python manage.py test tunisovereign_core.test_graphql_nplus1
"""
import json

from django.db import connection
from django.test import TestCase
from django.test.utils import CaptureQueriesContext
from rest_framework_simplejwt.tokens import RefreshToken

from tunisovereign_core import models

User = models.StakeholderUser
Role = User.Role

QUERY = "{ feeders { name nodes { nodeCode } } }"


class GraphQLQueryCountTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.admin = User.objects.create_user(
            "n_admin", password="x", role=Role.NATIONAL_ADMIN, governorate="TOZEUR"
        )
        cls.owner = User.objects.create_user(
            "n_owner", password="x", role=Role.COOP_MEMBER, governorate="TOZEUR"
        )
        cls.coop = models.CooperativeUnit.objects.create(
            name="N-Coop", governorate="TOZEUR", daily_quota_limit=100.0
        )
        cls.make_feeders(0, 2)

    @classmethod
    def make_feeders(cls, start, count):
        """Crée `count` feeders, chacun avec 2 nœuds appartenant à `owner`."""
        for i in range(start, start + count):
            feeder = models.Feeder.objects.create(
                name=f"N-Feeder-{i}", governorate="TOZEUR", capacity_kw=100.0
            )
            for j in range(2):
                models.ResourceNodePlot.objects.create(
                    coop=cls.coop, owner=cls.owner, feeder=feeder,
                    node_code=f"N-{i}-{j}", installed_kwp=10.0,
                )

    def run_query(self, user):
        """Exécute la requête et renvoie (nombre de requêtes SQL, données)."""
        token = RefreshToken.for_user(user).access_token
        with CaptureQueriesContext(connection) as queries:
            response = self.client.post(
                "/graphql/",
                data=json.dumps({"query": QUERY}),
                content_type="application/json",
                HTTP_AUTHORIZATION=f"Bearer {token}",
            )
        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertNotIn("errors", payload)
        return len(queries), payload["data"]["feeders"]

    def check_constant_queries(self, user):
        few_queries, few = self.run_query(user)
        self.assertEqual(len(few), 2)

        self.make_feeders(2, 4)  # 6 feeders au total
        many_queries, many = self.run_query(user)
        self.assertEqual(len(many), 6)
        for feeder in many:
            self.assertEqual(len(feeder["nodes"]), 2)

        # Le nombre de requêtes ne dépend pas du nombre de feeders...
        self.assertEqual(few_queries, many_queries)
        # ...et il reste petit (utilisateur, feeders, nœuds)
        self.assertLessEqual(many_queries, 5)

    def test_admin_query_count_is_constant(self):
        self.check_constant_queries(self.admin)

    def test_coop_member_query_count_is_constant(self):
        self.check_constant_queries(self.owner)
