"""Tests de write_settlement (Rôle 4) sans base de données.

Le vrai code utilise l'ORM Django ; ici on remplace les modèles et billing.py par de faux objets en mémoire
qui imitent update_or_create / get_or_create. On vérifie la logique du Rôle 4 : statut PENDING puis SETTLED,
lien avec le reçu, crédit carbone seulement s'il est fourni par la preuve, aucun doublon, erreur non bloquante.

Lancer depuis la racine du dépôt :  python -m unittest agent.test_write_settlement -v
"""
import contextlib
import sys
import types
import unittest
from unittest import mock

from agent.langgraph_agent import write_settlement

START = "2026-12-09T10:00:00+00:00"
END = "2026-12-09T12:00:00+00:00"
CARBON = {"green_kwh": 30.0, "co2_avoided_kg": 14.04, "emission_factor_kg_per_kwh": 0.468}
AMOUNTS = {"imported_kwh": 0.0, "exported_kwh": 0.0, "import_cost_millimes": 0,
           "export_credit_millimes": 0, "net_amount_millimes": 0}


class FakeDB:
    """Faux modèles Django : juste ce que write_settlement utilise."""

    def __init__(self):
        self.settlements = {}  # (node_code, start, end) -> settlement
        self.credits = {}  # settlement.id -> crédit
        db = self

        class DoesNotExist(Exception):
            pass

        class Node:
            def __init__(self, code):
                self.node_code = code

        class NodeManager:
            def get(self, node_code):
                if node_code not in ("TOZ-001", "TOZ-002"):
                    raise DoesNotExist(f"nœud {node_code} inconnu")
                return Node(node_code)

        class Settlement:
            class Status:
                PENDING = "PENDING"
                SETTLED = "SETTLED"

            def __init__(self, **fields):
                self.__dict__.update(fields)
                self.id = len(db.settlements) + 1
                self.zk_receipt = None

            @property
            def zk_receipt_id(self):
                return None if self.zk_receipt is None else self.zk_receipt.id

            def save(self, update_fields=None):
                pass

        class SettlementManager:
            def update_or_create(self, node, period_start, period_end, defaults):
                key = (node.node_code, period_start, period_end)
                if key in db.settlements:
                    db.settlements[key].__dict__.update(defaults)
                    return db.settlements[key], False
                s = Settlement(node=node, period_start=period_start, period_end=period_end, **defaults)
                db.settlements[key] = s
                return s, True

        class Credit:
            def __init__(self, settlement, **fields):
                self.settlement = settlement
                self.__dict__.update(fields)

        class CreditManager:
            def get_or_create(self, settlement, defaults):
                if settlement.id in db.credits:
                    return db.credits[settlement.id], False
                c = Credit(settlement, **defaults)
                db.credits[settlement.id] = c
                return c, True

        ResourceNodePlot = types.SimpleNamespace(objects=NodeManager(), DoesNotExist=DoesNotExist)
        Settlement.objects = SettlementManager()
        self.models = types.SimpleNamespace(ResourceNodePlot=ResourceNodePlot, NetMeteringSettlement=Settlement,
                                            CarbonCredit=types.SimpleNamespace(objects=CreditManager()))
        self.complete = False
        self.billing = types.SimpleNamespace(settlement_amounts=lambda node, s, e: dict(AMOUNTS),
                                             period_is_complete=lambda node, s, e: self.complete)

    @contextlib.contextmanager
    def installed(self):
        package = types.ModuleType("tunisovereign_core")
        package.models, package.billing = self.models, self.billing
        modules = {"tunisovereign_core": package, "tunisovereign_core.models": self.models,
                   "tunisovereign_core.billing": self.billing}
        with mock.patch.dict(sys.modules, modules), \
                mock.patch("django.db.transaction.atomic", contextlib.nullcontext):
            yield self


def state_for(node_code="TOZ-001"):
    return {"proof_target": {"node_code": node_code, "period_start": START, "period_end": END}}


RECU = types.SimpleNamespace(id=7, tx_hash="0xc68b21d8")


class WriteSettlementTests(unittest.TestCase):
    def setUp(self):
        self.db = FakeDB()

    def test_periode_incomplete_pending_relie_au_recu_avec_carbone(self):
        with self.db.installed():
            text = write_settlement(state_for(), {"carbon_credit": CARBON}, RECU)
        (s,) = self.db.settlements.values()
        self.assertEqual(s.status, "PENDING")
        self.assertIs(s.zk_receipt, RECU)
        self.assertEqual(s.net_amount_millimes, 0)
        self.assertEqual(self.db.credits[s.id].co2_avoided_kg, 14.04)
        self.assertIn("Règlement PENDING enregistré pour TOZ-001", text)
        self.assertIn("14.04 kg de CO2", text)

    def test_periode_complete_settled(self):
        self.db.complete = True
        with self.db.installed():
            text = write_settlement(state_for(), {"carbon_credit": CARBON}, RECU)
        (s,) = self.db.settlements.values()
        self.assertEqual(s.status, "SETTLED")
        self.assertIn("Règlement SETTLED", text)

    def test_relance_sans_doublon_et_passage_pending_settled(self):
        autre_recu = types.SimpleNamespace(id=8, tx_hash="0xautre")
        with self.db.installed():
            write_settlement(state_for(), {"carbon_credit": CARBON}, RECU)
            self.db.complete = True  # les mesures de la période sont arrivées
            write_settlement(state_for(), {"carbon_credit": CARBON}, autre_recu)
        self.assertEqual(len(self.db.settlements), 1)
        self.assertEqual(len(self.db.credits), 1)
        (s,) = self.db.settlements.values()
        self.assertEqual(s.status, "SETTLED")
        self.assertIs(s.zk_receipt, RECU)  # le premier reçu reste lié

    def test_sans_carbon_credit_pas_de_credit_invente(self):
        with self.db.installed():
            text = write_settlement(state_for(), {}, RECU)
        self.assertEqual(len(self.db.settlements), 1)
        self.assertEqual(self.db.credits, {})
        self.assertNotIn("crédit carbone", text)

    def test_noeud_inconnu_erreur_non_bloquante(self):
        with self.db.installed():
            text = write_settlement(state_for("XXX-999"), {"carbon_credit": CARBON}, RECU)
        self.assertTrue(text.startswith("Règlement net-metering non écrit"))
        self.assertEqual(self.db.settlements, {})

    def test_ancienne_version_billing_compute_bill(self):
        self.db.billing = types.SimpleNamespace(compute_bill=lambda node, s, e: {
            "total_import_kwh": 5.0, "total_export_kwh": 12.0, "total_import_cost_millimes": 900,
            "total_export_credit_millimes": 1500, "net_amount_millimes": -600})
        with self.db.installed():
            write_settlement(state_for(), {"carbon_credit": CARBON}, RECU)
        (s,) = self.db.settlements.values()
        self.assertEqual((s.imported_kwh, s.exported_kwh, s.net_amount_millimes), (5.0, 12.0, -600))
        self.assertEqual(s.status, "PENDING")  # sans period_is_complete : prudence, PENDING


if __name__ == "__main__":
    unittest.main()
