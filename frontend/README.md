# frontend

React + Vite + TypeScript + Tailwind on port 5173. `/api` is proxied to the backend.

```powershell
npm run dev                      # from the repo root: starts everything
npm run build --prefix frontend  # type check and production build
```

- Sign-in is Authorization Code + PKCE. Tokens are kept in memory only.
- After a reload, a silent sign-in (`prompt=none`) restores the session.
- There are two screens, so there is no router. `/callback` is handled by the OIDC library.
