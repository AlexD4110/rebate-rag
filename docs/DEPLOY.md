# Deploying to Cloud Run

The web page runs on Google Cloud Run and `openai/gpt-oss-20b` on Groq writes the answers.

## Before you start
- A Google Cloud project with billing turned on, and the
  [gcloud CLI](https://cloud.google.com/sdk/docs/install). Set a budget alert in Billing.
- A Groq API key from https://console.groq.com/keys. Check your limits at
  https://console.groq.com/settings/limits.
- A built index: `uv run rebate-rag ingest`.

## Try Groq on your machine first
Put `GROQ_API_KEY=...` in `.env`, then:

```bash
REBATE_RAG_MODELS__LLM_PROVIDER=groq uv run rebate-rag ask "Who can use Energy Savings Assistance?"
```

After the gcloud sign-in, `sh deploy.sh` does the steps below from the project folder. Create the
secret first, and set `PROJECT` in the script to your own.

## Once
```bash
gcloud auth login
```
```bash
gcloud config set project YOUR_PROJECT_ID
```
```bash
gcloud services enable run.googleapis.com cloudbuild.googleapis.com artifactregistry.googleapis.com secretmanager.googleapis.com
```

Store the key. `read -rs` keeps it off the screen and out of your shell history: paste it and
press Return.

```bash
gcloud secrets create groq-api-key --replication-policy=automatic
```
```bash
read -rs KEY && printf %s "$KEY" | gcloud secrets versions add groq-api-key --data-file=- && unset KEY
```

Let the service read it:

```bash
gcloud secrets add-iam-policy-binding groq-api-key --role=roles/secretmanager.secretAccessor --member="serviceAccount:$(gcloud projects describe "$(gcloud config get-value project)" --format='value(projectNumber)')-compute@developer.gserviceaccount.com"
```

Let it build the container (new projects don't allow this by default):

```bash
gcloud projects add-iam-policy-binding "$(gcloud config get-value project)" --condition=None --role=roles/run.builder --member="serviceAccount:$(gcloud projects describe "$(gcloud config get-value project)" --format='value(projectNumber)')-compute@developer.gserviceaccount.com"
```

## Deploy, and redeploy after each ingest
```bash
gcloud run deploy rebate-rag --source . --region us-west1 --allow-unauthenticated --memory 2Gi --cpu 1 --max-instances 1 --concurrency 8 --cpu-boost --set-secrets GROQ_API_KEY=groq-api-key:1
```

## Good to know
- `--max-instances 1` keeps the question limits in `config/default.yaml` meaningful and caps cost.
  The limits reset when the instance restarts.
- Groq's free tier also limits tokens per minute, which allows only about two questions a minute.
  When it refuses, the page shows its "something went wrong" message.
- Visitors' questions are sent to Groq.
- Errors are in the service's logs: `gcloud run services logs read rebate-rag --region us-west1`.
