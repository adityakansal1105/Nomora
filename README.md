# Nomora — Pharma Compliance Intelligence Platform

## Architecture

```
Browser (Frontend) → Node.js Backend (port 3000) → Python RAG API (port 8000) → MongoDB
```

## Quick Start

```bash
./start.sh
```

Then open **http://localhost:3000**

---

## Manual Setup

### 1. RAG API (Python / FastAPI)
```bash
cd rag
pip install fastapi uvicorn pydantic google-genai
uvicorn rag_api:app --host 0.0.0.0 --port 8000 --reload
```

### 2. Node.js Backend
```bash
cd backend
npm install
npm run dev
```

### 3. Frontend
The frontend is served automatically by the Node.js backend at http://localhost:3000

---

## Environment Variables

### backend/.env
```
PORT=3000
MONGODB_URL=mongodb+srv://...   # already configured
RAG_API_URL=http://localhost:8000
```

### rag/.env
```
GEMINI_API_KEY=your-key-here    # already configured
GEMINI_MODEL=gemini-2.5-flash
```

---

## Dependencies

### Python (RAG API)
```
pip install fastapi uvicorn pydantic google-genai
```

### Node.js (Backend)
```
npm install   # in /backend directory
```
Node.js v18+ required.

---

## How It Works

1. **User fills 3-step form** (Company Profile → Products & Batches → Audit & Inspection)
2. **Data is POSTed** to Node.js `/api/analyze` → forwarded to RAG API `/analyze`
3. **RAG pipeline runs:**
   - Extracts requirements from regulation text (CDSCO, GMP, NPPA, SLA PDFs)
   - Maps user's company data to regulation schema
   - Runs rule-based matching (`match_requirements.py`)
   - Scores risks (`score_risk.py`)
   - Generates recommendations (`generate_recommendations.py`)
4. **Real results displayed** on dashboard — compliance score, issue counts, charts, issues feed
5. **RAG chatbot** answers questions grounded in actual analysis data

## Data Flow

```
Form Input → backend/src/utils/ai.service.js
           → rag/rag_api.py /analyze
           → rag/rag_api.py build_company_json() [maps form→schema]
           → rag/src/pipeline.py run_analysis()
           → [extract_requirements → match_requirements → score_risk → generate_recommendations]
           → structured JSON response → dashboard
```
