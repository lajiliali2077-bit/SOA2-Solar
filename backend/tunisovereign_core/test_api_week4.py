"""
Tests de la Semaine 4 du Rôle 2 : validation des plannings, darja-intent asynchrone, limite de débit,
gouvernorat obligatoire pour l'auditeur, commande refresh_settlements.

Lancer depuis le dossier backend :
    python manage.py test tunisovereign_core.test_api_week4 -v 2
"""
import os
from datetime import date, timedelta
from io import StringIO
from unittest import mock

from django.core.cache import cache
from django.core.management import call_command
from django.test import TestCase
from django.utils import timezone

from .api_rest import DarjaIntentView
from .models import NetMeteringSettlement, PumpSchedule, Tariff, TelemetryReading
from .test_api_week3 import faux_agent
from .test_permissions import BaseCase


class ValidationPlanningTests(BaseCase):
    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        demain = timezone.now().replace(minute=0, second=0, microsecond=0) + timedelta(days=1)

        def creneau(node, decalage_h=0, statut="PROPOSED"):
            debut = demain + timedelta(hours=decalage_h)
            return PumpSchedule.objects.create(node=node, start=debut, end=debut + timedelta(hours=2),
                                               planned_kw=10, status=statut)

        cls.toz = creneau(cls.n1)
        cls.toz2 = creneau(cls.n2, 2)
        cls.sfx = creneau(cls.n3)
        cls.deja_applique = creneau(cls.n1, 4, "APPLIED")
        hier = timezone.now() - timedelta(days=1)
        cls.passe = PumpSchedule.objects.create(node=cls.n1, start=hier, end=hier + timedelta(hours=2), planned_kw=10)

    def decider(self, user, creneau, action):
        return self.client_de(user).post(f"/api/v1/pump-schedules/{creneau.id}/{action}/")

    def test_auditeur_approuve_dans_son_gouvernorat(self):
        r = self.decider(self.auditeur, self.toz, "approve")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.data["status"], "APPLIED")
        self.toz.refresh_from_db()
        self.assertEqual(self.toz.status, "APPLIED")

    def test_admin_annule_partout(self):
        r = self.decider(self.admin, self.sfx, "cancel")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.data["status"], "CANCELLED")

    def test_roles_et_perimetre(self):
        self.assertEqual(self.client_de(None).post(f"/api/v1/pump-schedules/{self.toz.id}/approve/").status_code, 401)
        self.assertEqual(self.decider(self.coop_toz, self.toz, "approve").status_code, 403)  # le membre consulte
        self.assertEqual(self.decider(self.agent, self.toz, "approve").status_code, 403)  # l'agent ne s'auto-valide pas
        self.assertEqual(self.decider(self.auditeur, self.sfx, "approve").status_code, 403)  # autre gouvernorat
        self.sfx.refresh_from_db()
        self.assertEqual(self.sfx.status, "PROPOSED")

    def test_seule_une_proposition_se_decide(self):
        self.assertEqual(self.decider(self.admin, self.deja_applique, "cancel").status_code, 409)
        self.assertEqual(self.decider(self.auditeur, self.toz2, "cancel").status_code, 200)
        self.assertEqual(self.decider(self.auditeur, self.toz2, "approve").status_code, 409)  # déjà CANCELLED

    def test_creneau_termine_ne_s_applique_plus(self):
        self.assertEqual(self.decider(self.admin, self.passe, "approve").status_code, 409)
        self.assertEqual(self.decider(self.admin, self.passe, "cancel").status_code, 200)  # l'annuler reste possible


