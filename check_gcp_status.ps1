param(
    [string]$ProjectId = "poc-z-in2400409",
    [string]$Region = "us-central1",
    [string]$ServiceName = "shipment-rating-agent",
    [string]$ArtifactRepo = "shipment-rating"
)

Write-Host "============================================================================" -ForegroundColor Cyan
Write-Host "  GCP LIVE DEPLOYMENT INSPECTOR — SHIPMENT RATING AGENT ($ProjectId)" -ForegroundColor Yellow
Write-Host "============================================================================" -ForegroundColor Cyan

Write-Host "`n[1/6] PYTHON RUNTIME SERVICE (Google Cloud Run: $ServiceName / $Region)" -ForegroundColor Green
gcloud run services describe $ServiceName `
    --region=$Region `
    --project=$ProjectId `
    --format="table(metadata.name,status.url,status.latestReadyRevisionName,spec.template.spec.serviceAccountName)"

Write-Host "`n[2/6] DOCKER CONTAINER IMAGES (Google Artifact Registry: $ArtifactRepo)" -ForegroundColor Green
gcloud artifacts docker images list "$Region-docker.pkg.dev/$ProjectId/$ArtifactRepo/$ServiceName" `
    --include-tags `
    --project=$ProjectId

Write-Host "`n[3/6] CLOUD STORAGE BUCKET & TARIFF DATA (gs://$ProjectId-shipment-rating-data)" -ForegroundColor Green
gcloud storage ls -l "gs://$ProjectId-shipment-rating-data/**"

Write-Host "`n[4/6] CI/CD BUILD PIPELINE HISTORY (Google Cloud Build)" -ForegroundColor Green
gcloud builds list --limit=5 --project=$ProjectId --format="table(id,createTime,duration,status)"

Write-Host "`n[5/6] IAM ACCESS & SERVICE ACCOUNTS" -ForegroundColor Green
Write-Host "  Active gcloud Account : $(gcloud config get-value account)"
gcloud projects get-iam-policy $ProjectId `
    --flatten="bindings[].members" `
    --filter="bindings.members:rakesh.kumar123@techmahindra.com OR bindings.members:journeygpt-build@$ProjectId.iam.gserviceaccount.com" `
    --format="table(bindings.members,bindings.role)"

Write-Host "`n[6/6] LIVE CLOUD LOGGING (Last 10 Requests & Events on Cloud Run)" -ForegroundColor Green
gcloud logging read "resource.type=cloud_run_revision AND resource.labels.service_name=$ServiceName" `
    --limit=10 `
    --project=$ProjectId `
    --format="table(timestamp,severity,httpRequest.requestMethod,httpRequest.requestUrl,httpRequest.status,textPayload)"
