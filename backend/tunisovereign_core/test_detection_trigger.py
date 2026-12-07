"""
Tests du Rôle 1 : commande detect_anomalies (règle feeder + IsolationForest) et
déclenchement automatique de l'agent (agent_trigger.py), y compris l'alerte n8n.

L'agent réel (Rôle 4) n'est jamais appelé : un faux run_agent respecte le contrat
(crée l'AgentLoopExecution liée à l'anomalie et renvoie son id). Aucun appel réseau :
urlopen est remplacé par un mock.
"""
import json
import math
import os
from datetime import datetime, timedelta, timezone as dt_tz
from io import StringIO
from unittest import mock

from django.core.management import call_command
from django.test import TestCase

from tunisovereign_core import agent_trigger
from tunisovereign_core.models import (
    AgentLoopExecution,
    AnomalyAndForecastEvent,
    CooperativeUnit,
    Feeder,
    ResourceNodePlot,
    StakeholderUser,
    TelemetryReading,
)

Event = AnomalyAndForecastEvent
Metric = TelemetryReading.MetricType
T0 = datetime(2026, 12, 1, 18, 0, tzinfo=dt_tz.utc)  # 19h heure de Tunis
WEBHOOK = "http://n8n.test/webhook/solarsouk-critical-alert"


def run_detection(*args):
    out = StringIO()
    with mock.patch.dict(os.environ, {"N8N_WEBHOOK_URL": ""}):
        call_command("detect_anomalies", *args, stdout=out)
    return out.getvalue()


class BaseData(TestCase):
    @classmethod
    def setUpTestData(cls):
        owner = StakeholderUser.objects.create_user(username="owner_t", password="x")
        coop = CooperativeUnit.objects.create(name="Coop T", governorate="TOZEUR", daily_quota_limit=400)
        cls.feeder = Feeder.objects.create(name="Feeder-T", governorate="TOZEUR", capacity_kw=10)
        cls.n1 = ResourceNodePlot.objects.create(
            coop=coop, owner=owner, feeder=cls.feeder, node_code="TST-001",
            installed_kwp=10, has_pump=True, pump_rated_kw=5,
        )
        cls.n2 = ResourceNodePlot.objects.create(
            coop=coop, owner=owner, feeder=cls.feeder, node_code="TST-002", installed_kwp=10,
        )

    def net(self, node, ts, kw):
        TelemetryReading.objects.create(node=node, timestamp=ts, metric_type=Metric.GRID_NET_KW, value=kw)


# =========================================================================== règle feeder
class FeederOverloadRuleTests(BaseData):
    def setUp(self):
        # charge du feeder = somme des GRID_NET_KW : 50 %, 95 % (surcharge), exactement 92 % (pas > 92 %)
        for i, (a, b) in enumerate([(2.5, 2.5), (5.0, 4.5), (4.6, 4.6)]):
            ts = T0 + timedelta(minutes=15 * i)
            self.net(self.n1, ts, a)
            self.net(self.n2, ts, b)

    def test_only_strictly_above_92_percent_is_an_overload(self):
        run_detection("--skip-ml", "--no-agent")
        events = Event.objects.filter(anomaly_type=Event.AnomalyType.FEEDER_OVERLOAD)
        self.assertEqual(events.count(), 1)
        event = events.get()
        self.assertEqual(event.reading_timestamp, T0 + timedelta(minutes=15))
        self.assertEqual(event.severity, Event.Severity.CRITICAL)
        self.assertEqual(event.feeder, self.feeder)
        self.assertIsNone(event.node)  # anomalie de niveau feeder
        self.assertIsNone(event.isolation_forest_score)  # règle déterministe : pas de score ML
        self.assertEqual(event.model_version, "rule-overload-v1")

    def test_detection_is_idempotent(self):
        run_detection("--skip-ml", "--no-agent")
        run_detection("--skip-ml", "--no-agent")
        self.assertEqual(Event.objects.count(), 1)

    def test_clear_removes_previous_events(self):
        Event.objects.create(feeder=self.feeder, anomaly_type=Event.AnomalyType.FEEDER_OVERLOAD,
                             severity=Event.Severity.LOW, reading_timestamp=T0 - timedelta(days=3))
        run_detection("--clear", "--skip-ml", "--no-agent")
        self.assertEqual(Event.objects.count(), 1)
        self.assertFalse(Event.objects.filter(severity=Event.Severity.LOW).exists())

    def test_summary_line_counts_events(self):
        out = run_detection("--skip-ml", "--no-agent")
        self.assertIn("Total : 1 événement(s) en base, dont 1 surcharge(s) feeder.", out)


