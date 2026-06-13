# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Goal

Academic RAG Agent for textbooks (e.g., CLRS _Introduction to Algorithms_) and course PPTs. Documents contain pseudocode, LaTeX math, and tables that must survive parsing/chunking intact.

## Tech Stack

### Backend (Python)
- **Python** 3.10+ (conda env: `rag-agent`)
- **Doc parsing:** `docling` — PDF → Markdown (preserves layout, formulas, tables)
- **Fallback:** `pymupdf`, `pypdf`
- **Orchestration:** `llama-index` (core framework for chunking, indexing, retrieval)
- **Embedding:** `llama-index-embeddings-huggingface` + `BAAI/bge-m3` (local, singleton)
- **Vector store:** FAISS (default), ChromaDB, Qdrant
- **LLM:** `openai` SDK pointed at DeepSeek API (OpenAI-compatible)
  - Default: `deepseek-v4-flash`, Pro: `deepseek-v4-pro`
- **Web:** FastAPI + uvicorn + SSE streaming

### Frontend (React)
- **Build:** Vite + React + TypeScript
- **CSS:** Tailwind CSS v4 (`@tailwindcss/vite` plugin)
- **Icons:** `lucide-react`
- **Markdown:** `react-markdown` v10 + `remark-math` + `rehype-katex`
- **Code highlight:** `react-syntax-highlighter` v16 (Prism, ESM)
- **Dev proxy:** Vite `/api` → `http://localhost:8000`

## Architecture (refactored — Core / Pipeline / Engine)

```
src/
├── core/                 # Shared: config + embedding singleton
│   ├── config.py
│   └── embedding.py      # BGE-M3 singleton (prevents duplicate loads)
├── pipeline/             # ETL: data processing
│   ├── ingestion.py      # MD5 incremental cache + ProcessPoolExecutor + fallback
│   └── chunking.py       # Anti-fracture chunking + PPT metadata cascading
└── engine/               # Online: retrieval + agent
    ├── retriever.py      # FAISS/ChromaDB indexing + top-K retrieval
    └── agent.py          # DeepSeek LLM + retriever → RAG pipeline

frontend/
└── src/
    ├── api.ts            # SSE stream parser (fetch + ReadableStream)
    ├── App.tsx           # Root: state management + streaming orchestration
    └── components/       # Header, ChatArea, MessageBubble, InputArea
```

## Core Business Rules (must follow)

1. **Anti-fracture chunking:** Never split a Markdown fenced code block (```) or LaTeX math block ($$) across chunks. Identify block boundaries before chunking.
2. **Large chunk strategy:** `chunk_size` 2000–4000 tokens, `chunk_overlap` 200.
3. **PPT metadata cascading:** When a Markdown file contains slide separators (`---`), attach the highest-level heading preceding that separator as metadata to all chunks from that slide.
4. **Embedding singleton:** Always import `create_embedding_model` from `src.core.embedding` — never create a separate instance.
5. **MD5 incremental cache:** Check `data/interim/{md5}.md` before re-parsing any document.

## Data Directory Layout

```
data/
  raw/           # Input PDFs and Markdown files
  interim/       # Parsed .md cache ({md5_hash}.md)
  vector_store/  # Persisted FAISS/ChromaDB index
```

## Environment

- Conda environment `rag-agent` is already active in this session
- `.env` must contain: `DEEPSEEK_API_KEY`, `DEEPSEEK_BASE_URL` (default: `https://api.deepseek.com/v1`)

## Development Commands

### Backend
```bash
conda activate rag-agent
pip install -r requirements.txt
python rebuild.py          # Full index rebuild (ingest → chunk → embed)
python main.py             # Interactive CLI
python server.py           # Web API + static hosting (:8000)
```

### Frontend
```bash
cd frontend
npm install
npm run dev                # Dev server (:5173, proxies /api → :8000)
npm run build              # Production build → dist/
```
