"""
Schéma GraphQL de SolarSouk-STEG (Rôle 3).
Les données renvoyées dépendent du rôle de l'utilisateur connecté
(session Django ou jeton JWT).

Semaine 3 : utilise les fonctions de visibilité partagées du Rôle 2
(backend/tunisovereign_core/permissions.py) pour rester cohérent avec son API REST.
Ajoute les exécutions de l'agent, les reçus on-chain, les règlements net-metering,
les crédits carbone et les plannings de pompes. Prévention des requêtes N+1 :
utilisateur mis en cache sur la requête, nœuds des feeders préchargés en une requête.
"""
from typing import List, Optional

import strawberry
import strawberry_django
from django.db.models import Prefetch, Sum
from django.db.models.functions import TruncMonth
from rest_framework_simplejwt.authentication import JWTAuthentication
from strawberry import auto
from strawberry.scalars import JSON
from strawberry.types import Info

from tunisovereign_core import models
from tunisovereign_core.permissions import (
    agent_runs_visible_to,
    feeders_visible_to,
    nodes_visible_to,
    pump_schedules_visible_to,
    readings_visible_to,
    receipts_visible_to,
    settlements_visible_to,
)
from tunisovereign_core.permissions import anomalies_visible_to as _anomalies_visible_to

Role = models.StakeholderUser.Role
MAX_LIMIT = 1000


def clamp(limit: int) -> int:
    """Ramène une limite demandée dans l'intervalle [1, MAX_LIMIT]."""
    return max(1, min(limit, MAX_LIMIT))


# ---------------------------------------------------------------------------
# Utilisateur courant
# ---------------------------------------------------------------------------
def current_user(info: Info):
    """
    Session Django d'abord (GraphiQL après connexion à /admin/), sinon jeton JWT.

    Le résultat est mis en cache sur la requête : sans cela, chaque résolveur imbriqué
    (par exemple un par feeder) relirait l'utilisateur en base, ce qui multiplie les requêtes.
    """
    request = info.context.request
    if hasattr(request, "_graphql_user"):
        return request._graphql_user

    user = getattr(request, "user", None)
    if user is None or not user.is_authenticated:
        try:
            result = JWTAuthentication().authenticate(request)
        except Exception:
            result = None
        user = result[0] if result else None

    request._graphql_user = user
    return user


def feeders_with_nodes(user):
    """Feeders visibles, avec leurs nœuds visibles préchargés en une seule requête."""
    return feeders_visible_to(user).prefetch_related(
        Prefetch("nodes", queryset=nodes_visible_to(user), to_attr="prefetched_visible_nodes")
    )


def carbon_credits_visible_to(user):
    """
    Crédits carbone. Pas de fonction partagée côté Rôle 2 pour ce modèle :
    un crédit est visible par qui voit le règlement auquel il est lié.
    """
    return models.CarbonCredit.objects.filter(settlement__in=settlements_visible_to(user))


# ---------------------------------------------------------------------------
# Types GraphQL
# ---------------------------------------------------------------------------
@strawberry_django.type(models.ResourceNodePlot)
class NodeType:
    id: auto
    node_code: auto
    site_type: auto
    installed_kwp: auto
    battery_capacity_kwh: auto
    has_pump: auto
    pump_rated_kw: auto
    is_pump_dispatch_active: auto


@strawberry_django.type(models.Feeder)
class FeederType:
    id: auto
    name: auto
    governorate: auto
    capacity_kw: auto
    created_at: auto

    @strawberry_django.field
    def nodes(self, info: Info) -> List[NodeType]:
        # Nœuds visibles, déjà préchargés par la requête parente (une requête pour tous les feeders)
        prefetched = getattr(self, "prefetched_visible_nodes", None)
        if prefetched is not None:
            return prefetched
        return list(nodes_visible_to(current_user(info)).filter(feeder=self))


@strawberry_django.type(models.TelemetryReading)
class TelemetryReadingType:
    id: auto
    timestamp: auto
    metric_type: auto
    value: auto
    ingestion_protocol: auto
    # le champ de vérité terrain du simulateur n'est volontairement pas exposé (ML)


