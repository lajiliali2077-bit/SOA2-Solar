// Génère une preuve Groth16 du circuit green_origin et la vérifie avant de la rendre.
// Entrée (stdin, JSON) : {green_wh, salt, node_hash, period_start, period_end, quota_wh, factor_mg_per_kwh}
//   (entiers en chaînes décimales). Sortie (stdout, JSON) :
//   {publicSignals: [...], proof: {a, b, c}}  avec b déjà dans l'ordre attendu par le vérificateur Solidity.
// Erreur : message sur stderr, code de sortie 1 (ex. green_wh > quota_wh : contrainte non satisfaite).
const fs = require("fs");
const path = require("path");
const snarkjs = require("snarkjs");

const ART = path.join(__dirname, "artifacts");

async function main() {
  const input = JSON.parse(fs.readFileSync(0, "utf8"));
  const { proof, publicSignals } = await snarkjs.groth16.fullProve(
    input,
    path.join(ART, "green_origin.wasm"),
    path.join(ART, "green_origin_final.zkey"),
  );
  const vkey = JSON.parse(fs.readFileSync(path.join(ART, "verification_key.json"), "utf8"));
  if (!(await snarkjs.groth16.verify(vkey, publicSignals, proof))) {
    throw new Error("preuve générée mais invalide (artefacts incohérents ?)");
  }
  const out = {
    publicSignals,
    proof: {
      a: [proof.pi_a[0], proof.pi_a[1]],
      // Le précompilé de pairing d'Ethereum attend les coordonnées de G2 dans l'ordre (imaginaire, réel).
      b: [
        [proof.pi_b[0][1], proof.pi_b[0][0]],
        [proof.pi_b[1][1], proof.pi_b[1][0]],
      ],
      c: [proof.pi_c[0], proof.pi_c[1]],
    },
  };
  process.stdout.write(JSON.stringify(out));
}

main()
  .then(() => process.exit(0))
  .catch((error) => {
    process.stderr.write(String(error && error.message ? error.message : error) + "\n");
    process.exit(1);
  });
