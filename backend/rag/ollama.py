"""The three Ollama calls the app makes."""

import json

import httpx
from django.conf import settings

# Room for five chunks, the question and the answer, without overfilling 4 GB of VRAM.
NUM_CTX = 4096


class OllamaError(Exception):
    """The message is shown to the user."""


def full_name(model):
    """Ollama lists an untagged model as "name:latest"."""
    return model if ":" in model else f"{model}:latest"


def pulled_models():
    """Names of the pulled models, or None when Ollama can't be reached."""
    try:
        response = httpx.get(f"{settings.OLLAMA_URL}/api/tags", timeout=5)
        response.raise_for_status()
        return {model["name"] for model in response.json()["models"]}
    except (httpx.HTTPError, ValueError, KeyError):
        return None


def failure(error):
    if isinstance(error, httpx.ConnectError):
        return OllamaError("Ollama is not running.")
    if isinstance(error, httpx.HTTPStatusError) and error.response.status_code == 404:
        return OllamaError("A required model isn't pulled. Run scripts/check_ollama.py.")
    return OllamaError("Ollama failed to respond.")


def _embed(texts):
    try:
        response = httpx.post(
            f"{settings.OLLAMA_URL}/api/embed",
            json={"model": settings.OLLAMA_EMBED_MODEL, "input": texts},
            timeout=httpx.Timeout(300, connect=5),
        )
        response.raise_for_status()
        return response.json()["embeddings"]
    except (httpx.HTTPError, ValueError, KeyError) as error:
        raise failure(error) from error


# nomic-embed-text is trained to see which side of a search a text is on.
def embed_documents(texts):
    return _embed([f"search_document: {text}" for text in texts])


def embed_query(text):
    return _embed([f"search_query: {text}"])[0]


def chat_stream(messages):
    """Yield the answer piece by piece."""
    payload = {
        "model": settings.OLLAMA_MODEL,
        "messages": messages,
        "stream": True,
        "options": {"num_ctx": NUM_CTX, "temperature": 0.1},
    }
    try:
        with httpx.stream(
            "POST",
            f"{settings.OLLAMA_URL}/api/chat",
            json=payload,
            timeout=httpx.Timeout(300, connect=5),
        ) as response:
            response.raise_for_status()
            for line in response.iter_lines():
                part = json.loads(line)
                if "error" in part:
                    raise OllamaError("Ollama failed while answering.")
                if content := part.get("message", {}).get("content"):
                    yield content
                if part.get("done"):
                    return
        raise OllamaError("The answer was cut off.")
    except (httpx.HTTPError, ValueError) as error:
        raise failure(error) from error
