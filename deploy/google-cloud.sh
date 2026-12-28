#!/usr/bin/env bash
# Puts this folder on Google Cloud Run. Run it in Google Cloud Shell; run it again to publish an update.
#   bash deploy/google-cloud.sh
# To use a project you already have:  PROJECT=my-project-id bash deploy/google-cloud.sh
set -euo pipefail

SERVICE=stock-analyzer
REGION=${REGION:-us-east1}      # the free allowance is worth the most in Google's cheapest regions; this one is close to Toronto
cd "$(dirname "$0")/.."
say() { printf '\n\033[1m%s\033[0m\n' "$*"; }
stop() { printf '\n%s\n' "$*" >&2; exit 1; }

# 1. Billing. Google asks for a card even for free use. Only you can add it.
ACCOUNTS=$(gcloud billing accounts list --filter=open=true --format='value(name.basename())')
[ -n "$ACCOUNTS" ] || stop "Google Cloud has no billing account for you yet. Add one at
  https://console.cloud.google.com/billing/create
then run this command again."

# 2. The project: the one you named, the one made last time, or a new one.
PROJECT=${PROJECT:-$(gcloud projects list --filter='projectId~^stock-analyzer-[a-z0-9]+$ AND lifecycleState=ACTIVE' --format='value(projectId)' --limit=1)}
if [ -z "$PROJECT" ]; then
  PROJECT=stock-analyzer-$(od -An -N3 -tx1 /dev/urandom | tr -d ' \n')
  say "Making a new Google Cloud project: $PROJECT"
  gcloud projects create "$PROJECT" --name="Stock Analyzer"
fi
say "Using project $PROJECT"

if [ "$(gcloud billing projects describe "$PROJECT" --format='value(billingEnabled)')" != "True" ]; then
  BILLING=$(head -n1 <<<"$ACCOUNTS")
  if [ "$(wc -l <<<"$ACCOUNTS")" -gt 1 ]; then
    gcloud billing accounts list --filter=open=true
    read -rp "Which ACCOUNT_ID should this project use? " BILLING
  fi
  gcloud billing projects link "$PROJECT" --billing-account="$BILLING" >/dev/null
fi

# 3. Turn on what Cloud Run needs, and let Google's builder build the app.
say "Turning on Cloud Run (about a minute)"
gcloud services enable run.googleapis.com cloudbuild.googleapis.com artifactregistry.googleapis.com compute.googleapis.com --project="$PROJECT"
NUMBER=$(gcloud projects describe "$PROJECT" --format='value(projectNumber)')
for try in 1 2 3 4 5 6; do      # a new project's builder account can take a minute to appear
  gcloud projects add-iam-policy-binding "$PROJECT" --member="serviceAccount:$NUMBER-compute@developer.gserviceaccount.com" \
    --role=roles/run.builder --condition=None >/dev/null 2>&1 && break
  [ "$try" = 6 ] && stop "Google's builder account isn't ready yet. Wait two minutes and run this again."
  sleep 15
done

# 4. Build and publish. One copy at most and none while nobody visits, so the cost stays low.
#    Open pages hold a connection. Google ends each one after an hour and the page reconnects by itself.
publish() {
  gcloud run deploy "$SERVICE" --source=. --project="$PROJECT" --region="$REGION" --allow-unauthenticated --quiet \
    --cpu=1 --memory=2Gi --min-instances=0 --max=1 --max-instances=1 --concurrency=80 --timeout=3600 --cpu-boost --cpu-throttling
}
say "Building and publishing (about 5 minutes)"
publish || { say "Trying once more, because new permissions can take two minutes to work"; sleep 90; publish; }

# 5. Keep only the newest build, because stored builds past 0.5 GB cost money.
POLICY=$(mktemp)
cat > "$POLICY" <<'JSON'
[{"name": "keep-newest", "action": {"type": "Keep"}, "mostRecentVersions": {"keepCount": 1}},
 {"name": "delete-older", "action": {"type": "Delete"}, "condition": {"olderThan": "1d"}}]
JSON
gcloud artifacts repositories set-cleanup-policies cloud-run-source-deploy --project="$PROJECT" --location="$REGION" \
  --policy="$POLICY" --no-dry-run >/dev/null || echo "Old builds won't be deleted automatically."
rm -f "$POLICY"

say "Your site is live: $(gcloud run services describe "$SERVICE" --project="$PROJECT" --region="$REGION" --format='value(status.url)')"
echo "Next, set a monthly spending limit for Cloud Run in project $PROJECT:"
echo "  https://console.cloud.google.com/billing/budgets"
