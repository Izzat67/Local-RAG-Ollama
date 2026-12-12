# Local PDF RAG

Upload PDFs and ask questions about them. Answers cite the filename and page.
Everything runs on your machine. Sign-in uses a mock Okta server (dev only).

The build follows [PLAN.md](PLAN.md). Start everything with `npm run dev`, then open http://localhost:5173.

## Prerequisites

- Python 3.12 and [uv](https://docs.astral.sh/uv/)
- Node.js 20.19 or newer
- [Ollama](https://ollama.com) with `llama3.2:3b` and `nomic-embed-text` pulled

## Setup

```powershell
powershell -ExecutionPolicy Bypass -File scripts/setup.ps1
uv run python scripts/check_ollama.py
```

## Ports

| Service | Port |
| --- | --- |
| frontend | 5173 |
| backend | 8000 |
| mock-okta | 9000 |
| Ollama | 11434 |
