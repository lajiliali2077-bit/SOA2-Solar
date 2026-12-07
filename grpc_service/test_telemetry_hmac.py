"""Tests de la signature HMAC des paquets (sans base). Depuis la racine :
    python -m unittest grpc_service.test_telemetry_hmac -v
"""
import os
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import telemetry_hmac  # noqa: E402
import tunisovereign_pb2 as pb2  # noqa: E402

KEY = b"cle-de-test"


def packet(**overrides):
    fields = dict(node_code="TOZ-001", governorate="TOZEUR", metric_type="GRID_NET_KW",
                  value=12.345, iso_timestamp="2026-12-01T18:00:00+00:00", is_injected_anomaly=False)
    fields.update(overrides)
    p = pb2.TelemetryPacket(**fields)
    p.signature_hmac = telemetry_hmac.sign_packet(KEY, p)
    return p


class TelemetryHmacTests(unittest.TestCase):
    def test_signed_packet_is_valid(self):
        self.assertTrue(telemetry_hmac.verify_packet(KEY, packet()))

    def test_signature_is_hex_sha256(self):
        self.assertRegex(packet().signature_hmac, r"^[0-9a-f]{64}$")

    def test_signature_survives_protobuf_serialization(self):
        """Le double transporté par protobuf redonne exactement la même signature."""
        p = packet(value=0.1 + 0.2)
        received = pb2.TelemetryPacket.FromString(p.SerializeToString())
        self.assertTrue(telemetry_hmac.verify_packet(KEY, received))

    def test_any_modified_field_is_rejected(self):
        changes = {"node_code": "TOZ-002", "governorate": "SFAX", "metric_type": "VOLTAGE_V",
                   "value": 12.346, "iso_timestamp": "2026-12-01T18:15:00+00:00",
                   "is_injected_anomaly": True}
        for field, new_value in changes.items():
            with self.subTest(field=field):
                p = packet()
                setattr(p, field, new_value)
                self.assertFalse(telemetry_hmac.verify_packet(KEY, p))

    def test_wrong_key_is_rejected(self):
        self.assertFalse(telemetry_hmac.verify_packet(b"autre-cle", packet()))

    def test_unsigned_packet_is_rejected(self):
        p = packet()
        p.signature_hmac = ""
        self.assertFalse(telemetry_hmac.verify_packet(KEY, p))

    def test_key_from_environment(self):
        with mock.patch.dict(os.environ, {"TELEMETRY_HMAC_KEY": "  secret  "}):
            self.assertEqual(telemetry_hmac.get_key(), b"secret")
        with mock.patch.dict(os.environ, {"TELEMETRY_HMAC_KEY": ""}):
            self.assertIsNone(telemetry_hmac.get_key())


if __name__ == "__main__":
    unittest.main()
