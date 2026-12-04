"""
prove_green_origin (Rôle 5) : STUB.

Signature figée par docs/contrats_interfaces.md §2.3. La vraie version la remplacera
sans changer la signature. Le résultat porte "stub": True : ne jamais le présenter
comme une preuve réelle en démonstration.
"""
import hashlib


def prove_green_origin(node_code: str, period_start: str, period_end: str, green_kwh: float, quota_kwh: float) -> dict:
    if green_kwh < 0 or quota_kwh < 0:
        raise ValueError("green_kwh et quota_kwh doivent être >= 0")
    if green_kwh > quota_kwh:
        raise ValueError(f"green_kwh ({green_kwh}) dépasse quota_kwh ({quota_kwh}) : preuve impossible")
    empreinte = hashlib.sha256(f"stub|{node_code}|{period_start}|{period_end}|{green_kwh}".encode()).hexdigest()
    return {
        "commitment_hash": "0x" + empreinte,
        "public_inputs": {  # green_kwh n'apparaît pas ici
            "node_code": node_code,
            "period_start": period_start,
            "period_end": period_end,
            "quota_kwh": quota_kwh,
            "bound_ok": True,
        },
        "stub": True,
    }
