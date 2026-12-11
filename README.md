# ExportIQ — AI-Powered Export Compliance & Intelligence Platform

> **LogiTHON 3.0 – Grand Finale Project**

ExportIQ is an integrated, full-stack enterprise B2B export compliance and trade intelligence platform built for Indian exporters. It combines **Google Gemini AI**, **Retrieval-Augmented Generation (RAG)** backed by **PostgreSQL + pgvector**, **Intelligent Document Processing (PyMuPDF + PaddleOCR)**, and a **deterministic Python Rule Engine** to analyze export readiness, catch document discrepancies, evaluate export incentives, monitor regulatory updates, and generate downloadable Export Intelligence Reports.

---

## Primary Demonstration Scenario

**Indian Perfume Exporter → UAE Importer** (`Eau de Parfum Floral Essence 100ml`, HS `33030040`)
- Sample Commercial Invoice (`100 Units`, `4500.00 USD`, HS `33030040`)
- Sample Packing List (`90 Units`, `16525.00 AED`, missing HS code)
- All demonstration records are explicitly tagged as **Sample Data / Sample Demo**.

---

## Architecture & Technology Stack

- **Frontend**: React 18, TypeScript, Vite, Tailwind CSS, Lucide React icons, Recharts
- **Backend**: Python 3.13, FastAPI, Pydantic v2, SQLAlchemy 2.0, ReportLab, httpx, BeautifulSoup4
- **AI & RAG**: Google Gemini API (`google-genai`), Gemini Embedding API (`text-embedding-004`)
- **Document Processing**: PyMuPDF (`pymupdf`) + PaddleOCR (`paddleocr`)
- **Database**: PostgreSQL (`exportiq` database — separate from any existing `ProcureAI` database) + `pgvector` extension
- **Deployment**: Docker & Docker Compose (`pgvector/pgvector:pg17` + Backend + Nginx Frontend)

---

## Six Core Modules & 11 Navigation Views

1. **Dashboard** — Workspace KPIs, Recharts risk severity breakdown, search/filter, recent alerts, reports, and activity feed.
2. **New Export Analysis** — Shared Export Workspace creation (product, origin, destination, HS code, shipment profile).
3. **AI Export Copilot** — RAG-grounded Gemini chat with active workspace context, session history, strict non-hallucination rules, and cited PostgreSQL sources.
4. **Document Intelligence** — PDF upload & validation, PyMuPDF + PaddleOCR extraction, Pydantic-validated structured field extraction (12 fields), and missing-field alerts.
5. **Compliance Intelligence** — Product & destination rule checks, HS code-assisted classification, export document checklist, and non-guarantee disclaimer.
6. **Incentive Discovery** — Deterministic eligibility checks for **RoDTEP**, **Duty Drawback**, **Advance Authorisation**, and **EPCG** without fabricated rates.
7. **Risk & Error Detection** — Deterministic Python Rule Engine comparing actual extracted document values across PDFs (quantity, currency, value, invoice number, exporter, importer, product description, HS code, origin/destination, missing fields/docs).
8. **Regulatory Update Monitor** — Official source registry (DGFT, CBIC, incentive portals, UAE Montaji), live URL refresh with accurate status/error reporting, PDF/text snapshot diffing, and dated alerts.
9. **Export Reports** — Consolidated, downloadable ReportLab PDF Export Intelligence Report built from live database analysis.
10. **Knowledge Base** — Admin interface to ingest regulatory PDFs/text, generate Gemini embeddings, and test PostgreSQL vector/similarity search.
11. **Settings** — Live PostgreSQL, `pgvector`, Gemini API key, and upload security diagnostics.

---

## Environment Variables (`.env`)

Copy `.env.example` to `.env` in the repository root and configure:

```env
GEMINI_API_KEY=your_google_gemini_api_key
GEMINI_CHAT_MODEL=gemini-2.5-flash
GEMINI_EMBEDDING_MODEL=text-embedding-004
DATABASE_URL=postgresql+psycopg2://postgres:YOUR_POSTGRES_PASSWORD@localhost:5432/exportiq
MAX_UPLOAD_SIZE_MB=15
ALLOWED_ORIGIN=http://localhost:5173
APP_ENV=development
```

> **Security**: API keys live strictly in backend `.env`. Never expose `GEMINI_API_KEY` in `frontend/`.

---

## PostgreSQL & `pgvector` Setup

### Option 1: Existing Local PostgreSQL (Windows PostgreSQL 18)

1. Ensure PostgreSQL is running and `.env` has your `DATABASE_URL` pointing to database `exportiq` (this will **never** modify `ProcureAI`).
2. Initialize the `exportiq` database and tables:
   ```powershell
   backend\.venv\Scripts\python.exe scripts\init_db.py
   ```
3. **Installing `pgvector` on Windows PostgreSQL 18** (if not already installed):
   - Obtain or build the `pgvector` binaries compiled for PostgreSQL 18 x64 (`vector.dll`, `vector.control`, `vector--*.sql`).
   - Copy `vector.dll` to `C:\Program Files\PostgreSQL\18\lib\`.
   - Copy `vector.control` and `vector--*.sql` to `C:\Program Files\PostgreSQL\18\share\extension\`.
   - Run `CREATE EXTENSION IF NOT EXISTS vector;` inside the `exportiq` database (or re-run `scripts\init_db.py` to add the `VECTOR(768)` column and HNSW index).
   - *Note*: If `pgvector` binaries are not yet present in your local PostgreSQL 18 installation, ExportIQ automatically stores embeddings in PostgreSQL `JSONB` fallback mode and reports exact install steps in `Settings`.

### Option 2: Docker Compose (Preconfigured with `pgvector`)

```bash
cp .env.example .env
# Add GEMINI_API_KEY in .env
docker compose up --build
```
- Frontend: `http://localhost:5173`
- Backend API: `http://localhost:8000`
- PostgreSQL + pgvector: `localhost:5433` (database `exportiq`)

---

## Local Development Run Commands

### Backend (FastAPI)
```powershell
cd backend
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

### Frontend (React + Vite)
```powershell
cd frontend
npm run dev
```

### Automated Tests
```powershell
backend\.venv\Scripts\python.exe -m pytest backend\tests -v
```
