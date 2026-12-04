"""
prove_green_origin (Rôle 5) : preuve zero-knowledge (Groth16) que green_kwh <= quota_kwh.

Signature figée par docs/contrats_interfaces.md §2.3.

Le circuit contracts/zk/green_origin.circom prouve, sans révéler green_wh ni le sel :
  1. commitment = Poseidon(green_wh, node_hash, period_start, period_end, salt)
  2. green_wh <= quota_wh
  3. co2_grams = floor(green_wh x facteur_mg / 1e6)   (tokens carbone à émettre)
Le contrat TuniSovereignLedger vérifie la preuve avec Groth16Verifier avant d'émettre.

Limite à connaître (voir contracts/ZK_DESIGN.md §4) : co2_avoided_g est public, puisque c'est le montant
du token. green_kwh s'en déduit donc à ~2 Wh près (co2 / facteur). La PREUVE est zero-knowledge, mais
le SYSTÈME révèle green_kwh dès qu'il émet des tokens. public_inputs le dit : "green_kwh_derivable_from_co2".
"""
from contracts import ledger_codec as codec
from contracts.carbon_credits import co2_grams, factor_mg_per_kwh, get_emission_factor_kg_per_kwh
from contracts.zk_runner import ZKProofError, groth16_prove


class BoundViolationError(ValueError):
    """green_kwh > quota_kwh : aucune preuve ne peut exister (le circuit est insatisfiable)."""


def prove_green_origin(node_code: str, period_start: str, period_end: str, green_kwh: float, quota_kwh: float) -> dict:
    # --- Entrées --------------------------------------------------------------------------
    green_wh = codec.kwh_to_wh(green_kwh, "green_kwh")
    quota_wh = codec.kwh_to_wh(quota_kwh, "quota_kwh")
    start_ts = codec.parse_utc_timestamp(period_start, "period_start")
    end_ts = codec.parse_utc_timestamp(period_end, "period_end")
    if end_ts <= start_ts:
        raise ValueError(f"period_end ({period_end}) doit être après period_start ({period_start})")

    # Contrôle anticipé (message clair) : de toute façon le circuit n'admet aucune preuve dans ce cas.
    if green_kwh > quota_kwh or green_wh > quota_wh:
        raise BoundViolationError(f"green_kwh ({green_kwh}) dépasse quota_kwh ({quota_kwh}) : preuve refusée")

    # --- Carbone : refuse si GRID_EMISSION_FACTOR_KG_CO2_PER_KWH est absent ------------------
    factor_mg = factor_mg_per_kwh(get_emission_factor_kg_per_kwh())
    if factor_mg >= 2**32:
        raise ValueError("facteur d'émission trop grand pour le circuit")

    # --- Preuve Groth16 ------------------------------------------------------------------
    node_hash = codec.node_hash_field(node_code)
    salt = codec.derive_salt(codec.salt_secret_key(), node_hash, start_ts, end_ts, green_wh)
    result = groth16_prove(green_wh, salt, node_hash, start_ts, end_ts, quota_wh, factor_mg)
    signals, proof = result["signals"], result["proof"]
    if signals["co2_grams"] != co2_grams(green_wh, factor_mg):
        raise ZKProofError("co2_grams du circuit différent du calcul Python")

    public_inputs = {
        "scheme": codec.SCHEME,
        "proof_type": "groth16-bn254",
        "is_zero_knowledge": True,
        "green_kwh_derivable_from_co2": True,  # voir ZK_DESIGN.md §4 : le montant public révèle green_kwh
        "trusted_setup": "local-single-party",  # cérémonie locale : insuffisante en production
        "node_code": node_code,
        "node_hash": codec.to_hex32(node_hash),
        "period_start": period_start,
        "period_end": period_end,
        "period_start_ts": start_ts,
        "period_end_ts": end_ts,
        "quota_kwh": quota_wh / 1000,
        "quota_wh": quota_wh,
        "emission_factor_kg_per_kwh": factor_mg / 1_000_000,
        "emission_factor_mg_per_kwh": factor_mg,
        "co2_avoided_g": signals["co2_grams"],
        "bound_ok": True,
        # Entiers en chaînes : > 2^53, ils perdraient leur précision dans un lecteur JSON JavaScript.
        "proof": {
            "a": [str(x) for x in proof["a"]],
            "b": [[str(x) for x in row] for row in proof["b"]],
            "c": [str(x) for x in proof["c"]],
        },
    }
    return {
        "commitment_hash": codec.to_hex32(signals["commitment"]),
        "public_inputs": public_inputs,
        # Données PRIVÉES : à ne jamais copier dans public_inputs_json ni sur la chaîne.
        # Inutile de les stocker : le sel est re-dérivable (voir ledger_codec.derive_salt).
        "private_opening": {"green_wh": green_wh, "salt": str(salt)},
        # Champs prêts pour CarbonCredit.objects.create(settlement=..., **resultat["carbon_credit"]).
        "carbon_credit": {
            "green_kwh": green_wh / 1000,
            "co2_avoided_kg": signals["co2_grams"] / 1000,
            "emission_factor_kg_per_kwh": factor_mg / 1_000_000,
        },
    }


def verify_opening(commitment_hash: str, public_inputs: dict, green_wh: int, salt: int) -> bool:
    """Ouverture sélective pour un auditeur, hors chaîne : vrai si (green_wh, salt) ouvre ce commitment.
    Recalcule le Poseidon via le circuit (aucune donnée n'est envoyée à un nœud RPC)."""
    try:
        signals = groth16_prove(
            green_wh, int(salt), int(public_inputs["node_hash"], 16), int(public_inputs["period_start_ts"]),
            int(public_inputs["period_end_ts"]), int(public_inputs["quota_wh"]),
            int(public_inputs["emission_factor_mg_per_kwh"]),
        )["signals"]
    except ZKProofError:
        return False  # ex. green_wh > quota_wh : ne peut pas être l'ouverture d'un règlement valide
    return codec.to_hex32(signals["commitment"]) == commitment_hash.lower() and (
        signals["co2_grams"] == int(public_inputs["co2_avoided_g"])
    )
