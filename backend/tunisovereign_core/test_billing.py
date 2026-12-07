"""
Tests du calcul de facture (Rôle 2, incrément 2).

Lancer depuis le dossier backend :
    python manage.py test tunisovereign_core.test_billing -v 2

Rappel : l'heure locale tunisienne = UTC + 1. Les mesures sont stockées en UTC.
Exemple : 09:00 UTC = 10:00 locale.
"""
from datetime import date, datetime, timedelta, timezone

from django.test import TestCase

from .billing import BillingError, band_covers_hour, compute_bill
from .models import CooperativeUnit, Feeder, ResourceNodePlot, StakeholderUser, Tariff, TelemetryReading

UTC = timezone.utc
GRID = TelemetryReading.MetricType.GRID_NET_KW


def utc(jour, heure, minute=0):
    """Instant en UTC, le jour `jour` de novembre 2026."""
    return datetime(2026, 11, jour, heure, minute, tzinfo=UTC)


class BillingBase(TestCase):
    @classmethod
    def setUpTestData(cls):
        user = StakeholderUser.objects.create_user("u", password="x" * 12, role="COOP_MEMBER", governorate="TOZEUR")
        feeder = Feeder.objects.create(name="F", governorate="TOZEUR", capacity_kw=100)
        coop = CooperativeUnit.objects.create(name="C", governorate="TOZEUR", daily_quota_limit=500)
        cls.node = ResourceNodePlot.objects.create(node_code="TOZ-001", owner=user, coop=coop, feeder=feeder, installed_kwp=10)
        cls.autre = ResourceNodePlot.objects.create(node_code="TOZ-002", owner=user, coop=coop, feeder=feeder, installed_kwp=10)
        debut = date(2026, 1, 1)
        cls.offpeak = Tariff.objects.create(name="Creuses", time_band="OFFPEAK", start_hour=22, end_hour=6,
                                            buy_price_millimes_kwh=150, sell_price_millimes_kwh=100, valid_from=debut)
        cls.day = Tariff.objects.create(name="Jour", time_band="DAY", start_hour=6, end_hour=18,
                                        buy_price_millimes_kwh=200, sell_price_millimes_kwh=130, valid_from=debut)
        cls.peak = Tariff.objects.create(name="Pointe", time_band="PEAK", start_hour=18, end_hour=22,
                                         buy_price_millimes_kwh=300, sell_price_millimes_kwh=160, valid_from=debut)

    def mesures(self, debut, valeurs, node=None, metric=GRID):
        """Crée des mesures toutes les 15 minutes à partir de `debut`."""
        for i, valeur in enumerate(valeurs):
            TelemetryReading.objects.create(
                node=node or self.node, timestamp=debut + timedelta(minutes=15 * i), metric_type=metric, value=valeur
            )

    def ligne(self, facture, tranche):
        lignes = [l for l in facture["lines"] if l["time_band"] == tranche]
        self.assertEqual(len(lignes), 1, f"une seule ligne attendue pour {tranche}")
        return lignes[0]


class TranchesTests(TestCase):
    def test_tranche_normale(self):
        self.assertTrue(band_covers_hour(6, 18, 6))
        self.assertTrue(band_covers_hour(6, 18, 17))
        self.assertFalse(band_covers_hour(6, 18, 18))
        self.assertFalse(band_covers_hour(6, 18, 5))

    def test_tranche_qui_passe_minuit(self):
        for heure in (22, 23, 0, 1, 5):
            self.assertTrue(band_covers_hour(22, 6, heure), heure)
        for heure in (6, 12, 21):
            self.assertFalse(band_covers_hour(22, 6, heure), heure)

    def test_tranche_jusqu_a_24h(self):
        self.assertTrue(band_covers_hour(18, 24, 23))
        self.assertFalse(band_covers_hour(18, 24, 0))