# =========================================================================== IsolationForest
class NodeAnomalyDetectionTests(BaseData):
    """Petit jeu de données régulier (2 nœuds x 120 instants) avec une tension aberrante."""

    OUTLIER_TS = T0 + timedelta(minutes=15 * 60)

    def setUp(self):
        rows = []
        for i in range(120):
            ts = T0 + timedelta(minutes=15 * i)
            for node in (self.n1, self.n2):
                wobble = 0.05 * math.sin(i / 5)
                values = {
                    Metric.GENERATION_KW: 0.0,
                    Metric.BATTERY_SOC: 50 + 5 * wobble,
                    Metric.PUMP_LOAD_KW: 0.0,
                    Metric.VOLTAGE_V: 220 + 2 * wobble,
                    Metric.GRID_NET_KW: 1.0 + wobble,
                }
                if node == self.n1 and ts == self.OUTLIER_TS:
                    values[Metric.VOLTAGE_V] = 300.0  # bien hors de 220 V ± 6 %
                for metric, value in values.items():
                    rows.append(TelemetryReading(node=node, timestamp=ts, metric_type=metric, value=value))
        TelemetryReading.objects.bulk_create(rows)

    def node_events(self):
        return list(
            Event.objects.filter(node__isnull=False)
            .order_by("reading_timestamp", "node_id")
            .values_list("node_id", "reading_timestamp", "anomaly_type", "severity")
        )

    def test_outlier_is_detected_typed_and_scored(self):
        run_detection("--no-agent")
        outlier = Event.objects.get(node=self.n1, reading_timestamp=self.OUTLIER_TS)
        self.assertEqual(outlier.anomaly_type, Event.AnomalyType.VOLTAGE_OUT_OF_RANGE)
        self.assertEqual(outlier.severity, Event.Severity.CRITICAL)  # le plus extrême
        self.assertEqual(outlier.model_version, "isoforest-v1")
        self.assertIsNotNone(outlier.isolation_forest_score)

    def test_node_anomalies_have_valid_type_and_severity(self):
        run_detection("--no-agent")
        events = Event.objects.filter(node__isnull=False)
        self.assertGreater(events.count(), 0)
        for event in events:
            self.assertIsNone(event.feeder)  # le feeder reste réservé aux surcharges
            self.assertIn(event.anomaly_type, Event.AnomalyType.values)
            self.assertIn(event.severity, Event.Severity.values)

    def test_node_detection_is_idempotent(self):
        run_detection("--no-agent")
        first = self.node_events()
        run_detection("--no-agent")
        self.assertEqual(self.node_events(), first)

    def test_ground_truth_label_is_never_used(self):
        """Inverser l'étiquette is_injected_anomaly ne doit rien changer à la détection."""
        run_detection("--no-agent")
        before = self.node_events()
        TelemetryReading.objects.update(is_injected_anomaly=True)
        run_detection("--clear", "--no-agent")
        self.assertEqual(self.node_events(), before)


# =========================================================================== déclenchement de l'agent
def fake_run_agent(calls):
    """Faux run_agent conforme au contrat 2.5 : crée l'exécution liée à l'anomalie, renvoie son id."""
    def run_agent(anomaly_id):
        calls.append(anomaly_id)
        execution = AgentLoopExecution.objects.create(
            thread_id=f"test-{anomaly_id}", trigger_source="gRPC_Anomaly",
            anomaly_id=anomaly_id, status=AgentLoopExecution.Status.COMPLETED,
        )
        return execution.id
    return run_agent


