# Lance forge dans le conteneur Foundry (même image que le service anvil-blockchain).
# Usage, depuis la racine du dépôt :
#   .\contracts\forge.ps1 build
#   .\contracts\forge.ps1 test -vv
# Le volume "foundry-home" garde le compilateur solc (~/.svm) entre deux lancements.
# Il est monté sur tout /home/foundry : Docker le crée alors avec le propriétaire de l'image
# (un volume monté sur ~/.svm seul appartiendrait à root, et forge échouerait : os error 13).
# Pas de $ErrorActionPreference = "Stop" : sous PowerShell 5.1, les avertissements que forge écrit
# sur stderr deviendraient des erreurs fatales. Le code de sortie de forge est renvoyé tel quel.
$contracts = $PSScriptRoot
docker run --rm `
    -v "${contracts}:/work" `
    -v "foundry-home:/home/foundry" `
    -w /work `
    --entrypoint forge `
    ghcr.io/foundry-rs/foundry:latest @args
exit $LASTEXITCODE
