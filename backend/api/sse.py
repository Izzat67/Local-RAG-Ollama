"""The chat answer as server-sent events: token..., sources, done. Or error."""

import json
import logging

from rag import chat, ollama

logger = logging.getLogger(__name__)

SNIPPET_CHARS = 200


def event(name, data):
    return f"event: {name}\ndata: {json.dumps(data)}\n\n"


def sources(hits):
    """One source per page, in the order they were retrieved."""
    pages = {}
    for hit in hits:
        pages.setdefault(
            (hit.document_id, hit.page),
            {
                "document_id": hit.document_id,
                "filename": hit.filename,
                "page": hit.page,
                "snippet": hit.text[:SNIPPET_CHARS],
            },
        )
    return list(pages.values())


def answer_events(question, owner_id):
    try:
        pieces, hits = chat.answer(question, owner_id)
        text = ""
        for piece in pieces:
            text += piece
            yield event("token", {"text": piece})
        # An answer that found nothing has nothing to cite.
        found = not text.strip().startswith(chat.NOT_FOUND)
        yield event("sources", {"sources": sources(hits) if found else []})
        yield event("done", {})
    except ollama.OllamaError as error:
        yield event("error", {"message": str(error)})
    except Exception:
        # The response has already started, so this is the only way to report it.
        logger.exception("Chat failed")
        yield event("error", {"message": "Something went wrong while answering."})
