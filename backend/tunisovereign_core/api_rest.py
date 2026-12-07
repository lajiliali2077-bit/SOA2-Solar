"""
API REST de SolarSouk-STEG (Rôle 2).

Authentification JWT :
  POST /api/auth/register/  -> créer un compte (toujours COOP_MEMBER)
  POST /api/auth/login/     -> obtenir un jeton d'accès (access) et un jeton de rafraîchissement (refresh)
  POST /api/auth/refresh/   -> obtenir un nouveau jeton d'accès à partir du refresh

Données (préfixe /api/v1/), filtrées selon le rôle (voir permissions.py) :
  GET  /api/v1/nodes/         et /api/v1/nodes/<id>/
  GET  /api/v1/nodes/<id>/bill/?start=...&end=...   facture d'un nœud (millimes entiers)
  GET  /api/v1/cooperatives/  et /api/v1/cooperatives/<id>/
  GET  /api/v1/readings/      mesures de compteur ; filtres : node, metric_type, from, to ; pagination
  GET  /api/v1/tariffs/       tarifs (lecture seule, pour tous les rôles)
  GET  /api/v1/anomalies/     et /api/v1/anomalies/<id>/  (le membre voit celles de ses nœuds)
  POST /api/v1/anomalies/     (AGENT_SERVICE et NATIONAL_ADMIN seulement)

Semaine 3 :
  POST /api/v1/darja-intent/  commande en darija -> agent LangGraph (run_agent_from_text, Rôle 4)
  GET  /api/v1/zk-receipts/   et /api/v1/zk-receipts/<id>/   reçus on-chain (preuve ZK + tx_hash)
  GET  /api/v1/settlements/   et /api/v1/settlements/<id>/   règlements net-metering (+ crédit carbone)
  GET  /api/v1/pump-schedules/ et /<id>/                     plannings de pompes proposés par l'agent
Référence complète : docs/api_rest.md
"""
import logging
import sys
from datetime import timedelta
from datetime import timezone as dt_timezone
from pathlib import Path

from django.contrib.auth.password_validation import validate_password
from django.db.models import Q
from django.utils.dateparse import parse_datetime
from rest_framework import generics, mixins, permissions, routers, serializers, status, viewsets
from rest_framework.decorators import action
from rest_framework.pagination import PageNumberPagination
from rest_framework.response import Response
from rest_framework_simplejwt.serializers import TokenObtainPairSerializer
from rest_framework_simplejwt.views import TokenObtainPairView

from .billing import BillingError, compute_bill
from .models import (
    AgentLoopExecution,
    AnomalyAndForecastEvent,
    CarbonCredit,
    CooperativeUnit,
    NetMeteringSettlement,
    OnChainZKReceipt,
    PumpSchedule,
    ResourceNodePlot,
    StakeholderUser,
    Tariff,
    TelemetryReading,
)
from .permissions import (
    ALL_ROLES,
    FULL_ACCESS_ROLES,
    InScopePermission,
    Role,
    RoleBasedPermission,
    anomalies_visible_to,
    cooperatives_visible_to,
    nodes_visible_to,
    pump_schedules_visible_to,
    readings_visible_to,
    receipts_visible_to,
    settlements_visible_to,
)

logger = logging.getLogger(__name__)

MAX_BILL_DAYS = 366  # on refuse les factures sur plus d'un an
MAX_DARJA_CHARS = 2000  # l'agent tronque darja_transcript à 2000 caractères : on refuse plus long
ROOT = Path(__file__).resolve().parents[2]  # racine du dépôt (contient le dossier "agent")


def parse_instant(value, name):
    """Lit une date ISO (ex. 2026-11-14T00:00:00Z). Sans fuseau : on suppose UTC. Sinon erreur 400."""
    try:
        parsed = parse_datetime(value) if value else None
    except ValueError:
        parsed = None
    if parsed is None:
        raise serializers.ValidationError({name: "Date ISO attendue, par exemple 2026-11-14T00:00:00Z"})
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=dt_timezone.utc)
    return parsed


