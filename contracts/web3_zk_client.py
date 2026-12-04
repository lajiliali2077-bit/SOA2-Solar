"""
settle_on_chain (Rôle 5) : STUB.

Signature figée par docs/contrats_interfaces.md §2.4. Ce stub ne touche AUCUNE blockchain :
network_name = "STUB-no-chain" et is_verified = False, pour qu'un reçu de stub ne passe
jamais pour un reçu vérifié. La vraie version remplacera ce fichier sans changer la signature.
"""
import hashlib


def settle_on_chain(commitment_hash: str, public_inputs: dict) -> dict:
    return {
        "tx_hash": "0x" + hashlib.sha256(f"stub-tx|{commitment_hash}".encode()).hexdigest(),
        "block_number": 0,
        "network_name": "STUB-no-chain",
        "is_verified": False,
        "stub": True,
    }
