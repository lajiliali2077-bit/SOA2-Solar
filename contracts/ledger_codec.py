"""
Encodages partagés entre le prouveur (agent/skills/zk_origin_prover.py), le client web3
(contracts/web3_zk_client.py) et le script de vérification (contracts/verify_tx.py).

Correspondances avec TuniSovereignLedger.sol et le circuit contracts/zk/green_origin.circom :
    node_hash_field  <-> keccak256(bytes(node_code)) mod r     (signal public du circuit)
    period_key       <-> periodKeyOf(nodeHash, periodStart, periodEnd)
    public_tuple     <-> struct PublicInputs
    proof_tuple      <-> struct Proof
Le commitment (Poseidon) est calculé DANS le circuit : il sort de la preuve comme signal public.
"""
import hashlib
import hmac
import json
import math
import os
from datetime import datetime
from pathlib import Path

from dotenv import load_dotenv
from eth_abi import encode as abi_encode
from web3 import Web3

ROOT = Path(__file__).resolve().parent.parent
CONTRACTS_DIR = Path(__file__).resolve().parent
ABI_DIR = CONTRACTS_DIR / "abi"
DEPLOYMENT_PATH = CONTRACTS_DIR / "deployment.json"  # local, non commité (propre à une instance d'Anvil)

load_dotenv(ROOT / ".env", override=False)

SCHEME = "TSL-GREEN-ORIGIN-GROTH16-V1"
SCHEME_ID = Web3.keccak(text=SCHEME)  # = TuniSovereignLedger.SCHEME()
SALT_KEY_TAG = b"TSL-SALT-KEY-V1"
ANVIL_CHAIN_ID = 31337
# Ordre du corps scalaire de BN254 (constante r de Groth16Verifier.sol) : tout signal public y est < r.
FIELD_R = 21888242871839275222246405745257275088548364400416034343698204186575808495617


# ---------------------------------------------------------------------------
# Conversions
# ---------------------------------------------------------------------------
def to_hex32(value: bytes | int) -> str:
    raw = value.to_bytes(32, "big") if isinstance(value, int) else bytes(value)
    return "0x" + raw.hex()


def from_hex32(value: str) -> bytes:
    raw = bytes.fromhex(value[2:] if value.startswith("0x") else value)
    if len(raw) != 32:
        raise ValueError(f"32 octets attendus, reçu {len(raw)} : {value!r}")
    return raw


def kwh_to_wh(kwh: float, name: str) -> int:
    """kWh (float) -> Wh (entier). Refuse NaN, infini, négatif et valeurs hors circuit (>= 2^40 Wh)."""
    if isinstance(kwh, bool) or not isinstance(kwh, (int, float)) or not math.isfinite(kwh):
        raise ValueError(f"{name} doit être un nombre fini, reçu {kwh!r}")
    if kwh < 0:
        raise ValueError(f"{name} doit être >= 0, reçu {kwh}")
    wh = int(round(kwh * 1000))
    if wh >= 2**40:
        raise ValueError(f"{name} trop grand pour le circuit (>= 2^40 Wh)")
    return wh


def parse_utc_timestamp(iso: str, name: str) -> int:
    """ISO 8601 avec fuseau (ex. 2026-11-01T00:00:00Z ou +00:00) -> secondes Unix.
    Un horodatage sans fuseau est refusé : la convention du projet est l'UTC explicite."""
    try:
        moment = datetime.fromisoformat(iso.replace("Z", "+00:00"))
    except (AttributeError, ValueError):
        raise ValueError(f"{name} n'est pas une date ISO 8601 : {iso!r}") from None
    if moment.tzinfo is None:
        raise ValueError(f"{name} doit porter un fuseau (UTC), reçu {iso!r}")
    timestamp = moment.timestamp()
    if timestamp != int(timestamp) or timestamp < 0:
        raise ValueError(f"{name} doit tomber sur une seconde entière >= 1970, reçu {iso!r}")
    return int(timestamp)