class BillTests(BillingBase):
    def test_import_en_journee(self):
        # 09:00-10:00 UTC = 10:00-11:00 locale (DAY) ; 4 mesures de 10 kW = 10 kWh x 200
        self.mesures(utc(2, 9), [10, 10, 10, 10])
        f = compute_bill(self.node, utc(2, 9), utc(2, 10))
        ligne = self.ligne(f, "DAY")
        self.assertEqual(ligne["import_kwh"], 10.0)
        self.assertEqual(ligne["import_cost_millimes"], 2000)
        self.assertEqual(f["net_amount_millimes"], 2000)
        self.assertEqual((f["readings_count"], f["expected_readings"]), (4, 4))

    def test_export_donne_un_credit(self):
        # 11:00 UTC = 12:00 locale (DAY) ; 4 x -8 kW = 8 kWh exportés x 130
        self.mesures(utc(2, 11), [-8, -8, -8, -8])
        f = compute_bill(self.node, utc(2, 11), utc(2, 12))
        self.assertEqual(f["total_export_kwh"], 8.0)
        self.assertEqual(f["total_export_credit_millimes"], 1040)
        self.assertEqual(f["net_amount_millimes"], -1040)  # la personne est créditée

    def test_import_et_export_dans_la_meme_tranche(self):
        self.mesures(utc(2, 9), [10, 10, -4, -4])  # 5 kWh importés, 2 kWh exportés
        f = compute_bill(self.node, utc(2, 9), utc(2, 10))
        ligne = self.ligne(f, "DAY")
        self.assertEqual((ligne["import_kwh"], ligne["export_kwh"]), (5.0, 2.0))
        self.assertEqual(f["net_amount_millimes"], 5 * 200 - 2 * 130)

    def test_tranche_de_nuit_qui_passe_minuit(self):
        # 22:45 UTC = 23:45 locale ; 23:00 UTC = 00:00 locale : les deux sont OFFPEAK, une seule ligne
        self.mesures(utc(2, 22, 45), [20, 20])
        f = compute_bill(self.node, utc(2, 22, 45), utc(2, 23, 15))
        self.assertEqual(len(f["lines"]), 1)
        ligne = self.ligne(f, "OFFPEAK")
        self.assertEqual(ligne["import_kwh"], 10.0)
        self.assertEqual(ligne["import_cost_millimes"], 1500)

    def test_limites_des_tranches_en_heure_locale(self):
        # une mesure de 4 kW (= 1 kWh) juste de chaque côté des limites, en heure LOCALE :
        # 05:45 OFFPEAK | 06:00 DAY | 17:45 DAY | 18:00 PEAK | 21:45 PEAK | 22:00 OFFPEAK
        for heure_utc, minute in ((4, 45), (5, 0), (16, 45), (17, 0), (20, 45), (21, 0)):
            self.mesures(utc(2, heure_utc, minute), [4])
        f = compute_bill(self.node, utc(2, 0), utc(3, 0))
        self.assertEqual(self.ligne(f, "OFFPEAK")["import_cost_millimes"], 2 * 150)
        self.assertEqual(self.ligne(f, "DAY")["import_cost_millimes"], 2 * 200)
        self.assertEqual(self.ligne(f, "PEAK")["import_cost_millimes"], 2 * 300)
        self.assertEqual(f["net_amount_millimes"], 300 + 400 + 600)

    def test_21h_utc_est_deja_la_nuit_locale(self):
        # 21:00 UTC = 22:00 locale -> OFFPEAK (150) et surtout pas PEAK (300)
        self.mesures(utc(2, 21), [4])
        f = compute_bill(self.node, utc(2, 21), utc(2, 22))
        self.assertEqual(f["lines"][0]["time_band"], "OFFPEAK")
        self.assertEqual(f["net_amount_millimes"], 150)

    def test_arrondi_demi_vers_le_haut_en_millimes_entiers(self):
        # 0,01 kW x 0,25 h = 0,0025 kWh x 200 = 0,5 millime -> 1
        self.mesures(utc(2, 9), [0.01])
        f = compute_bill(self.node, utc(2, 9), utc(2, 10))
        self.assertEqual(f["net_amount_millimes"], 1)
        self.assertIsInstance(f["net_amount_millimes"], int)
        self.assertIsInstance(f["lines"][0]["import_cost_millimes"], int)

    def test_le_total_est_la_somme_des_lignes(self):
        self.mesures(utc(2, 2), [3.3, 7.1, -2.2, 5.5])  # nuit
        self.mesures(utc(2, 9), [1.1, 2.2, -3.3, 4.4])  # jour
        self.mesures(utc(2, 18), [6.6, 9.9, 0.7, -1.9])  # pointe
        f = compute_bill(self.node, utc(2, 0), utc(3, 0))
        self.assertEqual(f["total_import_cost_millimes"], sum(l["import_cost_millimes"] for l in f["lines"]))
        self.assertEqual(f["total_export_credit_millimes"], sum(l["export_credit_millimes"] for l in f["lines"]))
        self.assertEqual(
            f["net_amount_millimes"], f["total_import_cost_millimes"] - f["total_export_credit_millimes"]
        )

    def test_ignore_autres_mesures_autres_noeuds_et_hors_periode(self):
        self.mesures(utc(2, 9), [10, 10, 10, 10])  # compté
        self.mesures(utc(2, 9), [50, 50, 50, 50], metric=TelemetryReading.MetricType.GENERATION_KW)  # autre métrique
        self.mesures(utc(2, 9), [99, 99, 99, 99], node=self.autre)  # autre nœud
        self.mesures(utc(2, 8, 45), [77])  # avant le début
        self.mesures(utc(2, 10), [88])  # à l'instant de fin : exclu
        f = compute_bill(self.node, utc(2, 9), utc(2, 10))
        self.assertEqual(f["readings_count"], 4)
        self.assertEqual(f["net_amount_millimes"], 2000)

    def test_periode_sans_mesure(self):
        f = compute_bill(self.node, utc(2, 9), utc(2, 10))
        self.assertEqual(f["lines"], [])
        self.assertEqual(f["net_amount_millimes"], 0)
        self.assertEqual(f["readings_count"], 0)

    def test_aucun_tarif_applicable_est_une_erreur(self):
        Tariff.objects.filter(time_band="PEAK").delete()
        self.mesures(utc(2, 18), [10])  # 19:00 locale : pointe
        with self.assertRaises(BillingError):
            compute_bill(self.node, utc(2, 18), utc(2, 19))

    def test_le_tarif_valide_ce_jour_la_est_utilise(self):
        # ancien tarif DAY jusqu'au 9 novembre, nouveau (250) à partir du 10
        Tariff.objects.filter(pk=self.day.pk).update(valid_to=date(2026, 11, 9))
        Tariff.objects.create(name="Jour 2", time_band="DAY", start_hour=6, end_hour=18,
                              buy_price_millimes_kwh=250, sell_price_millimes_kwh=130, valid_from=date(2026, 11, 10))
        self.mesures(utc(9, 9), [4])
        self.mesures(utc(10, 9), [4])
        self.assertEqual(compute_bill(self.node, utc(9, 9), utc(9, 10))["net_amount_millimes"], 200)
        self.assertEqual(compute_bill(self.node, utc(10, 9), utc(10, 10))["net_amount_millimes"], 250)

