"""
Tests des adresses de données (Rôle 2, incrément 2) : mesures, tarifs, facture.

Lancer depuis le dossier backend :
    python manage.py test tunisovereign_core.test_api_data -v 2

Codes : 200 = ok | 400 = demande invalide | 401 = pas connecté | 403 = interdit | 422 = calcul impossible
"""
from datetime import date, datetime, timedelta, timezone

from .models import Tariff, TelemetryReading
from .test_permissions import BaseCase

UTC = timezone.utc
GRID = TelemetryReading.MetricType.GRID_NET_KW
GEN = TelemetryReading.MetricType.GENERATION_KW


def utc(jour, heure, minute=0):
    return datetime(2026, 11, jour, heure, minute, tzinfo=UTC)


class DataBase(BaseCase):
    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        debut = date(2026, 1, 1)
        Tariff.objects.create(name="Creuses", time_band="OFFPEAK", start_hour=22, end_hour=6, buy_price_millimes_kwh=150, sell_price_millimes_kwh=100, valid_from=debut)
        Tariff.objects.create(name="Jour", time_band="DAY", start_hour=6, end_hour=18, buy_price_millimes_kwh=200, sell_price_millimes_kwh=130, valid_from=debut)
        Tariff.objects.create(name="Pointe", time_band="PEAK", start_hour=18, end_hour=22, buy_price_millimes_kwh=300, sell_price_millimes_kwh=160, valid_from=debut)
        # TOZ-001 : 4 mesures GRID de 10 kW (09:00-10:00 UTC) + 1 mesure de production
        for i in range(4):
            TelemetryReading.objects.create(node=cls.n1, timestamp=utc(2, 9, 15 * i), metric_type=GRID, value=10)
        TelemetryReading.objects.create(node=cls.n1, timestamp=utc(2, 9), metric_type=GEN, value=33, is_injected_anomaly=True)
        TelemetryReading.objects.create(node=cls.n2, timestamp=utc(2, 9), metric_type=GRID, value=5)
        TelemetryReading.objects.create(node=cls.n3, timestamp=utc(2, 9), metric_type=GRID, value=7)

    def lire(self, user, url, params=None):
        return self.client_de(user).get(url, params or {})


class ReadingsTests(DataBase):
    def codes(self, reponse):
        return sorted({m["node_code"] for m in reponse.data["results"]})

    def test_anonyme_refuse(self):
        self.assertEqual(self.lire(None, "/api/v1/readings/").status_code, 401)

    def test_chacun_ne_voit_que_ses_mesures(self):
        self.assertEqual(self.codes(self.lire(self.coop_toz, "/api/v1/readings/")), ["TOZ-001"])
        self.assertEqual(self.lire(self.coop_toz, "/api/v1/readings/").data["count"], 5)
        self.assertEqual(self.codes(self.lire(self.auditeur, "/api/v1/readings/")), ["TOZ-001", "TOZ-002"])
        self.assertEqual(self.codes(self.lire(self.admin, "/api/v1/readings/")), ["SFX-001", "TOZ-001", "TOZ-002"])

    def test_filtrer_sur_un_noeud_interdit_donne_une_liste_vide(self):
        r = self.lire(self.coop_toz, "/api/v1/readings/", {"node": "SFX-001"})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.data["count"], 0)

    def test_filtre_par_metrique(self):
        r = self.lire(self.coop_toz, "/api/v1/readings/", {"metric_type": "GENERATION_KW"})
        self.assertEqual(r.data["count"], 1)
        self.assertEqual(self.lire(self.coop_toz, "/api/v1/readings/", {"metric_type": "NIMPORTE"}).status_code, 400)

    def test_filtre_par_dates_to_est_exclu(self):
        params = {"node": "TOZ-001", "metric_type": "GRID_NET_KW", "from": "2026-11-02T09:15:00Z", "to": "2026-11-02T09:45:00Z"}
        r = self.lire(self.coop_toz, "/api/v1/readings/", params)
        self.assertEqual(r.data["count"], 2)  # 09:15 et 09:30 (09:45 exclu)
        self.assertEqual(self.lire(self.coop_toz, "/api/v1/readings/", {"from": "pas-une-date"}).status_code, 400)

    def test_pagination(self):
        for i in range(60):
            TelemetryReading.objects.create(node=self.n1, timestamp=utc(3, 0) + timedelta(minutes=i), metric_type=GRID, value=1)
        page1 = self.lire(self.coop_toz, "/api/v1/readings/")
        self.assertEqual((page1.data["count"], len(page1.data["results"])), (65, 50))
        self.assertIsNotNone(page1.data["next"])
        page2 = self.lire(self.coop_toz, "/api/v1/readings/", {"page": 2})
        self.assertEqual(len(page2.data["results"]), 15)
        petit = self.lire(self.coop_toz, "/api/v1/readings/", {"page_size": 10})
        self.assertEqual(len(petit.data["results"]), 10)

    def test_les_plus_recentes_d_abord(self):
        r = self.lire(self.coop_toz, "/api/v1/readings/", {"metric_type": "GRID_NET_KW"})
        horodatages = [m["timestamp"] for m in r.data["results"]]
        self.assertEqual(horodatages, sorted(horodatages, reverse=True))

    def test_l_etiquette_du_simulateur_n_est_pas_exposee(self):
        r = self.lire(self.coop_toz, "/api/v1/readings/")
        self.assertNotIn("is_injected_anomaly", r.data["results"][0])
        self.assertIn("node_code", r.data["results"][0])

    def test_detail_d_une_mesure(self):
        propre = TelemetryReading.objects.filter(node=self.n1).first()
        autre = TelemetryReading.objects.filter(node=self.n2).first()
        self.assertEqual(self.lire(self.coop_toz, f"/api/v1/readings/{propre.id}/").status_code, 200)
        self.assertEqual(self.lire(self.coop_toz, f"/api/v1/readings/{autre.id}/").status_code, 403)

    def test_lecture_seule(self):
        self.assertEqual(self.client_de(self.admin).post("/api/v1/readings/", {}, format="json").status_code, 403)


