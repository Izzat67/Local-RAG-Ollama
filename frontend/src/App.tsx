import { useEffect, useMemo, useRef, useState } from "react";
import { useAuth } from "react-oidc-context";
import { createApi } from "./api/client";
import { SESSION_HINT } from "./auth/config";
import { Landing } from "./pages/Landing";
import { Workspace } from "./pages/Workspace";

export function App() {
  const auth = useAuth();
  const [expired, setExpired] = useState(false);
  // Read once: was this tab signed in before it reloaded?
  const [restoring] = useState(
    () => window.location.pathname !== "/callback" && sessionStorage.getItem(SESSION_HINT) !== null,
  );
  // The API client outlives token renewals, so it reads the latest one from here.
  const latest = useRef(auth);
  latest.current = auth;

  const api = useMemo(
    () =>
      createApi(
        () => latest.current.user?.access_token ?? "",
        // Show the sign-in page. Redirecting at once could loop if the backend rejects every token.
        () => {
          sessionStorage.removeItem(SESSION_HINT);
          setExpired(true);
          latest.current.removeUser();
        },
      ),
    [],
  );

  useEffect(() => {
    if (!restoring || auth.isLoading || auth.isAuthenticated) return;
    if (sessionStorage.getItem(SESSION_HINT) === null) return;
    // Cleared first, so a failure lands on the sign-in page instead of looping.
    sessionStorage.removeItem(SESSION_HINT);
    auth.signinRedirect({ prompt: "none" });
  }, [restoring, auth]);

  if (auth.isAuthenticated) {
    return (
      <Workspace
        api={api}
        onLogout={() => {
          sessionStorage.removeItem(SESSION_HINT);
          // If the sign-in server fails, still forget the tokens here.
          auth.signoutRedirect().catch(() => auth.removeUser());
        }}
      />
    );
  }
  if (auth.isLoading || (restoring && !auth.error && !expired)) {
    return <p className="p-8 text-center text-slate-600">Signing in…</p>;
  }
  const message = expired
    ? "Your session ended. Sign in again."
    : auth.error
      ? `Sign-in failed: ${auth.error.message}`
      : "";
  return <Landing message={message} onSignIn={() => auth.signinRedirect()} />;
}
