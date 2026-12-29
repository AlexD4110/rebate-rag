#!/bin/sh
# Deploys the web page to Cloud Run. Safe to run again: finished steps are skipped.
set -eu
cd "$(dirname "$0")"
PROJECT=rebate-rag

if [ -z "$(gcloud secrets versions list groq-api-key --project "$PROJECT" --filter=state=ENABLED --format='value(name)')" ]; then
  key=$(grep '^GROQ_API_KEY=' .env | cut -d= -f2- | tr -d "\"' \r\n")
  [ -n "$key" ] || { echo "GROQ_API_KEY is empty in .env"; exit 1; }
  printf %s "$key" | gcloud secrets versions add groq-api-key --data-file=- --project "$PROJECT"
fi

number=$(gcloud projects describe "$PROJECT" --format='value(projectNumber)')
gcloud secrets add-iam-policy-binding groq-api-key --project "$PROJECT" \
  --role=roles/secretmanager.secretAccessor \
  --member="serviceAccount:$number-compute@developer.gserviceaccount.com" >/dev/null
echo "Key stored and readable by the app."

# Lets Cloud Build read the uploaded source and publish the image.
gcloud projects add-iam-policy-binding "$PROJECT" --condition=None \
  --role=roles/run.builder \
  --member="serviceAccount:$number-compute@developer.gserviceaccount.com" >/dev/null
echo "Build permission granted. Waiting a minute for it to take effect..."
sleep 60

gcloud run deploy rebate-rag --project "$PROJECT" --source . --region us-west1 \
  --allow-unauthenticated --memory 2Gi --cpu 1 --max-instances 1 --concurrency 8 --cpu-boost \
  --set-secrets GROQ_API_KEY=groq-api-key:1
