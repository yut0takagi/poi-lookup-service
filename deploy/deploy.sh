#!/usr/bin/env bash
# Build and deploy the POI Lookup Service to Cloud Run.
#
# Prerequisites (one-time):
#   gcloud auth login && gcloud config set project "$PROJECT_ID"
#   gcloud services enable run.googleapis.com artifactregistry.googleapis.com \
#       places-backend.googleapis.com secretmanager.googleapis.com
#   gcloud artifacts repositories create poi --repository-format=docker --location="$REGION"
#   printf '%s' "$YOUR_PLACES_KEY" | gcloud secrets create places-api-key --data-file=-
#   printf '%s' "$YOUR_API_KEYS"   | gcloud secrets create poi-api-keys   --data-file=-
set -euo pipefail

PROJECT_ID="${PROJECT_ID:?set PROJECT_ID}"
REGION="${REGION:-asia-northeast1}"
IMAGE="${REGION}-docker.pkg.dev/${PROJECT_ID}/poi/poi-lookup-service:latest"

ROOT="$(cd "$(dirname "$0")/.." && pwd)"

echo ">> Building image: ${IMAGE}"
gcloud builds submit "${ROOT}" \
  --tag "${IMAGE}" \
  --config /dev/stdin <<CLOUDBUILD
steps:
  - name: gcr.io/cloud-builders/docker
    args: ["build", "-f", "deploy/Dockerfile", "-t", "${IMAGE}", "."]
images: ["${IMAGE}"]
CLOUDBUILD

echo ">> Deploying service"
TMP="$(mktemp)"
sed -e "s#PROJECT_ID#${PROJECT_ID}#g" -e "s#REGION#${REGION}#g" \
  "${ROOT}/deploy/service.yaml" > "${TMP}"
gcloud run services replace "${TMP}" --region "${REGION}"
rm -f "${TMP}"

echo ">> Done. URL:"
gcloud run services describe poi-lookup-service --region "${REGION}" \
  --format='value(status.url)'
