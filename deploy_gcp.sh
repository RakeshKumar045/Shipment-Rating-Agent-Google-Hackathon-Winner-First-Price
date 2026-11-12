#!/usr/bin/env bash
# One-Command Google Cloud Shell / Linux Deployment Script for Shipment Rating Agent
set -euo pipefail

PROJECT_ID="${1:-$(gcloud config get-value project)}"
REGION="${2:-us-central1}"
SERVICE_NAME="shipment-rating-agent"
ARTIFACT_REPO="shipment-rating"
SA_NAME="shipment-rating-sa"
SA_EMAIL="${SA_NAME}@${PROJECT_ID}.iam.gserviceaccount.com"
BUCKET_NAME="${PROJECT_ID}-shipment-rating-data"

echo "=== Deploying Shipment Rating Agent to Google Cloud (${PROJECT_ID} / ${REGION}) ==="

gcloud services enable \
  run.googleapis.com \
  aiplatform.googleapis.com \
  sqladmin.googleapis.com \
  storage.googleapis.com \
  secretmanager.googleapis.com \
  cloudbuild.googleapis.com \
  artifactregistry.googleapis.com \
  logging.googleapis.com \
  monitoring.googleapis.com \
  cloudtrace.googleapis.com \
  --project="${PROJECT_ID}"

gcloud iam service-accounts create "${SA_NAME}" \
  --display-name="Shipment Rating Agent Cloud Run & Build SA" \
  --project="${PROJECT_ID}" 2>/dev/null || true

for ROLE in \
  roles/aiplatform.user \
  roles/cloudsql.client \
  roles/storage.admin \
  roles/artifactregistry.admin \
  roles/run.admin \
  roles/iam.serviceAccountUser \
  roles/secretmanager.secretAccessor \
  roles/cloudtrace.agent \
  roles/logging.logWriter \
  roles/monitoring.metricWriter; do
  gcloud projects add-iam-policy-binding "${PROJECT_ID}" \
    --member="serviceAccount:${SA_EMAIL}" \
    --role="${ROLE}" \
    --condition=None \
    --quiet >/dev/null
done

gcloud storage buckets create "gs://${BUCKET_NAME}" --location="${REGION}" --project="${PROJECT_ID}" 2>/dev/null || true
gcloud storage cp data/tariffs.json "gs://${BUCKET_NAME}/tariffs/tariffs.json" --project="${PROJECT_ID}" || true
gcloud storage cp data/accessorial_rules.json "gs://${BUCKET_NAME}/tariffs/accessorial_rules.json" --project="${PROJECT_ID}" || true
gcloud storage cp data/zone_table.csv "gs://${BUCKET_NAME}/zones/zone_table.csv" --project="${PROJECT_ID}" || true
gcloud storage cp data/fuel_index.json "gs://${BUCKET_NAME}/fuel/fuel_index.json" --project="${PROJECT_ID}" || true

gcloud artifacts repositories create "${ARTIFACT_REPO}" \
  --repository-format=docker \
  --location="${REGION}" \
  --project="${PROJECT_ID}" 2>/dev/null || true

gcloud builds submit \
  --config="cloudbuild.yaml" \
  --substitutions="_REGION=${REGION},_REPO=${ARTIFACT_REPO},_SERVICE_NAME=${SERVICE_NAME},_SA_NAME=${SA_NAME}" \
  --project="${PROJECT_ID}" .

SERVICE_URL="$(gcloud run services describe "${SERVICE_NAME}" --region="${REGION}" --project="${PROJECT_ID}" --format='value(status.url)')"
echo "================================================================"
echo "LIVE ON GOOGLE CLOUD RUN: ${SERVICE_URL}"
echo "OpenAPI Docs           :  ${SERVICE_URL}/docs"
echo "================================================================"
