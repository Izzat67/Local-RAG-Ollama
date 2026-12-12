# backend

Django + DRF API on port 8000. The RAG pipeline lives in `rag/`.

```powershell
uv run python backend/manage.py migrate
uv run python backend/manage.py runserver 127.0.0.1:8000
uv run python scripts/backend_smoke.py   # needs mock-okta running too
```

| Endpoint | Auth | Returns |
| --- | --- | --- |
| `GET /api/health` | none | Whether Ollama and both models are available |
| `GET /api/me` | Bearer | Your subject, email, name, groups and role |

Users in a group listed in `ADMIN_GROUPS` are admins.

## Try the pipeline without HTTP

```powershell
uv run python scripts/sample_pdf.py backend/var/samples
uv run python backend/manage.py rag_try backend/var/samples/handbook.pdf "How many days of annual leave do I get?"
```