# ---------------------------------------------------------------------------
# 1. Connexion : le jeton contient le rôle et le gouvernorat de la personne
# ---------------------------------------------------------------------------
class SolarTokenObtainPairSerializer(TokenObtainPairSerializer):
    @classmethod
    def get_token(cls, user):
        token = super().get_token(user)
        token["role"] = user.role
        token["governorate"] = user.governorate
        return token


class LoginView(TokenObtainPairView):
    serializer_class = SolarTokenObtainPairSerializer


# ---------------------------------------------------------------------------
# 2. Inscription : ouverte à tous, mais le rôle est TOUJOURS COOP_MEMBER
# ---------------------------------------------------------------------------
class RegisterSerializer(serializers.ModelSerializer):
    password = serializers.CharField(write_only=True, validators=[validate_password])

    class Meta:
        model = StakeholderUser
        fields = ["id", "username", "email", "password", "governorate", "role"]
        read_only_fields = ["id", "role"]  # le client ne peut pas choisir son rôle

    def create(self, validated_data):
        # create_user chiffre le mot de passe (on ne le stocke jamais en clair)
        return StakeholderUser.objects.create_user(
            role=StakeholderUser.Role.COOP_MEMBER, **validated_data
        )


class RegisterView(generics.CreateAPIView):
    queryset = StakeholderUser.objects.all()
    serializer_class = RegisterSerializer
    authentication_classes = []  # route publique : on ignore tout jeton envoyé (même périmé)
    permission_classes = [permissions.AllowAny]


# ---------------------------------------------------------------------------
# 3. Serializers : on choisit explicitement les champs exposés
# ---------------------------------------------------------------------------
class NodeSerializer(serializers.ModelSerializer):
    class Meta:
        model = ResourceNodePlot
        fields = [
            "id", "node_code", "coop", "owner", "feeder", "site_type",
            "installed_kwp", "battery_capacity_kwh", "has_pump",
            "pump_rated_kw", "is_pump_dispatch_active",
        ]


class CooperativeSerializer(serializers.ModelSerializer):
    class Meta:
        model = CooperativeUnit
        fields = ["id", "name", "governorate", "track_domain", "daily_quota_limit", "contract_address"]


class ReadingSerializer(serializers.ModelSerializer):
    node_code = serializers.CharField(source="node.node_code", read_only=True)

    class Meta:
        model = TelemetryReading
        # is_injected_anomaly (étiquette du simulateur) n'est volontairement PAS exposé
        fields = ["id", "node_code", "timestamp", "metric_type", "value", "ingestion_protocol"]


class TariffSerializer(serializers.ModelSerializer):
    class Meta:
        model = Tariff
        fields = [
            "id", "name", "time_band", "start_hour", "end_hour",
            "buy_price_millimes_kwh", "sell_price_millimes_kwh", "valid_from", "valid_to",
        ]


class AnomalySerializer(serializers.ModelSerializer):
    class Meta:
        model = AnomalyAndForecastEvent
        fields = "__all__"
        read_only_fields = ["id", "detected_at"]

    def validate(self, attrs):
        # La base exige au moins un nœud ou un feeder : on répond proprement (400) au lieu de planter.
        if not attrs.get("node") and not attrs.get("feeder"):
            raise serializers.ValidationError("Il faut au moins un nœud (node) ou un feeder.")
        return attrs


# ---------------------------------------------------------------------------
# 4. Vues : même squelette pour toutes les ressources
# ---------------------------------------------------------------------------
class RoleScopedViewSet(viewsets.GenericViewSet):
    """
    - read_roles / write_roles : rôles autorisés à lire / écrire (sinon 403)
    - visible_to(user) : ce que la personne a le droit de voir
      * dans une liste : on ne montre que ces objets
      * pour un objet précis : hors de ce périmètre -> 403
    """

    permission_classes = [RoleBasedPermission, InScopePermission]
    read_roles = ALL_ROLES
    write_roles = ()

    def visible_to(self, user):
        raise NotImplementedError

    def get_queryset(self):
        queryset = self.queryset.all()
        if self.action == "list":
            queryset = queryset.filter(pk__in=self.visible_to(self.request.user).values("pk"))
        return queryset


class NodeViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, RoleScopedViewSet):
    queryset = ResourceNodePlot.objects.order_by("node_code")
    serializer_class = NodeSerializer

    def visible_to(self, user):
        return nodes_visible_to(user)

    @action(detail=True, methods=["get"], url_path="bill")
    def bill(self, request, pk=None):
        """Facture du nœud pour la période [start, end[. get_object() refuse (403) le nœud d'un autre."""
        node = self.get_object()
        start = parse_instant(request.query_params.get("start"), "start")
        end = parse_instant(request.query_params.get("end"), "end")
        if start >= end:
            raise serializers.ValidationError({"end": "end doit être après start"})
        if end - start > timedelta(days=MAX_BILL_DAYS):
            raise serializers.ValidationError({"end": f"période trop longue (maximum {MAX_BILL_DAYS} jours)"})
        try:
            return Response(compute_bill(node, start, end))
        except BillingError as erreur:
            return Response({"detail": str(erreur)}, status=422)


class CooperativeViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, RoleScopedViewSet):
    queryset = CooperativeUnit.objects.order_by("name")
    serializer_class = CooperativeSerializer

    def visible_to(self, user):
        return cooperatives_visible_to(user)


class ReadingPagination(PageNumberPagination):
    page_size = 50
    page_size_query_param = "page_size"
    max_page_size = 500


class ReadingViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, RoleScopedViewSet):
    """Mesures de compteur. Filtres : ?node=TOZ-001 &metric_type=GRID_NET_KW &from=... &to=... (to exclu)."""

    queryset = TelemetryReading.objects.select_related("node").order_by("-timestamp", "-id")
    serializer_class = ReadingSerializer
    pagination_class = ReadingPagination

    def visible_to(self, user):
        return readings_visible_to(user)

    def get_queryset(self):
        queryset = super().get_queryset()
        if self.action != "list":
            return queryset
        params = self.request.query_params
        if params.get("node"):
            queryset = queryset.filter(node__node_code=params["node"])
        metric = params.get("metric_type")
        if metric:
            if metric not in TelemetryReading.MetricType.values:
                raise serializers.ValidationError(
                    {"metric_type": f"Valeurs possibles : {TelemetryReading.MetricType.values}"}
                )
            queryset = queryset.filter(metric_type=metric)
        if params.get("from"):
            queryset = queryset.filter(timestamp__gte=parse_instant(params["from"], "from"))
        if params.get("to"):
            queryset = queryset.filter(timestamp__lt=parse_instant(params["to"], "to"))
        return queryset


class TariffViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, RoleScopedViewSet):
    """Les tarifs sont publics pour toute personne connectée (lecture seule)."""

    queryset = Tariff.objects.order_by("valid_from", "start_hour")
    serializer_class = TariffSerializer

    def visible_to(self, user):
        return Tariff.objects.all()


class AnomalyViewSet(
    mixins.ListModelMixin, mixins.RetrieveModelMixin, mixins.CreateModelMixin, RoleScopedViewSet
):
    # Semaine 3 : lecture ouverte au membre de coopérative (anomalies de ses nœuds), comme en GraphQL
    queryset = AnomalyAndForecastEvent.objects.order_by("-detected_at")
    serializer_class = AnomalySerializer
    read_roles = ALL_ROLES
    write_roles = FULL_ACCESS_ROLES

    def visible_to(self, user):
        return anomalies_visible_to(user)


