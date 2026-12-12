"""ChromaDB storage. Every search is limited to one owner."""

from dataclasses import dataclass
from functools import cache

import chromadb
from chromadb.config import Settings as ChromaSettings
from django.conf import settings

from . import ollama

TOP_K = 5


@dataclass(frozen=True)
class Hit:
    document_id: str
    filename: str
    page: int
    text: str


@cache
def collection():
    client = chromadb.PersistentClient(
        path=str(settings.CHROMA_DIR), settings=ChromaSettings(anonymized_telemetry=False)
    )
    return client.get_or_create_collection(
        "chunks", configuration={"hnsw": {"space": "cosine"}}, embedding_function=None
    )


def add(document_id, owner_id, filename, chunks, embeddings):
    collection().upsert(
        # Stable ids make a rerun overwrite instead of duplicate.
        ids=[f"{document_id}:{chunk.index}" for chunk in chunks],
        embeddings=embeddings,
        documents=[chunk.text for chunk in chunks],
        metadatas=[
            {
                "document_id": str(document_id),
                "owner_id": owner_id,
                "filename": filename,
                "page": chunk.page,
            }
            for chunk in chunks
        ],
    )


def delete_document(document_id):
    collection().delete(where={"document_id": str(document_id)})


def query(text, owner_id, k=TOP_K):
    """The owner's k closest chunks. There is no unfiltered form on purpose."""
    if not owner_id:
        raise ValueError("owner_id is required")
    result = collection().query(
        query_embeddings=[ollama.embed_query(text)],
        n_results=k,
        where={"owner_id": owner_id},
    )
    return [
        Hit(meta["document_id"], meta["filename"], meta["page"], document)
        for document, meta in zip(result["documents"][0], result["metadatas"][0])
    ]
