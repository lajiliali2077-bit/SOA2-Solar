"""
Flux temps réel Server-Sent Events (SSE) pour SolarSouk-STEG (Rôle 3).

Diffuse les mises à jour d'anomalies et d'exécutions d'agent visibles par
l'utilisateur authentifié (JWT ou session Django), sans dépendance WebSocket.
"""
import json
import time
from datetime import datetime, timezone

from django.http import HttpResponse, StreamingHttpResponse
from rest_framework_simplejwt.authentication import JWTAuthentication

from tunisovereign_core.permissions import agent_runs_visible_to, anomalies_visible_to


def _authenticate(request):
    """Retourne l'utilisateur authentifié (session Django ou jeton JWT), sinon None."""
    user = getattr(request, "user", None)
    if user is not None and user.is_authenticated:
        return user
    try:
        result = JWTAuthentication().authenticate(request)
    except Exception:
        result = None
    return result[0] if result else None


def _snapshot_for(user) -> dict:
    """État courant des anomalies et exécutions visibles par cet utilisateur."""
    anomalies_qs = anomalies_visible_to(user)
    runs_qs = agent_runs_visible_to(user)
    latest_anomaly = anomalies_qs.order_by("-id").values_list("id", "severity", "anomaly_type").first()
    latest_run = runs_qs.order_by("-id").values_list("id", "status", "trigger_source").first()
    return {
        "timestamp": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        "anomalies_count": anomalies_qs.count(),
        "latest_anomaly_id": latest_anomaly[0] if latest_anomaly else None,
        "latest_anomaly_severity": latest_anomaly[1] if latest_anomaly else None,
        "latest_anomaly_type": latest_anomaly[2] if latest_anomaly else None,
        "agent_runs_count": runs_qs.count(),
        "latest_agent_run_id": latest_run[0] if latest_run else None,
        "latest_agent_run_status": latest_run[1] if latest_run else None,
    }


def _format_sse(event: str, data: dict) -> str:
    return f"event: {event}\ndata: {json.dumps(data)}\n\n"


def sse_events_view(request):
    """Endpoint GET /api/v1/stream/events/ au format text/event-stream."""
    user = _authenticate(request)
    if user is None:
        return HttpResponse(
            json.dumps({"detail": "Authentification requise."}),
            status=401,
            content_type="application/json",
        )

    once = request.GET.get("once") == "1"

    def event_stream():
        prev = _snapshot_for(user)
        yield _format_sse("snapshot", prev)
        if once:
            return
        # Boucle bornée (~30 s) pour ne pas bloquer indéfiniment un worker synchrone
        for _ in range(15):
            time.sleep(2)
            curr = _snapshot_for(user)
            if (
                curr["latest_anomaly_id"] != prev["latest_anomaly_id"]
                or curr["anomalies_count"] != prev["anomalies_count"]
                or curr["latest_agent_run_id"] != prev["latest_agent_run_id"]
                or curr["agent_runs_count"] != prev["agent_runs_count"]
                or curr["latest_agent_run_status"] != prev["latest_agent_run_status"]
            ):
                yield _format_sse("update", curr)
                prev = curr
            else:
                yield ": keep-alive\n\n"

    response = StreamingHttpResponse(event_stream(), content_type="text/event-stream")
    response["Cache-Control"] = "no-cache"
    response["X-Accel-Buffering"] = "no"
    return response
