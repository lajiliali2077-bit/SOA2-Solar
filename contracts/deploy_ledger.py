"""
Déploie Groth16Verifier puis TuniSovereignLedger sur la blockchain de WEB3_RPC_URL (Anvil par défaut).

Depuis la racine du dépôt :
    .\\contracts\\forge.ps1 build                       compile (conteneur Foundry)
    python contracts\\deploy_ledger.py --export          copie ABI + bytecode de out/ vers contracts/abi/
    python contracts\\deploy_ledger.py                   déploie et écrit contracts/deployment.json

Sur Anvil, settle_on_chain redéploie tout seul si le contrat a disparu (redémarrage d'Anvil).
"""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from contracts import ledger_codec as codec  # noqa: E402
from contracts.web3_zk_client import connect, deploy_ledger  # noqa: E402

CONTRACTS = {"TuniSovereignLedger": "TuniSovereignLedger.sol", "Groth16Verifier": "Groth16Verifier.sol"}


def export_artifacts() -> None:
    codec.ABI_DIR.mkdir(exist_ok=True)
    for name, source in CONTRACTS.items():
        forge_artifact = codec.CONTRACTS_DIR / "out" / source / f"{name}.json"
        if not forge_artifact.exists():
            sys.exit(f"{forge_artifact} introuvable : lancer d'abord .\\contracts\\forge.ps1 build")
        forge = json.loads(forge_artifact.read_text(encoding="utf-8"))
        target = codec.ABI_DIR / f"{name}.json"
        target.write_text(
            json.dumps({"contractName": name, "abi": forge["abi"], "bytecode": forge["bytecode"]["object"]}, indent=1)
            + "\n",
            encoding="utf-8",
        )
        print(f"Artefact exporté : {target}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--export", action="store_true", help="exporter les ABI depuis out/ au lieu de déployer")
    args = parser.parse_args()
    if args.export:
        export_artifacts()
    else:
        w3 = connect()
        address = deploy_ledger(w3)
        print(f"TuniSovereignLedger déployé à {address} (chain {w3.eth.chain_id}). Voir {codec.DEPLOYMENT_PATH}")