class AgentTriggerTests(BaseData):
    def setUp(self):
        # Indépendant du .env : pas d'alerte n8n (testée à part, avec un mock) ni d'appel réseau.
        env = mock.patch.dict(os.environ, {"N8N_WEBHOOK_URL": ""})
        env.start()
        self.addCleanup(env.stop)
        overload = dict(feeder=self.feeder, anomaly_type=Event.AnomalyType.FEEDER_OVERLOAD,
                        severity=Event.Severity.CRITICAL)
        # Jour 1 : 3 surcharges du même feeder = 1 incident ; jour 2 : 1 incident de plus
        self.day1 = [Event.objects.create(reading_timestamp=T0 + timedelta(minutes=15 * i), **overload)
                     for i in range(3)]
        self.day2 = Event.objects.create(reading_timestamp=T0 + timedelta(days=1), **overload)
        # Jour 1 : anomalie CRITICAL d'un nœud = incident distinct (autre entité)
        self.node_event = Event.objects.create(
            node=self.n1, anomaly_type=Event.AnomalyType.PUMP_MISALIGNED,
            severity=Event.Severity.CRITICAL, reading_timestamp=T0 + timedelta(hours=1),
        )
        # Ni MEDIUM ni CRITICAL sans horodatage ne forment un incident
        Event.objects.create(node=self.n2, anomaly_type=Event.AnomalyType.SOC_INCONSISTENT,
                             severity=Event.Severity.MEDIUM, reading_timestamp=T0)
        Event.objects.create(feeder=self.feeder, anomaly_type=Event.AnomalyType.FEEDER_OVERLOAD,
                             severity=Event.Severity.CRITICAL)

    def trigger(self, **kwargs):
        logs = []
        started = agent_trigger.trigger_agent_on_critical(log=logs.append, **kwargs)
        return started, logs

    def test_one_run_per_incident_on_its_first_anomaly(self):
        calls = []
        started, _ = self.trigger(run_agent=fake_run_agent(calls))
        self.assertEqual(started, 3)
        self.assertCountEqual(calls, [self.day1[0].id, self.day2.id, self.node_event.id])

    def test_most_recent_incidents_first_and_bounded(self):
        calls = []
        started, logs = self.trigger(max_runs=2, run_agent=fake_run_agent(calls))
        self.assertEqual(started, 2)
        self.assertEqual(calls, [self.day2.id, self.node_event.id])
        self.assertIn("1 incident(s) restant(s)", logs[-1])

    def test_handled_incidents_are_never_relaunched(self):
        calls = []
        self.trigger(max_runs=2, run_agent=fake_run_agent(calls))
        self.trigger(run_agent=fake_run_agent(calls))
        self.assertEqual(len(calls), 3)
        started, logs = self.trigger(run_agent=fake_run_agent(calls))
        self.assertEqual(started, 0)
        self.assertEqual(logs, ["Agent : aucun incident CRITICAL en attente."])

    def test_incident_handled_through_any_of_its_anomalies(self):
        AgentLoopExecution.objects.create(thread_id="manual", trigger_source="gRPC_Anomaly",
                                          anomaly=self.day1[2])  # ex. via TriggerUrgentAudit
        calls = []
        self.trigger(run_agent=fake_run_agent(calls))
        self.assertNotIn(self.day1[0].id, calls)
        self.assertEqual(len(calls), 2)

    def test_failing_agent_does_not_stop_the_others(self):
        calls = []
        ok = fake_run_agent(calls)

        def flaky(anomaly_id):
            if anomaly_id == self.node_event.id:
                raise RuntimeError("Groq indisponible")
            return ok(anomaly_id)

        started, logs = self.trigger(run_agent=flaky)
        self.assertEqual(started, 2)
        self.assertTrue(any("l'agent a échoué (Groq indisponible)" in line for line in logs))

    def test_missing_agent_is_reported_without_crash(self):
        with mock.patch.object(agent_trigger, "_import_run_agent", side_effect=ImportError("absent")):
            started, logs = self.trigger()
        self.assertEqual(started, 0)
        self.assertIn("3 incident(s) CRITICAL en attente", logs[0])
        self.assertFalse(AgentLoopExecution.objects.exists())

    def test_command_option_no_agent(self):
        with mock.patch.object(agent_trigger, "_import_run_agent") as importer:
            run_detection("--skip-ml", "--no-agent")
        importer.assert_not_called()


