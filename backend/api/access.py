"""Which documents a caller may see and delete."""

from .models import Document
from .roles import Role


def visible_documents(request):
    documents = Document.objects.select_related("owner")
    if request.auth.role == Role.ADMIN:
        return documents
    return documents.filter(owner=request.user)
