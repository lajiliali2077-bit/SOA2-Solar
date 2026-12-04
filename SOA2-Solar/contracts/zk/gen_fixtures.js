// Génère test/GreenOriginFixtures.sol : de vraies preuves Groth16 pour les tests Foundry.
// Appelé par build.sh (les preuves dépendent des clés de la cérémonie).
const path = require("path");
const snarkjs = require("snarkjs");
const { keccak_256 } = require("@noble/hashes/sha3");

const ART = path.join(__dirname, "artifacts");
// Ordre du corps scalaire de BN254 (constante r de Groth16Verifier.sol) : tout signal public doit lui être inférieur.
const R = 21888242871839275222246405745257275088548364400416034343698204186575808495617n;

const nodeHash = (code) => BigInt("0x" + Buffer.from(keccak_256(Buffer.from(code, "utf8"))).toString("hex")) % R;
const START = 1793491200n; // 2026-11-01T00:00:00Z
const END = START + 86400n;

const CASES = {
  // nominal : 40 kWh verts, quota 120 kWh, facteur 0,468 kg/kWh -> 18 720 g
  A: { code: "TOZ-001", green_wh: 40000n, quota_wh: 120000n, salt: 42n },
  // même nœud et même période que A, autre valeur : doit être refusé par le contrat (période déjà réglée)
  B: { code: "TOZ-001", green_wh: 41000n, quota_wh: 120000n, salt: 43n },
  // cas limite green = quota
  C: { code: "KEB-001", green_wh: 120000n, quota_wh: 120000n, salt: 44n },
};

async function prove(c) {
  const input = {
    green_wh: c.green_wh.toString(),
    salt: c.salt.toString(),
    node_hash: nodeHash(c.code).toString(),
    period_start: START.toString(),
    period_end: END.toString(),
    quota_wh: c.quota_wh.toString(),
    factor_mg_per_kwh: "468000",
  };
  const { proof, publicSignals } = await snarkjs.groth16.fullProve(
    input,
    path.join(ART, "green_origin.wasm"),
    path.join(ART, "green_origin_final.zkey"),
  );
  const flat = [
    proof.pi_a[0], proof.pi_a[1],
    proof.pi_b[0][1], proof.pi_b[0][0], proof.pi_b[1][1], proof.pi_b[1][0],
    proof.pi_c[0], proof.pi_c[1],
  ];
  return { publicSignals, flat };
}

function solArray(name, type, values) {
  const n = values.length;
  const body = values.map((v, i) => `        r[${i}] = ${v};`).join("\n");
  return `    function ${name}() internal pure returns (${type}[${n}] memory r) {\n${body}\n    }`;
}

async function main() {
  const fns = [];
  for (const [name, c] of Object.entries(CASES)) {
    const { publicSignals, flat } = await prove(c);
    fns.push(`    // ${name} : ${c.code}, green_wh=${c.green_wh} (privé), quota_wh=${c.quota_wh}, sel=${c.salt}`);
    fns.push(solArray(`signals${name}`, "uint256", publicSignals));
    fns.push(solArray(`proof${name}`, "uint256", flat));
    fns.push(`    uint256 internal constant GREEN_WH_${name} = ${c.green_wh};`);
    fns.push(`    uint256 internal constant SALT_${name} = ${c.salt};`);
  }
  process.stdout.write(`// SPDX-License-Identifier: MIT
// FICHIER GÉNÉRÉ par contracts/zk/gen_fixtures.js (via build.sh) : ne pas modifier à la main.
pragma solidity ^0.8.20;

/// Vraies preuves Groth16 du circuit green_origin, pour les clés de contracts/zk/artifacts.
/// signals = [commitment, co2_grams, node_hash, period_start, period_end, quota_wh, factor_mg_per_kwh]
/// proof   = [a0, a1, b00, b01, b10, b11, c0, c1] (b déjà dans l'ordre du précompilé)
library GreenOriginFixtures {
${fns.join("\n")}
}
`);
}

main()
  .then(() => process.exit(0))
  .catch((e) => {
    process.stderr.write(String(e) + "\n");
    process.exit(1);
  });
