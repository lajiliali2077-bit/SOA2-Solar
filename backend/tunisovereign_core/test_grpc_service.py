"""
Tests du serveur gRPC (Rôle 1) : StreamTelemetry (avec signature HMAC) et TriggerUrgentAudit.

Le servicer est appelé directement (sans réseau) : un vrai serveur gRPC écrirait depuis un autre
thread, hors de la transaction du test. L'agent du Rôle 4 est remplacé par un faux run_agent.
"""
import sys
from datetime import datetime, timezone as dt_tz
from pathlib import Path
from unittest import mock

from django.test import TestCase

GRPC_DIR = Path(__file__).resolve().parents[2] / "grpc_service"
if str(GRPC_DIR) not in sys.path:
    sys.path.insert(0, str(GRPC_DIR))

import server as grpc_server  # noqa: E402
import telemetry_hmac  # noqa: E402
import tunisovereign_pb2 as pb2  # noqa: E402

from tunisovereign_core.models import (  # noqa: E402
    AgentLoopExecution,
    AnomalyAndForecastEvent,
    CooperativeUnit,
    Feeder,
    OnChainZKReceipt,
    ResourceNodePlot,
    StakeholderUser,
    TelemetryReading,
)

KEY = b"cle-de-test"
Event = AnomalyAndForecastEvent


class GrpcTestBase(TestCase):
    @classmethod
    def setUpTestData(cls):
        owner = StakeholderUser.objects.create_user(username="grpc_owner", password="x")
        coop = CooperativeUnit.objects.create(name="Coop G", governorate="TOZEUR", daily_quota_limit=400)
        cls.feeder = Feeder.objects.create(name="Feeder-G", governorate="TOZEUR", capacity_kw=45)
        cls.node = ResourceNodePlot.objects.create(coop=coop, owner=owner, feeder=cls.feeder,
                                                   node_code="TOZ-001", installed_kwp=30)
        cls.other = ResourceNodePlot.objects.create(coop=coop, owner=owner, feeder=cls.feeder,
                                                    node_code="TOZ-003", installed_kwp=15)

    def setUp(self):
        # Le serveur ferme les connexions périmées après chaque appel : inutile (et gênant) en test.
        patcher = mock.patch.object(grpc_server, "close_old_connections")
        patcher.start()
        self.addCleanup(patcher.stop)


def make_packet(key=None, **overrides):
    fields = dict(node_code="TOZ-001", governorate="TOZEUR", metric_type="GRID_NET_KW",
                  value=3.5, iso_timestamp="2026-12-01T18:00:00+00:00")
    fields.update(overrides)
    p = pb2.TelemetryPacket(**fields)
    if key:
        p.signature_hmac = telemetry_hmac.sign_packet(key, p)
    return p


class StreamTelemetryTests(GrpcTestBase):
    def stream(self, packets, hmac_key=None):
        return grpc_server.TelemetryIngestServicer(hmac_key).StreamTelemetry(iter(packets), None)

    def test_signed_packets_are_stored(self):
        ack = self.stream([make_packet(KEY), make_packet(KEY, metric_type="VOLTAGE_V", value=221.0)], KEY)
        self.assertEqual(ack.accepted_count, 2)
        reading = TelemetryReading.objects.get(metric_type="GRID_NET_KW")
        self.assertEqual(reading.node, self.node)
        self.assertEqual(reading.value, 3.5)
        self.assertEqual(reading.timestamp, datetime(2026, 12, 1, 18, 0, tzinfo=dt_tz.utc))
        self.assertEqual(reading.ingestion_protocol, TelemetryReading.Protocol.GRPC)

    def test_unsigned_or_tampered_packets_are_rejected_when_a_key_is_set(self):
        tampered = make_packet(KEY)
        tampered.value = 99.0  # modifié après signature
        ack = self.stream([make_packet(KEY), make_packet(), tampered, make_packet(b"autre-cle")], KEY)
        self.assertEqual(ack.accepted_count, 1)
        self.assertEqual(TelemetryReading.objects.count(), 1)

    def test_without_key_unsigned_packets_are_accepted(self):
        ack = self.stream([make_packet()], None)
        self.assertEqual(ack.accepted_count, 1)

    def test_invalid_node_metric_or_timestamp_are_rejected(self):
        ack = self.stream([
            make_packet(KEY, node_code="XXX-999"),
            make_packet(KEY, metric_type="MOISTURE"),
            make_packet(KEY, iso_timestamp="hier soir"),
            make_packet(KEY),
        ], KEY)
        self.assertEqual(ack.accepted_count, 1)

    def test_naive_and_z_timestamps_are_utc(self):
        self.stream([make_packet(iso_timestamp="2026-12-01T18:00:00Z"),
                     make_packet(iso_timestamp="2026-12-01T18:15:00", metric_type="VOLTAGE_V")])
        stamps = sorted(TelemetryReading.objects.values_list("timestamp", flat=True))
        self.assertEqual(stamps, [datetime(2026, 12, 1, 18, 0, tzinfo=dt_tz.utc),
                                  datetime(2026, 12, 1, 18, 15, tzinfo=dt_tz.utc)])

    def test_ground_truth_label_is_stored_for_evaluation_only(self):
        self.stream([make_packet(KEY, is_injected_anomaly=True)], KEY)
        self.assertTrue(TelemetryReading.objects.get().is_injected_anomaly)


