# Construit l'archive de remise du projet (DS2 SOA, Track 7).
# Usage, depuis la racine du dépôt :
#   .\livrables\make_archive.ps1 -Section "3BI1" -Group "<numéro du groupe>"
# Contenu : le code tel qu'il est dans le dossier de travail (fichiers suivis par git et nouveaux
# fichiers non ignorés : .env, node_modules, .venv restent dehors), les slides, la vidéo si elle est là.
param(
    [Parameter(Mandatory = $true)][string]$Section,
    [Parameter(Mandatory = $true)][string]$Group,
    [string]$Members = "Lajili-Mahmoudi-Ouerfelli-Ziadi-Hamrouni",
    [string]$OutDir = (Join-Path $PSScriptRoot "..\..")
)
$ErrorActionPreference = "Stop"
$root = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$name = "[DS22026-2027-Track#7]SolarSouk-STEG-[$Section]-[$Group&$Members]"
$staging = Join-Path ([System.IO.Path]::GetTempPath()) ("solarsouk-remise-" + [guid]::NewGuid().ToString("N"))
$dest = Join-Path $staging "SolarSouk-STEG"
New-Item -ItemType Directory -Force $dest | Out-Null

Push-Location $root
try {
    $files = git -c core.quotepath=off ls-files --cached --others --exclude-standard
    if ($LASTEXITCODE -ne 0) { throw "git ls-files a échoué" }
    foreach ($f in $files) {
        if (-not (Test-Path -LiteralPath $f -PathType Leaf)) { continue }   # fichier supprimé, pas encore commité
        if ($f -match '(^|/)\.env$') { throw "Refus : $f ne doit jamais être dans l'archive" }
        $target = Join-Path $dest $f
        New-Item -ItemType Directory -Force (Split-Path $target) | Out-Null
        Copy-Item -LiteralPath $f -Destination $target
    }
} finally { Pop-Location }

foreach ($required in @("livrables\SolarSouk-STEG_Track7_slides.pptx", "livrables\SolarSouk-STEG_Track7_slides.pdf")) {
    if (-not (Test-Path (Join-Path $dest $required))) { throw "Livrable manquant : $required" }
}
if (-not (Get-ChildItem (Join-Path $dest "livrables") -Filter *.mp4 -ErrorAction SilentlyContinue)) {
    Write-Warning "Aucune vidéo .mp4 dans livrables/ : l'archive est construite sans vidéo."
}

$zip = Join-Path (Resolve-Path $OutDir).Path "$name.zip"
if (Test-Path -LiteralPath $zip) { Remove-Item -LiteralPath $zip }
Compress-Archive -Path $dest -DestinationPath $zip -CompressionLevel Optimal
Remove-Item -Recurse -Force $staging
$size = [math]::Round((Get-Item -LiteralPath $zip).Length / 1MB, 1)
Write-Host "Archive : $zip ($size Mo)"
Write-Host "Objet du message : $name"