# ---------------------------------------------------------------------------
# 5. Semaine 3 : reçus on-chain et règlements net-metering (lecture seule)
# ---------------------------------------------------------------------------
class ReceiptSerializer(serializers.ModelSerializer):
    """
    Reçu d'une preuve ZK ancrée sur la blockchain. public_inputs_json contient la preuve Groth16
    (données publiques, revérifiables) ; le secret private_opening n'est jamais stocké en base.
    """

    settlement_id = serializers.SerializerMethodField()
    agent_status = serializers.CharField(source="agent_execution.status", read_only=True)

    class Meta:
        model = OnChainZKReceipt
        fields = [
            "id", "agent_execution", "agent_status", "settlement_id", "zk_commitment_hash",
            "tx_hash", "block_number", "network_name", "is_verified_on_chain",
            "public_inputs_json", "created_at",
        ]

    def get_settlement_id(self, receipt):
        settlement = getattr(receipt, "settlement", None)  # OneToOne inverse : absent -> None
        return settlement.id if settlement else None


class ReceiptViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, RoleScopedViewSet):
    """Reçus on-chain. Filtres : ?verified=true|false &tx_hash=0x... &node=TOZ-001 (nœud prouvé)."""

    queryset = OnChainZKReceipt.objects.select_related("agent_execution", "settlement").order_by("-created_at", "-id")
    serializer_class = ReceiptSerializer

    def visible_to(self, user):
        return receipts_visible_to(user)

    def get_queryset(self):
        queryset = super().get_queryset()
        if self.action != "list":
            return queryset
        params = self.request.query_params
        verified = params.get("verified")
        if verified is not None:
            if verified.lower() not in ("true", "false"):
                raise serializers.ValidationError({"verified": "true ou false"})
            queryset = queryset.filter(is_verified_on_chain=verified.lower() == "true")
        if params.get("tx_hash"):
            queryset = queryset.filter(tx_hash__iexact=params["tx_hash"])
        if params.get("node"):
            # le nœud prouvé : celui du règlement, sinon celui des pompes planifiées par l'exécution
            node = params["node"]
            queryset = queryset.filter(
                Q(settlement__node__node_code=node) | Q(agent_execution__pump_schedules__node__node_code=node)
            ).distinct()
        return queryset


class CarbonCreditSerializer(serializers.ModelSerializer):
    class Meta:
        model = CarbonCredit
        fields = ["green_kwh", "co2_avoided_kg", "emission_factor_kg_per_kwh", "created_at"]


class SettlementSerializer(serializers.ModelSerializer):
    node_code = serializers.CharField(source="node.node_code", read_only=True)
    tx_hash = serializers.CharField(source="zk_receipt.tx_hash", read_only=True, default=None)
    carbon_credit = serializers.SerializerMethodField()

    class Meta:
        model = NetMeteringSettlement
        fields = [
            "id", "node", "node_code", "period_start", "period_end", "imported_kwh", "exported_kwh",
            "import_cost_millimes", "export_credit_millimes", "net_amount_millimes", "status",
            "zk_receipt", "tx_hash", "carbon_credit", "created_at",
        ]

    def get_carbon_credit(self, settlement):
        # OneToOne inverse, préchargé par select_related ; absent -> RelatedObjectDoesNotExist (AttributeError)
        credit = getattr(settlement, "carbon_credit", None)
        return CarbonCreditSerializer(credit).data if credit else None


class SettlementViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, RoleScopedViewSet):
    """Règlements net-metering (écrits par l'agent, Rôle 4). Filtres : ?node=TOZ-001 &status=PENDING."""

    queryset = NetMeteringSettlement.objects.select_related(
        "node", "zk_receipt", "carbon_credit"
    ).order_by("-period_start", "-id")
    serializer_class = SettlementSerializer

    def visible_to(self, user):
        return settlements_visible_to(user)

    def get_queryset(self):
        queryset = super().get_queryset()
        if self.action != "list":
            return queryset
        params = self.request.query_params
        if params.get("node"):
            queryset = queryset.filter(node__node_code=params["node"])
        settlement_status = params.get("status")
        if settlement_status:
            if settlement_status not in NetMeteringSettlement.Status.values:
                raise serializers.ValidationError(
                    {"status": f"Valeurs possibles : {NetMeteringSettlement.Status.values}"}
                )
            queryset = queryset.filter(status=settlement_status)
        return queryset


