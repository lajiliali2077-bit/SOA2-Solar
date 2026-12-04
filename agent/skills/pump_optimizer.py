"""
PumpPeakShavingOptimizerSkill : optimisation du planning des pompes (Rôle 4).

Version réelle (remplace le stub, même signature) :

    optimize_pump_schedule(feeder_id: int, forecast: dict) -> dict
    {"feasible": bool, "peak_pct_before": float, "peak_pct_after": float,
     "schedules": [{"node_code": str, "start": ISO UTC, "end": ISO UTC, "planned_kw": float}]}

`forecast` est le résultat de forecast_peak_load (Rôle 1) : "hourly" donne, pour chaque heure
UTC, la charge nette du feeder (load_kw).

Méthode (écrêtage de pointe par déplacement de charge) :
  1. Seuil = 92 % de Feeder.capacity_kw. On repère les heures de la prévision au-dessus du seuil.
  2. Hypothèse (vraie dans les données de démo) : la surcharge vient des pompes du feeder qui
     démarrent ensemble le soir. On retire donc leur puissance de ces heures-là.
  3. On replace chaque pompe dans la fenêtre solaire (10h-15h locale = 09h-14h UTC), pour la même
     durée que la surcharge, en commençant par la plus puissante, au créneau où la charge obtenue
     est la plus basse (algorithme glouton « min-max »). Les pompes se répartissent ainsi d'elles-mêmes.
  4. On recalcule la pointe : feasible = pointe après <= 92 %.

Le calcul (plan_pump_schedule) est une fonction pure, testée sans base de données
(test_pump_optimizer.py). optimize_pump_schedule ne fait que lire le feeder et ses pompes en base.
Horodatages en UTC. La Tunisie est à UTC+1.
"""
import os
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

IS_STUB = False
PEAK_LIMIT_PCT = 92.0            # seuil de surcharge du feeder (énoncé, Track 7)
SOLAR_START_UTC_HOUR = 9         # 10h Tunis = 09h UTC
SOLAR_END_UTC_HOUR = 14          # 15h Tunis = 14h UTC (fin exclue)
WINDOW_HOURS = SOLAR_END_UTC_HOUR - SOLAR_START_UTC_HOUR


def optimize_pump_schedule(feeder_id: int, forecast: dict) -> dict:
    """Point d'entrée du contrat : lit le feeder et ses pompes en base, puis planifie."""
    capacity_kw, pumps = _feeder_and_pumps(feeder_id)
    return plan_pump_schedule(pumps, capacity_kw, forecast)


def _ensure_django():
    """Permet d'appeler la skill hors du dossier backend (même convention que irradiance_forecaster.py)."""
    import django
    from django.apps import apps

    if apps.ready:
        return
    backend = Path(__file__).resolve().parents[2] / "backend"
    if str(backend) not in sys.path:
        sys.path.insert(0, str(backend))
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
    django.setup()


def _feeder_and_pumps(feeder_id: int):
    """(capacité kW, [(node_code, pump_rated_kw)]) des nœuds équipés d'une pompe sur ce feeder."""
    _ensure_django()
    from tunisovereign_core.models import Feeder, ResourceNodePlot

    try:
        feeder = Feeder.objects.get(pk=feeder_id)
    except Feeder.DoesNotExist:
        raise ValueError(f"Feeder {feeder_id} introuvable") from None
    pumps = list(
        ResourceNodePlot.objects.filter(feeder_id=feeder_id, has_pump=True)
        .order_by("node_code")
        .values_list("node_code", "pump_rated_kw")
    )
    return feeder.capacity_kw, pumps


def _parse_hour(value) -> datetime:
    moment = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=timezone.utc)
    return moment.astimezone(timezone.utc)


def _candidate_starts(hours: list, run_hours: int) -> list:
    """Indices de départ possibles dans la PREMIÈRE fenêtre solaire couverte par la prévision.

    Un départ est valable si les `run_hours` heures suivantes se suivent, sont le même jour
    et restent entre 09h et 14h UTC.
    """
    by_day = {}
    for i, moment in enumerate(hours):
        if SOLAR_START_UTC_HOUR <= moment.hour < SOLAR_END_UTC_HOUR:
            by_day.setdefault(moment.date(), []).append(i)
    for day in sorted(by_day):
        starts = []
        for i in by_day[day]:
            run = list(range(i, i + run_hours))
            if run[-1] >= len(hours):
                continue
            if all(
                hours[j].date() == day
                and hours[j] == hours[i] + timedelta(hours=j - i)
                and hours[j].hour < SOLAR_END_UTC_HOUR
                for j in run
            ):
                starts.append(i)
        if starts:
            return starts
    return []


def plan_pump_schedule(pumps: list, capacity_kw: float, forecast: dict) -> dict:
    """Calcul pur : pumps = [(node_code, kW)], capacity_kw du feeder, forecast au format 2.1."""
    if capacity_kw <= 0:
        raise ValueError("capacity_kw doit être > 0")
    hourly = forecast.get("hourly") or []
    hours = [_parse_hour(point["hour"]) for point in hourly]
    loads = [float(point["load_kw"]) for point in hourly]
    limit_kw = capacity_kw * PEAK_LIMIT_PCT / 100.0

    def pct(values):
        return round(max(values) / capacity_kw * 100.0, 1)

    before = pct(loads) if loads else round(float(forecast.get("peak_pct", 0.0)), 1)
    result = {"feasible": before <= PEAK_LIMIT_PCT, "peak_pct_before": before,
              "peak_pct_after": before, "schedules": []}

    overload = [i for i, load in enumerate(loads) if load > limit_kw]
    pumps = [(code, float(kw)) for code, kw in pumps if kw and kw > 0]
    if not overload or not pumps:
        return result  # rien à déplacer (pas de surcharge, ou aucune pompe sur ce feeder)

    run_hours = min(max(len(overload), 1), WINDOW_HOURS)  # même durée de pompage, déplacée
    starts = _candidate_starts(hours, run_hours)
    if not starts:
        return result  # la prévision ne couvre aucune fenêtre solaire : infaisable

    after = list(loads)
    total_pump_kw = sum(kw for _, kw in pumps)
    for i in overload:  # 2. les pompes ne tournent plus aux heures de surcharge
        after[i] = max(0.0, after[i] - total_pump_kw)

    schedules = []
    for code, kw in sorted(pumps, key=lambda p: (-p[1], p[0])):  # 3. la plus puissante d'abord
        best = min(starts, key=lambda s: (max(after[j] for j in range(s, s + run_hours)), s))
        for j in range(best, best + run_hours):
            after[j] += kw
        schedules.append({
            "node_code": code,
            "start": hours[best].isoformat(),
            "end": (hours[best] + timedelta(hours=run_hours)).isoformat(),
            "planned_kw": round(kw, 2),
        })

    peak_after = pct(after)
    result.update({
        "feasible": peak_after <= PEAK_LIMIT_PCT,
        "peak_pct_after": peak_after,
        "schedules": sorted(schedules, key=lambda s: (s["start"], s["node_code"])),
    })
    return result
