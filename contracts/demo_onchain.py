"""
Démonstration on-chain du Rôle 5 (segment vidéo 5:00–6:15 de livrables/script_video.md).

Deux usages :

1. Vérifier le reçu écrit par l'agent (après `docker compose run --rm simulate`) :
       docker compose exec web python contracts/demo_onchain.py --latest
   ou pour un reçu précis :
       docker compose exec web python contracts/demo_onchain.py --tx 0x<tx_hash> --commitment 0x<commitment>
   Affiche : ce que la base contient (reçu, règlement, crédit carbone), puis la vérification indépendante
   sur la chaîne (7 contrôles, dont la preuve Groth16 revérifiée par le contrat), puis ce qui est
   zero-knowledge et ce qui ne l'est pas.

2. Dérouler toute la chaîne du Rôle 5 sans l'agent (aucune base nécessaire, seulement Anvil) :
       docker compose exec web python contracts/demo_onchain.py --full
   Étapes : preuve Groth16 → tentative de fraude (CO2 gonflé) refusée sans émission → règlement →
   vérification 7/7 → nouvel essai idempotent → ouverture sélective pour un auditeur → green > quota refusé.
   Chaque lancement utilise une période nouvelle (à la minute près) : il ne touche pas aux règlements de l'agent.

Option --json : rapport complet en JSON (pour le README ou un test). Code de sortie 0 si tout est vérifié.
"""
import argparse
import json
import os
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

try:  # hors Docker : lire le .env de la racine s'il existe (dans Docker, Compose l'a déjà chargé)
    from dotenv import load_dotenv

    load_dotenv(ROOT / ".env")
except ImportError:
    pass

from contracts import ledger_codec as codec  # noqa: E402
from contracts.verify_tx import verify_settlement_tx  # noqa: E402
from contracts.web3_zk_client import LedgerError, connect, resolve_ledger, settle_on_chain  # noqa: E402

CHECK_LABELS = {
    "tx_succeeded": "Transaction réussie (status 1)",
    "sent_to_ledger": "Envoyée au contrat TuniSovereignLedger",
    "settlement_event": "Événement GreenOriginSettled émis",
    "carbon_matches_settlement": "Tokens TSCO2 émis = CO2 du règlement",
    "still_settled_in_contract": "Commitment toujours réglé dans le contrat",
    "groth16_proof_valid": "Preuve Groth16 revérifiée par le vérificateur on-chain",
    "commitment_matches_db": "Commitment identique à celui attendu (base ou prouveur)",
}

QUIET = False


def say(text: str = "") -> None:
    if not QUIET:
        print(text, flush=True)


def title(text: str) -> None:
    say()
    say(f"=== {text} " + "=" * max(0, 70 - len(text)))


def short(value: str, keep: int = 10) -> str:
    value = str(value)
    return value if len(value) <= 2 * keep + 2 else f"{value[:keep + 2]}…{value[-keep:]}"


def print_report(report: dict) -> None:
    for key, ok in report["checks"].items():
        say(f"  [{'OK' if ok else 'ÉCHEC'}] {CHECK_LABELS.get(key, key)}")
    passed = sum(report["checks"].values())
    say(f"  → {passed} contrôle(s) sur {len(report['checks'])} ; vérifié : {'OUI' if report['is_verified'] else 'NON'}")
    for error in report.get("errors", []):
        say(f"  ! {error}")
    if report.get("settlement"):
        s = report["settlement"]
        say(f"  Bloc {report.get('block_number')} ({report.get('confirmations')} confirmations), "
            f"réseau {report.get('network_name')}, contrat {short(report.get('contract_address', ''))}")
        say(f"  Tokens TSCO2 émis : {report['carbon_minted_g']} g = {report['carbon_minted_g'] / 1000:.3f} kg de CO2 évité")
        say(f"  Quota public : {s['quota_kwh']} kWh ; facteur : {s['emission_factor_kg_per_kwh']} kg CO2/kWh ; "
            f"bénéficiaire : {short(s['beneficiary'])}")


