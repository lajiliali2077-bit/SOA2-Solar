"""
Tests du Rôle 5 : circuit Groth16 -> prove_green_origin -> settle_on_chain -> verify_settlement_tx.

Depuis la racine du dépôt :
    python -m unittest contracts.test_zk_pipeline -v
Prérequis : snarkjs installé (.\\contracts\\zk\\zk.ps1 npm ci) et Node ou Docker disponible.
Les tests « chaîne » sont sautés si Anvil ne répond pas (docker compose up -d anvil-blockchain).
Chaque preuve passe par un conteneur Node sous Windows : compter environ une minute au total.
"""
import os
import random
import unittest
from datetime import datetime, timedelta, timezone
from unittest import mock

from web3 import Web3

from agent.skills.zk_origin_prover import BoundViolationError, prove_green_origin, verify_opening
from contracts import ledger_codec as codec
from contracts.carbon_credits import EmissionFactorError, compute_carbon_credit
from contracts.verify_tx import verify_settlement_tx
from contracts.web3_zk_client import LedgerError, PeriodAlreadySettledError, connect, resolve_ledger, settle_on_chain
from contracts.zk_runner import ZKProofError, groth16_prove

FACTOR = {"GRID_EMISSION_FACTOR_KG_CO2_PER_KWH": "0.468"}
START, END = "2026-11-01T00:00:00Z", "2026-11-02T00:00:00Z"
START_TS, END_TS = 1793491200, 1793577600


def _random_period():
    """Période unique par test : Anvil garde son état entre deux lancements de la suite."""
    start = datetime(2027, 1, 1, tzinfo=timezone.utc) + timedelta(days=random.randrange(1, 10**6))
    return start.isoformat(), (start + timedelta(days=1)).isoformat()


def _anvil_up() -> bool:
    try:
        connect()
        return True
    except ConnectionError:
        return False


# ---------------------------------------------------------------------------
# Facteur d'émission (aucune preuve générée)
# ---------------------------------------------------------------------------
class CarbonFactorTests(unittest.TestCase):
    def test_refuses_without_factor(self):
        with mock.patch.dict(os.environ, {"GRID_EMISSION_FACTOR_KG_CO2_PER_KWH": ""}):
            with self.assertRaises(EmissionFactorError):
                compute_carbon_credit(40.0)
            with self.assertRaises(EmissionFactorError):
                prove_green_origin("TOZ-001", START, END, 40.0, 120.0)

    def test_refuses_invalid_factor(self):
        for bad in ("abc", "0", "-0.4", "nan", "468"):  # "468" : des grammes saisis à la place de kg
            with self.subTest(bad=bad), mock.patch.dict(os.environ, {"GRID_EMISSION_FACTOR_KG_CO2_PER_KWH": bad}):
                with self.assertRaises(EmissionFactorError):
                    compute_carbon_credit(40.0)

    @mock.patch.dict(os.environ, FACTOR)
    def test_co2_value(self):
        self.assertEqual(
            compute_carbon_credit(40.0),
            {"green_kwh": 40.0, "co2_avoided_kg": 18.72, "emission_factor_kg_per_kwh": 0.468},
        )


# ---------------------------------------------------------------------------
# Circuit seul (sans le contrôle Python de prove_green_origin)
# ---------------------------------------------------------------------------
class CircuitTests(unittest.TestCase):
    NODE = codec.node_hash_field("TOZ-001")

    def test_valid_witness(self):
        out = groth16_prove(40_000, 42, self.NODE, START_TS, END_TS, 120_000, 468_000)
        self.assertEqual(out["signals"]["co2_grams"], 18_720)
        self.assertLess(out["signals"]["commitment"], codec.FIELD_R)

    def test_circuit_rejects_green_above_quota(self):
        # Même en contournant Python, aucune preuve n'existe pour green > quota.
        with self.assertRaises(ZKProofError):
            groth16_prove(120_001, 42, self.NODE, START_TS, END_TS, 120_000, 468_000)

    def test_circuit_rejects_out_of_range(self):
        # Sans les Num2Bits(40), un green_wh « négatif » (p - 1) passerait la comparaison modulo p.
        with self.assertRaises(ZKProofError):
            groth16_prove(codec.FIELD_R - 1, 42, self.NODE, START_TS, END_TS, 120_000, 468_000)

    def test_rounding_down_of_co2(self):
        # 1 Wh x 468 000 mg/kWh = 0,468 g -> 0 g ; 3 Wh -> 1,404 g -> 1 g
        self.assertEqual(groth16_prove(3, 1, self.NODE, START_TS, END_TS, 10, 468_000)["signals"]["co2_grams"], 1)


