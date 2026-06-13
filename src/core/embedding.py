"""
Embedding model module — singleton factory for the BGE-M3 local model.

Prevents loading multiple copies of the large embedding model into GPU/CPU
memory (bge-m3 is ~2.2GB). All modules that need embeddings should call
`create_embedding_model()` which returns the same cached instance.
"""

from llama_index.embeddings.huggingface import HuggingFaceEmbedding

from src.core.config import (
    EMBEDDING_MODEL_NAME,
    EMBEDDING_DEVICE,
    EMBEDDING_BATCH_SIZE,
)

# Module-level singleton cache
_embed_model: HuggingFaceEmbedding = None


def create_embedding_model() -> HuggingFaceEmbedding:
    """
    Create and return the local HuggingFace embedding model (BGE-M3).

    Uses module-level caching (singleton pattern) to ensure only one
    model instance is loaded in memory regardless of how many callers
    request it.

    Returns:
        HuggingFaceEmbedding instance (cached after first call).
    """
    global _embed_model

    if _embed_model is None:
        _embed_model = HuggingFaceEmbedding(
            model_name=EMBEDDING_MODEL_NAME,
            device=EMBEDDING_DEVICE,
            embed_batch_size=EMBEDDING_BATCH_SIZE,
            trust_remote_code=True,
        )

    return _embed_model


def reset_embedding_model():
    """
    Release the cached embedding model from memory.
    Useful for testing or when GPU memory must be reclaimed.
    """
    global _embed_model
    _embed_model = None
