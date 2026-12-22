"""Markdown policy ingestion, heading-aware chunking, and Qdrant indexing."""

import logging
import re
import uuid
from dataclasses import dataclass
from pathlib import Path

from qdrant_client import QdrantClient
from qdrant_client.models import Distance, PointStruct, VectorParams

from app.config import get_settings
from app.rag.embeddings import embed_texts, get_embedding_dimension

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class PolicyChunk:
    """A single chunk extracted from a Markdown policy document."""

    filename: str
    source: str
    section: str
    chunk_index: int
    text: str


def create_qdrant_client() -> QdrantClient:
    """Create a Qdrant client using remote URL (Docker/cloud) or local disk path."""
    settings = get_settings()
    if settings.qdrant_url:
        api_key = (
            settings.qdrant_api_key.get_secret_value()
            if settings.qdrant_api_key
            else None
        )
        return QdrantClient(url=settings.qdrant_url, api_key=api_key, timeout=15)
    settings.qdrant_local_path.mkdir(parents=True, exist_ok=True)
    return QdrantClient(path=str(settings.qdrant_local_path))


def make_point_id(filename: str, section: str, chunk_index: int) -> str:
    """Return a deterministic UUIDv5 so repeated ingestion is idempotent."""
    key = f"{filename}::{section}::{chunk_index}"
    return str(uuid.uuid5(uuid.NAMESPACE_URL, key))


def split_with_overlap(text: str, chunk_size: int, overlap: int) -> list[str]:
    """Split text into overlapping word windows while preserving order."""
    words = text.split()
    if not words:
        return []
    safe_overlap = min(overlap, max(0, chunk_size - 1))
    step = max(1, chunk_size - safe_overlap)
    chunks: list[str] = []
    for start in range(0, len(words), step):
        piece = " ".join(words[start : start + chunk_size])
        chunks.append(piece)
        if start + chunk_size >= len(words):
            break
    return chunks


def parse_markdown_policy(
    path: Path,
    chunk_size: int,
    overlap: int,
) -> list[PolicyChunk]:
    """Parse a Markdown policy into section-tagged overlapping chunks."""
    raw = path.read_text(encoding="utf-8")
    title_match = re.search(r"^#\s+(.+)$", raw, flags=re.MULTILINE)
    source = title_match.group(1).strip() if title_match else path.stem.replace("_", " ").title()

    sections = re.split(r"^##\s+", raw, flags=re.MULTILINE)[1:]
    chunks: list[PolicyChunk] = []

    for section_block in sections:
        lines = section_block.strip().splitlines()
        if not lines:
            continue
        section_title = lines[0].strip()
        body = "\n".join(lines[1:]).strip()
        if not body:
            continue

        # Remove horizontal rule separators left between Markdown sections.
        body = re.sub(r"^-{3,}\s*$", "", body, flags=re.MULTILINE).strip()

        for idx, piece in enumerate(split_with_overlap(body, chunk_size, overlap)):
            chunks.append(
                PolicyChunk(
                    filename=path.name,
                    source=source,
                    section=section_title,
                    chunk_index=idx,
                    text=f"{source} — {section_title}\n{piece}",
                )
            )
    return chunks


def load_all_policy_chunks(documents_dir: Path | None = None) -> list[PolicyChunk]:
    """Load and chunk all Markdown policy files from the documents directory."""
    settings = get_settings()
    docs_path = documents_dir or settings.documents_dir
    if not docs_path.exists():
        raise FileNotFoundError(f"Documents directory not found: {docs_path}")

    all_chunks: list[PolicyChunk] = []
    for md_file in sorted(docs_path.glob("*.md")):
        file_chunks = parse_markdown_policy(
            md_file,
            chunk_size=settings.chunk_size_words,
            overlap=settings.chunk_overlap_words,
        )
        all_chunks.extend(file_chunks)
    return all_chunks


def ensure_collection(
    client: QdrantClient,
    collection_name: str,
    vector_size: int,
) -> None:
    """Create the Qdrant collection with cosine distance if it does not exist."""
    if not client.collection_exists(collection_name=collection_name):
        client.create_collection(
            collection_name=collection_name,
            vectors_config=VectorParams(size=vector_size, distance=Distance.COSINE),
        )
        logger.info(
            "Created Qdrant collection '%s' (size=%d, distance=COSINE).",
            collection_name,
            vector_size,
        )


def ingest_policies(
    client: QdrantClient | None = None,
    documents_dir: Path | None = None,
) -> int:
    """Embed and idempotently upsert all policy documents into Qdrant.

    Returns the total number of chunks upserted.
    """
    settings = get_settings()
    chunks = load_all_policy_chunks(documents_dir=documents_dir)
    if not chunks:
        logger.warning("No policy chunks found to ingest.")
        return 0

    vectors = embed_texts([chunk.text for chunk in chunks])
    vector_size = get_embedding_dimension()

    owns_client = client is None
    qdrant = client if client is not None else create_qdrant_client()
    try:
        ensure_collection(qdrant, settings.qdrant_collection, vector_size)
        points = [
            PointStruct(
                id=make_point_id(chunk.filename, chunk.section, chunk.chunk_index),
                vector=vector,
                payload={
                    "filename": chunk.filename,
                    "source": chunk.source,
                    "section": chunk.section,
                    "chunk_index": chunk.chunk_index,
                    "text": chunk.text,
                },
            )
            for chunk, vector in zip(chunks, vectors, strict=True)
        ]
        qdrant.upsert(collection_name=settings.qdrant_collection, points=points, wait=True)
        logger.info(
            "Upserted %d policy chunks into '%s'.",
            len(points),
            settings.qdrant_collection,
        )
        return len(points)
    finally:
        if owns_client:
            qdrant.close()


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")
    total = ingest_policies()
    print(f"Indexed {total} policy chunks into Qdrant collection '{get_settings().qdrant_collection}'.")
