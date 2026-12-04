"""
Vérification indépendante d'un règlement on-chain à partir de son tx_hash (pour le dashboard, Rôle 3).

Ne fait PAS confiance à la base : relit la blockchain et contrôle, un par un :
  1. la transaction existe et a réussi (status 1) ;
  2. elle a été envoyée au contrat TuniSovereignLedger ;
  3. elle a émis GreenOriginSettled (et CarbonCreditMinted si des tokens ont été émis) ;
  4. le contrat considère toujours ce commitment comme réglé (isSettled) ;
  5. la preuve Groth16 contenue dans la transaction est valide (revérifiée par le vérificateur on-chain) ;
  6. (optionnel) le commitment correspond à celui attendu (OnChainZKReceipt.zk_commitment_hash).

Usage en Python (dashboard) :
    from contracts.verify_tx import verify_settlement_tx
    rapport = verify_settlement_tx(receipt.tx_hash, expected_commitment=receipt.zk_commitment_hash)
    st.metric("Vérifié on-chain", "oui" if rapport["is_verified"] else "non"); st.json(rapport)

En ligne de commande, depuis la racine :
    python contracts\\verify_tx.py 0x<tx_hash> [--commitment 0x<hash>]
Code de sortie 0 si vérifié, 1 sinon.
"""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from web3 import Web3  # noqa: E402
from web3.exceptions import TransactionNotFound  # noqa: E402
from web3.logs import DISCARD  # noqa: E402

from contracts import ledger_codec as codec  # noqa: E402
from contracts.web3_zk_client import connect, resolve_ledger, verifier_of  # noqa: E402


def verify_settlement_tx(tx_hash: str, expected_commitment: str | None = None, rpc_url: str | None = None) -> dict:
    report = {"tx_hash": tx_hash, "is_verified": False, "checks": {}, "errors": []}
    checks = report["checks"]

    def fail(message: str) -> dict:
        report["errors"].append(message)
        return report

    try:
        w3 = connect(rpc_url)
        contract = resolve_ledger(w3, auto_deploy=False)
    except Exception as error:  # chaîne injoignable, contrat absent...
        return fail(str(error))
    report.update({"chain_id": w3.eth.chain_id, "network_name": codec.network_name_for(w3.eth.chain_id),
                   "contract_address": contract.address})

    try:
        tx = w3.eth.get_transaction(tx_hash)
        receipt = w3.eth.get_transaction_receipt(tx_hash)
    except (TransactionNotFound, ValueError):
        return fail("Transaction introuvable sur cette chaîne (Anvil redémarré ? mauvais réseau ?)")

    checks["tx_succeeded"] = receipt["status"] == 1
    checks["sent_to_ledger"] = tx["to"] is not None and Web3.to_checksum_address(tx["to"]) == contract.address
    report.update({"block_number": receipt["blockNumber"], "from": tx["from"],
                   "confirmations": w3.eth.block_number - receipt["blockNumber"] + 1})
    block = w3.eth.get_block(receipt["blockNumber"])
    report["block_timestamp"] = block["timestamp"]

    settled = contract.events.GreenOriginSettled().process_receipt(receipt, errors=DISCARD)
    minted = contract.events.CarbonCreditMinted().process_receipt(receipt, errors=DISCARD)
    settled = [e for e in settled if e["address"] == contract.address]
    checks["settlement_event"] = len(settled) == 1
    if not checks["settlement_event"]:
        return fail("Aucun événement GreenOriginSettled du contrat dans cette transaction")

    args = settled[0]["args"]
    commitment = args["commitment"]
    report["settlement"] = {
        "zk_commitment_hash": codec.to_hex32(commitment),
        "period_key": codec.to_hex32(args["periodKey"]),
        "node_hash": codec.to_hex32(args["nodeHash"]),
        "period_start_ts": args["periodStart"],
        "period_end_ts": args["periodEnd"],
        "quota_kwh": args["quotaWh"] / 1000,
        "co2_avoided_kg": args["co2Grams"] / 1000,
        "emission_factor_kg_per_kwh": args["emissionFactorMgPerKwh"] / 1_000_000,
        "beneficiary": args["beneficiary"],
    }
    report["carbon_minted_g"] = sum(e["args"]["co2Grams"] for e in minted if e["address"] == contract.address)
    checks["carbon_matches_settlement"] = report["carbon_minted_g"] == args["co2Grams"]
    checks["still_settled_in_contract"] = bool(contract.functions.isSettled(commitment).call())

    # Attestation : relue dans les données d'appel de la transaction, revérifiée hors chaîne.
    # Preuve Groth16 : relue dans les données d'appel de la transaction, revérifiée par le vérificateur
    # du contrat (appel en lecture, sans transaction). Le dashboard n'a besoin ni de Node ni de snarkjs.
    try:
        _, call_args = contract.decode_function_input(tx["input"])
        p, proof = call_args["p"], call_args["proof"]
        p_tuple = tuple(p.values()) if isinstance(p, dict) else tuple(p)
        proof_tuple = tuple(proof.values()) if isinstance(proof, dict) else tuple(proof)
        signals = contract.functions.publicSignals(p_tuple).call()
        verifier = verifier_of(w3, contract)
        report["verifier_address"] = verifier.address
        checks["groth16_proof_valid"] = bool(verifier.functions.verifyProof(*proof_tuple, signals).call())
    except Exception as error:
        checks["groth16_proof_valid"] = False
        report["errors"].append(f"Preuve illisible : {error}")

    if expected_commitment is not None:
        checks["commitment_matches_db"] = codec.to_hex32(commitment) == expected_commitment.strip().lower()

    report["is_verified"] = all(checks.values())
    if not report["is_verified"]:
        report["errors"].append("Contrôles en échec : " + ", ".join(k for k, ok in checks.items() if not ok))
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Vérifie un règlement TuniSovereignLedger à partir de son tx_hash")
    parser.add_argument("tx_hash")
    parser.add_argument("--commitment", help="zk_commitment_hash attendu (celui de la base)")
    parser.add_argument("--rpc", help="URL RPC (défaut : WEB3_RPC_URL ou http://localhost:8545)")
    options = parser.parse_args()
    result = verify_settlement_tx(options.tx_hash, options.commitment, options.rpc)
    print(json.dumps(result, indent=2, ensure_ascii=False, default=str))
    sys.exit(0 if result["is_verified"] else 1)