# ---------------------------------------------------------------------------
# prove_green_origin
# ---------------------------------------------------------------------------
@mock.patch.dict(os.environ, FACTOR)
class ProverTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with mock.patch.dict(os.environ, FACTOR):
            cls.proof = prove_green_origin("TOZ-001", START, END, 40.0, 120.0)

    def test_green_kwh_absent_from_public_inputs(self):
        public = self.proof["public_inputs"]
        for secret in ("green_kwh", "green_wh", "salt"):
            self.assertNotIn(secret, public)
        self.assertNotIn(self.proof["private_opening"]["salt"], str(public))
        self.assertEqual(len(self.proof["commitment_hash"]), 66)
        self.assertIs(public["is_zero_knowledge"], True)
        self.assertIs(public["green_kwh_derivable_from_co2"], True)
        self.assertEqual(public["co2_avoided_g"], 18_720)
        self.assertEqual(self.proof["carbon_credit"]["co2_avoided_kg"], 18.72)

    def test_commitment_deterministic_and_binding(self):
        again = prove_green_origin("TOZ-001", START, END, 40.0, 120.0)
        self.assertEqual(again["commitment_hash"], self.proof["commitment_hash"])  # idempotent
        self.assertNotEqual(again["public_inputs"]["proof"], self.proof["public_inputs"]["proof"])  # preuve aléatoire
        other = prove_green_origin("TOZ-001", START, END, 40.001, 120.0)
        self.assertNotEqual(other["commitment_hash"], self.proof["commitment_hash"])  # 1 Wh d'écart

    def test_verify_opening(self):
        c, p, o = self.proof["commitment_hash"], self.proof["public_inputs"], self.proof["private_opening"]
        self.assertTrue(verify_opening(c, p, o["green_wh"], o["salt"]))
        self.assertFalse(verify_opening(c, p, o["green_wh"] + 1, o["salt"]))
        self.assertFalse(verify_opening(c, p, o["green_wh"], int(o["salt"]) + 1))

    def test_bound_violation_refused(self):
        with self.assertRaises(BoundViolationError):
            prove_green_origin("TOZ-001", START, END, 120.001, 120.0)

    def test_invalid_inputs_refused(self):
        for args in (
            ("TOZ-001", "2026-11-01T00:00:00", END, 1.0, 2.0),  # sans fuseau
            ("TOZ-001", END, START, 1.0, 2.0),  # fin avant début
            ("TOZ-001", START, END, -1.0, 2.0),
            ("TOZ-001", START, END, float("nan"), 2.0),
            ("TOZ-001", START, END, 1.0, 2.0**41),  # hors des 40 bits du circuit
            ("", START, END, 1.0, 2.0),
        ):
            with self.subTest(args=args), self.assertRaises(ValueError):
                prove_green_origin(*args)


