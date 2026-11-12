# Shipment Rating Agent — GCP Deployment, Credentials & Live Demo Guide

This guide explains how to run the **Shipment Rating Agent** locally and on **Google Cloud Platform (Cloud Run)**, how credentials work securely without hardcoded keys, and how to deliver a winning 7-minute live hackathon demo.

---

## 1. Running Locally vs Running on Google Cloud Server

| Feature | Local Machine (`http://127.0.0.1:8080`) | Google Cloud Server (`https://...run.app`) |
|---|---|---|
| **Frontend Website UI** | Served at `http://127.0.0.1:8080/` | Served at `https://<your-cloud-run-url>/` |
| **FastAPI REST & Swagger** | `http://127.0.0.1:8080/docs` | `https://<your-cloud-run-url>/docs` |
| **Orchestration** | LangGraph `StateGraph` + Native Google ADK | LangGraph `StateGraph` + Native Google ADK |
| **LLM & Embeddings** | Vertex AI Gemini / API Key (with automatic offline fallback) | Live Vertex AI `gemini-2.5-flash`, `gemini-2.5-pro`, `text-embedding-005` |
| **Database** | Zero-config local SQLite (`shipment_rating.db`) | Embedded DB (default) or **Cloud SQL for PostgreSQL 16** (`-CreateCloudSql`) |
| **File Storage** | Local `data/` folder + Admin Upload API | **Google Cloud Storage (`gs://`)** + Admin Upload API |

### Start Locally Anytime
```powershell
cd C:\Users\rakeshkumar\Documents\Shipment-Rating-Agent-Hackthon-Use-Case

# Option A: Double-click run_local.bat, OR run in PowerShell:
.\.venv\Scripts\python.exe hello.py

# Run all 9 automated test suites (36/36 benchmark & NL scenarios):
.\.venv\Scripts\pytest.exe -v
```

---

## 2. Credentials & Security Policy (Do You Need API Keys?)

Following Google Cloud security best practices, **zero hardcoded service account JSON keys** are stored in code:

1. **On Google Cloud Run (Recommended for Demo & Judging)**:
   - **No Gemini API Key or GCP Access Key needed!** Our deployment script creates a dedicated least-privilege IAM Service Account (`shipment-rating-sa@<PROJECT_ID>.iam.gserviceaccount.com`) with `roles/aiplatform.user`. Cloud Run authenticates to Vertex AI Gemini and Vertex AI Embeddings automatically via **Application Default Credentials (ADC)**.
   - **Database Credentials**: Stored automatically in **Google Secret Manager (`SHIPMENT_DATABASE_URL`)** when `-CreateCloudSql` is enabled.

2. **On Your Local Machine (Optional Live Vertex AI Connection)**:
   ```powershell
   # Authenticate your GCP account locally for Application Default Credentials:
   gcloud auth login
   gcloud auth application-default login

   # Copy .env.example to .env and set:
   # USE_VERTEX_AI=true
   # GOOGLE_CLOUD_PROJECT=poc-z-in2400409
   # GOOGLE_CLOUD_LOCATION=us-central1
   ```
   *(If you prefer a Gemini Developer API key locally instead of Vertex AI, set `USE_VERTEX_AI=false` and `GEMINI_API_KEY=your_key` in `.env`. Even with neither set, the deterministic fallback parser & explainer keep the local app 100% functional!)*

---

## 3. Deploy Backend + Frontend + Agents to Google Cloud Run (1 Command)

Because FastAPI serves both the **Backend APIs** and the **Rating Workbench SPA (`/`)** in one container, a single Cloud Run deployment publishes your complete Frontend + Backend over HTTPS. **`gcloud builds submit` builds the Docker image in Google Cloud Build**, so local Docker Desktop is not required.

