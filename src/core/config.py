"""
Centralized configuration for the RAG Agent project.
All tunable parameters and paths are managed here.
"""

import os
from pathlib import Path
from dotenv import load_dotenv

# Load environment variables from .env file
load_dotenv()

# ── Project paths ──────────────────────────────────────────────────────────
PROJECT_ROOT = Path(__file__).parent.parent.parent  # src/core/config.py → project root
DATA_DIR = PROJECT_ROOT / "data"
RAW_DATA_DIR = DATA_DIR / "raw"
INTERIM_DATA_DIR = DATA_DIR / "interim"               # parsed .md intermediate files
VECTOR_STORE_DIR = DATA_DIR / "vector_store"
SRC_DIR = PROJECT_ROOT / "src"

# ── DeepSeek API ───────────────────────────────────────────────────────────
# API docs: https://api.deepseek.com
# OpenAI-compatible: base_url = https://api.deepseek.com
# Anthropic-compatible: base_url = https://api.deepseek.com/anthropic
DEEPSEEK_API_KEY = os.getenv("DEEPSEEK_API_KEY", "")
DEEPSEEK_BASE_URL = os.getenv("DEEPSEEK_BASE_URL", "https://api.deepseek.com")
DEEPSEEK_CHAT_MODEL = "deepseek-v4-flash"     # fast, cost-effective
DEEPSEEK_PRO_MODEL = "deepseek-v4-pro"        # more capable
DEEPSEEK_REASONER_MODEL = "deepseek-reasoner" # R1 (deprecated after 2026/07/24, maps to v4-flash non-thinking)

# DeepSeek extended parameters (v4-pro supports reasoning_effort and thinking)
REASONING_EFFORT = "high"       # "low" | "medium" | "high" (v4-pro only)
THINKING_ENABLED = True         # enable thinking/reasoning chain-of-thought

# ── Embedding Model ────────────────────────────────────────────────────────
EMBEDDING_MODEL_NAME = str(PROJECT_ROOT / "bge-m3")  # local model; use "BAAI/bge-m3" to download from HF
EMBEDDING_DEVICE = "cuda"  # "cuda" if GPU available, "cpu" fallback
EMBEDDING_BATCH_SIZE = 8   # 8GB GPU 推荐 4-8；16+ 容易 OOM

# ── Docling Acceleration ────────────────────────────────────────────────────
# NOTE: device="cuda" may cause OOM with OCR ONNX models on 8GB GPUs.
#   Use "auto" for safe auto-detection, "cpu" if memory is tight.
DOCLING_DEVICE = "auto"          # layout/table 模型设备
DOCLING_NUM_THREADS = 4          # OCR 等 CPU 任务的线程数
DOCLING_PARALLEL_WORKERS = 1     # PDF 并行数: >1 会成倍消耗内存

# ── Chunking Parameters ────────────────────────────────────────────────────
CHUNK_SIZE = 3000       # tokens (large chunk strategy for DeepSeek cache)
CHUNK_OVERLAP = 200     # tokens
MAX_CHUNK_SIZE = 4000   # hard upper limit

# ── Vector Store ───────────────────────────────────────────────────────────
VECTOR_STORE_TYPE = "faiss"  # "faiss" | "chromadb" | "qdrant"
FAISS_EMBED_DIM = 1024      # bge-m3 embedding dimension

# ChromaDB (if chosen)
CHROMA_COLLECTION_NAME = "rag_academic_docs"

# Qdrant (if chosen)
QDRANT_HOST = "localhost"
QDRANT_PORT = 6333

# ── Retrieval ──────────────────────────────────────────────────────────────
RETRIEVAL_TOP_K = 5
SIMILARITY_THRESHOLD = 0.5  # minimum similarity score

# ── LLM Generation ─────────────────────────────────────────────────────────
LLM_TEMPERATURE = 0.1
LLM_MAX_TOKENS = 4096
LLM_TIMEOUT = 60  # seconds

SYSTEM_PROMPT = """\
你是一位严谨的计算机科学助教。你的回答必须严格基于提供的上下文资料。

要求：
1. 针对代码块（伪代码/算法），逐步解释其逻辑和执行流程。
2. 针对数学公式，拆解每个符号的含义并给出直观解释。
3. 如果上下文中没有足够信息，请明确说明"此问题需要更多资料来回答"。
4. 在回答末尾，列出你引用的资料来源（文档名或段落编号）。
5. 使用中文回答，但保留专业术语的英文原名。
"""