class TariffsTests(DataBase):
    def test_tous_les_roles_connectes_peuvent_lire(self):
        for user in (self.coop_toz, self.auditeur, self.admin, self.agent):
            r = self.lire(user, "/api/v1/tariffs/")
            self.assertEqual(r.status_code, 200, user.username)
            self.assertEqual(r.data["count"], 3)

    def test_anonyme_refuse_et_lecture_seule(self):
        self.assertEqual(self.lire(None, "/api/v1/tariffs/").status_code, 401)
        self.assertEqual(self.client_de(self.admin).post("/api/v1/tariffs/", {}, format="json").status_code, 403)


class BillEndpointTests(DataBase):
    def url(self, node):
        return f"/api/v1/nodes/{node.id}/bill/"

    PERIODE = {"start": "2026-11-02T09:00:00Z", "end": "2026-11-02T10:00:00Z"}

    def test_proprietaire_obtient_sa_facture(self):
        r = self.lire(self.coop_toz, self.url(self.n1), self.PERIODE)
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.data["net_amount_millimes"], 2000)  # 10 kWh en DAY x 200
        self.assertEqual(r.data["node_code"], "TOZ-001")

    def test_droits(self):
        self.assertEqual(self.lire(None, self.url(self.n1), self.PERIODE).status_code, 401)
        self.assertEqual(self.lire(self.coop_toz, self.url(self.n2), self.PERIODE).status_code, 403)  # nœud d'un collègue
        self.assertEqual(self.lire(self.coop_toz, self.url(self.n3), self.PERIODE).status_code, 403)  # autre gouvernorat
        self.assertEqual(self.lire(self.auditeur, self.url(self.n2), self.PERIODE).status_code, 200)
        self.assertEqual(self.lire(self.auditeur, self.url(self.n3), self.PERIODE).status_code, 403)
        self.assertEqual(self.lire(self.admin, self.url(self.n3), self.PERIODE).status_code, 200)

    def test_parametres_invalides(self):
        u = self.url(self.n1)
        self.assertEqual(self.lire(self.coop_toz, u).status_code, 400)  # rien
        self.assertEqual(self.lire(self.coop_toz, u, {"start": "2026-11-02T09:00:00Z"}).status_code, 400)  # pas de fin
        self.assertEqual(self.lire(self.coop_toz, u, {"start": "n'importe quoi", "end": "2026-11-03T00:00:00Z"}).status_code, 400)
        self.assertEqual(self.lire(self.coop_toz, u, {"start": "2026-11-03T00:00:00Z", "end": "2026-11-02T00:00:00Z"}).status_code, 400)
        self.assertEqual(self.lire(self.coop_toz, u, {"start": "2026-11-02T09:00:00Z", "end": "2026-11-02T09:00:00Z"}).status_code, 400)
        trop_long = {"start": "2025-01-01T00:00:00Z", "end": "2026-11-02T00:00:00Z"}
        self.assertEqual(self.lire(self.coop_toz, u, trop_long).status_code, 400)

    def test_sans_tarif_la_reponse_est_422(self):
        Tariff.objects.all().delete()
        r = self.lire(self.coop_toz, self.url(self.n1), self.PERIODE)
        self.assertEqual(r.status_code, 422)
        self.assertIn("Aucun tarif", r.data["detail"])