# =========================================================================== alerte n8n
class N8nAlertTests(BaseData):
    def setUp(self):
        self.net(self.n1, T0, 5.0)
        self.net(self.n2, T0, 4.5)  # 95 % de 10 kW
        self.event = Event.objects.create(
            feeder=self.feeder, anomaly_type=Event.AnomalyType.FEEDER_OVERLOAD,
            severity=Event.Severity.CRITICAL, reading_timestamp=T0,
        )

    def test_payload_matches_the_n8n_workflow(self):
        payload = agent_trigger.critical_alert_payload(self.event)
        self.assertEqual(payload, {
            "anomaly_id": self.event.id,
            "anomaly_type": "FEEDER_OVERLOAD",
            "severity": "CRITICAL",
            "node_code": None,
            "feeder_name": "Feeder-T",
            "governorate": "TOZEUR",
            "reading_timestamp": "2026-12-01T18:00:00Z",
            "peak_load_pct": 95.0,
        })

    def test_node_anomaly_uses_the_feeder_of_its_node(self):
        event = Event.objects.create(node=self.n1, anomaly_type=Event.AnomalyType.PUMP_MISALIGNED,
                                     severity=Event.Severity.CRITICAL, reading_timestamp=T0)
        payload = agent_trigger.critical_alert_payload(event)
        self.assertEqual(payload["node_code"], "TST-001")
        self.assertEqual(payload["feeder_name"], "Feeder-T")
        self.assertEqual(payload["peak_load_pct"], 95.0)

    def test_payload_without_timestamp_does_not_crash(self):
        event = Event.objects.create(feeder=self.feeder, anomaly_type=Event.AnomalyType.FEEDER_OVERLOAD,
                                     severity=Event.Severity.CRITICAL)
        payload = agent_trigger.critical_alert_payload(event)
        self.assertIsNone(payload["reading_timestamp"])
        self.assertIsNone(payload["peak_load_pct"])

    @mock.patch.dict(os.environ, {"N8N_WEBHOOK_URL": ""})
    def test_no_call_without_webhook_url(self):
        with mock.patch("urllib.request.urlopen") as urlopen:
            self.assertFalse(agent_trigger.notify_n8n_critical(self.event))
        urlopen.assert_not_called()

    @mock.patch.dict(os.environ, {"N8N_WEBHOOK_URL": WEBHOOK})
    def test_posts_json_to_the_webhook(self):
        with mock.patch("urllib.request.urlopen") as urlopen:
            self.assertTrue(agent_trigger.notify_n8n_critical(self.event))
        request = urlopen.call_args.args[0]
        self.assertEqual(request.full_url, WEBHOOK)
        self.assertEqual(request.get_method(), "POST")
        self.assertEqual(request.get_header("Content-type"), "application/json")
        self.assertEqual(json.loads(request.data)["anomaly_id"], self.event.id)

    @mock.patch.dict(os.environ, {"N8N_WEBHOOK_URL": WEBHOOK})
    def test_unreachable_n8n_never_blocks(self):
        logs = []
        with mock.patch("urllib.request.urlopen", side_effect=OSError("connexion refusée")):
            self.assertFalse(agent_trigger.notify_n8n_critical(self.event, log=logs.append))
        self.assertIn("connexion refusée", logs[0])

    @mock.patch.dict(os.environ, {"N8N_WEBHOOK_URL": WEBHOOK})
    def test_one_alert_per_launched_incident_and_never_twice(self):
        calls = []
        with mock.patch("urllib.request.urlopen") as urlopen:
            agent_trigger.trigger_agent_on_critical(log=lambda _: None, run_agent=fake_run_agent(calls))
            agent_trigger.trigger_agent_on_critical(log=lambda _: None, run_agent=fake_run_agent(calls))
        self.assertEqual(len(calls), 1)
        self.assertEqual(urlopen.call_count, 1)

    @mock.patch.dict(os.environ, {"N8N_WEBHOOK_URL": WEBHOOK})
    def test_no_alert_when_the_agent_fails(self):
        def broken(_anomaly_id):
            raise RuntimeError("panne")

        with mock.patch("urllib.request.urlopen") as urlopen:
            agent_trigger.trigger_agent_on_critical(log=lambda _: None, run_agent=broken)
        urlopen.assert_not_called()