def zk_summary(co2_g: int, factor_kg: float) -> dict:
    """Ce qu'un observateur de la chaîne peut déduire (ZK_DESIGN.md §4, limite 1)."""
    derived_kwh = co2_g / 1000 / factor_kg if factor_kg else None
    title("Ce qui est zero-knowledge, et ce qui ne l'est pas")
    say("  Prouvé sans révéler green_kwh ni le sel : green ≤ quota, commitment bien formé, CO2 = green × facteur.")
    say("  Limite 1 : le montant de tokens est public → green_kwh ≈ CO2 / facteur"
        + (f" = {derived_kwh:.3f} kWh (à ~2 Wh près)." if derived_kwh is not None else "."))
    say("  Limite 2 : cérémonie Groth16 locale, un seul participant (\"trusted_setup\": \"local-single-party\").")
    say("  Le nœud n'est qu'un pseudonyme (keccak du code, retrouvable parmi ~10 codes).")
    return {"green_kwh_derivable_kwh": derived_kwh, "trusted_setup": "local-single-party"}


# ---------------------------------------------------------------------------
# Mode 1 : reçu écrit par l'agent
# ---------------------------------------------------------------------------
def latest_receipt_from_db() -> dict:
    import django

    sys.path.insert(0, str(ROOT / "backend"))
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
    django.setup()
    from tunisovereign_core.models import OnChainZKReceipt

    receipt = OnChainZKReceipt.objects.select_related("agent_execution").order_by("-created_at", "-id").first()
    if receipt is None:
        raise SystemExit("Aucun OnChainZKReceipt en base : lancer d'abord `docker compose run --rm simulate`.")
    info = {
        "tx_hash": receipt.tx_hash,
        "zk_commitment_hash": receipt.zk_commitment_hash,
        "block_number": receipt.block_number,
        "network_name": receipt.network_name,
        "is_verified_on_chain": receipt.is_verified_on_chain,
        "agent_execution": f"{receipt.agent_execution_id} [{receipt.agent_execution.status}]",
        "node_code": receipt.public_inputs_json.get("node_code"),
        "period": f"{receipt.public_inputs_json.get('period_start')} → {receipt.public_inputs_json.get('period_end')}",
        "private_opening_stored": "private_opening" in receipt.public_inputs_json
        or "salt" in json.dumps(receipt.public_inputs_json),
    }
    settlement = getattr(receipt, "settlement", None)
    if settlement is not None:
        info["settlement"] = f"n° {settlement.id} {settlement.status}, net {settlement.net_amount_millimes} millimes"
        credit = getattr(settlement, "carbon_credit", None)
        if credit is not None:
            info["carbon_credit"] = {"green_kwh": credit.green_kwh, "co2_avoided_kg": credit.co2_avoided_kg,
                                     "emission_factor_kg_per_kwh": credit.emission_factor_kg_per_kwh}
    return info


def demo_receipt(tx_hash: str, commitment: str | None, db_info: dict | None) -> dict:
    result = {"mode": "receipt", "db": db_info}
    if db_info:
        title("1. Ce que l'agent a écrit en base (PostgreSQL)")
        say(f"  Exécution de l'agent : {db_info['agent_execution']} ; nœud {db_info['node_code']} ; {db_info['period']}")
        say(f"  Reçu : tx_hash {short(db_info['tx_hash'])}, bloc {db_info['block_number']}, {db_info['network_name']}")
        say(f"  Commitment : {short(db_info['zk_commitment_hash'])}")
        if "settlement" in db_info:
            say(f"  Règlement net-metering : {db_info['settlement']}")
        if "carbon_credit" in db_info:
            c = db_info["carbon_credit"]
            say(f"  Crédit carbone : {c['green_kwh']} kWh × {c['emission_factor_kg_per_kwh']} = {c['co2_avoided_kg']} kg CO2")
        say(f"  Secret (sel, green_wh brut) stocké dans public_inputs_json : "
            f"{'OUI (anomalie !)' if db_info['private_opening_stored'] else 'non'}")

    title(("2. " if db_info else "") + "Vérification indépendante sur la chaîne (ne lit pas la base)")
    report = verify_settlement_tx(tx_hash, expected_commitment=commitment)
    print_report(report)
    result["verification"] = report
    if report.get("settlement"):
        result["zk"] = zk_summary(report["carbon_minted_g"], report["settlement"]["emission_factor_kg_per_kwh"])
    result["ok"] = bool(report["is_verified"])
    return result