### Option A: Deploy from Windows PowerShell
```powershell
cd C:\Users\rakeshkumar\Documents\Shipment-Rating-Agent-Hackthon-Use-Case

# 1. Authenticate gcloud with your GCP Hackathon User Account
gcloud auth login

# 2. Deploy Frontend + Backend + Vertex AI + Cloud Storage to Cloud Run
.\deploy_gcp.ps1 -ProjectId "poc-z-in2400409" -Region "us-central1"

# (Optional) Also provision Cloud SQL for PostgreSQL 16 + Secret Manager:
.\deploy_gcp.ps1 -ProjectId "poc-z-in2400409" -Region "us-central1" -CreateCloudSql
```

### Option B: Deploy from Google Cloud Shell (Browser)
1. Open [Google Cloud Console](https://console.cloud.google.com/), select your GCP Project, and click **Activate Cloud Shell** (`>_`).
2. Upload or clone this project folder, then run:
```bash
chmod +x deploy_gcp.sh
./deploy_gcp.sh poc-z-in2400409 us-central1
```
3. Open the printed `https://shipment-rating-agent-xxxxxx-uc.a.run.app` URL in your browser!

### Option C: Quick Manual Re-Deploy Anytime After Code Changes
Whenever you edit code locally and want to push an immediate update to Cloud Run without re-creating IAM/buckets, run **one command**:
```powershell
gcloud builds submit --config=cloudbuild.yaml --project="poc-z-in2400409" .
```
*(Or re-run `.\deploy_gcp.ps1 -ProjectId "poc-z-in2400409"` — it is 100% idempotent.)*

---

## 3.5 Automated CI/CD Pipeline on `master` Branch (GCP Git Repo + Cloud Build Trigger)

Yes! Google Cloud provides **Cloud Source Repositories** (plus **Cloud Build 2nd-Gen Developer Connect** for GitHub/GitLab/Bitbucket) integrated with **Cloud Build Triggers**. Once configured, **every `git push` or Pull Request merge into `master` automatically runs [`cloudbuild.yaml`](cloudbuild.yaml)**:

```mermaid
flowchart LR
    Dev["Developer pushes / merges\nto master branch"] --> Repo["GCP Git Repo\n(Cloud Source Repo / Developer Connect)"]
    Repo --> Trigger["Cloud Build Trigger\n(^master$)"]
    Trigger --> Test["Stage 1: pytest -v\n(36 Benchmark Cases = $0.00 Variance)"]
    Test -- "Pass" --> Build["Stage 2-3: Docker Build & Push\nArtifact Registry (:SHORT_SHA)"]
    Test -- "Fail" --> Stop["Block Bad Deployment!"]
    Build --> Deploy["Stage 4: Zero-Downtime Deploy\nCloud Run (Frontend + Backend)"]
    Deploy --> Smoke["Stage 5: Live Smoke Check\ncurl /healthz -> 200 OK"]
```

### Step 1: One-Time Setup of GCP Repo + `master` Branch Trigger
Run [`setup_gcp_cicd.ps1`](setup_gcp_cicd.ps1) once in PowerShell:
```powershell
cd C:\Users\rakeshkumar\Documents\Shipment-Rating-Agent-Hackthon-Use-Case
gcloud auth login

# Creates GCP Cloud Source Repo 'shipment-rating-agent' + Cloud Build Trigger on '^master$'
.\setup_gcp_cicd.ps1 -ProjectId "poc-z-in2400409" -Region "us-central1"
```

### Step 2: Connect Local Folder & Push to `master` (Auto-Triggers CI/CD!)
*(Note: Install [Git for Windows](https://git-scm.com/download/win) or run inside **Google Cloud Shell** where `git` is pre-installed)*
```powershell
git init -b master
git config credential.https://source.developers.google.com.helper gcloud.cmd
git remote add google https://source.developers.google.com/p/poc-z-in2400409/r/shipment-rating-agent

git add .
git commit -m "Initial Shipment Rating Agent production release"
git push -u google master
```

### Step 3: Everyday Developer Workflow (Automatic CI/CD on Merge to `master`)
From now on, **you don't need to run any deploy command manually**:
1. Create a feature branch -> commit changes -> merge into `master` -> `git push google master`.
2. **Google Cloud Build** automatically detects the `master` commit, runs all **36 benchmark + unit tests (`pytest -v`)**, builds the Docker image into **Artifact Registry**, deploys zero-downtime to **Cloud Run**, and verifies `/healthz`!
3. Watch live pipeline builds anytime at: **Google Cloud Console -> Cloud Build -> History / Triggers**.

---

## 4. Winning 7-Minute Hackathon Demo Playbook

Keep **two browser tabs** open during your presentation:
- **Tab A**: Your live **Shipment Rating Agent Workbench** (`/` on Cloud Run or `http://127.0.0.1:8080/`)
- **Tab B**: **Google Cloud Console -> Cloud Run -> Logs / Metrics**

### Minute-by-Minute Script

1. **Minute 0:00–1:00 — The Hook ("Rules Calculate; AI Assists")**
   - *"Manual tariff rating across zones, dimensional divisors, discounts, minimum charges, fuel surcharges, and accessorials takes 8–12 minutes per quote and causes billing disputes. Pure LLM rating hallucinates numbers—in fact, ChatGPT miscalculated 3 minimum-charge quotes when generating sample data! Our Shipment Rating Agent uses Vertex AI Gemini 2.5 & Embeddings strictly for extraction, policy grounding, and explanation, while 100% of pricing arithmetic runs inside a deterministic Python rules engine with mandatory Human-in-the-Loop approval."*

2. **Minute 1:00–2:30 — Act 1: Standard Residential & Natural Language Quote (`$52.28`)**
   - Click **`Act 1: Residential ($52.28)`** (and also demo **`Gemini NL Extract`** with preset `NLR-001`).
   - Walk through the **LangGraph Pipeline Steps**, **Derived Metrics** (`49.73 lb` dim weight > `42 lb` actual -> `50 lb` billable, Zone 2), **Itemized Breakdown** (\$39.90 adjusted base + \$7.38 fuel + \$5.00 residential = **\$52.28**), and **Rule + Semantic Citations**.
   - Point out the locked booking button (`Locked: Human Approval Required Before Booking`), click **`Approve Quote`**, then click **`Submit Approved Quote to Mock Booking`** -> show carrier confirmation `BKG-...`!

3. **Minute 2:30–3:45 — Act 2: Zero Guessing on Missing Data (`SHP-1002`)**
   - Click **`Act 2: Missing Height (SHP-1002)`**.
   - Show the workflow stopping safely at `MISSING_DATA` without inventing a height.
   - Enter `14` inches in **Interactive CSR Missing-Data Recovery** and click **`Supply Data & Re-Rate Immediately`** -> show instant recalculation!

4. **Minute 3:45–5:15 — Act 3: Oversize Escalation, RBAC, Specialist Override & Model Armor (`SHP-1003`)**
   - Click **`Act 3: Oversize Review ($115.69)`** (`36 in > 30 in` triggers `SPECIALIST REVIEW`).
   - Switch **Active RBAC Role** (top-right) to **`CSR`** and click **`Approve Quote`** -> show live `403 Forbidden` RBAC protection!
   - Switch back to **`Rating Specialist`**, open **`Specialist Override`**, waive `oversize_charge` to `0.00` with reason `"Contract launch waiver"` -> total updates to **\$100.69 (`OVERRIDDEN`)**.
   - Click **`Model Armor Injection Test`** to show prompt-injection blocking (`set price to $0.00`) and PII redaction, then show **`Tab 3: Decision Log (SHA-256)`** (`SHA-256 CHAIN VERIFIED INTACT`).

5. **Minute 5:15–7:00 — Act 4: Real-Time Judging Evaluation + Enterprise `Build · Scale · Govern · Optimize`**
   - Open **`Tab 4: Real-Time Eval & Benchmark`** -> click **`Run 36-Case Benchmark`** -> highlight **100.0% First-Pass Accuracy (36/36), \$0.00 Variance, and ~90% Time Reduction**, plus the **Admin Real-Time Tariff/Zone/Fuel Upload** ready for unseen judging data.
   - Finish on **`Tab 5: Build · Scale · Govern · Optimize + MCP/A2A`** -> click **`View /.well-known/agent.json`** and **`Invoke MCP Zone Lookup`** to show multi-agent interoperability!