class SettlementAmountsTests(BillingBase):
    """Semaine 3 : montants prêts pour NetMeteringSettlement (écrit par le Rôle 4)."""

    def test_noms_des_champs_du_modele_et_valeurs(self):
        from .billing import settlement_amounts

        self.mesures(utc(10, 9), [4.0, -2.0])  # 10:00 locale (DAY) : 1 kWh importé, 0,5 kWh exporté
        montants = settlement_amounts(self.node, utc(10, 9), utc(10, 10))
        self.assertEqual(montants, {
            "imported_kwh": 1.0, "exported_kwh": 0.5,
            "import_cost_millimes": 200, "export_credit_millimes": 65, "net_amount_millimes": 135,
        })

    def test_ecriture_reelle_et_recalcul_sans_doublon(self):
        """Le dictionnaire s'écrit tel quel (contrainte net = import - export) ; un recalcul met à jour la ligne."""
        from .billing import settlement_amounts
        from .models import NetMeteringSettlement

        debut, fin = utc(11, 9), utc(11, 11)
        reglement, cree = NetMeteringSettlement.objects.update_or_create(
            node=self.node, period_start=debut, period_end=fin,
            defaults={**settlement_amounts(self.node, debut, fin), "status": "PENDING"},
        )
        self.assertTrue(cree)
        self.assertEqual(reglement.net_amount_millimes, 0)  # période planifiée : pas encore de mesure

        self.mesures(debut, [8.0] * 8)  # les mesures arrivent : 8 kW x 2 h = 16 kWh
        reglement, cree = NetMeteringSettlement.objects.update_or_create(
            node=self.node, period_start=debut, period_end=fin,
            defaults={**settlement_amounts(self.node, debut, fin), "status": "SETTLED"},
        )
        self.assertFalse(cree)
        self.assertEqual(NetMeteringSettlement.objects.count(), 1)
        self.assertEqual(reglement.imported_kwh, 16.0)
        self.assertEqual(reglement.net_amount_millimes, 3200)

    def test_periode_complete(self):
        from .billing import period_is_complete

        debut, fin = utc(12, 9), utc(12, 10)
        self.assertFalse(period_is_complete(self.node, debut, fin))
        self.mesures(debut, [1.0, 1.0, 1.0])
        self.assertFalse(period_is_complete(self.node, debut, fin))
        self.mesures(utc(12, 9, 45), [1.0])
        self.assertTrue(period_is_complete(self.node, debut, fin))
