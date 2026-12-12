# mock-okta

DEV ONLY OIDC server that imitates Okta on port 9000. Never expose it to a network.

```powershell
uv run python mock-okta/manage.py migrate
uv run python mock-okta/manage.py runserver 127.0.0.1:9000
uv run python scripts/okta_smoke.py          # in a second terminal
```

- Issuer: `http://localhost:9000/oauth2/default`
- Users: `alice@example.com` (Admins), `bob@example.com`, `carol@example.com` (Users)
- Password: `MOCK_OKTA_DEV_PASSWORD` in `.env`
- The signing key is created in `var/` on first run. Deleting it makes a new one.

Tests, from this folder: `uv run pytest`.
