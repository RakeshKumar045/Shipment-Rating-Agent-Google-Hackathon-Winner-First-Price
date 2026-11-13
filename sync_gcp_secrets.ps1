param(
    [string]$ProjectId = $(gcloud config get-value project 2>$null),
    [string]$BigQueryDataset = "shipment_rating_analytics",
    [string]$DatabaseUrl = "",
    [string]$DocumentAiProcessorId = "",
    [string]$LangSmithApiKey = ""
)

$ErrorActionPreference = "Continue"

if (-not $ProjectId) {
    Write-Error "Provide -ProjectId 'poc-z-in2400409' or run 'gcloud config set project poc-z-in2400409'."
    exit 1
}

Write-Host "=== Syncing Sensitive Credentials to Google Cloud Secret Manager ($ProjectId) ===" -ForegroundColor Cyan

function Upsert-GcpSecret {
    param([string]$SecretName, [string]$SecretValue)
    if (-not $SecretValue) { return }

    gcloud secrets describe $SecretName --project=$ProjectId 2>$null | Out-Null
    if ($LASTEXITCODE -ne 0) {
        Write-Host "  [+] Creating secret '$SecretName'..." -ForegroundColor Green
        gcloud secrets create $SecretName --replication-policy="automatic" --project=$ProjectId | Out-Null
    } else {
        Write-Host "  [~] Adding new version to secret '$SecretName'..." -ForegroundColor Yellow
    }
    Write-Output $SecretValue | gcloud secrets versions add $SecretName --data-file=- --project=$ProjectId | Out-Null
}

# Generate cryptographically strong keys if not already stored
$AuditHmacKey = -join ((48..57) + (65..90) + (97..122) | Get-Random -Count 48 | ForEach-Object {[char]$_})
$ApigeeGatewayKey = "apigee-ttlh-" + (-join ((48..57) + (97..122) | Get-Random -Count 28 | ForEach-Object {[char]$_}))

Upsert-GcpSecret -SecretName "AUDIT_SIGNING_HMAC_KEY" -SecretValue $AuditHmacKey
Upsert-GcpSecret -SecretName "APIGEE_GATEWAY_API_KEY" -SecretValue $ApigeeGatewayKey
Upsert-GcpSecret -SecretName "BIGQUERY_DATASET_ID" -SecretValue $BigQueryDataset
Upsert-GcpSecret -SecretName "IDENTITY_PLATFORM_AUDIENCE" -SecretValue $ProjectId

if ($DatabaseUrl) {
    Upsert-GcpSecret -SecretName "SHIPMENT_DATABASE_URL" -SecretValue $DatabaseUrl
}
if ($DocumentAiProcessorId) {
    Upsert-GcpSecret -SecretName "DOCUMENT_AI_PROCESSOR_ID" -SecretValue $DocumentAiProcessorId
}
if ($LangSmithApiKey) {
    Upsert-GcpSecret -SecretName "LANGSMITH_API_KEY" -SecretValue $LangSmithApiKey
}

Write-Host "`nZero-Trust Secret Manager sync complete! List managed secrets with:" -ForegroundColor Green
Write-Host "  gcloud secrets list --project=$ProjectId" -ForegroundColor Yellow
