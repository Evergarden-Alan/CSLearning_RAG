"""
Vector store and retrieval module.
Supports FAISS (default, fast) and ChromaDB (fallback).
Uses the shared singleton embedding model from src.core.embedding.
"""

from pathlib import Path
from typing import List, Optional

from llama_index.core import VectorStoreIndex, StorageContext
from llama_index.core.schema import TextNode
from llama_index.core.retrievers import VectorIndexRetriever

from src.core.config import (
    VECTOR_STORE_DIR,
    VECTOR_STORE_TYPE,
    FAISS_EMBED_DIM,
    CHROMA_COLLECTION_NAME,
    RETRIEVAL_TOP_K,
    SIMILARITY_THRESHOLD,
)
from src.core.embedding import create_embedding_model


# ── FAISS ─────────────────────────────────────────────────────────────────────

def build_faiss_index(
    nodes: List[TextNode],
    persist_dir: Optional[Path] = None,
) -> VectorStoreIndex:
    """
    Embed nodes and persist to FAISS (in-memory build, one-shot disk write).

    Args:
        nodes: List of TextNode objects to index.
        persist_dir: Directory for FAISS persistence. Defaults to VECTOR_STORE_DIR.

    Returns:
        A LlamaIndex VectorStoreIndex ready for querying.
    """
    import faiss
    from llama_index.vector_stores.faiss import FaissVectorStore

    persist_dir = persist_dir or VECTOR_STORE_DIR
    persist_dir = Path(persist_dir)
    persist_dir.mkdir(parents=True, exist_ok=True)

    embed_model = create_embedding_model()

    # FAISS inner-product -> cosine similarity via normalized vectors
    faiss_index = faiss.IndexFlatIP(FAISS_EMBED_DIM)
    vector_store = FaissVectorStore(faiss_index=faiss_index)

    storage_context = StorageContext.from_defaults(vector_store=vector_store)

    index = VectorStoreIndex(
        nodes=nodes,
        storage_context=storage_context,
        embed_model=embed_model,
        show_progress=True,
    )

    # Persist to disk
    index.storage_context.persist(persist_dir=str(persist_dir))
    print(f"[retriever] FAISS index built: {len(nodes)} nodes -> '{persist_dir}'")
    return index


def load_faiss_index(
    persist_dir: Optional[Path] = None,
) -> Optional[VectorStoreIndex]:
    """
    Load a persisted FAISS index from disk.

    Returns None if the persist directory doesn't exist or has no index.
    """
    from llama_index.vector_stores.faiss import FaissVectorStore
    from llama_index.core import load_index_from_storage

    persist_dir = persist_dir or VECTOR_STORE_DIR
    persist_dir = Path(persist_dir)

    faiss_file = persist_dir / "default__vector_store.json"
    if not faiss_file.exists():
        print(f"[retriever] FAISS index not found at: {persist_dir}")
        return None

    embed_model = create_embedding_model()
    vector_store = FaissVectorStore.from_persist_dir(str(persist_dir))
    storage_context = StorageContext.from_defaults(
        vector_store=vector_store,
        persist_dir=str(persist_dir),
    )
    index = load_index_from_storage(storage_context, embed_model=embed_model)
    print(f"[retriever] Loaded FAISS index from: {persist_dir}")
    return index


# ── ChromaDB (fallback) ───────────────────────────────────────────────────────

def build_chroma_index(
    nodes: List[TextNode],
    collection_name: str = CHROMA_COLLECTION_NAME,
    persist_dir: Optional[Path] = None,
) -> VectorStoreIndex:
    """
    Embed nodes and persist them to a local ChromaDB vector store.
    """
    import chromadb
    from llama_index.vector_stores.chroma import ChromaVectorStore

    persist_dir = persist_dir or VECTOR_STORE_DIR
    persist_dir = Path(persist_dir)
    persist_dir.mkdir(parents=True, exist_ok=True)

    embed_model = create_embedding_model()

    chroma_client = chromadb.PersistentClient(path=str(persist_dir))
    chroma_collection = chroma_client.get_or_create_collection(name=collection_name)

    vector_store = ChromaVectorStore(chroma_collection=chroma_collection)
    storage_context = StorageContext.from_defaults(vector_store=vector_store)

    index = VectorStoreIndex(
        nodes=nodes,
        storage_context=storage_context,
        embed_model=embed_model,
        show_progress=True,
    )

    print(f"[retriever] ChromaDB index built: {len(nodes)} nodes -> '{persist_dir}'")
    return index