# ---------------------------------------------------------------------------
# Mode 2 : toute la chaîne du Rôle 5, sans l'agent
# ---------------------------------------------------------------------------
def demo_full(node_code: str, green_kwh: float, quota_kwh: float, start: datetime, hours: int) -> dict:
    from agent.skills.zk_origin_prover import BoundViolationError, prove_green_origin, verify_opening

    period_start = start.isoformat().replace("+00:00", "Z")
    period_end = (start + timedelta(hours=hours)).isoformat().replace("+00:00", "Z")
    w3 = connect()
    ledger = resolve_ledger(w3)
    steps: dict = {"mode": "full", "node_code": node_code, "period_start": period_start, "period_end": period_end}

    title("1. Preuve zero-knowledge (Groth16, circuit green_origin)")
    say(f"  Entrée secrète : {green_kwh} kWh verts pour {node_code}, {period_start} → {period_end}")
    t0 = time.perf_counter()
    proof = prove_green_origin(node_code, period_start, period_end, green_kwh, quota_kwh)
    public = proof["public_inputs"]
    steps["prove_seconds"] = round(time.perf_counter() - t0, 2)
    say(f"  Preuve générée en {steps['prove_seconds']} s ; commitment {short(proof['commitment_hash'])}")
    say(f"  Signaux publics : co2 = {public['co2_avoided_g']} g, quota = {public['quota_wh']} Wh, "
        f"facteur = {public['emission_factor_mg_per_kwh']} mg/kWh, nœud haché {short(public['node_hash'])}")
    say(f"  green_kwh absent des entrées publiques : {'green_kwh' not in public and 'green_wh' not in public}")
    say("  private_opening (green_wh, sel) reste chez le prouveur : jamais envoyé ni stocké")
    steps["commitment_hash"] = proof["commitment_hash"]
    steps["co2_avoided_g"] = public["co2_avoided_g"]

    # CO2 doublé : reste sous la borne publique quota × facteur (tant que green ≤ quota / 2), donc c'est
    # bien la preuve Groth16 qui refuse (InvalidProof). Au-delà de la borne, le contrat refuse plus tôt
    # avec BoundViolated (défense en profondeur) : refus aussi, mais pour une autre raison.
    title("2. Tentative de fraude : CO2 doublé avec la même preuve")
    supply_before = ledger.functions.totalSupply().call()
    try:
        settle_on_chain(proof["commitment_hash"], dict(public, co2_avoided_g=public["co2_avoided_g"] * 2))
        steps["tamper_rejected"], steps["tamper_reason"] = False, None
        say("  ÉCHEC : la transaction falsifiée a été acceptée")
    except LedgerError as error:
        steps["tamper_rejected"] = True
        steps["tamper_reason"] = next((n for n in ("InvalidProof", "BoundViolated") if n in str(error)), str(error))
        say(f"  {error}")
    steps["tamper_minted_nothing"] = ledger.functions.totalSupply().call() == supply_before
    say(f"  Aucun token émis : {steps['tamper_minted_nothing']}")

    title("3. Règlement on-chain (TuniSovereignLedger.settleGreenOrigin)")
    settled = settle_on_chain(proof["commitment_hash"], public)
    token = settled["carbon_token"]
    say(f"  tx_hash {settled['tx_hash']}")
    say(f"  Bloc {settled['block_number']}, {settled['network_name']}, contrat {short(settled['contract_address'])}")
    say(f"  Tokens {token['symbol']} émis : {token['minted_g']} g = {token['co2_avoided_kg']} kg de CO2 évité "
        f"→ {short(token['beneficiary'])}")
    steps["settlement"] = {k: settled[k] for k in ("tx_hash", "block_number", "network_name", "is_verified",
                                                   "already_settled", "contract_address")}
    steps["carbon_token"] = token

    title("4. Vérification indépendante (comme l'onglet « Transactions on-chain » du dashboard)")
    report = verify_settlement_tx(settled["tx_hash"], expected_commitment=proof["commitment_hash"])
    print_report(report)
    steps["verification"] = report

    title("5. Nouvel essai identique (nouvelle preuve, même commitment)")
    supply = ledger.functions.totalSupply().call()
    retry_proof = prove_green_origin(node_code, period_start, period_end, green_kwh, quota_kwh)
    retry = settle_on_chain(retry_proof["commitment_hash"], retry_proof["public_inputs"])
    steps["retry_idempotent"] = (retry["already_settled"] and retry["tx_hash"] == settled["tx_hash"]
                                 and ledger.functions.totalSupply().call() == supply)
    say(f"  already_settled = {retry['already_settled']}, même tx_hash : {retry['tx_hash'] == settled['tx_hash']}, "
        f"aucune double émission : {ledger.functions.totalSupply().call() == supply}")

    title("6. Ouverture sélective pour un auditeur (hors chaîne)")
    opening = proof["private_opening"]
    good = verify_opening(proof["commitment_hash"], public, opening["green_wh"], int(opening["salt"]))
    bad = verify_opening(proof["commitment_hash"], public, opening["green_wh"] + 1000, int(opening["salt"]))
    steps["opening_ok"], steps["opening_wrong_value_rejected"] = good, not bad
    say(f"  Valeur révélée {opening['green_wh'] / 1000} kWh ouvre le commitment : {good}")
    say(f"  Valeur mensongère (+1 kWh) refusée : {not bad}")

    title("7. Production supérieure au quota")
    try:
        prove_green_origin(node_code, period_start, period_end, quota_kwh + 1, quota_kwh)
        steps["bound_violation_refused"] = False
        say("  ÉCHEC : preuve produite pour green > quota")
    except BoundViolationError as error:
        steps["bound_violation_refused"] = True
        say(f"  Refusée : {error} (le circuit est de toute façon insatisfiable)")

    steps["zk"] = zk_summary(public["co2_avoided_g"], public["emission_factor_kg_per_kwh"])
    steps["total_supply_g"] = ledger.functions.totalSupply().call()
    steps["settlement_count"] = ledger.functions.settlementCount().call()
    say(f"\n  Registre : {steps['settlement_count']} règlement(s), {steps['total_supply_g']} g de TSCO2 en circulation")
    steps["ok"] = all((steps["tamper_rejected"], steps["tamper_minted_nothing"], report["is_verified"],
                       steps["retry_idempotent"], steps["opening_ok"], steps["opening_wrong_value_rejected"],
                       steps["bound_violation_refused"]))
    title("Résultat : " + ("tout est vérifié" if steps["ok"] else "AU MOINS UN CONTRÔLE EN ÉCHEC"))
    return steps


