"""Turn an uploaded PDF into searchable chunks on a background thread."""

import logging
import threading

from django.conf import settings
from django.db import connection

from api.models import Document

from . import ollama, store
from .chunking import chunk_pages
from .pdf import PdfError, read_pages

logger = logging.getLogger(__name__)

EMBED_BATCH = 32


def upload_path(document_id):
    return settings.UPLOAD_DIR / f"{document_id}.pdf"


def ingest(document_id):
    document = Document.objects.select_related("owner").get(pk=document_id)
    row = Document.objects.filter(pk=document_id)
    try:
        pages = read_pages(upload_path(document_id))
        chunks = chunk_pages(pages)
        for start in range(0, len(chunks), EMBED_BATCH):
            batch = chunks[start : start + EMBED_BATCH]
            store.add(
                document_id,
                # The token's sub. Unlike a row id, it is never reassigned.
                document.owner.username,
                document.filename,
                batch,
                ollama.embed_documents([chunk.text for chunk in batch]),
            )
        saved = row.update(status=Document.Status.READY, page_count=len(pages), error="")
    except Exception as error:
        if isinstance(error, (PdfError, ollama.OllamaError)):
            message = str(error)
        else:
            logger.exception("Ingestion failed for %s", document_id)
            message = "Something went wrong while processing this file."
        store.delete_document(document_id)
        saved = row.update(status=Document.Status.FAILED, error=message)

    # The document was deleted while we worked, so leave nothing behind.
    if not saved:
        store.delete_document(document_id)


def _run(document_id):
    try:
        ingest(document_id)
    finally:
        # Each thread gets its own database connection.
        connection.close()


def start_ingest(document_id):
    thread = threading.Thread(target=_run, args=(document_id,), daemon=True)
    thread.start()
    return thread


def fail_interrupted():
    """A restart kills ingestion threads, so nothing left in processing will finish."""
    return Document.objects.filter(status=Document.Status.PROCESSING).update(
        status=Document.Status.FAILED,
        error="Processing was interrupted. Delete the file and upload it again.",
    )
