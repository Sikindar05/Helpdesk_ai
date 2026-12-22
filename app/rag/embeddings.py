"""Sentence Transformers embedding wrapper with singleton caching."""

from functools import lru_cache

from sentence_transformers import SentenceTransformer

from app.config import get_settings


@lru_cache(maxsize=1)
def get_embedding_model() -> SentenceTransformer:
    """Load and cache the configured SentenceTransformer model once per process."""
    settings = get_settings()
    return SentenceTransformer(settings.embedding_model)


def get_embedding_dimension() -> int:
    """Return the vector dimension produced by the configured embedding model."""
    model = get_embedding_model()
    if hasattr(model, "get_embedding_dimension"):
        dim = model.get_embedding_dimension()
    else:
        dim = model.get_sentence_embedding_dimension()
    if dim is None:
        raise RuntimeError("Could not determine embedding dimension.")
    return int(dim)


def embed_texts(texts: list[str]) -> list[list[float]]:
    """Generate unit-normalized embedding vectors for a batch of texts."""
    if not texts:
        return []
    vectors = get_embedding_model().encode(
        texts,
        normalize_embeddings=True,
        convert_to_numpy=True,
        show_progress_bar=False,
    )
    return vectors.tolist()


def embed_query(query: str) -> list[float]:
    """Generate a single unit-normalized embedding vector for a user query."""
    cleaned = query.strip()
    if not cleaned:
        raise ValueError("Cannot embed an empty query string.")
    return embed_texts([cleaned])[0]