class PumpScheduleSerializer(serializers.ModelSerializer):
    node_code = serializers.CharField(source="node.node_code", read_only=True)

    class Meta:
        model = PumpSchedule
        fields = ["id", "node", "node_code", "agent_execution", "start", "end", "planned_kw", "status", "created_at"]


class PumpScheduleViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, RoleScopedViewSet):
    """
    Plannings de pompes proposés par l'agent (lecture seule). Filtres : ?node=TOZ-001 &status=PROPOSED
    &agent_execution=<id> &from=... &to=... (sur le début du créneau, to exclu). Heures en UTC.
    Le membre de coopérative voit les créneaux de SES pompes : c'est l'information utile à l'agriculteur.
    """

    queryset = PumpSchedule.objects.select_related("node").order_by("-start", "node__node_code")
    serializer_class = PumpScheduleSerializer

    def visible_to(self, user):
        return pump_schedules_visible_to(user)

    def get_queryset(self):
        queryset = super().get_queryset()
        if self.action != "list":
            return queryset
        params = self.request.query_params
        if params.get("node"):
            queryset = queryset.filter(node__node_code=params["node"])
        schedule_status = params.get("status")
        if schedule_status:
            if schedule_status not in PumpSchedule.Status.values:
                raise serializers.ValidationError({"status": f"Valeurs possibles : {PumpSchedule.Status.values}"})
            queryset = queryset.filter(status=schedule_status)
        if params.get("agent_execution"):
            if not params["agent_execution"].isdigit():
                raise serializers.ValidationError({"agent_execution": "Identifiant entier attendu"})
            queryset = queryset.filter(agent_execution_id=int(params["agent_execution"]))
        if params.get("from"):
            queryset = queryset.filter(start__gte=parse_instant(params["from"], "from"))
        if params.get("to"):
            queryset = queryset.filter(start__lt=parse_instant(params["to"], "to"))
        return queryset


# ---------------------------------------------------------------------------
# 6. Semaine 3 : commande en darija -> agent LangGraph (Rôle 4)
# ---------------------------------------------------------------------------
def _import_agent_from_text():
    """Importe run_agent_from_text du Rôle 4 (dossier agent/ à la racine du dépôt)."""
    if str(ROOT) not in sys.path:
        sys.path.append(str(ROOT))
    from agent.langgraph_agent import run_agent_from_text

    return run_agent_from_text


def _governorate_in_text(text):
    """Gouvernorat cité dans la commande, par les règles déterministes du parseur darija (sans LLM)."""
    try:
        if str(ROOT) not in sys.path:
            sys.path.append(str(ROOT))
        from agent.skills.darja_parser import parse_rules
    except ImportError:
        return None
    return parse_rules(text).get("governorate")


class DarjaIntentSerializer(serializers.Serializer):
    """Accepte {"text": "..."} ; {"message": "..."} aussi, format envoyé par la console du dashboard."""

    text = serializers.CharField(required=False, allow_blank=True, trim_whitespace=True)
    message = serializers.CharField(required=False, allow_blank=True, trim_whitespace=True)

    def validate(self, attrs):
        text = (attrs.get("text") or attrs.get("message") or "").strip()
        if not text:
            raise serializers.ValidationError({"text": "Commande vide : envoyer {\"text\": \"...\"}"})
        if len(text) > MAX_DARJA_CHARS:
            raise serializers.ValidationError({"text": f"Commande trop longue (maximum {MAX_DARJA_CHARS} caractères)"})
        return {"text": text}


