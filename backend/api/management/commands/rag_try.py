"""Ingest one PDF and ask it a question, without HTTP. Cleans up afterwards."""

import shutil
import sys
from pathlib import Path

from django.contrib.auth.models import User
from django.core.management.base import BaseCommand, CommandError

from api.models import Document
from rag import chat, store
from rag.ingest import start_ingest, upload_path


class Command(BaseCommand):
    help = "Try the RAG pipeline on one PDF."

    def add_arguments(self, parser):
        parser.add_argument("pdf", type=Path)
        parser.add_argument("question")

    def handle(self, *args, pdf, question, **options):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        if not pdf.is_file():
            raise CommandError(f"No such file: {pdf}")
        # Throwaway owners, so real users' documents stay out of the results.
        owner, _ = User.objects.get_or_create(username="rag-try-owner")
        document = Document.objects.create(owner=owner, filename=pdf.name)
        try:
            shutil.copyfile(pdf, upload_path(document.id))
            start_ingest(document.id).join()
            document.refresh_from_db()
            self.stdout.write(f"status: {document.status}, pages: {document.page_count}")
            if document.status != Document.Status.READY:
                raise CommandError(document.error)

            pieces, hits = chat.answer(question, owner.username)
            for hit in hits:
                self.stdout.write(f"  hit: {hit.filename} p.{hit.page}: {hit.text[:70]}")
            self.stdout.write("answer: ", ending="")
            for piece in pieces:
                self.stdout.write(piece, ending="")
                self.stdout.flush()
            others = store.query(question, "rag-try-someone-else")
            self.stdout.write(f"\nhits for another user: {len(others)}")
        finally:
            store.delete_document(document.id)
            upload_path(document.id).unlink(missing_ok=True)
            document.delete()
