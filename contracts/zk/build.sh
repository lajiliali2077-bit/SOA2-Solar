#!/bin/sh
# Compile le circuit, refait la cérémonie Groth16 et régénère tout ce qui en dépend.
# Lancer depuis la racine du dépôt : .\contracts\zk\zk.ps1 sh build.sh
#
# ATTENTION : chaque lancement produit de NOUVELLES clés. Il faut ensuite recompiler et redéployer
# le contrat (le vérificateur change) et recommiter artifacts/, ../Groth16Verifier.sol et les fixtures.
#
# Cérémonie LOCALE à un seul participant : celui qui la lance pourrait garder le « déchet toxique »
# et forger des preuves. Acceptable pour une démo, pas pour une mise en production (voir ZK_DESIGN.md).
set -e
cd "$(dirname "$0")"
mkdir -p build artifacts

echo "== 1. Compilation du circuit"
npx circom2 green_origin.circom --r1cs --wasm --sym -o build
npx snarkjs r1cs info build/green_origin.r1cs

entropy() { head -c 64 /dev/urandom | od -An -tx1 | tr -d ' \n'; }

echo "== 2. Phase 1 : powers of tau (2^12 contraintes max)"
npx snarkjs powersoftau new bn128 12 build/pot12_0000.ptau
npx snarkjs powersoftau contribute build/pot12_0000.ptau build/pot12_0001.ptau --name="TuniSovereign phase 1" -e="$(entropy)"
npx snarkjs powersoftau prepare phase2 build/pot12_0001.ptau build/pot12_final.ptau

echo "== 3. Phase 2 : clés propres au circuit"
npx snarkjs groth16 setup build/green_origin.r1cs build/pot12_final.ptau build/green_origin_0000.zkey
npx snarkjs zkey contribute build/green_origin_0000.zkey artifacts/green_origin_final.zkey --name="TuniSovereign phase 2" -e="$(entropy)"
npx snarkjs zkey verify build/green_origin.r1cs build/pot12_final.ptau artifacts/green_origin_final.zkey

echo "== 4. Export"
npx snarkjs zkey export verificationkey artifacts/green_origin_final.zkey artifacts/verification_key.json
npx snarkjs zkey export solidityverifier artifacts/green_origin_final.zkey ../Groth16Verifier.sol
cp build/green_origin_js/green_origin.wasm artifacts/green_origin.wasm

echo "== 5. Fixtures des tests Foundry"
node gen_fixtures.js > ../test/GreenOriginFixtures.sol

# L'entropie des contributions (-e) ne reste qu'en mémoire ; on supprime aussi les fichiers intermédiaires.
rm -rf build
echo "OK : artefacts régénérés. Lancer ensuite forge test, deploy_ledger.py --export et les tests Python."