class DarjaAsynchroneTests(BaseCase):
    URL = "/api/v1/darja-intent/"

    def setUp(self):
        cache.clear()
        self.jobs = []  # le travail de fond est gardé ici, puis lancé à la main (pas de vrai thread en test)

    def poster_async(self, user, texte, agent=None):
        with mock.patch.object(DarjaIntentView, "run_agent_from_text", agent or faux_agent()), \
                mock.patch.object(DarjaIntentView, "start_background", self.jobs.append):
            return self.client_de(user).post(self.URL + "?async=true", {"text": texte}, format="json")

    def etat(self, user, request_id):
        return self.client_de(user).get(f"{self.URL}{request_id}/")

    def test_202_puis_running_puis_resultat(self):
        r = self.poster_async(self.auditeur, "7arrek el pompe fi Tozeur")
        self.assertEqual(r.status_code, 202)
        self.assertEqual(r.data["status"], "RUNNING")
        request_id = r.data["request_id"]
        self.assertEqual(r.data["status_url"], f"{self.URL}{request_id}/")

        self.assertEqual(self.etat(self.auditeur, request_id).data["status"], "RUNNING")
        self.jobs.pop()()  # l'agent termine
        etat = self.etat(self.auditeur, request_id)
        self.assertEqual(etat.status_code, 200)
        self.assertEqual(etat.data["status"], "COMPLETED")
        self.assertEqual(etat.data["intent"], "SHIFT_PUMPS")
        self.assertIn("execution_id", etat.data)
        self.assertNotIn("user_id", etat.data)

    def test_erreurs_de_l_agent(self):
        def refuse(text, trigger_source="Darja_Voice"):
            raise ValueError("Commande vide")

        def en_panne(text, trigger_source="Darja_Voice"):
            raise RuntimeError("base injoignable")

        for agent, attendu in ((refuse, "REJECTED"), (en_panne, "ERROR")):
            r = self.poster_async(self.admin, "Tozeur", agent)
            self.jobs.pop()()
            self.assertEqual(self.etat(self.admin, r.data["request_id"]).data["status"], attendu)

    def test_seul_l_auteur_ou_l_admin_lit_l_etat(self):
        r = self.poster_async(self.auditeur, "chnowa el wadh3iya fi Tozeur")
        request_id = r.data["request_id"]
        autre_auditeur = type(self.auditeur).objects.create_user(
            "auditeur_toz2", password="x" * 12, role="REGIONAL_AUDITOR", governorate="TOZEUR")
        self.assertEqual(self.etat(autre_auditeur, request_id).status_code, 404)
        self.assertEqual(self.etat(self.admin, request_id).status_code, 200)
        self.assertEqual(self.etat(self.coop_toz, request_id).status_code, 403)
        self.assertEqual(self.etat(self.auditeur, "inconnu").status_code, 404)

    def test_validation_avant_lancement(self):
        r = self.poster_async(self.auditeur, "7arrek el pompe fi Sfax")
        self.assertEqual(r.status_code, 403)
        self.assertEqual(self.jobs, [])  # rien n'a été lancé


class GouvernoratEtDebitTests(BaseCase):
    URL = "/api/v1/darja-intent/"

    def setUp(self):
        cache.clear()

    def poster(self, user, texte, agent=None):
        with mock.patch.object(DarjaIntentView, "run_agent_from_text", agent or faux_agent()):
            return self.client_de(user).post(self.URL, {"text": texte}, format="json")

    def test_auditeur_doit_citer_son_gouvernorat(self):
        agent = faux_agent()
        r = self.poster(self.auditeur, "7arrek el pompe lil 9ayla", agent)
        self.assertEqual(r.status_code, 400)
        self.assertIn("Tozeur", r.data["text"])
        self.assertEqual(agent.appels, [])
        self.assertEqual(self.poster(self.auditeur, "7arrek TOZ-001 lil 9ayla").status_code, 201)  # code de nœud
        self.assertEqual(self.poster(self.admin, "7arrek el pompe lil 9ayla").status_code, 201)  # admin : libre

    def test_limite_de_debit(self):
        with mock.patch.dict(os.environ, {"DARJA_INTENT_RATE": "2/min"}):
            codes = [self.poster(self.admin, "Tozeur").status_code for _ in range(3)]
            self.assertEqual(codes, [201, 201, 429])
            # la limite est par utilisateur : l'agent n'est pas bloqué par l'admin
            self.assertEqual(self.poster(self.agent, "Tozeur").status_code, 201)


class RefreshSettlementsTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        from .models import CooperativeUnit, Feeder, ResourceNodePlot, StakeholderUser

        user = StakeholderUser.objects.create_user("u", password="x" * 12, role="COOP_MEMBER", governorate="TOZEUR")
        feeder = Feeder.objects.create(name="F", governorate="TOZEUR", capacity_kw=100)
        coop = CooperativeUnit.objects.create(name="C", governorate="TOZEUR", daily_quota_limit=500)
        cls.node = ResourceNodePlot.objects.create(node_code="TOZ-001", owner=user, coop=coop, feeder=feeder,
                                                   installed_kwp=10)
        cls.tarif = Tariff.objects.create(name="Jour", time_band="DAY", start_hour=6, end_hour=18,
                                          buy_price_millimes_kwh=200, sell_price_millimes_kwh=130,
                                          valid_from=date(2020, 1, 1))
        # période d'hier 10 h - 11 h UTC (11 h - 12 h locale, tranche DAY)
        cls.debut = (timezone.now() - timedelta(days=1)).replace(hour=10, minute=0, second=0, microsecond=0)
        cls.fin = cls.debut + timedelta(hours=1)

    def reglement(self, debut=None, fin=None, statut="PENDING"):
        return NetMeteringSettlement.objects.create(
            node=self.node, period_start=debut or self.debut, period_end=fin or self.fin, imported_kwh=0,
            exported_kwh=0, import_cost_millimes=0, export_credit_millimes=0, net_amount_millimes=0, status=statut)

    def mesures(self, nombre, kw=4.0):
        for i in range(nombre):
            TelemetryReading.objects.create(node=self.node, timestamp=self.debut + timedelta(minutes=15 * i),
                                            metric_type="GRID_NET_KW", value=kw)

    def lancer(self, *args):
        sortie = StringIO()
        call_command("refresh_settlements", *args, stdout=sortie, stderr=sortie)
        return sortie.getvalue()

    def test_periode_complete_reglee(self):
        r = self.reglement()
        self.mesures(4)  # 4 x 4 kW x 0,25 h = 4 kWh x 200 = 800 millimes
        self.assertIn("1 réglé(s)", self.lancer())
        r.refresh_from_db()
        self.assertEqual((r.status, r.imported_kwh, r.net_amount_millimes), ("SETTLED", 4.0, 800))

    def test_periode_incomplete_reste_en_attente(self):
        r = self.reglement()
        self.mesures(2)
        self.lancer()
        r.refresh_from_db()
        self.assertEqual((r.status, r.net_amount_millimes), ("PENDING", 400))  # montants à jour, pas réglé

    def test_periode_future_et_reglements_finaux_ignores(self):
        demain = self.debut + timedelta(days=2)
        futur = self.reglement(demain, demain + timedelta(hours=1))
        regle = self.reglement(self.debut - timedelta(days=1), self.fin - timedelta(days=1), "SETTLED")
        self.lancer()
        futur.refresh_from_db()
        regle.refresh_from_db()
        self.assertEqual(futur.status, "PENDING")
        self.assertEqual(regle.net_amount_millimes, 0)

    def test_essai_sans_ecriture_et_idempotence(self):
        r = self.reglement()
        self.mesures(4)
        self.assertIn("[essai, rien n'est écrit]", self.lancer("--dry-run"))
        r.refresh_from_db()
        self.assertEqual(r.status, "PENDING")
        self.lancer()
        self.assertIn("0 réglé(s)", self.lancer())  # plus rien à faire
        self.assertEqual(NetMeteringSettlement.objects.count(), 1)  # jamais de création

    def test_sans_tarif_reste_en_attente(self):
        r = self.reglement()
        self.mesures(4)
        Tariff.objects.all().delete()
        self.assertIn("1 en erreur", self.lancer())
        r.refresh_from_db()
        self.assertEqual(r.status, "PENDING")
