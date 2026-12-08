"""
Matrice complète des accès (Rôle 2, Semaine 4) : CHAQUE point d'accès de l'API x CHAQUE rôle.

Lancer depuis le dossier backend :
    python manage.py test tunisovereign_core.test_api_matrix -v 2

Ce qui est vérifié, adresse par adresse :
  - sans jeton : 401 partout (sauf inscription et connexion) ;
  - liste : 200 pour les rôles autorisés, 403 pour les autres ;
  - objet hors du périmètre (nœud de Sfax pour un utilisateur de Tozeur) : 403 ; pour l'admin : 200 ;
  - écriture sur une ressource en lecture seule : refusée (403, ou 405 pour un rôle qui peut décider d'un planning).
Plus le contenu du jeton JWT (rôle, gouvernorat, portefeuille : énoncé § 2.2).
"""
from datetime import datetime, timezone

from django.core.cache import cache
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import AccessToken

from .models import (
    AgentLoopExecution,
    NetMeteringSettlement,
    OnChainZKReceipt,
    PumpSchedule,
    StakeholderUser,
    TelemetryReading,
)
from .test_permissions import MOT_DE_PASSE, BaseCase

TOUS = ("coop", "auditeur", "admin", "agent")
SUPERVISION = ("auditeur", "admin", "agent")


class MatriceDesAcces(BaseCase):
    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        instant = datetime(2026, 12, 8, 10, tzinfo=timezone.utc)
        cls.mesure_sfx = TelemetryReading.objects.create(node=cls.n3, timestamp=instant, metric_type="GRID_NET_KW",
                                                         value=3.0)
        run = AgentLoopExecution.objects.create(thread_id="t", trigger_source="Darja_Voice", status="COMPLETED",
                                                parsed_intent_json={"governorate": "SFAX"})
        cls.recu_sfx = OnChainZKReceipt.objects.create(agent_execution=run, zk_commitment_hash="0x" + "c" * 64,
                                                       tx_hash="0x" + "d" * 64, block_number=1)
        cls.reglement_sfx = NetMeteringSettlement.objects.create(
            node=cls.n3, period_start=instant, period_end=instant.replace(hour=12), imported_kwh=0, exported_kwh=0,
            import_cost_millimes=0, export_credit_millimes=0, net_amount_millimes=0, zk_receipt=cls.recu_sfx)
        cls.planning_sfx = PumpSchedule.objects.create(node=cls.n3, agent_execution=run, start=instant,
                                                       end=instant.replace(hour=12), planned_kw=5)

    def setUp(self):
        cache.clear()
        self.users = {"coop": self.coop_toz, "auditeur": self.auditeur, "admin": self.admin, "agent": self.agent}

    def code(self, qui, methode, url):
        client = self.client_de(self.users.get(qui))
        return getattr(client, methode)(url, {}, format="json").status_code if methode == "post" \
            else client.get(url).status_code

    # (adresse de la liste, rôles qui peuvent la lire, adresse d'un objet de Sfax ou None)
    def ressources(self):
        # période sans mesure : la facture vaut 0 (le contrôle d'accès est ce qui est testé ici)
        bill = f"/api/v1/nodes/{self.n3.id}/bill/?start=2026-12-01T00:00:00Z&end=2026-12-02T00:00:00Z"
        return [
            ("/api/v1/nodes/", TOUS, f"/api/v1/nodes/{self.n3.id}/"),
            ("/api/v1/cooperatives/", TOUS, f"/api/v1/cooperatives/{self.cooperative_sfx.id}/"),
            ("/api/v1/readings/", TOUS, f"/api/v1/readings/{self.mesure_sfx.id}/"),
            ("/api/v1/telemetry/", TOUS, f"/api/v1/telemetry/{self.mesure_sfx.id}/"),
            ("/api/v1/tariffs/", TOUS, None),
            ("/api/v1/anomalies/", TOUS, f"/api/v1/anomalies/{self.anomalie_sfx.id}/"),
            ("/api/v1/zk-receipts/", TOUS, f"/api/v1/zk-receipts/{self.recu_sfx.id}/"),
            ("/api/v1/settlements/", TOUS, f"/api/v1/settlements/{self.reglement_sfx.id}/"),
            ("/api/v1/pump-schedules/", TOUS, f"/api/v1/pump-schedules/{self.planning_sfx.id}/"),
            (None, (), bill),
        ]

    def test_sans_jeton_401_partout(self):
        for liste, _, objet in self.ressources():
            for url in filter(None, (liste, objet)):
                self.assertEqual(self.code(None, "get", url), 401, url)
        for url in ("/api/v1/darja-intent/", f"/api/v1/pump-schedules/{self.planning_sfx.id}/approve/"):
            self.assertEqual(self.code(None, "post", url), 401, url)
        self.assertEqual(self.code(None, "get", "/api/v1/darja-intent/abc/"), 401)

    def test_listes_selon_le_role(self):
        for liste, autorises, _ in self.ressources():
            if liste is None:
                continue
            for qui in TOUS:
                attendu = 200 if qui in autorises else 403
                self.assertEqual(self.code(qui, "get", liste), attendu, f"{qui} {liste}")

    def test_objet_hors_perimetre(self):
        """Un objet de Sfax : 403 pour le membre et l'auditeur de Tozeur, 200 pour l'admin et l'agent."""
        for _, _, objet in self.ressources():
            if objet is None:
                continue
            for qui in TOUS:
                attendu = 200 if qui in ("admin", "agent") else 403
                self.assertEqual(self.code(qui, "get", objet), attendu, f"{qui} {objet}")

    def test_objet_dans_le_perimetre(self):
        noeud_toz = f"/api/v1/nodes/{self.n1.id}/"
        self.assertEqual(self.code("coop", "get", noeud_toz), 200)
        self.assertEqual(self.code("auditeur", "get", noeud_toz), 200)
        self.assertEqual(self.code("coop", "get", f"/api/v1/cooperatives/{self.cooperative_toz.id}/"), 200)

    def test_ecritures_refusees_sur_les_ressources_en_lecture_seule(self):
        lecture_seule = ["/api/v1/nodes/", "/api/v1/cooperatives/", "/api/v1/readings/", "/api/v1/telemetry/",
                         "/api/v1/tariffs/", "/api/v1/zk-receipts/", "/api/v1/settlements/"]
        for url in lecture_seule:
            for qui in TOUS:
                self.assertEqual(self.code(qui, "post", url), 403, f"{qui} POST {url}")
        # pump-schedules : l'auditeur et l'admin peuvent décider (approve/cancel) mais pas créer
        for qui, attendu in (("coop", 403), ("agent", 403), ("auditeur", 405), ("admin", 405)):
            self.assertEqual(self.code(qui, "post", "/api/v1/pump-schedules/"), attendu, qui)
        # anomalies : écriture réservée à l'admin et à l'agent
        for qui, attendu in (("coop", 403), ("auditeur", 403), ("admin", 400), ("agent", 400)):  # 400 : corps vide
            self.assertEqual(self.code(qui, "post", "/api/v1/anomalies/"), attendu, qui)

    def test_darja_intent_selon_le_role(self):
        # corps vide : 400 pour les rôles autorisés (l'agent n'est jamais lancé), 403 pour le membre
        for qui in TOUS:
            attendu = 400 if qui in SUPERVISION else 403
            self.assertEqual(self.code(qui, "post", "/api/v1/darja-intent/"), attendu, qui)
            self.assertEqual(self.code(qui, "get", "/api/v1/darja-intent/"), 403, qui)  # pas de lecture ici


