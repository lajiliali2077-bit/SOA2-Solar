"""
Tests de optimize_pump_schedule (Rôle 4), SANS base de données : on teste le calcul pur
plan_pump_schedule avec des prévisions synthétiques dont le résultat est connu d'avance.

Lancement depuis la racine du dépôt :
    python -m unittest agent.skills.test_pump_optimizer -v
"""
import unittest
from datetime import datetime, timedelta, timezone

from agent.skills import pump_optimizer as po

UTC = timezone.utc
START = datetime(2026, 11, 16, 0, 0, tzinfo=UTC)
CONTRACT_KEYS = {"feasible", "peak_pct_before", "peak_pct_after", "schedules"}
SCHEDULE_KEYS = {"node_code", "start", "end", "planned_kw"}
TOZEUR_PUMPS = [("TOZ-001", 15.0), ("TOZ-002", 11.0)]   # comme en base
CAPACITY = 45.0                                           # Feeder-TOZ-01


def forecast(load_of, start=START, horizon=24):
    """Prévision au format du contrat 2.1 ; load_of(heure UTC) -> charge nette kW."""
    hourly = []
    for i in range(horizon):
        hour = start + timedelta(hours=i)
        hourly.append({"hour": hour.isoformat(), "load_kw": load_of(hour.hour), "generation_kw": 0.0})
    peak = max(p["load_kw"] for p in hourly)
    return {"feeder_id": 1, "horizon_hours": horizon, "hourly": hourly,
            "peak_kw": peak, "peak_pct": round(peak / CAPACITY * 100, 1),
            "forecasted_deficit_24h_kwh": 0.0}


def tozeur_day(hour):
    """Profil type Tozeur : surcharge à 18h et 19h UTC (19h-20h30 locale), creux à midi (soleil)."""
    if hour in (18, 19):
        return 44.1                     # 98 % de 45 kW : pompes + charge du soir
    if 9 <= hour < 14:
        return 5.0                      # le solaire couvre presque tout
    return 15.0


class ContractTests(unittest.TestCase):
    def test_result_and_schedules_have_exactly_the_contract_keys(self):
        result = po.plan_pump_schedule(TOZEUR_PUMPS, CAPACITY, forecast(tozeur_day))
        self.assertEqual(set(result), CONTRACT_KEYS)
        self.assertTrue(result["schedules"])
        for schedule in result["schedules"]:
            self.assertEqual(set(schedule), SCHEDULE_KEYS)

    def test_real_version_flag(self):
        self.assertFalse(po.IS_STUB)


class TozeurOverloadTests(unittest.TestCase):
    def setUp(self):
        self.result = po.plan_pump_schedule(TOZEUR_PUMPS, CAPACITY, forecast(tozeur_day))

    def test_peak_goes_under_92_percent(self):
        self.assertEqual(self.result["peak_pct_before"], 98.0)
        self.assertLessEqual(self.result["peak_pct_after"], po.PEAK_LIMIT_PCT)
        self.assertTrue(self.result["feasible"])

    def test_every_pump_is_scheduled_once_with_its_power(self):
        planned = {s["node_code"]: s["planned_kw"] for s in self.result["schedules"]}
        self.assertEqual(planned, dict(TOZEUR_PUMPS))

    def test_schedules_stay_in_solar_window_utc(self):
        for s in self.result["schedules"]:
            start, end = datetime.fromisoformat(s["start"]), datetime.fromisoformat(s["end"])
            self.assertEqual(start.utcoffset(), timedelta(0))           # UTC
            self.assertGreaterEqual(start.hour, 9)
            self.assertLessEqual(end, start.replace(hour=14, minute=0))  # fin <= 14h UTC
            self.assertEqual(end - start, timedelta(hours=2))            # 2 h de surcharge déplacées

    def test_pumps_are_staggered_not_started_together(self):
        starts = {s["start"] for s in self.result["schedules"]}
        self.assertEqual(len(starts), 2)


class NothingToDoTests(unittest.TestCase):
    def test_no_overload_returns_no_schedule(self):
        result = po.plan_pump_schedule(TOZEUR_PUMPS, CAPACITY, forecast(lambda h: 20.0))
        self.assertEqual(result["schedules"], [])
        self.assertTrue(result["feasible"])
        self.assertEqual(result["peak_pct_before"], result["peak_pct_after"])

    def test_feeder_without_pump_is_not_feasible_when_overloaded(self):
        result = po.plan_pump_schedule([], CAPACITY, forecast(tozeur_day))
        self.assertFalse(result["feasible"])
        self.assertEqual(result["schedules"], [])


class InfeasibleTests(unittest.TestCase):
    def test_overload_not_caused_by_pumps_stays_infeasible(self):
        # 44 kW à 18h-19h mais une seule petite pompe : la retirer ne suffit pas.
        result = po.plan_pump_schedule([("X-1", 2.0)], CAPACITY, forecast(tozeur_day))
        self.assertGreater(result["peak_pct_after"], po.PEAK_LIMIT_PCT)
        self.assertFalse(result["feasible"])

    def test_forecast_without_solar_window_is_infeasible(self):
        short = forecast(tozeur_day, start=START + timedelta(hours=15), horizon=6)  # 15h-20h UTC
        result = po.plan_pump_schedule(TOZEUR_PUMPS, CAPACITY, short)
        self.assertFalse(result["feasible"])
        self.assertEqual(result["schedules"], [])


class WindowChoiceTests(unittest.TestCase):
    def test_uses_next_day_window_when_forecast_starts_in_the_evening(self):
        evening = START + timedelta(hours=17)  # prévision lancée à 17h UTC, comme par l'agent
        result = po.plan_pump_schedule(TOZEUR_PUMPS, CAPACITY, forecast(tozeur_day, start=evening))
        self.assertTrue(result["feasible"])
        for s in result["schedules"]:
            self.assertTrue(s["start"].startswith("2026-11-17"))

    def test_accepts_z_suffix_timestamps(self):
        fc = forecast(tozeur_day)
        for p in fc["hourly"]:
            p["hour"] = p["hour"].replace("+00:00", "Z")
        self.assertTrue(po.plan_pump_schedule(TOZEUR_PUMPS, CAPACITY, fc)["feasible"])


if __name__ == "__main__":
    unittest.main()
