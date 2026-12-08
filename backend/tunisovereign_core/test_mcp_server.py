"""
Tests automatiques du serveur MCP SolarGridMCP (Rôle 2, Semaine 4).

Lancer depuis le dossier backend :
    python manage.py test tunisovereign_core.test_mcp_server -v 2

Les fonctions des outils et des ressources sont appelées directement (le décorateur MCP renvoie la
fonction d'origine) : elles lisent ainsi la base de test. Le protocole lui-même (stdio) est couvert
par agent/test_mcp_bridge.py (Rôle 4).
"""
import asyncio
import json
import sys
from datetime import date, datetime, timezone
from pathlib import Path

from django.test import TestCase

from .models import (
    AnomalyAndForecastEvent,
    CooperativeUnit,
    Feeder,
    ResourceNodePlot,
    StakeholderUser,
    Tariff,
    TelemetryReading,
)

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from mcp.server.mcpserver.exceptions import ToolError  # noqa: E402

from mcp_server import solargrid_mcp as srv  # noqa: E402

GRID = TelemetryReading.MetricType.GRID_NET_KW


def utc(jour, heure, minute=0):
    return datetime(2026, 12, jour, heure, minute, tzinfo=timezone.utc)


class ServeurMcpTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        user = StakeholderUser.objects.create_user("u", password="x" * 12, role="COOP_MEMBER", governorate="TOZEUR")
        cls.feeder = Feeder.objects.create(name="F-TOZ", governorate="TOZEUR", capacity_kw=40)
        cls.feeder_sfx = Feeder.objects.create(name="F-SFX", governorate="SFAX", capacity_kw=30)
        cls.coop = CooperativeUnit.objects.create(name="Coop Tozeur", governorate="TOZEUR", daily_quota_limit=400)
        cls.n1 = ResourceNodePlot.objects.create(node_code="TOZ-001", owner=user, coop=cls.coop, feeder=cls.feeder,
                                                 installed_kwp=10, has_pump=True, pump_rated_kw=15)
        cls.n2 = ResourceNodePlot.objects.create(node_code="TOZ-002", owner=user, coop=cls.coop, feeder=cls.feeder,
                                                 installed_kwp=8)
        # dernières mesures : 20 + 18 = 38 kW sur 40 kW = 95 % (> 92 %)
        for node, anciennes, derniere in ((cls.n1, 5.0, 20.0), (cls.n2, 4.0, 18.0)):
            TelemetryReading.objects.create(node=node, timestamp=utc(6, 17), metric_type=GRID, value=anciennes)
            TelemetryReading.objects.create(node=node, timestamp=utc(6, 18), metric_type=GRID, value=derniere)
        Tariff.objects.create(name="Pointe", time_band="PEAK", start_hour=18, end_hour=22,
                              buy_price_millimes_kwh=300, sell_price_millimes_kwh=160, valid_from=date(2026, 1, 1))
        cls.critique = AnomalyAndForecastEvent.objects.create(
            feeder=cls.feeder, anomaly_type="FEEDER_OVERLOAD", severity="CRITICAL", reading_timestamp=utc(6, 18))
        AnomalyAndForecastEvent.objects.create(node=cls.n2, anomaly_type="PUMP_MISALIGNED", severity="LOW",
                                               isolation_forest_score=-0.1, reading_timestamp=utc(6, 19))
        AnomalyAndForecastEvent.objects.create(feeder=cls.feeder_sfx, anomaly_type="FEEDER_OVERLOAD",
                                               severity="CRITICAL", reading_timestamp=utc(6, 18))

    # --- inventaire du serveur (exigence de l'énoncé : au moins 2 outils et 2 ressources) ---
    def test_six_outils_et_trois_ressources(self):
        outils = {t.name for t in asyncio.run(srv.mcp.list_tools())}
        self.assertEqual(outils, {"get_feeder_status", "get_cooperative_quota", "forecast_peak_load",
                                  "optimize_pump_schedule", "prove_green_origin", "settle_on_chain"})
        ressources = {str(r.uri) for r in asyncio.run(srv.mcp.list_resources())}
        self.assertEqual(ressources, {"solargrid://network/feeders", "solargrid://tariffs"})
        modeles = {t.uri_template for t in asyncio.run(srv.mcp.list_resource_templates())}
        self.assertEqual(modeles, {"solargrid://anomalies/critical/{governorate}"})

    # --- outils ---
    def test_get_feeder_status_derniere_mesure_et_surcharge(self):
        etat = srv.get_feeder_status(self.feeder.pk)
        self.assertEqual(etat["load_kw"], 38.0)
        self.assertEqual(etat["load_pct"], 95.0)
        self.assertTrue(etat["is_overloaded"])
        self.assertEqual(etat["node_count"], 2)
        self.assertEqual(etat["as_of"], utc(6, 18).isoformat())

    def test_get_feeder_status_sans_mesure(self):
        etat = srv.get_feeder_status(self.feeder_sfx.pk)
        self.assertEqual(etat["load_pct"], 0.0)
        self.assertFalse(etat["is_overloaded"])
        self.assertIsNone(etat["as_of"])

    def test_get_feeder_status_introuvable(self):
        with self.assertRaisesMessage(ToolError, "introuvable"):
            srv.get_feeder_status(99999)

    def test_get_cooperative_quota(self):
        quota = srv.get_cooperative_quota(str(self.coop.pk))
        self.assertEqual(quota["daily_quota_limit_kwh"], 400)
        self.assertEqual(quota["node_codes"], ["TOZ-001", "TOZ-002"])

    def test_get_cooperative_quota_erreurs(self):
        with self.assertRaisesMessage(ToolError, "UUID"):
            srv.get_cooperative_quota("pas-un-uuid")
        with self.assertRaisesMessage(ToolError, "introuvable"):
            srv.get_cooperative_quota("00000000-0000-0000-0000-000000000000")

    def test_erreur_prevue_renvoyee_au_client_avec_son_message(self):
        """Par le protocole : is_error / ToolError avec un message clair (pas « Error executing tool » seul)."""
        try:
            resultat = asyncio.run(srv.mcp.call_tool("get_cooperative_quota", {"coop_id": "pas-un-uuid"}))
        except ToolError as erreur:  # selon la version du SDK, l'erreur est levée ou renvoyée
            self.assertIn("UUID", str(erreur))
        else:
            self.assertTrue(resultat.is_error)
            self.assertIn("UUID", resultat.content[0].text)

    def test_erreurs_du_role5_converties_en_message_clair(self):
        def anvil_arrete(*args):
            raise ConnectionError("Anvil injoignable sur http://localhost:8545")

        with self.assertRaisesMessage(ToolError, "ConnectionError: Anvil injoignable"):
            srv._call_with_clear_error("settle_on_chain", anvil_arrete, "0x1", {})

        def deja_tool_error(*args):
            raise ToolError("green_kwh dépasse quota_kwh")

        with self.assertRaisesMessage(ToolError, "green_kwh dépasse quota_kwh"):  # message inchangé
            srv._call_with_clear_error("prove_green_origin", deja_tool_error)

        self.assertEqual(srv._call_with_clear_error("x", lambda a: {"ok": a}, 1), {"ok": 1})

    # --- ressources ---
    def test_ressource_feeders(self):
        donnees = json.loads(srv.resource_feeders())
        toz = next(f for f in donnees["feeders"] if f["name"] == "F-TOZ")
        self.assertEqual(toz["capacity_kw"], 40)
        self.assertEqual(toz["overload_threshold_pct"], 92.0)
        self.assertEqual([n["node_code"] for n in toz["nodes"]], ["TOZ-001", "TOZ-002"])
        self.assertEqual(toz["nodes"][0]["pump_rated_kw"], 15)

    def test_ressource_tarifs(self):
        donnees = json.loads(srv.resource_tariffs())
        self.assertEqual(donnees["timezone_for_bands"], "UTC+01:00")
        self.assertEqual(donnees["tariffs"][0]["buy_price_millimes_kwh"], 300)
        self.assertIsNone(donnees["tariffs"][0]["valid_to"])

    def test_ressource_anomalies_critiques_par_gouvernorat(self):
        donnees = json.loads(srv.resource_critical_anomalies("tozeur"))
        self.assertEqual(donnees["governorate"], "TOZEUR")
        self.assertEqual([a["anomaly_id"] for a in donnees["anomalies"]], [self.critique.pk])  # ni LOW ni Sfax
        self.assertEqual(donnees["anomalies"][0]["feeder"], "F-TOZ")
        with self.assertRaises(ValueError):
            srv.resource_critical_anomalies("Paris")