def load_chroma_index(
    collection_name: str = CHROMA_COLLECTION_NAME,
    persist_dir: Optional[Path] = None,
) -> Optional[VectorStoreIndex]:
    """
    Load an existing ChromaDB index from disk.
    """
    import chromadb
    from llama_index.vector_stores.chroma import ChromaVectorStore

    persist_dir = persist_dir or VECTOR_STORE_DIR
    persist_dir = Path(persist_dir)

    if not persist_dir.exists():
        print(f"[retriever] Vector store directory not found: {persist_dir}")
        return None

    embed_model = create_embedding_model()
    chroma_client = chromadb.PersistentClient(path=str(persist_dir))

    try:
        chroma_collection = chroma_client.get_collection(name=collection_name)
    except Exception:
        print(f"[retriever] Collection '{collection_name}' not found.")
        return None

    if chroma_collection.count() == 0:
        print(f"[retriever] Collection '{collection_name}' is empty.")
        return None

    vector_store = ChromaVectorStore(chroma_collection=chroma_collection)
    index = VectorStoreIndex.from_vector_store(
        vector_store=vector_store,
        embed_model=embed_model,
    )
    print(f"[retriever] Loaded ChromaDB index: {chroma_collection.count()} vectors")
    return index


# ── Unified dispatch ──────────────────────────────────────────────────────────

def build_index(
    nodes: List[TextNode],
    store_type: Optional[str] = None,
    persist_dir: Optional[Path] = None,
) -> VectorStoreIndex:
    """Build index using configured vector store type."""
    store_type = store_type or VECTOR_STORE_TYPE
    persist_dir = persist_dir or VECTOR_STORE_DIR

    if store_type == "faiss":
        return build_faiss_index(nodes, persist_dir=persist_dir)
    elif store_type == "chromadb":
        return build_chroma_index(nodes, persist_dir=persist_dir)
    else:
        raise ValueError(f"Unsupported vector store type: {store_type}")


def load_existing_index(
    store_type: Optional[str] = None,
    persist_dir: Optional[Path] = None,
) -> Optional[VectorStoreIndex]:
    """Load index from configured vector store type."""
    store_type = store_type or VECTOR_STORE_TYPE
    persist_dir = persist_dir or VECTOR_STORE_DIR

    if store_type == "faiss":
        return load_faiss_index(persist_dir=persist_dir)
    elif store_type == "chromadb":
        return load_chroma_index(persist_dir=persist_dir)
    else:
        raise ValueError(f"Unsupported vector store type: {store_type}")


# ── Retrieval ─────────────────────────────────────────────────────────────────

def create_retriever(
    index: VectorStoreIndex,
    top_k: int = RETRIEVAL_TOP_K,
    similarity_threshold: float = SIMILARITY_THRESHOLD,
) -> VectorIndexRetriever:
    """Create a retriever from a VectorStoreIndex."""
    retriever = VectorIndexRetriever(
        index=index,
        similarity_top_k=top_k,
    )
    return retriever


def retrieve(
    retriever: VectorIndexRetriever,
    query: str,
) -> List[dict]:
    """Retrieve top-K relevant nodes for a query."""
    results = retriever.retrieve(query)

    output: List[dict] = []
    for node_with_score in results:
        output.append({
            "text": node_with_score.node.get_content(),
            "score": round(node_with_score.score or 0.0, 4),
            "metadata": node_with_score.node.metadata,
        })

    return output


def search(
    query: str,
    index: Optional[VectorStoreIndex] = None,
    top_k: int = RETRIEVAL_TOP_K,
) -> List[dict]:
    """Convenience: load index, retrieve, return formatted results."""
    if index is None:
        index = load_existing_index()

    if index is None:
        print("[retriever] No index available. Build the index first.")
        return []

    retriever = create_retriever(index, top_k=top_k)
    return retrieve(retriever, query)
