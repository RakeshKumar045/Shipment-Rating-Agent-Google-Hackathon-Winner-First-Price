param(
    [string]$ProjectId = "poc-z-in2400409",
    [string]$Region = "us-central1",
    [string]$TriggerName = "shipment-rating-master-cicd",
    [string]$BranchPattern = "^master$",
    [string]$ConnectedRepoResource = "",
    [string]$BuildSaEmail = "dev-subha@poc-z-in2400409.iam.gserviceaccount.com"
)

Write-Host "=== GCP Cloud Build Automated CI/CD Trigger Setup (Branch: $BranchPattern) ===" -ForegroundColor Cyan
Write-Host "Project: $ProjectId | Region: $Region | Trigger: $TriggerName" -ForegroundColor Green

# Note: Google Cloud retired legacy Cloud Source Repositories for new repos in 2024
# and replaced it with Cloud Build 2nd-Gen Repository Connections (GitHub / GitLab / Bitbucket).
gcloud services enable cloudbuild.googleapis.com developerconnect.googleapis.com run.googleapis.com artifactregistry.googleapis.com --project=$ProjectId

if (-not $ConnectedRepoResource) {
    Write-Host "`n[Step 1] Link your GitHub / GitLab / Bitbucket repository once in GCP Console (OAuth popup required):" -ForegroundColor Yellow
    Write-Host "  Open: https://console.cloud.google.com/cloud-build/repositories/2nd-gen?project=$ProjectId"
    Write-Host "  1. Set Region = '$Region' -> click '+ LINK REPOSITORY' (connect GitHub/GitLab if not yet linked)."
    Write-Host "  2. Select your 'shipment-rating-agent' repository."
    Write-Host "  3. Copy the repository resource path or re-run this script with:"
    Write-Host "     .\setup_gcp_cicd.ps1 -ConnectedRepoResource 'projects/$ProjectId/locations/$Region/connections/YOUR_CONN/repositories/YOUR_REPO'" -ForegroundColor Cyan
    exit 0
}

Write-Host "`nCreating Automated Cloud Build Trigger '$TriggerName' on branch '$BranchPattern'..." -ForegroundColor Green
gcloud builds triggers create repository `
    --name=$TriggerName `
    --repository=$ConnectedRepoResource `
    --branch-pattern=$BranchPattern `
    --build-config="cloudbuild.yaml" `
    --service-account="projects/$ProjectId/serviceAccounts/$BuildSaEmail" `
    --region=$Region `
    --project=$ProjectId

Write-Host "`n======================================================================" -ForegroundColor Green
Write-Host "SUCCESS! Automated GCP CI/CD Trigger '$TriggerName' is ACTIVE!" -ForegroundColor Yellow
Write-Host "Every push or Pull Request merge into 'master' will now automatically:"
Write-Host "  1. Run all 9 Pytest suites & 36 Benchmark Cases ($0.00 variance gate)"
Write-Host "  2. Build & push Docker image to Artifact Registry"
Write-Host "  3. Zero-downtime deploy to Cloud Run (https://shipment-rating-agent-828994036889.us-central1.run.app)"
Write-Host "  4. Verify live HTTPS /api/v1/health == 200 OK"
Write-Host "======================================================================" -ForegroundColor Green