class TriggerUrgentAuditTests(GrpcTestBase):
    def audit(self, node_code):
        return grpc_server.TelemetryIngestServicer().TriggerUrgentAudit(
            pb2.AuditRequest(node_code=node_code, reason="test"), None
        )

    def critical_overload(self, hour=18):
        return Event.objects.create(
            feeder=self.feeder, anomaly_type=Event.AnomalyType.FEEDER_OVERLOAD,
            severity=Event.Severity.CRITICAL,
            reading_timestamp=datetime(2026, 12, 1, hour, 0, tzinfo=dt_tz.utc),
        )

    def fake_agent(self, with_receipt=False):
        calls = []

        def run_agent(anomaly_id):
            calls.append(anomaly_id)
            execution = AgentLoopExecution.objects.create(
                thread_id="audit", trigger_source="gRPC_Anomaly", anomaly_id=anomaly_id,
                status=AgentLoopExecution.Status.COMPLETED,
            )
            if with_receipt:
                OnChainZKReceipt.objects.create(
                    agent_execution=execution, zk_commitment_hash="0x" + "a" * 64,
                    public_inputs_json={}, tx_hash="0x" + "b" * 64, block_number=38,
                    is_verified_on_chain=True,
                )
            return execution.id

        return run_agent, calls

    def test_unknown_node(self):
        self.assertEqual(self.audit("XXX-999").status, "UNKNOWN_NODE")

    def test_node_without_critical_anomaly(self):
        Event.objects.create(node=self.node, anomaly_type=Event.AnomalyType.PUMP_MISALIGNED,
                             severity=Event.Severity.MEDIUM,
                             reading_timestamp=datetime(2026, 12, 1, 18, tzinfo=dt_tz.utc))
        self.assertEqual(self.audit("TOZ-001").status, "NO_CRITICAL_ANOMALY")

    def test_agent_not_connected(self):
        self.critical_overload()
        with mock.patch.object(grpc_server, "launch_agent", return_value=None):
            self.assertEqual(self.audit("TOZ-001").status, "AGENT_NOT_CONNECTED")

    def test_runs_the_agent_on_the_latest_critical_anomaly_of_the_feeder(self):
        self.critical_overload(hour=18)
        latest = self.critical_overload(hour=19)
        run_agent, calls = self.fake_agent(with_receipt=True)
        with mock.patch.object(grpc_server, "launch_agent", side_effect=run_agent):
            reply = self.audit("TOZ-003")  # nœud du même feeder
        self.assertEqual(calls, [latest.id])
        self.assertEqual(reply.status, "COMPLETED")
        self.assertEqual(reply.tx_hash, "0x" + "b" * 64)

    def test_no_receipt_gives_empty_tx_hash(self):
        self.critical_overload()
        run_agent, _ = self.fake_agent(with_receipt=False)
        with mock.patch.object(grpc_server, "launch_agent", side_effect=run_agent):
            reply = self.audit("TOZ-001")
        self.assertEqual((reply.status, reply.tx_hash), ("COMPLETED", ""))

    def test_reused_receipt_tx_hash_is_read_from_parsed_intent(self):
        """Période déjà réglée : le reçu appartient à la 1re exécution (OneToOne) ;
        la 2e exécution porte son tx_hash dans parsed_intent_json."""
        self.critical_overload()
        first_run, _ = self.fake_agent(with_receipt=True)
        with mock.patch.object(grpc_server, "launch_agent", side_effect=first_run):
            first = self.audit("TOZ-001")
        receipt = OnChainZKReceipt.objects.get()

        def second_run(anomaly_id):
            return AgentLoopExecution.objects.create(
                thread_id="audit-2", trigger_source="gRPC_Anomaly", anomaly_id=anomaly_id,
                status=AgentLoopExecution.Status.COMPLETED,
                parsed_intent_json={"tx_hash": receipt.tx_hash,
                                    "receipt_execution_id": receipt.agent_execution_id},
            ).id

        with mock.patch.object(grpc_server, "launch_agent", side_effect=second_run):
            second = self.audit("TOZ-001")
        self.assertEqual(OnChainZKReceipt.objects.count(), 1)
        self.assertEqual(first.tx_hash, "0x" + "b" * 64)
        self.assertEqual((second.status, second.tx_hash), ("COMPLETED", "0x" + "b" * 64))

    def test_agent_crash_does_not_bring_the_server_down(self):
        self.critical_overload()
        with mock.patch.object(grpc_server, "launch_agent", side_effect=RuntimeError("panne")), \
                mock.patch("traceback.print_exc"):
            self.assertEqual(self.audit("TOZ-001").status, "AGENT_ERROR")
