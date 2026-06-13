# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Goal

Academic RAG Agent for textbooks (e.g., CLRS _Introduction to Algorithms_) and course PPTs. Documents contain pseudocode, LaTeX math, and tables that must survive parsing/chunking intact.

## Tech Stack

- **Python** 3.10+ (conda env: `rag-agent`)
- **Doc parsing:** `docling` — PDF → Markdown (preserves layout, formulas, tables)
- **Orchestration:** `llama-index` (core framework for chunking, indexing, retrieval)
- **Embedding:** `llama-index-embeddings-huggingface` + `BAAI/bge-m3` (local)
- **Vector store:** `chromadb` or `qdrant-client` (local, persisted to `data/vector_store/`)
- **LLM:** `openai` SDK pointed at DeepSeek API (OpenAI-compatible)
  - Default model: `deepseek-chat` (V3)
  - Alternate: `deepseek-reasoner` (R1)
- **Config:** `.env` for secrets, `config.py` for centralized parameters

## Core Business Rules (must follow)

1. **Anti-fracture chunking:** Never split a Markdown fenced code block (```) or LaTeX math block ($$) across chunks. Identify block boundaries before chunking.
2. **Large chunk strategy:** `chunk_size` 2000–4000 tokens, `chunk_overlap` 200. DeepSeek's low-cost long-context caching makes large chunks viable.
3. **PPT metadata cascading:** When a Markdown file contains slide separators (`---`), attach the highest-level heading preceding that separator as metadata to all chunks from that slide.

## Architecture (per project blueprint)

Phased build-out, each phase verified before proceeding:

| Phase | Module | Purpose |
|-------|--------|---------|
| 1 | `config.py`, `.env` | Project skeleton, env vars, centralized config |
| 2 | `src/ingestion.py` | Docling PDF→Markdown + native Markdown reader |
| 3 | `src/chunking_and_embed.py` | Custom `MarkdownNodeParser` with anti-fracture logic + `bge-m3` embedding |
| 4 | `src/retriever.py` | ChromaDB/Qdrant indexing + top-K retrieval |
| 5 | `src/agent.py` | DeepSeek LLM (OpenAI SDK) + retriever → RAG pipeline |
| 6 | `main.py` | Interactive CLI REPL |

## Data Directory Layout

```
data/
  raw/           # Input PDFs and Markdown files
  vector_store/  # Persisted vector DB
```

## Environment

- Conda environment `rag-agent` is already active in this session
- `.env` must contain: `DEEPSEEK_API_KEY`, `DEEPSEEK_BASE_URL` (default: `https://api.deepseek.com/v1`)

## Development Commands

_To be added as each phase is implemented._ For now:
- Activate environment: `conda activate rag-agent`
- Install deps: `pip install -r requirements.txt`
