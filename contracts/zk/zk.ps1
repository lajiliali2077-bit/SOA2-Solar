# Lance une commande Node dans le conteneur node:20-alpine (aucune installation de Node sous Windows).
# Tout contracts/ est monté sur /contracts (build.sh écrit aussi dans contracts/ et contracts/test/) ;
# le dossier de travail est /contracts/zk. Depuis la racine du dépôt :
#   .\contracts\zk\zk.ps1 npm ci         installe snarkjs, circomlib, circom2 (une fois)
#   .\contracts\zk\zk.ps1 sh build.sh    compile le circuit et refait la cérémonie (rarement : change les clés)
$contracts = Split-Path -Parent $PSScriptRoot
docker run --rm -v "${contracts}:/contracts" -w /contracts/zk node:20-alpine @args
exit $LASTEXITCODE
