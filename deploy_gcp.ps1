param(
    [string]$ProjectId = $(gcloud config get-value project 2>$null),
    [string]$Region = "us-central1",
    [string]$ServiceName = "shipment-rating-agent",
    [string]$ArtifactRepo = "shipment-rating",
    [string]$BuildSaEmail = "",
    [string]$RuntimeSaEmail = "",
    [switch]$CreateGcsBucket = $true,
    [switch]$CreateCloudSql = $false,
    [string]$CloudSqlInstance = "shipment-rating-sql"
)

$ErrorActionPreference = "Continue"

if (-not $ProjectId) {
    Write-Error "Please provide -ProjectId 'your-gcp-project-id' or run 'gcloud config set project YOUR_PROJECT_ID'."
    exit 1
}

Write-Host "=== Deploying Shipment Rating Agent (Frontend + Backend + Agents) to Google Cloud ===" -ForegroundColor Cyan
Write-Host "Project: $ProjectId | Region: $Region | Service: $ServiceName" -ForegroundColor Green

# 1. Enable All Required GCP Services (20-Service Enterprise Architecture)
Write-Host "`n[1/6] Enabling 20-Service Google Cloud APIs (Cloud Run, Vertex AI, BigQuery, Document AI, Vector Search, Cloud SQL, GCS, Secret Manager, Identity Platform, Cloud Build, Artifact Registry, Observability)..."
gcloud services enable `
    run.googleapis.com `
    aiplatform.googleapis.com `
    bigquery.googleapis.com `
    documentai.googleapis.com `
    discoveryengine.googleapis.com `
    identitytoolkit.googleapis.com `
    compute.googleapis.com `
    sqladmin.googleapis.com `
    storage.googleapis.com `
    secretmanager.googleapis.com `
    cloudbuild.googleapis.com `
    artifactregistry.googleapis.com `
    logging.googleapis.com `
    monitoring.googleapis.com `
    cloudtrace.googleapis.com `
    --project=$ProjectId

# 2. Resolve Build & Runtime Service Accounts (Supports both Project Owners and Project Editors without setIamPolicy)
Write-Host "`n[2/6] Resolving IAM Service Accounts for Cloud Build & Cloud Run..."
if (-not $BuildSaEmail) {
    if ($ProjectId -eq "poc-z-in2400409") {
        # Pre-provisioned least-privilege Cloud Build builder SA & Vertex AI runtime SA in poc-z-in2400409
        $BuildSaEmail = "journeygpt-build@poc-z-in2400409.iam.gserviceaccount.com"
        if (-not $RuntimeSaEmail) {
            $RuntimeSaEmail = "828994036889-compute@developer.gserviceaccount.com"
        }
    } else {
        $SaName = "shipment-rating-sa"
        $BuildSaEmail = "$SaName@$ProjectId.iam.gserviceaccount.com"
        gcloud iam service-accounts create $SaName --display-name="Shipment Rating Agent SA" --project=$ProjectId 2>$null
        foreach ($Role in @(
            "roles/aiplatform.user",
            "roles/cloudbuild.builds.builder",
            "roles/artifactregistry.admin",
            "roles/storage.admin",
            "roles/run.admin",
            "roles/iam.serviceAccountUser",
            "roles/logging.logWriter"
        )) {
            gcloud projects add-iam-policy-binding $ProjectId `
                --member="serviceAccount:$BuildSaEmail" `
                --role=$Role `
                --condition=None `
                --quiet 2>$null | Out-Null
        }
    }
}
Write-Host "  -> Cloud Build SA : $BuildSaEmail"

# 3. Google Cloud Storage Bucket, BigQuery Analytics Dataset & Zero-Trust Secret Manager Vault
$BucketName = "$ProjectId-shipment-rating-data"
if ($CreateGcsBucket) {
    Write-Host "`n[3/6] Syncing Tariff, Zone & Fuel Reference Data to gs://$BucketName + BigQuery + Secret Manager..."
    gcloud storage buckets create "gs://$BucketName" --location=$Region --project=$ProjectId 2>$null
    gcloud storage cp data/tariffs.json "gs://$BucketName/tariffs/tariffs.json" --project=$ProjectId 2>$null
    gcloud storage cp data/accessorial_rules.json "gs://$BucketName/tariffs/accessorial_rules.json" --project=$ProjectId 2>$null
    gcloud storage cp data/zone_table.csv "gs://$BucketName/zones/zone_table.csv" --project=$ProjectId 2>$null
    gcloud storage cp data/fuel_index.json "gs://$BucketName/fuel/fuel_index.json" --project=$ProjectId 2>$null
}
if (Test-Path ".\sync_gcp_secrets.ps1") {
    & ".\sync_gcp_secrets.ps1" -ProjectId $ProjectId
}
if (Get-Command bq -ErrorAction SilentlyContinue) {
    bq --location=$Region mk --dataset "$ProjectId`:shipment_rating_analytics" 2>$null | Out-Null
}

