"""
Calcul de facture (Rôle 2).

Principe : chaque mesure GRID_NET_KW (une toutes les 15 minutes) est une puissance en kW.
  énergie de la mesure (kWh) = puissance (kW) x 0,25 h
  puissance positive = import (on achète au réseau), négative = export (on est racheté)
On range chaque mesure dans la bonne tranche tarifaire (OFFPEAK / DAY / PEAK) selon
l'HEURE LOCALE tunisienne, puis on multiplie par le prix de la tranche.

Choix importants (à pouvoir expliquer en soutenance) :
- Heure locale = UTC+1 toute l'année (docs/contrats_interfaces.md). Les mesures sont
  stockées en UTC, on les convertit avant de choisir la tranche.
- Une tranche peut passer minuit : OFFPEAK 22 -> 6 couvre 22h, 23h, 0h ... 5h.
- Argent en millimes ENTIERS. On calcule avec Decimal (pas de float) et on arrondit
  UNE seule fois par ligne de facture (demi vers le haut). Le total est la somme des
  lignes arrondies : la facture "tombe juste".
- Aucun tarif applicable -> erreur explicite, jamais un montant à 0 silencieux.

Pour écrire un NetMeteringSettlement (Rôle 4) : settlement_amounts(node, start, end) renvoie les montants
avec les noms exacts des champs du modèle ; period_is_complete(...) dit si on peut passer en SETTLED.
"""
from datetime import timedelta, timezone
from decimal import ROUND_HALF_UP, Decimal

from .models import Tariff, TelemetryReading

TUNIS_TZ = timezone(timedelta(hours=1))  # Tunisie : UTC+1, sans changement d'heure
STEP = timedelta(minutes=15)  # un pas de télémétrie
STEP_HOURS = Decimal("0.25")
BAND_ORDER = {"OFFPEAK": 0, "DAY": 1, "PEAK": 2}


class BillingError(Exception):
    """La facture ne peut pas être calculée (ex. aucun tarif applicable)."""


def band_covers_hour(start_hour, end_hour, hour):
    """Vrai si l'heure (0-23) est dans la tranche [start_hour, end_hour). Gère le passage de minuit."""
    if start_hour < end_hour:
        return start_hour <= hour < end_hour
    return hour >= start_hour or hour < end_hour  # ex. 22 -> 6


def find_tariff(tariffs, local_moment):
    """Tarif applicable à cet instant local : bonne tranche, valide ce jour-là (le plus récent gagne)."""
    jour = local_moment.date()
    candidats = [
        t
        for t in tariffs
        if band_covers_hour(t.start_hour, t.end_hour, local_moment.hour)
        and t.valid_from <= jour
        and (t.valid_to is None or jour <= t.valid_to)
    ]
    if not candidats:
        raise BillingError(
            f"Aucun tarif applicable le {jour.isoformat()} à {local_moment.hour:02d}h (heure locale)."
        )
    return max(candidats, key=lambda t: (t.valid_from, t.pk))


def _millimes(montant):
    """Arrondit à l'entier le plus proche (0,5 vers le haut) : des millimes entiers."""
    return int(montant.quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def _kwh(energie):
    return float(energie.quantize(Decimal("0.001")))


def compute_bill(node, start, end):
    """
    Facture d'un nœud pour la période [start, end[ (datetimes avec fuseau).
    Renvoie un dictionnaire prêt à être renvoyé en JSON.
    """
    tariffs = list(Tariff.objects.all())
    mesures = (
        TelemetryReading.objects.filter(
            node=node,
            metric_type=TelemetryReading.MetricType.GRID_NET_KW,
            timestamp__gte=start,
            timestamp__lt=end,
        )
        .order_by("timestamp")
        .values_list("timestamp", "value")
    )

    par_tarif = {}
    nombre = 0
    for instant, kw in mesures:
        nombre += 1
        tarif = find_tariff(tariffs, instant.astimezone(TUNIS_TZ))
        energie = Decimal(str(kw)) * STEP_HOURS
        ligne = par_tarif.setdefault(tarif.pk, {"tariff": tarif, "import": Decimal(0), "export": Decimal(0)})
        if energie >= 0:
            ligne["import"] += energie
        else:
            ligne["export"] += -energie

    lignes = []
    for ligne in sorted(
        par_tarif.values(), key=lambda x: (BAND_ORDER.get(x["tariff"].time_band, 9), x["tariff"].valid_from)
    ):
        t = ligne["tariff"]
        lignes.append(
            {
                "tariff_id": t.pk,
                "time_band": t.time_band,
                "import_kwh": _kwh(ligne["import"]),
                "export_kwh": _kwh(ligne["export"]),
                "buy_price_millimes_kwh": t.buy_price_millimes_kwh,
                "sell_price_millimes_kwh": t.sell_price_millimes_kwh,
                "import_cost_millimes": _millimes(ligne["import"] * t.buy_price_millimes_kwh),
                "export_credit_millimes": _millimes(ligne["export"] * t.sell_price_millimes_kwh),
            }
        )

    total_cout = sum(l["import_cost_millimes"] for l in lignes)
    total_credit = sum(l["export_credit_millimes"] for l in lignes)
    return {
        "node_code": node.node_code,
        "period_start": start.astimezone(timezone.utc).isoformat(),
        "period_end": end.astimezone(timezone.utc).isoformat(),
        "timezone_for_tariff_bands": "UTC+01:00",
        "readings_count": nombre,
        "expected_readings": int((end - start) // STEP),
        "lines": lignes,
        "total_import_kwh": round(sum(l["import_kwh"] for l in lignes), 3),
        "total_export_kwh": round(sum(l["export_kwh"] for l in lignes), 3),
        "total_import_cost_millimes": total_cout,
        "total_export_credit_millimes": total_credit,
        "net_amount_millimes": total_cout - total_credit,  # négatif = la personne est créditée
    }


def settlement_amounts(node, start, end):
    """
    Montants d'un NetMeteringSettlement, avec EXACTEMENT les noms des champs du modèle (Semaine 3).

    Pour le Rôle 4, qui écrit la table (décision « qui écrit quoi », docs/models.md) :

        NetMeteringSettlement.objects.update_or_create(
            node=node, period_start=start, period_end=end,
            defaults={**settlement_amounts(node, start, end), "status": statut},
        )

    - net_amount_millimes = import_cost_millimes - export_credit_millimes : la contrainte en base est respectée.
    - Période sans mesure (fenêtre planifiée du lendemain) : tout à 0 ; on recalcule plus tard avec la même
      fonction (update_or_create sur la même clé, donc sans doublon).
    - Lève BillingError si une mesure n'a aucun tarif applicable.
    """
    bill = compute_bill(node, start, end)
    return {
        "imported_kwh": bill["total_import_kwh"],
        "exported_kwh": bill["total_export_kwh"],
        "import_cost_millimes": bill["total_import_cost_millimes"],
        "export_credit_millimes": bill["total_export_credit_millimes"],
        "net_amount_millimes": bill["net_amount_millimes"],
    }


def period_is_complete(node, start, end):
    """Vrai si toutes les mesures GRID_NET_KW de la période sont arrivées : le règlement peut passer en SETTLED."""
    arrivees = TelemetryReading.objects.filter(
        node=node, metric_type=TelemetryReading.MetricType.GRID_NET_KW, timestamp__gte=start, timestamp__lt=end
    ).count()
    return arrivees >= int((end - start) // STEP)