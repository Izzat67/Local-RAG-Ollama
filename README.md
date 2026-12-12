# Local PDF RAG

Upload PDFs and ask questions about them. Answers stream in and cite the filename
and page. The app, the models and your documents all stay on your computer.
Sign-in uses a **mock Okta server that is for development only**.

## How it works

```mermaid
flowchart LR
    B["Browser<br/>React :5173"] -- "sign in (PKCE)" --> O["mock-okta<br/>:9000"]
    B -- "Bearer token" --> A["backend<br/>Django :8000"]
    A -- "public keys" --> O
    A --> S[("SQLite<br/>ChromaDB")]
    A -- "embed and chat" --> L["Ollama :11434"]
```

A PDF is split into chunks that never cross a page, so each citation has an exact
page number. Each chunk is stored with its owner, and every search is limited to
that owner.

## Prerequisites

- Windows (the setup script is PowerShell)
- [uv](https://docs.astral.sh/uv/). It installs Python 3.12 if you don't have it
- [Node.js](https://nodejs.org) 22.12 or newer
- [Ollama](https://ollama.com), then pull the two models:

```powershell
ollama pull llama3.2:3b
ollama pull nomic-embed-text
```

## Setup

```powershell
git clone https://github.com/Izzat67/Local-RAG-Ollama.git
cd Local-RAG-Ollama
powershell -ExecutionPolicy Bypass -File scripts/setup.ps1
uv run python scripts/check_ollama.py
```

Setup installs the packages, creates the databases and copies each
`.env.example` to `.env`. It is safe to run again.

## Run

```powershell
npm run dev
```

Open http://localhost:5173. Press `Ctrl+C` to stop.

| User | Group | Can see and delete |
| --- | --- | --- |
| `alice@example.com` | Admins | Everyone's documents |
| `bob@example.com` | Users | Their own |
| `carol@example.com` | Users | Their own |

All three use the password in `MOCK_OKTA_DEV_PASSWORD` in `mock-okta/.env`
(default `DevOnly-Passw0rd!`, **dev only**). Chat searches only your own
documents, for admins too.

Need a PDF to try? This writes two, one normal and one that imitates a scan:

```powershell
uv run python scripts/sample_pdf.py backend/var/samples
```

## Test

```powershell
cd backend; uv run pytest; cd ..
cd mock-okta; uv run pytest; cd ..
npm run build --prefix frontend
```

The tests fake Ollama, so nothing needs to be running. To check the live app, run
`npm run dev` in one terminal and this in another:

```powershell
uv run python scripts/e2e.py
```

## Settings

| File | Setting | Meaning |
| --- | --- | --- |
| `backend/.env` | `OLLAMA_MODEL` | Chat model. Default `llama3.2:3b` |
| `backend/.env` | `OLLAMA_EMBED_MODEL` | Embedding model. Changing it needs a data reset |
| `backend/.env` | `ADMIN_GROUPS` | Comma-separated groups that are admins |
| `backend/.env`, `frontend/.env` | issuer, audience, client ID | Which sign-in server to trust |

Restart `npm run dev` after changing a `.env` file.

To reset all documents, stop the app and delete `backend/var`, then run setup
again.

## Troubleshooting

| Problem | What to do |
| --- | --- |
| "Ollama is not running" | Start the Ollama app, then run `uv run python scripts/check_ollama.py` |
| "Model not pulled" | Run the `ollama pull` command the check prints |
| Answers are very slow | The model doesn't fit your GPU. `llama3.2:3b` fits 4 GB. `llama3.1:8b` needs about 6 GB or more. The first answer is slower while the model loads |
| "This PDF has no extractable text" | It is probably scanned. OCR isn't supported |
| A document is stuck on `failed` after a restart | Processing was interrupted. Delete it and upload it again |
| A port is already in use | `netstat -ano \| findstr :8000` shows the process ID in the last column. Close that program, or `taskkill /PID <id> /F` |
| `uv`, `python` or `ollama` is "not recognized" | It was installed after VS Code started. Close every VS Code window and reopen it |
| "Invalid or expired token" after `mock-okta/var` was deleted | A new signing key was made. Sign in again |
| "Sign-in failed" or "Can't reach the sign-in server" | Check that the `okta` process is running in the `npm run dev` output |

## Switching to real Okta

Only `.env` values change in the code. **This has not been tested against a real
Okta org.** Real Okta is a cloud service, so sign-in would no longer be local.

In the Okta admin console:

1. Create an app: **OIDC**, **Single-Page Application**. Enable the
   **Authorization Code** and **Refresh Token** grants.
2. Sign-in redirect URI `http://localhost:5173/callback`. Sign-out redirect URI
   `http://localhost:5173/`.
3. Add `http://localhost:5173` as a **Trusted Origin** (CORS and redirect).
4. In **Security > API > Authorization Servers > default**:
   - add a scope named `groups`
   - add a `groups` claim to both the ID token and the access token
   - add `email` and `name` claims to the access token
   - check that an access policy rule allows your app
5. Create an `Admins` group and assign users to it and to the app.

Then set these and restart:

```ini
# backend/.env
OKTA_ISSUER=https://YOUR_DOMAIN.okta.com/oauth2/default
OKTA_AUDIENCE=api://default
ADMIN_GROUPS=Admins

# frontend/.env
VITE_OKTA_ISSUER=https://YOUR_DOMAIN.okta.com/oauth2/default
VITE_OKTA_CLIENT_ID=YOUR_CLIENT_ID
```

Use a custom authorization server such as `default`. The backend reads keys from
`<issuer>/v1/keys`, and the tokens of the Okta org authorization server aren't
meant to be checked by your own API. You also no longer need the `okta` process
in the `dev` script in `package.json`.

## Project layout

| Folder | Contents |
| --- | --- |
| `frontend/` | React, Vite, TypeScript, Tailwind |
| `backend/` | Django REST API in `api/`, the PDF and search pipeline in `rag/` |
| `mock-okta/` | The dev-only sign-in server |
| `scripts/` | Setup, checks and test PDFs |

The three app folders have their own README.
