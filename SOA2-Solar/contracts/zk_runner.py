"""
Exécution du prouveur Groth16 (snarkjs, contracts/zk/prove.js) depuis Python.

snarkjs est un programme Node. On l'exécute, dans cet ordre :
  1. avec le Node local : ZK_NODE_BIN, ou `node` trouvé dans le PATH ;
  2. sinon dans le conteneur node:20-alpine (Docker Desktop sous Windows, aucune installation).
Prérequis une seule fois : .\\contracts\\zk\\zk.ps1 npm ci   (installe snarkjs dans contracts/zk/node_modules)

Ce module ne connaît ni la base ni la blockchain : il transforme des entiers en preuve.
"""
import json
import os
import shutil
import subprocess
from pathlib import Path

CONTRACTS_DIR = Path(__file__).resolve().parent
ZK_DIR = CONTRACTS_DIR / "zk"
NODE_IMAGE = "node:20-alpine"
TIMEOUT_S = 120

# Ordre des signaux publics (identique au circuit et à TuniSovereignLedger.publicSignals)
SIGNALS = ["commitment", "co2_grams", "node_hash", "period_start", "period_end", "quota_wh", "factor_mg_per_kwh"]


class ZKProverUnavailable(RuntimeError):
    """Ni Node ni Docker, ou snarkjs pas installé : impossible de produire une preuve."""


class ZKProofError(RuntimeError):
    """Le circuit refuse les entrées (contrainte non satisfaite) ou la preuve est incohérente."""


def _command() -> tuple[list[str], Path | None]:
    if not (ZK_DIR / "node_modules" / "snarkjs").exists():
        raise ZKProverUnavailable(
            "snarkjs n'est pas installé dans contracts/zk/node_modules : lancer .\\contracts\\zk\\zk.ps1 npm ci"
        )
    node = os.environ.get("ZK_NODE_BIN", "").strip() or shutil.which("node")
    if node:
        return [node, "prove.js"], ZK_DIR
    if shutil.which("docker"):
        return ["docker", "run", "--rm", "-i", "-v", f"{CONTRACTS_DIR}:/contracts", "-w", "/contracts/zk",
                NODE_IMAGE, "node", "prove.js"], None
    raise ZKProverUnavailable(
        "Node introuvable (ZK_NODE_BIN ou PATH) et Docker absent : impossible de générer la preuve Groth16"
    )


def groth16_prove(green_wh: int, salt: int, node_hash: int, period_start: int, period_end: int,
                  quota_wh: int, factor_mg_per_kwh: int) -> dict:
    """Renvoie {"signals": {nom: int}, "proof": {"a": [int,int], "b": [[int,int],[int,int]], "c": [int,int]}}.
    La preuve est déjà vérifiée par prove.js avec la clé de vérification avant d'être rendue."""
    witness = {
        "green_wh": green_wh, "salt": salt, "node_hash": node_hash, "period_start": period_start,
        "period_end": period_end, "quota_wh": quota_wh, "factor_mg_per_kwh": factor_mg_per_kwh,
    }
    command, cwd = _command()
    try:
        run = subprocess.run(
            command, cwd=cwd, input=json.dumps({k: str(v) for k, v in witness.items()}),
            capture_output=True, text=True, timeout=TIMEOUT_S,
        )
    except subprocess.TimeoutExpired:
        raise ZKProofError(f"Prouveur Groth16 trop lent (> {TIMEOUT_S} s)") from None
    if run.returncode != 0:
        detail = (run.stderr or "").strip().splitlines()
        raise ZKProofError("Le circuit refuse ces entrées : " + (detail[-1] if detail else f"code {run.returncode}"))

    out = json.loads(run.stdout)
    signals = dict(zip(SIGNALS, (int(x) for x in out["publicSignals"])))
    # Les entrées publiques ressortent telles qu'elles sont entrées : sinon, artefacts incohérents.
    for name in SIGNALS[2:]:
        if signals[name] != witness[name]:
            raise ZKProofError(f"Signal public {name} incohérent dans la preuve")
    to_int = lambda xs: [int(x) for x in xs]  # noqa: E731
    proof = {"a": to_int(out["proof"]["a"]), "b": [to_int(r) for r in out["proof"]["b"]], "c": to_int(out["proof"]["c"])}
    return {"signals": signals, "proof": proof}
