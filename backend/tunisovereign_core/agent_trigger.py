"""
Déclenchement automatique de l'agent (run_agent, Rôle 4) sur les anomalies CRITICAL,
et alerte n8n (workflow Telegram du Rôle 3) pour chaque incident pris en charge.

Contrat : run_agent(anomaly_id) -> id de l'AgentLoopExecution (docs/contrats_interfaces.md).

Règles :
  - un INCIDENT = les anomalies CRITICAL d'un même nœud (ou feeder) le même jour.
    L'agent n'est lancé qu'une fois par incident (sur sa première anomalie), pas 62 fois ;
  - un incident déjà traité (une AgentLoopExecution existe) n'est jamais relancé : idempotent ;
  - les incidents les plus récents passent en premier, dans la limite de max_runs ;
  - si l'agent n'existe pas encore, rien ne plante : un message l'indique ;
  - une alerte n8n est envoyée par incident lancé (donc jamais deux fois pour le même incident),
    seulement si N8N_WEBHOOK_URL est défini ; n8n injoignable ne bloque jamais la détection.
"""
import json
import os
import sys
import urllib.request
from pathlib import Path

from django.db.models import Sum

from tunisovereign_core.models import AgentLoopExecution, AnomalyAndForecastEvent, TelemetryReading

Event = AnomalyAndForecastEvent
ROOT = Path(__file__).resolve().parents[2]  # racine du dépôt (contient le dossier "agent")
DEFAULT_MAX_RUNS = 5
N8N_TIMEOUT_S = 5


def pending_critical_incidents():
    """Première anomalie CRITICAL de chaque incident non encore traité, du plus récent au plus ancien."""
    handled_ids = set(
        AgentLoopExecution.objects.filter(anomaly__isnull=False).values_list("anomaly_id", flat=True)
    )
    events = (
        Event.objects.filter(severity=Event.Severity.CRITICAL, reading_timestamp__isnull=False)
        .order_by("reading_timestamp", "id")
    )
    incidents = {}
    for event in events:
        entity = ("node", event.node_id) if event.node_id else ("feeder", event.feeder_id)
        key = entity + (event.reading_timestamp.date(),)
        incident = incidents.setdefault(key, {"first": event, "handled": False})
        if event.id in handled_ids:
            incident["handled"] = True
    pending = [i["first"] for i in incidents.values() if not i["handled"]]
    pending.sort(key=lambda e: (e.reading_timestamp, e.id), reverse=True)
    return pending


# ---------------------------------------------------------------------------- alerte n8n
def critical_alert_payload(event):
    """Corps JSON attendu par workflows/solarsouk_n8n_critical_alert.json (Rôle 3)."""
    feeder = event.feeder or (event.node.feeder if event.node_id else None)
    peak_pct = None
    if feeder and event.reading_timestamp and feeder.capacity_kw:
        total_kw = TelemetryReading.objects.filter(
            node__feeder=feeder,
            timestamp=event.reading_timestamp,
            metric_type=TelemetryReading.MetricType.GRID_NET_KW,
        ).aggregate(s=Sum("value"))["s"]
        if total_kw is not None:
            peak_pct = round(total_kw / feeder.capacity_kw * 100, 1)
    return {
        "anomaly_id": event.id,
        "anomaly_type": event.anomaly_type,
        "severity": event.severity,
        "node_code": event.node.node_code if event.node_id else None,
        "feeder_name": feeder.name if feeder else None,
        "governorate": feeder.governorate if feeder else None,
        "reading_timestamp": (
            event.reading_timestamp.strftime("%Y-%m-%dT%H:%M:%SZ") if event.reading_timestamp else None
        ),
        "peak_load_pct": peak_pct,
    }


def notify_n8n_critical(event, log=print):
    """Envoie l'alerte au webhook n8n. Retourne True si n8n a répondu, False sinon (jamais d'exception)."""
    url = os.environ.get("N8N_WEBHOOK_URL", "").strip()
    if not url:
        return False
    try:
        body = json.dumps(critical_alert_payload(event)).encode("utf-8")
        req = urllib.request.Request(
            url, data=body, headers={"Content-Type": "application/json"}, method="POST"
        )
        with urllib.request.urlopen(req, timeout=N8N_TIMEOUT_S):
            pass
        return True
    except Exception as exc:  # n8n arrêté, URL fausse... : la détection continue
        log(f"  Alerte n8n non envoyée pour l'anomalie {event.id} ({exc})")
        return False


# ---------------------------------------------------------------------------- agent
def _import_run_agent():
    if str(ROOT) not in sys.path:
        sys.path.append(str(ROOT))
    from agent.langgraph_agent import run_agent

    return run_agent


def trigger_agent_on_critical(max_runs=DEFAULT_MAX_RUNS, log=print, run_agent=None):
    """Lance run_agent sur les incidents CRITICAL en attente. Retourne le nombre d'exécutions lancées.

    run_agent peut être fourni (tests) ; sinon il est importé depuis agent.langgraph_agent (Rôle 4).
    """
    incidents = pending_critical_incidents()
    if not incidents:
        log("Agent : aucun incident CRITICAL en attente.")
        return 0

    if run_agent is None:
        try:
            run_agent = _import_run_agent()
        except ImportError as exc:
            log(
                f"Agent non connecté (Rôle 4) : {len(incidents)} incident(s) CRITICAL en attente. "
                f"Ils seront traités quand l'agent existera. (détail : {exc})"
            )
            return 0

    started = alerts = 0
    for event in incidents[:max_runs]:
        try:
            execution_id = run_agent(event.id)
        except Exception as exc:  # un agent en panne ne doit pas arrêter la détection
            log(f"  Anomalie {event.id} : l'agent a échoué ({exc})")
            continue
        started += 1
        log(f"  Anomalie {event.id} ({event.anomaly_type}, {event.reading_timestamp:%Y-%m-%d %H:%M} UTC) "
            f"-> exécution de l'agent {execution_id}")
        alerts += notify_n8n_critical(event, log=log)

    remaining = len(incidents) - started
    log(f"Agent : {started} exécution(s) lancée(s), {remaining} incident(s) restant(s) "
        f"(limite {max_runs} par lancement).")
    if os.environ.get("N8N_WEBHOOK_URL", "").strip():
        log(f"n8n : {alerts} alerte(s) envoyée(s).")
    return started
