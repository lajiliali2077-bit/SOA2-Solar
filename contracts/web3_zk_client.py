"""
settle_on_chain (Rôle 5) : enregistre un règlement net-metering sur TuniSovereignLedger. Le contrat
vérifie la preuve Groth16 et, seulement si elle est valide, émet les tokens carbone TSCO2
(1 unité = 1 g CO2 évité).

Signature figée par docs/contrats_interfaces.md §2.4. Entrée = sortie de prove_green_origin.

Pas de mode « hors ligne » simulé : si la blockchain est injoignable, la fonction lève une
exception. Un faux tx_hash enregistré comme reçu serait un mensonge dans la base.

Variables d'environnement :
    WEB3_RPC_URL        défaut http://localhost:8545 (dans Docker : http://anvil-blockchain:8545)
    AGENT_PRIVATE_KEY   compte « operator » qui envoie la transaction (obligatoire)
    CONTRACT_ADDRESS    adresse du contrat (optionnelle, voir resolve_ledger)
    WEB3_NETWORK_NAME   nom du réseau écrit en base (optionnel)
"""
import json
import logging
import os

from eth_abi import decode as abi_decode
from eth_account import Account
from web3 import Web3
from web3.exceptions import ContractCustomError, ContractLogicError

from contracts import ledger_codec as codec

log = logging.getLogger("web3_zk_client")

RECEIPT_TIMEOUT_S = 60


class LedgerError(RuntimeError):
    """Erreur de règlement on-chain (contrat absent, transaction rejetée...)."""


class PeriodAlreadySettledError(LedgerError):
    """La période de ce nœud est déjà réglée avec un AUTRE commitment (autre green_kwh)."""


# ---------------------------------------------------------------------------
# Connexion et contrats
# ---------------------------------------------------------------------------
def connect(rpc_url: str | None = None) -> Web3:
    url = rpc_url or os.environ.get("WEB3_RPC_URL", "http://localhost:8545")
    w3 = Web3(Web3.HTTPProvider(url, request_kwargs={"timeout": 10}))
    if not w3.is_connected():
        raise ConnectionError(f"Blockchain injoignable à {url} (Anvil est-il lancé ? docker compose up -d anvil-blockchain)")
    return w3


def _ledger_at(w3: Web3, address: str):
    return w3.eth.contract(address=Web3.to_checksum_address(address), abi=codec.load_artifact()["abi"])


def verifier_of(w3: Web3, ledger):
    return w3.eth.contract(address=ledger.functions.verifier().call(), abi=codec.load_artifact("Groth16Verifier")["abi"])


def _is_our_ledger(w3: Web3, address: str) -> bool:
    if not address or not Web3.is_address(address) or len(w3.eth.get_code(Web3.to_checksum_address(address))) == 0:
        return False
    try:
        return _ledger_at(w3, address).functions.SCHEME().call() == codec.SCHEME_ID
    except Exception:  # autre contrat (ex. ancienne version à attestation ECDSA)
        return False


def deploy_ledger(w3: Web3) -> str:
    """Déploie Groth16Verifier puis TuniSovereignLedger (AGENT_PRIVATE_KEY = operator). Écrit deployment.json."""
    account = Account.from_key(codec.operator_key())
    chain_id = w3.eth.chain_id

    def deploy(name: str, *args) -> dict:
        artifact = codec.load_artifact(name)
        factory = w3.eth.contract(abi=artifact["abi"], bytecode=artifact["bytecode"])
        tx = factory.constructor(*args).build_transaction(
            {"from": account.address, "nonce": w3.eth.get_transaction_count(account.address), "chainId": chain_id}
        )
        return _send(w3, account, tx)

    verifier = deploy("Groth16Verifier")["contractAddress"]
    receipt = deploy("TuniSovereignLedger", verifier)
    address = receipt["contractAddress"]
    codec.DEPLOYMENT_PATH.write_text(
        json.dumps(
            {
                "address": address,
                "verifier": verifier,
                "chain_id": chain_id,
                "block_number": receipt["blockNumber"],
                "tx_hash": receipt["transactionHash"].to_0x_hex(),
                "operator": account.address,
            },
            indent=2,
        ),
        encoding="utf-8",
    )
    log.info("TuniSovereignLedger déployé à %s (vérificateur %s, bloc %s)", address, verifier, receipt["blockNumber"])
    return address


def resolve_ledger(w3: Web3, auto_deploy: bool = True):
    """Contrat à utiliser, dans cet ordre : CONTRACT_ADDRESS (.env), puis contracts/deployment.json,
    puis, sur Anvil local uniquement, un nouveau déploiement (l'état d'Anvil est perdu à chaque redémarrage)."""
    candidates = [os.environ.get("CONTRACT_ADDRESS", "").strip()]
    if codec.DEPLOYMENT_PATH.exists():
        candidates.append(json.loads(codec.DEPLOYMENT_PATH.read_text(encoding="utf-8")).get("address", ""))
    address = next((a for a in candidates if _is_our_ledger(w3, a)), None)
    if address is None:
        if not (auto_deploy and w3.eth.chain_id == codec.ANVIL_CHAIN_ID):
            raise LedgerError(
                "Aucun TuniSovereignLedger (Groth16) trouvé (CONTRACT_ADDRESS / contracts/deployment.json). "
                "Déployer avec : python contracts/deploy_ledger.py"
            )
        log.warning("Aucun contrat trouvé sur Anvil : déploiement automatique")
        address = deploy_ledger(w3)
    return _ledger_at(w3, address)


