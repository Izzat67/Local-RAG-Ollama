import httpx
from django.conf import settings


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
