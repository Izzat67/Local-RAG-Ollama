import { InMemoryWebStorage, WebStorageStateStore } from "oidc-client-ts";
import type { AuthProviderProps } from "react-oidc-context";

// Set while signed in, so a reload knows to try a silent sign-in. Not a token.
export const SESSION_HINT = "signed-in";

export const oidcConfig: AuthProviderProps = {
  authority: import.meta.env.VITE_OKTA_ISSUER,
  client_id: import.meta.env.VITE_OKTA_CLIENT_ID,
  redirect_uri: `${window.location.origin}/callback`,
  post_logout_redirect_uri: `${window.location.origin}/`,
  scope: "openid profile email groups offline_access",
  // Tokens live in memory only. The PKCE state still survives the redirect.
  userStore: new WebStorageStateStore({ store: new InMemoryWebStorage() }),
  // Renews with the refresh token before the access token expires.
  automaticSilentRenew: true,
  revokeTokensOnSignout: true,
  onSigninCallback: () => {
    sessionStorage.setItem(SESSION_HINT, "1");
    window.history.replaceState({}, "", "/");
  },
};

/** A failed silent sign-in is normal, not an error to show. Call before rendering. */
export function ignoreFailedSilentSignIn() {
  const params = new URLSearchParams(window.location.search);
  if (window.location.pathname === "/callback" && params.get("error") === "login_required") {
    window.history.replaceState({}, "", "/");
  }
}