class JetonJwt(BaseCase):
    def contenu_du_jeton(self, username):
        r = APIClient().post("/api/auth/login/", {"username": username, "password": MOT_DE_PASSE}, format="json")
        self.assertEqual(r.status_code, 200)
        return AccessToken(r.data["access"])

    def test_jeton_porte_role_gouvernorat_et_portefeuille(self):
        adresse = "0x" + "aB" * 20
        StakeholderUser.objects.filter(pk=self.coop_toz.pk).update(wallet_address=adresse)
        jeton = self.contenu_du_jeton("coop_toz")
        self.assertEqual((jeton["role"], jeton["governorate"], jeton["wallet_address"]),
                         ("COOP_MEMBER", "TOZEUR", adresse))

    def test_sans_portefeuille_la_valeur_est_null(self):
        self.assertIsNone(self.contenu_du_jeton("auditeur_toz")["wallet_address"])

    def test_inscription_avec_portefeuille(self):
        client = APIClient()
        corps = {"username": "ferme_kebili", "password": "Tres-Solide-2026!", "governorate": "KEBILI",
                 "wallet_address": "0x" + "1" * 40}
        r = client.post("/api/auth/register/", corps, format="json")
        self.assertEqual(r.status_code, 201)
        self.assertEqual(StakeholderUser.objects.get(username="ferme_kebili").wallet_address, "0x" + "1" * 40)
        jeton = AccessToken(client.post("/api/auth/login/", {"username": "ferme_kebili",
                                                             "password": "Tres-Solide-2026!"}, format="json")
                            .data["access"])
        self.assertEqual(jeton["wallet_address"], "0x" + "1" * 40)

    def test_inscription_portefeuille_invalide_ou_vide(self):
        client = APIClient()
        base = {"password": "Tres-Solide-2026!", "governorate": "SFAX"}
        for i, mauvais in enumerate(("0x123", "1" * 42, "0x" + "g" * 40)):
            r = client.post("/api/auth/register/", {**base, "username": f"x{i}", "wallet_address": mauvais},
                            format="json")
            self.assertEqual(r.status_code, 400, mauvais)
        r = client.post("/api/auth/register/", {**base, "username": "sans", "wallet_address": ""}, format="json")
        self.assertEqual(r.status_code, 201)
        self.assertIsNone(StakeholderUser.objects.get(username="sans").wallet_address)