def execution_summary(execution):
    """Résumé d'une exécution de l'agent, renvoyé au client (console du dashboard)."""
    intent = execution.parsed_intent_json or {}
    receipt = OnChainZKReceipt.objects.filter(agent_execution=execution).first()
    return {
        "execution_id": execution.id,
        "thread_id": execution.thread_id,
        "trigger_source": execution.trigger_source,
        "status": execution.status,
        "transcript": execution.darja_transcript,
        "intent": intent.get("intent"),
        "governorate": intent.get("governorate"),
        "node_code": intent.get("node_code"),
        "confidence_score": execution.confidence_score,
        "retry_count": execution.retry_count,
        "skills_executed": execution.skills_executed,
        "mcp_tools_invoked": [
            {"tool": t.get("tool"), "mode": t.get("mode")} if isinstance(t, dict) else t
            for t in (execution.mcp_tools_invoked or [])
        ],
        "final_recommendation": execution.final_recommendation,
        "pump_schedules": [
            {"node_code": s.node.node_code, "start": s.start, "end": s.end, "planned_kw": s.planned_kw,
             "status": s.status}
            for s in execution.pump_schedules.select_related("node").order_by("start")
        ],
        "tx_hash": receipt.tx_hash if receipt else None,
        "is_verified_on_chain": receipt.is_verified_on_chain if receipt else None,
        "created_at": execution.created_at,
    }


class DarjaIntentView(generics.GenericAPIView):
    """
    POST /api/v1/darja-intent/  {"text": "7arrek el pompe TOZ-002 fi Tozeur lil 9ayla"}

    Lance l'agent (run_agent_from_text) et renvoie le résumé de l'exécution (201).
    L'appel est synchrone : l'agent prévoit, optimise, prouve et règle on-chain (environ 1 minute).

    Rôles : REGIONAL_AUDITOR (seulement pour son gouvernorat), NATIONAL_ADMIN, AGENT_SERVICE.
    Un membre de coopérative ne lance pas l'agent : la commande déclenche une transaction on-chain.
    Erreurs : 400 commande vide ou trop longue ; 401 non connecté ; 403 rôle ou gouvernorat interdit ;
              503 agent indisponible (module absent ou erreur avant la création de l'exécution).
    """

    permission_classes = [RoleBasedPermission]
    read_roles = ()  # pas de GET : seule l'écriture (POST) est prévue
    write_roles = (Role.REGIONAL_AUDITOR, Role.NATIONAL_ADMIN, Role.AGENT_SERVICE)
    serializer_class = DarjaIntentSerializer

    # injectable dans les tests (sinon import réel de agent.langgraph_agent)
    run_agent_from_text = None

    def post(self, request):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        text = serializer.validated_data["text"]

        user = request.user
        if user.role == Role.REGIONAL_AUDITOR:
            cited = _governorate_in_text(text)
            if cited and cited != user.governorate:
                return Response(
                    {"detail": f"Un auditeur de {user.governorate} ne peut pas commander l'agent pour {cited}."},
                    status=status.HTTP_403_FORBIDDEN,
                )

        try:
            run = type(self).run_agent_from_text or _import_agent_from_text()
        except ImportError as erreur:
            logger.error("Agent introuvable : %s", erreur)
            return Response({"detail": "Agent indisponible (module agent.langgraph_agent introuvable)."},
                            status=status.HTTP_503_SERVICE_UNAVAILABLE)

        try:
            execution_id = run(text)
        except ValueError as erreur:  # commande refusée par l'agent (ex. vide)
            return Response({"text": str(erreur)}, status=status.HTTP_400_BAD_REQUEST)
        except Exception as erreur:  # l'agent n'a pas pu démarrer (base, configuration...)
            logger.exception("Échec de run_agent_from_text")
            return Response({"detail": f"Agent indisponible : {type(erreur).__name__}"},
                            status=status.HTTP_503_SERVICE_UNAVAILABLE)

        execution = AgentLoopExecution.objects.get(pk=execution_id)
        return Response(execution_summary(execution), status=status.HTTP_201_CREATED)


router = routers.DefaultRouter()
router.register("nodes", NodeViewSet, basename="node")
router.register("cooperatives", CooperativeViewSet, basename="cooperative")
router.register("readings", ReadingViewSet, basename="reading")
router.register("tariffs", TariffViewSet, basename="tariff")
router.register("anomalies", AnomalyViewSet, basename="anomaly")
router.register("zk-receipts", ReceiptViewSet, basename="zk-receipt")
router.register("settlements", SettlementViewSet, basename="settlement")
router.register("pump-schedules", PumpScheduleViewSet, basename="pump-schedule")