from dataclasses import asdict

from django.conf import settings
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from rag import ollama


class MeView(APIView):
    def get(self, request):
        return Response(asdict(request.auth))


class HealthView(APIView):
    # Open to everyone, so the landing page can report problems before sign-in.
    authentication_classes = []
    permission_classes = [AllowAny]

    def get(self, request):
        pulled = ollama.pulled_models()
        models = {
            name: pulled is not None and ollama.full_name(name) in pulled
            for name in (settings.OLLAMA_MODEL, settings.OLLAMA_EMBED_MODEL)
        }
        return Response(
            {
                "status": "ok" if all(models.values()) else "degraded",
                "ollama_reachable": pulled is not None,
                "models": models,
            }
        )
