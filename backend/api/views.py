from dataclasses import asdict

from django.conf import settings
from django.db import transaction
from django.http import StreamingHttpResponse
from django.shortcuts import get_object_or_404
from rest_framework.exceptions import ValidationError
from rest_framework.negotiation import DefaultContentNegotiation
from rest_framework.parsers import MultiPartParser
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from rag import ingest, ollama, store

from .access import visible_documents
from .models import Document
from .serializers import DocumentSerializer, QuestionSerializer
from .sse import answer_events

MAX_UPLOAD_BYTES = 25 * 1024 * 1024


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


def checked_pdf(upload):
    if upload is None:
        raise ValidationError({"file": "Attach a PDF in the 'file' field."})
    if upload.size > MAX_UPLOAD_BYTES:
        raise ValidationError({"file": "The file is larger than 25 MB."})
    header = upload.read(5)
    upload.seek(0)
    if not upload.name.lower().endswith(".pdf") or header != b"%PDF-":
        raise ValidationError({"file": "Only PDF files are accepted."})
    return upload


class DocumentListView(APIView):
    parser_classes = [MultiPartParser]

    def get(self, request):
        documents = visible_documents(request)
        context = {"request": request}
        return Response(DocumentSerializer(documents, many=True, context=context).data)

    def post(self, request):
        upload = checked_pdf(request.FILES.get("file"))
        # The name is shown in citations, so drop control characters.
        name = "".join(c for c in upload.name if c.isprintable())
        document = Document(owner=request.user, filename=name[-255:])
        path = ingest.upload_path(document.id)
        with path.open("wb") as target:
            for chunk in upload.chunks():
                target.write(chunk)
        document.save()
        ingest.start_ingest(document.id)
        serializer = DocumentSerializer(document, context={"request": request})
        return Response(serializer.data, status=202)


class DocumentDetailView(APIView):
    def delete(self, request, document_id):
        # 404 for someone else's document, so its existence doesn't leak.
        document = get_object_or_404(visible_documents(request), pk=document_id)
        # If removing the vectors fails, the row stays and the delete can be retried.
        # A running ingestion sees the missing row and removes what it added.
        with transaction.atomic():
            document.delete()
            store.delete_document(document_id)
        ingest.upload_path(document_id).unlink(missing_ok=True)
        return Response(status=204)


class IgnoreAccept(DefaultContentNegotiation):
    """A client asking for text/event-stream must not get 406."""

    def select_renderer(self, request, renderers, format_suffix=None):
        return renderers[0], renderers[0].media_type


class ChatView(APIView):
    content_negotiation_class = IgnoreAccept

    def post(self, request):
        serializer = QuestionSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        # Only the caller's own documents, admins included.
        events = answer_events(serializer.validated_data["question"], request.user.username)
        response = StreamingHttpResponse(events, content_type="text/event-stream")
        response["Cache-Control"] = "no-cache"
        response["X-Accel-Buffering"] = "no"
        return response
