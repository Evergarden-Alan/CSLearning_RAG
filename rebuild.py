#!/usr/bin/env python3
"""Full index rebuild: ingest -> chunk -> embed -> store."""
import sys
import os
import pickle
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))

# Force UTF-8 on Windows to avoid GBK encoding errors with CJK/emoji
if sys.platform == "win32":
    os.environ["PYTHONIOENCODING"] = "utf-8"
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

import shutil
from src.core.config import VECTOR_STORE_DIR, DATA_DIR, VECTOR_STORE_TYPE
from src.pipeline.ingestion import ingest_all_parallel
from src.pipeline.chunking import chunk_documents
from src.engine.retriever import build_index

NODES_CACHE = DATA_DIR / "nodes_cache.pkl"


def rebuild():
    """Execute the full rebuild pipeline: ingest -> chunk -> embed -> store."""
    print("=" * 60)
    print("[rebuild] Starting full index rebuild")
    print("=" * 60)

    # Clean old vector store to avoid duplicate data
    if VECTOR_STORE_DIR.exists():
        try:
            shutil.rmtree(VECTOR_STORE_DIR)
            print(f"\n[cleanup] Removed old index: {VECTOR_STORE_DIR}")
        except PermissionError:
            print(f"\n[cleanup] WARNING: Could not remove old index (files in use), proceeding anyway")
            print(f"  If the rebuild fails, manually close the process locking: {VECTOR_STORE_DIR}")

    # Step 1+2: Ingest + Chunk (skip if cached nodes exist)
    all_nodes = None

    if NODES_CACHE.exists():
        print(f"\n[skip] Found cached nodes: {NODES_CACHE}")
        try:
            with open(NODES_CACHE, "rb") as f:
                all_nodes = pickle.load(f)
            print(f"  Loaded {len(all_nodes)} nodes from cache")
        except Exception as e:
            print(f"  Failed to load cache: {e}, re-running ingest + chunk")
            all_nodes = None

    if all_nodes is None:
        print("\n[1/3] Parsing documents...")
        data = ingest_all_parallel()
        pdfs, mds = data["pdfs"], data["markdowns"]
        print(f"  PDF: {len(pdfs)}, Markdown: {len(mds)}")

        print("\n[2/3] Chunking...")
        all_nodes = []
        for pdf in pdfs:
            all_nodes.extend(chunk_documents([pdf], is_ppt=False))
        for md in mds:
            is_ppt = "---" in md.get("content", "")
            all_nodes.extend(chunk_documents([md], is_ppt=is_ppt))
        print(f"  Total: {len(all_nodes)} nodes")

        # Save cache so step 3 can be retried independently
        with open(NODES_CACHE, "wb") as f:
            pickle.dump(all_nodes, f)
        print(f"  Cached to {NODES_CACHE}")

    # Step 3: Embed + Store
    print(f"\n[3/3] Writing to {VECTOR_STORE_TYPE.upper()}...")
    build_index(all_nodes)

    # Clean up cache on success
    if NODES_CACHE.exists():
        NODES_CACHE.unlink()
    print(f"\n[DONE] {len(all_nodes)} nodes indexed successfully")


if __name__ == "__main__":
    rebuild()