def main(argv=None) -> int:
    global QUIET
    parser = argparse.ArgumentParser(description="Démonstration on-chain du Rôle 5 (preuve ZK, règlement, tokens)")
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--latest", action="store_true", help="vérifie le dernier reçu écrit par l'agent (base Django)")
    mode.add_argument("--tx", help="vérifie ce tx_hash")
    mode.add_argument("--full", action="store_true", help="déroule toute la chaîne du Rôle 5 sans l'agent")
    parser.add_argument("--commitment", help="avec --tx : zk_commitment_hash attendu (celui de la base)")
    parser.add_argument("--node", default="TOZ-001")
    parser.add_argument("--green-kwh", type=float, default=30.0)
    parser.add_argument("--quota-kwh", type=float, default=120.0)
    parser.add_argument("--hours", type=int, default=2)
    parser.add_argument("--start", help="début de période ISO 8601 UTC (défaut : demain, à la minute près)")
    parser.add_argument("--json", action="store_true", help="affiche le rapport JSON au lieu du récit")
    options = parser.parse_args(argv)
    QUIET = options.json

    if options.full:
        start = (datetime.fromisoformat(options.start.replace("Z", "+00:00")) if options.start else
                 datetime.now(timezone.utc).replace(second=0, microsecond=0) + timedelta(days=1))
        result = demo_full(options.node, options.green_kwh, options.quota_kwh, start, options.hours)
    elif options.latest:
        db_info = latest_receipt_from_db()
        result = demo_receipt(db_info["tx_hash"], db_info["zk_commitment_hash"], db_info)
    else:
        result = demo_receipt(options.tx, options.commitment, None)

    if options.json:
        print(json.dumps(result, indent=2, ensure_ascii=False, default=str))
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
