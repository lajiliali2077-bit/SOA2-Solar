"""
Crédits carbone (Rôle 5) : CO2 évité = kWh verts x facteur d'émission du réseau.

Le facteur vient UNIQUEMENT de la variable d'environnement GRID_EMISSION_FACTOR_KG_CO2_PER_KWH
(.env à la racine, ou environnement du conteneur). Aucune valeur par défaut : si elle est absente
ou invalide, on REFUSE de calculer (EmissionFactorError). Un crédit carbone calculé avec un
facteur inventé serait pire qu'aucun crédit.

Unités entières utilisées on-chain (pas de float dans le contrat) :
    green_wh            = round(green_kwh x 1000)
    factor_mg_per_kwh   = round(facteur_kg x 1e6)          ex. 0,468 kg/kWh -> 468 000 mg/kWh
    co2_grams           = floor(green_wh x factor_mg / 1e6) = tokens TSCO2 émis (1 unité = 1 g)
Les valeurs écrites en base (CarbonCredit) sont dérivées de ces entiers, pour que la base
et la blockchain disent exactement la même chose.
"""
import math
import os

from contracts import ledger_codec  # noqa: F401  (charge .env)

ENV_VAR = "GRID_EMISSION_FACTOR_KG_CO2_PER_KWH"
# Garde-fou : les réseaux électriques réels sont entre ~0 et ~1,2 kg CO2/kWh.
# Au-delà de 2, c'est presque sûrement une erreur d'unité (g au lieu de kg).
MAX_PLAUSIBLE_FACTOR = 2.0


class EmissionFactorError(RuntimeError):
    """Facteur d'émission absent ou invalide : le calcul carbone est refusé."""


def get_emission_factor_kg_per_kwh() -> float:
    raw = os.environ.get(ENV_VAR, "").strip()
    if not raw:
        raise EmissionFactorError(
            f"{ENV_VAR} est absent : calcul du CO2 évité refusé. "
            "Ajoutez la valeur validée par l'équipe (avec sa source) dans .env."
        )
    try:
        factor = float(raw)
    except ValueError:
        raise EmissionFactorError(f"{ENV_VAR}={raw!r} n'est pas un nombre") from None
    if not math.isfinite(factor) or factor <= 0 or factor > MAX_PLAUSIBLE_FACTOR:
        raise EmissionFactorError(
            f"{ENV_VAR}={raw!r} hors de ]0 ; {MAX_PLAUSIBLE_FACTOR}] kg CO2/kWh (erreur d'unité ?)"
        )
    return factor


def factor_mg_per_kwh(factor_kg_per_kwh: float) -> int:
    return int(round(factor_kg_per_kwh * 1_000_000))


def co2_grams(green_wh: int, factor_mg: int) -> int:
    """Identique au contrat : floor(greenWh x facteur_mg / 1e6)."""
    return (green_wh * factor_mg) // 1_000_000


def compute_carbon_credit(green_kwh: float) -> dict:
    """Champs prêts pour CarbonCredit (hors `settlement`) :
    CarbonCredit.objects.create(settlement=reglement, **compute_carbon_credit(green_kwh))"""
    factor_mg = factor_mg_per_kwh(get_emission_factor_kg_per_kwh())
    green_wh = ledger_codec.kwh_to_wh(green_kwh, "green_kwh")
    return {
        "green_kwh": green_wh / 1000,
        "co2_avoided_kg": co2_grams(green_wh, factor_mg) / 1000,
        "emission_factor_kg_per_kwh": factor_mg / 1_000_000,  # facteur réellement utilisé (précision 1 mg)
    }
