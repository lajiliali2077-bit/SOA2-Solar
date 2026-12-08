# Configure l'alerte n8n -> Telegram (Rôle 3) dans le conteneur n8n, en une commande.
# Usage, depuis la racine du dépôt, services Docker lancés (docker compose up -d) :
#   .\workflows\configurer_telegram.ps1 -Token "<jeton du bot, donné par @BotFather>"
#   .\workflows\configurer_telegram.ps1 -Token "<jeton>" -ChatId "<chat id>"   # autre destinataire
# Ce que fait le script :
#   1. crée (ou remplace) l'identifiant n8n « Telegram account » (id ZLpMEIwSah5p51Ec, celui
#      qu'attend le workflow) avec le jeton du bot ;
#   2. importe workflows/solarsouk_n8n_critical_alert.json et l'active, puis redémarre n8n ;
#   3. envoie une alerte LOW (filtrée) puis une alerte CRITICAL de test, et lit le journal de n8n.
# À relancer après un « docker compose down -v », qui efface les données de n8n.
param(
    [Parameter(Mandatory = $true)][string]$Token,
    [string]$ChatId = ""
)
$ErrorActionPreference = "Stop"
$root = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$workflowId = "O1mY0VspSxp07uQX"
$credentialId = "ZLpMEIwSah5p51Ec"
$webhook = "http://localhost:5678/webhook/solarsouk-critical-alert"
$tmp = Join-Path ([System.IO.Path]::GetTempPath()) ("solarsouk-n8n-" + [guid]::NewGuid().ToString("N"))
New-Item -ItemType Directory -Force $tmp | Out-Null

# Docker écrit ses messages de progression sur stderr : sous Windows PowerShell 5.1, avec
# « Stop », une redirection les transformerait en erreurs. On juge sur le code de sortie.
function Invoke-Docker([string[]]$DockerArgs) {
    $previous = $ErrorActionPreference
    $ErrorActionPreference = "Continue"
    try { & docker @DockerArgs 2>&1 | ForEach-Object { "$_" } | Where-Object { $_ -notmatch "license SDK|Copying|Copied" } }
    finally { $ErrorActionPreference = $previous }
    if ($LASTEXITCODE -ne 0) { throw "docker $($DockerArgs -join ' ') a échoué (code $LASTEXITCODE)" }
}
function Invoke-N8n([string[]]$CliArgs) { Invoke-Docker (@("compose", "exec", "-T", "n8n-boundary", "n8n") + $CliArgs) }

Push-Location $root
try {
    # 1. Identifiant Telegram (le jeton est chiffré par n8n à l'import)
    $cred = @(@{ id = $credentialId; name = "Telegram account"; type = "telegramApi"; data = @{ accessToken = $Token } })
    $credFile = Join-Path $tmp "cred.json"
    [System.IO.File]::WriteAllText($credFile, (ConvertTo-Json $cred -Depth 5), (New-Object System.Text.UTF8Encoding $false))
    Invoke-Docker @("compose", "cp", $credFile, "n8n-boundary:/tmp/solarsouk_cred.json")
    Invoke-N8n @("import:credentials", "--input=/tmp/solarsouk_cred.json")

    # 2. Workflow (chat id remplacé seulement si demandé), activation, redémarrage
    $wfFile = Join-Path $tmp "workflow.json"
    $wf = Get-Content (Join-Path $root "workflows\solarsouk_n8n_critical_alert.json") -Raw -Encoding UTF8 | ConvertFrom-Json
    if ($ChatId) {
        foreach ($node in $wf.nodes) { if ($node.type -eq "n8n-nodes-base.telegram") { $node.parameters.chatId = $ChatId } }
    }
    [System.IO.File]::WriteAllText($wfFile, (ConvertTo-Json $wf -Depth 50), (New-Object System.Text.UTF8Encoding $false))
    Invoke-Docker @("compose", "cp", $wfFile, "n8n-boundary:/tmp/solarsouk_workflow.json")
    Invoke-N8n @("import:workflow", "--input=/tmp/solarsouk_workflow.json")
    Invoke-N8n @("publish:workflow", "--id=$workflowId")
    Invoke-Docker @("compose", "exec", "-T", "-u", "root", "n8n-boundary", "rm", "-f", "/tmp/solarsouk_cred.json", "/tmp/solarsouk_workflow.json")
    Invoke-Docker @("compose", "restart", "n8n-boundary")
    $ok = $false
    for ($i = 0; $i -lt 40; $i++) {
        try { if ((Invoke-WebRequest "http://localhost:5678/healthz" -UseBasicParsing -TimeoutSec 3).StatusCode -eq 200) { $ok = $true; break } } catch { }
        Start-Sleep -Seconds 2
    }
    if (-not $ok) { throw "n8n ne répond pas après le redémarrage" }

    # 3. Essais : LOW filtrée, CRITICAL envoyée
    $since = (Get-Date).ToUniversalTime().ToString("yyyy-MM-ddTHH:mm:ssZ")
    $low = @{ severity = "LOW"; anomaly_id = 0 } | ConvertTo-Json
    $critical = @{
        anomaly_id = 0; anomaly_type = "FEEDER_OVERLOAD"; severity = "CRITICAL"; node_code = $null
        feeder_name = "Feeder-TOZ-01"; governorate = "TOZEUR"; peak_load_pct = 97.3
        reading_timestamp = (Get-Date).ToUniversalTime().ToString("yyyy-MM-ddTHH:mm:ssZ")
    } | ConvertTo-Json
    # n8n répond à /healthz avant d'avoir réenregistré ses webhooks : on réessaie l'alerte LOW
    # (filtrée par le nœud If, donc sans message) jusqu'à ce que le webhook l'accepte.
    $registered = $false
    for ($i = 0; $i -lt 30; $i++) {
        try { Invoke-RestMethod -Method Post -Uri $webhook -ContentType "application/json" -Body $low | Out-Null; $registered = $true; break }
        catch { Start-Sleep -Seconds 2 }
    }
    if (-not $registered) { throw "Le webhook n'est pas enregistré : le workflow n'est pas actif dans n8n" }
    Invoke-RestMethod -Method Post -Uri $webhook -ContentType "application/json; charset=utf-8" -Body ([System.Text.Encoding]::UTF8.GetBytes($critical)) | Out-Null
    Start-Sleep -Seconds 5
    $errors = Invoke-Docker @("compose", "logs", "--since", $since, "n8n-boundary") | Select-String -Pattern "401|Unauthorized|chat not found|Bad Request"
    if ($errors) {
        Write-Warning "Telegram a refusé l'envoi :"
        $errors | ForEach-Object { Write-Warning $_.Line }
        Write-Warning "401 = jeton invalide ; « chat not found » = envoyer /start au bot depuis le compte destinataire, ou vérifier -ChatId."
        exit 1
    }
    Write-Host "Alerte n8n -> Telegram configurée : workflow actif, alerte CRITICAL de test envoyée (anomalie n° 0)."
    Write-Host "Chaîne réelle : docker compose run --rm simulate (une alerte par incident CRITICAL pris en charge par l'agent)."
} finally {
    Pop-Location
    Remove-Item -Recurse -Force $tmp -ErrorAction SilentlyContinue
}