# ---------------------------------------------------------------------------
# Hachages et sel
# ---------------------------------------------------------------------------
def node_hash_field(node_code: str) -> int:
    """keccak256(node_code) ramené dans le corps BN254, pour servir de signal public au circuit."""
    if not node_code:
        raise ValueError("node_code est vide")
    return int.from_bytes(Web3.keccak(text=node_code), "big") % FIELD_R


def period_key(node_hash: int, period_start: int, period_end: int) -> bytes:
    return Web3.keccak(
        abi_encode(["bytes32", "uint64", "uint64"], [node_hash.to_bytes(32, "big"), period_start, period_end])
    )


def load_private_key(*env_names: str) -> str:
    for name in env_names:
        value = os.environ.get(name, "").strip()
        if value:
            return value
    raise RuntimeError(f"Clé privée absente : définir {' ou '.join(env_names)} dans .env")


def salt_secret_key() -> str:
    """Secret dont le sel est dérivé. ZK_PROVER_PRIVATE_KEY si défini, sinon AGENT_PRIVATE_KEY."""
    return load_private_key("ZK_PROVER_PRIVATE_KEY", "AGENT_PRIVATE_KEY")


def operator_key() -> str:
    return load_private_key("AGENT_PRIVATE_KEY")


def derive_salt(secret_key: str, node_hash: int, period_start: int, period_end: int, green_wh: int) -> int:
    """Sel secret et déterministe, élément du corps BN254 :
    HMAC-SHA256(SHA256(tag ‖ secret), node_hash ‖ début ‖ fin ‖ green_wh) mod r.
    Secret : sans lui, impossible de tester des valeurs de green_wh contre le commitment.
    Déterministe : un nouvel essai de l'agent redonne le même commitment (idempotence), et l'opérateur
    peut ré-ouvrir le commitment pour un auditeur sans avoir stocké le sel."""
    key_bytes = bytes.fromhex(secret_key[2:] if secret_key.startswith("0x") else secret_key)
    salt_key = hashlib.sha256(SALT_KEY_TAG + key_bytes).digest()
    message = abi_encode(["uint256", "uint64", "uint64", "uint256"], [node_hash, period_start, period_end, green_wh])
    return int.from_bytes(hmac.new(salt_key, message, hashlib.sha256).digest(), "big") % FIELD_R


# ---------------------------------------------------------------------------
# Structures du contrat
# ---------------------------------------------------------------------------
def public_tuple(public_inputs: dict, commitment_hash: str) -> tuple:
    """struct PublicInputs (ordre des champs du contrat)."""
    return (
        from_hex32(commitment_hash),
        from_hex32(public_inputs["node_hash"]),
        int(public_inputs["period_start_ts"]),
        int(public_inputs["period_end_ts"]),
        int(public_inputs["quota_wh"]),
        int(public_inputs["co2_avoided_g"]),
        int(public_inputs["emission_factor_mg_per_kwh"]),
    )


def proof_tuple(proof: dict) -> tuple:
    """struct Proof ; accepte des entiers ou des chaînes décimales (forme stockée dans public_inputs_json)."""
    return (
        [int(x) for x in proof["a"]],
        [[int(x) for x in row] for row in proof["b"]],
        [int(x) for x in proof["c"]],
    )


# ---------------------------------------------------------------------------
# Artefacts compilés et nom du réseau
# ---------------------------------------------------------------------------
def load_artifact(name: str = "TuniSovereignLedger") -> dict:
    """ABI + bytecode commités dans contracts/abi/ (régénérés par deploy_ledger.py --export)."""
    with open(ABI_DIR / f"{name}.json", encoding="utf-8") as fichier:
        return json.load(fichier)


def network_name_for(chain_id: int) -> str:
    """Valeur de OnChainZKReceipt.network_name (32 caractères max)."""
    custom = os.environ.get("WEB3_NETWORK_NAME", "").strip()
    if custom:
        return custom[:32]
    known = {ANVIL_CHAIN_ID: "Foundry-Anvil-Local", 80002: "Polygon-Amoy", 421614: "Arbitrum-Sepolia"}
    return known.get(chain_id, f"EVM-chain-{chain_id}")[:32]