# ---------------------------------------------------------------------------
# Transactions et erreurs du contrat
# ---------------------------------------------------------------------------
def _send(w3: Web3, account, tx: dict) -> dict:
    tx.setdefault("gas", int(w3.eth.estimate_gas(tx) * 1.2))
    signed = account.sign_transaction(tx)
    tx_hash = w3.eth.send_raw_transaction(signed.raw_transaction)
    receipt = w3.eth.wait_for_transaction_receipt(tx_hash, timeout=RECEIPT_TIMEOUT_S)
    if receipt["status"] != 1:
        raise LedgerError(f"Transaction {tx_hash.to_0x_hex()} annulée (status 0)")
    return receipt


def decode_contract_error(contract, error: Exception) -> str:
    """Transforme une erreur personnalisée Solidity (ex. InvalidProof()) en texte lisible."""
    data = getattr(error, "data", None)
    if isinstance(data, str) and data.startswith("0x") and len(data) >= 10:
        selector = data[:10]
        for item in contract.abi:
            if item.get("type") != "error":
                continue
            types = [i["type"] for i in item["inputs"]]
            signature = f"{item['name']}({','.join(types)})"
            if Web3.keccak(text=signature)[:4].hex() == selector[2:]:
                args = abi_decode(types, bytes.fromhex(data[10:])) if types else ()
                shown = ", ".join("0x" + a.hex() if isinstance(a, bytes) else str(a) for a in args)
                return f"{item['name']}({shown})"
    return str(error)


def _find_settlement_event(contract, commitment: bytes, block_number: int):
    logs = contract.events.GreenOriginSettled().get_logs(
        from_block=block_number, to_block=block_number, argument_filters={"commitment": commitment}
    )
    return logs[0] if logs else None


# ---------------------------------------------------------------------------
# Fonction du contrat d'interface
# ---------------------------------------------------------------------------
def settle_on_chain(commitment_hash: str, public_inputs: dict) -> dict:
    if public_inputs.get("stub"):
        raise ValueError("public_inputs vient d'un stub : rien à régler on-chain")
    try:
        if codec.to_hex32(codec.node_hash_field(public_inputs["node_code"])) != public_inputs["node_hash"].lower():
            raise ValueError("node_hash ne correspond pas à node_code")
        params = codec.public_tuple(public_inputs, commitment_hash)
        proof = codec.proof_tuple(public_inputs["proof"])
    except KeyError as missing:
        raise ValueError(
            f"public_inputs incomplet ({missing} manquant) : utiliser la sortie de prove_green_origin"
        ) from None
    commitment = params[0]

    w3 = connect()
    contract = resolve_ledger(w3)
    account = Account.from_key(codec.operator_key())
    beneficiary = Web3.to_checksum_address(public_inputs.get("beneficiary") or account.address)
    chain_id = w3.eth.chain_id

    # Idempotence : un nouvel essai de l'agent ne crée ni double règlement ni double émission.
    p_key = codec.period_key(int.from_bytes(params[1], "big"), params[2], params[3])
    existing = contract.functions.commitmentOfPeriod(p_key).call()
    already_settled = existing != b"\x00" * 32
    if already_settled and existing != commitment:
        raise PeriodAlreadySettledError(
            f"{public_inputs['node_code']} {public_inputs['period_start']} -> {public_inputs['period_end']} "
            f"est déjà réglé avec le commitment {codec.to_hex32(existing)} (green_kwh différent ?)"
        )

    if already_settled:
        stored = contract.functions.settlements(commitment).call()
        event = _find_settlement_event(contract, commitment, stored[9])
        if event is None:
            raise LedgerError("Règlement présent dans le contrat mais événement introuvable")
        tx_hash, block_number = event["transactionHash"].to_0x_hex(), event["blockNumber"]
        beneficiary = event["args"]["beneficiary"]
    else:
        call = contract.functions.settleGreenOrigin(params, proof, beneficiary)
        try:
            call.call({"from": account.address})  # simulation : remonte l'erreur exacte du contrat
        except (ContractCustomError, ContractLogicError) as error:
            raise LedgerError(f"Règlement refusé par le contrat : {decode_contract_error(contract, error)}") from None
        tx = call.build_transaction(
            {"from": account.address, "nonce": w3.eth.get_transaction_count(account.address), "chainId": chain_id}
        )
        receipt = _send(w3, account, tx)
        tx_hash, block_number = receipt["transactionHash"].to_0x_hex(), receipt["blockNumber"]

    is_verified = bool(contract.functions.isSettled(commitment).call())
    network_name = codec.network_name_for(chain_id)
    co2_g = int(public_inputs["co2_avoided_g"])
    return {
        # Contrat 2.4
        "tx_hash": tx_hash,
        "block_number": block_number,
        "network_name": network_name,
        "is_verified": is_verified,
        # Champs exacts de OnChainZKReceipt (hors agent_execution) :
        # OnChainZKReceipt.objects.create(agent_execution=execution, **resultat["onchain_receipt"])
        "onchain_receipt": {
            "zk_commitment_hash": commitment_hash.lower(),
            "public_inputs_json": public_inputs,
            "tx_hash": tx_hash,
            "block_number": block_number,
            "network_name": network_name,
            "is_verified_on_chain": is_verified,
        },
        "carbon_token": {
            "symbol": "TSCO2",
            "minted_g": co2_g,
            "co2_avoided_kg": co2_g / 1000,
            "emission_factor_kg_per_kwh": int(public_inputs["emission_factor_mg_per_kwh"]) / 1_000_000,
            "beneficiary": beneficiary,
        },
        "contract_address": contract.address,
        "chain_id": chain_id,
        "period_key": codec.to_hex32(p_key),
        "already_settled": already_settled,
        "stub": False,
    }
