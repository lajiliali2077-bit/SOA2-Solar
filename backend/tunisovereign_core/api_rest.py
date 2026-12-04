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
  GET  /api/v1/anomalies/     et /api/v1/anomalies/<id>/
  POST /api/v1/anomalies/     (AGENT_SERVICE et NATIONAL_ADMIN seulement)
"""
from datetime import timedelta
from datetime import timezone as dt_timezone

from django.contrib.auth.password_validation import validate_password
from django.utils.dateparse import parse_datetime
from rest_framework import generics, mixins, permissions, routers, serializers, viewsets
from rest_framework.decorators import action
from rest_framework.pagination import PageNumberPagination
from rest_framework.response import Response
from rest_framework_simplejwt.serializers import TokenObtainPairSerializer
from rest_framework_simplejwt.views import TokenObtainPairView

from .billing import BillingError, compute_bill
from .models import (
    AnomalyAndForecastEvent,
    CooperativeUnit,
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
    readings_visible_to,
)

MAX_BILL_DAYS = 366  # on refuse les factures sur plus d'un an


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
    queryset = AnomalyAndForecastEvent.objects.order_by("-detected_at")
    serializer_class = AnomalySerializer
    read_roles = (Role.REGIONAL_AUDITOR, Role.NATIONAL_ADMIN, Role.AGENT_SERVICE)
    write_roles = FULL_ACCESS_ROLES

    def visible_to(self, user):
        return anomalies_visible_to(user)


router = routers.DefaultRouter()
router.register("nodes", NodeViewSet, basename="node")
router.register("cooperatives", CooperativeViewSet, basename="cooperative")
router.register("readings", ReadingViewSet, basename="reading")
router.register("tariffs", TariffViewSet, basename="tariff")
router.register("anomalies", AnomalyViewSet, basename="anomaly")