@strawberry_django.type(models.AnomalyAndForecastEvent)
class AnomalyType:
    id: auto
    reading_timestamp: auto
    detected_at: auto
    anomaly_type: auto
    severity: auto
    isolation_forest_score: auto
    forecasted_deficit_24h: auto
    model_version: auto


@strawberry_django.type(models.AgentLoopExecution)
class AgentRunType:
    id: auto
    thread_id: auto
    trigger_source: auto
    status: auto
    retry_count: auto
    darja_transcript: auto
    final_recommendation: auto
    confidence_score: auto
    created_at: auto
    mcp_tools_invoked: JSON
    skills_executed: JSON
    parsed_intent_json: JSON

    @strawberry_django.field
    def anomaly_id(self) -> Optional[int]:
        return self.anomaly_id


@strawberry_django.type(models.OnChainZKReceipt)
class ReceiptType:
    id: auto
    zk_commitment_hash: auto
    tx_hash: auto
    block_number: auto
    network_name: auto
    is_verified_on_chain: auto
    created_at: auto
    public_inputs_json: JSON


@strawberry_django.type(models.CarbonCredit)
class CarbonCreditType:
    id: auto
    green_kwh: auto
    co2_avoided_kg: auto
    emission_factor_kg_per_kwh: auto
    created_at: auto


@strawberry_django.type(models.NetMeteringSettlement)
class SettlementType:
    id: auto
    period_start: auto
    period_end: auto
    imported_kwh: auto
    exported_kwh: auto
    import_cost_millimes: auto
    export_credit_millimes: auto
    net_amount_millimes: auto
    status: auto
    created_at: auto

    @strawberry_django.field
    def node_code(self) -> str:
        return self.node.node_code

    @strawberry_django.field
    def carbon_credit(self) -> Optional[CarbonCreditType]:
        return getattr(self, "carbon_credit", None)

    @strawberry_django.field
    def receipt(self) -> Optional[ReceiptType]:
        return self.zk_receipt


@strawberry_django.type(models.PumpSchedule)
class PumpScheduleType:
    id: auto
    start: auto
    end: auto
    planned_kw: auto
    status: auto
    created_at: auto

    @strawberry_django.field
    def node_code(self) -> str:
        return self.node.node_code

    @strawberry_django.field
    def agent_run_id(self) -> Optional[int]:
        return self.agent_execution_id


@strawberry.type
class CarbonSummaryRowType:
    cooperative: str
    month: str
    green_kwh: float
    co2_avoided_kg: float


@strawberry.type
class LoadPointType:
    timestamp: str
    total_kw: float
    percentage_capacity: float


@strawberry.type
class FeederLoadGraphType:
    feeder_id: int
    feeder_name: str
    capacity_kw: float
    points: List[LoadPointType]
    anomalies: List[AnomalyType]