# 4. Optional Cloud SQL PostgreSQL Provisioning (if -CreateCloudSql is passed)
$EnvVars = "ENVIRONMENT=production,USE_VERTEX_AI=true,GOOGLE_CLOUD_PROJECT=$ProjectId,GOOGLE_CLOUD_LOCATION=$Region,GOOGLE_CLOUD_GLOBAL_LOCATION=global,GCS_BUCKET_NAME=$BucketName,GEMINI_FAST_MODEL=gemini-3-flash-preview,GEMINI_REASONING_MODEL=gemini-3.1-pro-preview,GEMINI_EMBEDDING_MODEL=gemini-embedding-001"
$SqlFlag = @()

if ($CreateCloudSql) {
    Write-Host "`n[4/6] Provisioning Cloud SQL PostgreSQL instance ($CloudSqlInstance)..."
    $DbPass = -join ((48..57) + (65..90) + (97..122) | Get-Random -Count 20 | ForEach-Object {[char]$_})
    gcloud sql instances create $CloudSqlInstance `
        --database-version=POSTGRES_16 `
        --tier=db-f1-micro `
        --region=$Region `
        --root-password=$DbPass `
        --project=$ProjectId 2>$null
    gcloud sql databases create shipment_rating --instance=$CloudSqlInstance --project=$ProjectId 2>$null
    $ConnName = "$ProjectId`:$Region`:$CloudSqlInstance"
    $DbUrl = "postgresql+psycopg2://postgres:$DbPass@/shipment_rating?host=/cloudsql/$ConnName"
    Write-Output $DbUrl | gcloud secrets create SHIPMENT_DATABASE_URL --data-file=- --project=$ProjectId 2>$null
    $SqlFlag = @("--add-cloudsql-instances=$ConnName", "--set-secrets=DATABASE_URL=SHIPMENT_DATABASE_URL:latest")
} else {
    Write-Host "`n[4/6] Using zero-config embedded database (pass -CreateCloudSql to provision Cloud SQL PostgreSQL)."
}

# 5. Ensure Artifact Registry & Build Image in Cloud Build (Runs 36-Case Pytest Gate First!)
Write-Host "`n[5/6] Building Container Image in Cloud Build (Running 36-Case Pytest Gate + Docker Push)..."
gcloud artifacts repositories describe $ArtifactRepo --location=$Region --project=$ProjectId 2>$null | Out-Null
if ($LASTEXITCODE -ne 0) {
    gcloud artifacts repositories create $ArtifactRepo `
        --repository-format=docker `
        --location=$Region `
        --project=$ProjectId
}

gcloud builds submit `
    --config="cloudbuild.yaml" `
    --substitutions="_REGION=$Region,_REPO=$ArtifactRepo,_SERVICE_NAME=$ServiceName,_BUILD_SA_EMAIL=$BuildSaEmail,_AUTO_DEPLOY_CLOUD_RUN=false" `
    --project=$ProjectId .

if ($LASTEXITCODE -ne 0) {
    Write-Error "Cloud Build failed! Aborting Cloud Run deployment."
    exit 1
}

# 6. Deploy Unified Frontend + Backend + Agents to Cloud Run
Write-Host "`n[6/6] Deploying Unified Rating Workbench UI + FastAPI + LangGraph/ADK to Cloud Run..."
$ImageUri = "$Region-docker.pkg.dev/$ProjectId/$ArtifactRepo/${ServiceName}:latest"
$SaArgs = @()
if ($RuntimeSaEmail) {
    $SaArgs = @("--service-account=$RuntimeSaEmail")
}

$AuthFlag = @()
gcloud run services describe $ServiceName --region=$Region --project=$ProjectId 2>$null | Out-Null
if ($LASTEXITCODE -ne 0) {
    $AuthFlag = @("--allow-unauthenticated")
}

gcloud run deploy $ServiceName `
    --image=$ImageUri `
    --region=$Region `
    --platform=managed `
    --memory=1Gi `
    --cpu=1 `
    --set-env-vars=$EnvVars `
    @SaArgs `
    @SqlFlag `
    @AuthFlag `
    --project=$ProjectId

$ServiceUrl = gcloud run services describe $ServiceName --region=$Region --project=$ProjectId --format="value(status.url)"
Write-Host "`n================================================================" -ForegroundColor Green
Write-Host "LIVE ON GOOGLE CLOUD RUN: $ServiceUrl" -ForegroundColor Yellow
Write-Host "Swagger / OpenAPI Docs :  $ServiceUrl/docs"
Write-Host "A2A Agent Card         :  $ServiceUrl/.well-known/agent.json"
Write-Host "MCP Tools Endpoint     :  $ServiceUrl/mcp/tools"
Write-Host "================================================================" -ForegroundColor Green
