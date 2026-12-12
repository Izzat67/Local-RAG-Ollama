import os

from django.core.wsgi import get_wsgi_application

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
application = get_wsgi_application()

# This module loads when the server starts, not for other manage.py commands.
from rag.ingest import fail_interrupted  # noqa: E402

fail_interrupted()