# ---------------------------------------------------------------------------
# Requêtes
# ---------------------------------------------------------------------------
@strawberry.type
class Query:
    @strawberry.field
    def resource_node_plots(self, info: Info) -> List[NodeType]:
        return list(nodes_visible_to(current_user(info)))

    @strawberry.field
    def feeders(self, info: Info) -> List[FeederType]:
        return list(feeders_with_nodes(current_user(info)))

    @strawberry.field
    def feeder(self, info: Info, id: int) -> Optional[FeederType]:
        return feeders_with_nodes(current_user(info)).filter(pk=id).first()

    @strawberry.field
    def telemetry_readings(
        self, info: Info, metric_type: Optional[str] = None, limit: int = 100
    ) -> List[TelemetryReadingType]:
        qs = readings_visible_to(current_user(info))
        if metric_type:
            qs = qs.filter(metric_type=metric_type)
        return list(qs.order_by("-timestamp")[: clamp(limit)])

    @strawberry.field
    def anomalies(
        self, info: Info, severity: Optional[str] = None, limit: int = 200
    ) -> List[AnomalyType]:
        qs = _anomalies_visible_to(current_user(info))
        if severity:
            qs = qs.filter(severity=severity)
        return list(qs.order_by("-detected_at")[: clamp(limit)])

    @strawberry.field
    def agent_runs(
        self, info: Info, status: Optional[str] = None, limit: int = 50
    ) -> List[AgentRunType]:
        qs = agent_runs_visible_to(current_user(info))
        if status:
            qs = qs.filter(status=status)
        return list(qs.order_by("-created_at")[: clamp(limit)])

    @strawberry.field
    def receipts(self, info: Info, limit: int = 50) -> List[ReceiptType]:
        qs = receipts_visible_to(current_user(info))
        return list(qs.order_by("-created_at")[: clamp(limit)])

    @strawberry.field
    def settlements(
        self, info: Info, node_code: Optional[str] = None, limit: int = 50
    ) -> List[SettlementType]:
        qs = settlements_visible_to(current_user(info)).select_related(
            "node", "zk_receipt", "carbon_credit"
        )
        if node_code:
            qs = qs.filter(node__node_code=node_code)
        return list(qs.order_by("-period_start")[: clamp(limit)])

    @strawberry.field
    def carbon_credits(self, info: Info, limit: int = 50) -> List[CarbonCreditType]:
        qs = carbon_credits_visible_to(current_user(info))
        return list(qs.order_by("-created_at")[: clamp(limit)])

    @strawberry.field
    def carbon_credit_summary(self, info: Info) -> List[CarbonSummaryRowType]:
        """Crédits carbone par coopérative et par mois (date de début de la période de règlement)."""
        rows = (
            carbon_credits_visible_to(current_user(info))
            .annotate(month=TruncMonth("settlement__period_start"))
            .values("settlement__node__coop__name", "month")
            .annotate(green=Sum("green_kwh"), co2=Sum("co2_avoided_kg"))
            .order_by("month", "settlement__node__coop__name")
        )
        return [
            CarbonSummaryRowType(
                cooperative=r["settlement__node__coop__name"],
                month=r["month"].date().isoformat() if r["month"] else "",
                green_kwh=float(r["green"] or 0.0),
                co2_avoided_kg=float(r["co2"] or 0.0),
            )
            for r in rows
        ]

    @strawberry.field
    def pump_schedules(
        self, info: Info, node_code: Optional[str] = None, limit: int = 100
    ) -> List[PumpScheduleType]:
        qs = pump_schedules_visible_to(current_user(info)).select_related("node")
        if node_code:
            qs = qs.filter(node__node_code=node_code)
        return list(qs.order_by("-start")[: clamp(limit)])

    @strawberry.field
    def feeder_load_graph(self, info: Info, feeder_id: int) -> Optional[FeederLoadGraphType]:
        user = current_user(info)
        # La charge agrégée d'un feeder n'est pas montrée aux membres de coopérative
        if user is None or user.role == Role.COOP_MEMBER:
            return None
        feeder = feeders_visible_to(user).filter(pk=feeder_id).first()
        if feeder is None:
            return None

        rows = (
            models.TelemetryReading.objects
            .filter(node__feeder_id=feeder.id, metric_type="GRID_NET_KW")
            .values("timestamp")
            .annotate(total_kw=Sum("value"))
            .order_by("timestamp")
        )

        points = []
        for row in rows:
            total_kw = row["total_kw"] or 0.0
            pct = total_kw / feeder.capacity_kw * 100 if feeder.capacity_kw else 0.0
            points.append(
                LoadPointType(
                    timestamp=row["timestamp"].isoformat(),
                    total_kw=float(total_kw),
                    percentage_capacity=float(pct),
                )
            )

        # Anomalies du feeder (ou de ses nœuds), limitées à ce que l'utilisateur peut voir
        anomalies = list(
            _anomalies_visible_to(user)
            .filter(models.Q(feeder=feeder) | models.Q(node__feeder=feeder))
            .order_by("-detected_at")[:MAX_LIMIT]
        )

        return FeederLoadGraphType(
            feeder_id=feeder.id,
            feeder_name=feeder.name,
            capacity_kw=feeder.capacity_kw,
            points=points,
            anomalies=anomalies,
        )


schema = strawberry.Schema(query=Query)