# ---------------------------------------------------------------------------
# Sur la chaîne (Anvil)
# ---------------------------------------------------------------------------
@unittest.skipUnless(_anvil_up(), "Anvil injoignable")
@mock.patch.dict(os.environ, FACTOR)
class OnChainTests(unittest.TestCase):
    def setUp(self):
        self.w3 = connect()
        self.ledger = resolve_ledger(self.w3)

    def test_full_pipeline(self):
        start, end = _random_period()
        proof = prove_green_origin("TOZ-001", start, end, 40.0, 120.0)
        result = settle_on_chain(proof["commitment_hash"], proof["public_inputs"])

        self.assertTrue(result["is_verified"])
        self.assertFalse(result["already_settled"])
        self.assertEqual(result["network_name"], "Foundry-Anvil-Local")
        self.assertEqual(len(result["tx_hash"]), 66)
        self.assertEqual(
            set(result["onchain_receipt"]),
            {"zk_commitment_hash", "public_inputs_json", "tx_hash", "block_number", "network_name", "is_verified_on_chain"},
        )
        self.assertEqual(result["carbon_token"]["minted_g"], 18_720)

        # Vérification indépendante (dashboard) : relit la chaîne et revérifie la preuve
        report = verify_settlement_tx(result["tx_hash"], expected_commitment=proof["commitment_hash"])
        self.assertTrue(report["is_verified"], report)
        self.assertTrue(report["checks"]["groth16_proof_valid"])
        self.assertEqual(report["carbon_minted_g"], 18_720)
        self.assertFalse(verify_settlement_tx(result["tx_hash"], expected_commitment="0x" + "11" * 32)["is_verified"])

        # Nouvel essai identique (nouvelle preuve, même commitment) : pas de double émission, même reçu
        supply = self.ledger.functions.totalSupply().call()
        retry = prove_green_origin("TOZ-001", start, end, 40.0, 120.0)
        again = settle_on_chain(retry["commitment_hash"], retry["public_inputs"])
        self.assertTrue(again["already_settled"])
        self.assertEqual(again["tx_hash"], result["tx_hash"])
        self.assertEqual(self.ledger.functions.totalSupply().call(), supply)

        # Même période, autre valeur : refusé
        other = prove_green_origin("TOZ-001", start, end, 41.0, 120.0)
        with self.assertRaises(PeriodAlreadySettledError):
            settle_on_chain(other["commitment_hash"], other["public_inputs"])

    def test_tampered_inputs_rejected_without_minting(self):
        start, end = _random_period()
        proof = prove_green_origin("KEB-001", start, end, 10.0, 120.0)
        public = proof["public_inputs"]
        supply = self.ledger.functions.totalSupply().call()
        for field, value in (("co2_avoided_g", public["co2_avoided_g"] * 5), ("quota_wh", public["quota_wh"] + 1)):
            with self.subTest(field=field), self.assertRaisesRegex(LedgerError, "InvalidProof"):
                settle_on_chain(proof["commitment_hash"], dict(public, **{field: value}))
        self.assertEqual(self.ledger.functions.totalSupply().call(), supply)

    def test_verify_unknown_tx(self):
        report = verify_settlement_tx("0x" + "ab" * 32)
        self.assertFalse(report["is_verified"])
        self.assertTrue(report["errors"])

    def test_beneficiary_receives_tokens(self):
        start, end = _random_period()
        wallet = Web3.to_checksum_address("0x" + "c0" * 20)
        proof = prove_green_origin("SFX-001", start, end, 5.0, 10.0)
        before = self.ledger.functions.balanceOf(wallet).call()
        settle_on_chain(proof["commitment_hash"], dict(proof["public_inputs"], beneficiary=wallet))
        self.assertEqual(self.ledger.functions.balanceOf(wallet).call() - before, 2_340)

    # --- Semaine 4 : script de démonstration de la vidéo (contracts/demo_onchain.py) ---------
    def test_demo_full_every_step_checks(self):
        from contracts import demo_onchain

        demo_onchain.QUIET = True
        start = datetime.fromisoformat(_random_period()[0])
        result = demo_onchain.demo_full("TAT-001", 12.0, 50.0, start, 2)
        self.assertTrue(result["ok"], result)
        self.assertTrue(result["tamper_rejected"])          # CO2 doublé avec la même preuve
        self.assertEqual(result["tamper_reason"], "InvalidProof")
        self.assertTrue(result["tamper_minted_nothing"])
        self.assertTrue(result["verification"]["is_verified"])
        self.assertEqual(len(result["verification"]["checks"]), 7)
        self.assertTrue(result["retry_idempotent"])
        self.assertEqual(result["carbon_token"]["minted_g"], 5_616)  # 12 kWh x 0,468 kg/kWh

    def test_demo_receipt_unknown_tx_is_not_ok(self):
        from contracts import demo_onchain

        demo_onchain.QUIET = True
        self.assertFalse(demo_onchain.demo_receipt("0x" + "cd" * 32, None, None)["ok"])


class DemoSummaryTests(unittest.TestCase):
    def test_green_kwh_derivable_from_public_tokens(self):
        from contracts import demo_onchain

        demo_onchain.QUIET = True
        # Démonstration du 8 décembre : 14 040 g de TSCO2 publics -> 30 kWh verts retrouvés (limite 1)
        self.assertAlmostEqual(demo_onchain.zk_summary(14_040, 0.468)["green_kwh_derivable_kwh"], 30.0)


if __name__ == "__main__":
    unittest.main()
