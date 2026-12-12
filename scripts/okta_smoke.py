"""Drive the running mock Okta through the full PKCE flow, including the failures.

Pass --quick to skip the check that waits 61 seconds for a code to expire.
"""

import base64
import hashlib
import html
import re
import secrets
import sys
import time
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import httpx
import jwt
from dotenv import dotenv_values

ROOT = Path(__file__).resolve().parent.parent
ENV = dotenv_values(ROOT / "mock-okta" / ".env")
ISSUER = ENV["OKTA_ISSUER"]
CLIENT_ID = ENV["OKTA_CLIENT_ID"]
REDIRECT_URI = ENV["OKTA_REDIRECT_URIS"].split(",")[0]
LOGOUT_URI = ENV["OKTA_POST_LOGOUT_REDIRECT_URIS"].split(",")[0]
ORIGIN = ENV["OKTA_TRUSTED_ORIGINS"].split(",")[0]

failures = []


def check(label, ok):
    print(f"{'PASS' if ok else 'FAIL'}  {label}")
    if not ok:
        failures.append(label)


def new_pkce():
    verifier = secrets.token_urlsafe(48)
    digest = hashlib.sha256(verifier.encode()).digest()
    return verifier, base64.urlsafe_b64encode(digest).rstrip(b"=").decode()


def authorize_params(challenge, **overrides):
    return {
        "client_id": CLIENT_ID,
        "response_type": "code",
        "redirect_uri": REDIRECT_URI,
        "scope": "openid profile email groups offline_access",
        "state": "state-123",
        "nonce": "nonce-456",
        "code_challenge": challenge,
        "code_challenge_method": "S256",
        **overrides,
    }


def redirect_query(response):
    location = response.headers.get("location", "")
    return {key: values[0] for key, values in parse_qs(urlsplit(location).query).items()}


def get_code(http, challenge, email="alice@example.com"):
    """Sign in through the login form and return the authorization code."""
    params = authorize_params(challenge, prompt="login")
    page = http.get("/v1/authorize", params=params)
    csrf = html.unescape(re.search(r'name="csrfmiddlewaretoken" value="([^"]+)"', page.text)[1])
    response = http.post(
        "/v1/authorize",
        params=params,
        data={
            "csrfmiddlewaretoken": csrf,
            "username": email,
            "password": ENV["MOCK_OKTA_DEV_PASSWORD"],
        },
    )
    return redirect_query(response)["code"]


def exchange(http, code, verifier, **overrides):
    return http.post(
        "/v1/token",
        headers={"Origin": ORIGIN},
        data={
            "grant_type": "authorization_code",
            "client_id": CLIENT_ID,
            "redirect_uri": REDIRECT_URI,
            "code": code,
            "code_verifier": verifier,
            **overrides,
        },
    )


def decode(token, audience):
    key = jwt.PyJWKClient(f"{ISSUER}/v1/keys").get_signing_key_from_jwt(token)
    return jwt.decode(token, key.key, algorithms=["RS256"], audience=audience, issuer=ISSUER)


def bearer(token):
    return {"Authorization": f"Bearer {token}"}


def introspect(http, token):
    return http.post("/v1/introspect", data={"client_id": CLIENT_ID, "token": token}).json()


def main():
    with httpx.Client(base_url=ISSUER, timeout=10) as http:
        discovery = http.get("/.well-known/openid-configuration").json()
        check("discovery reports the issuer", discovery["issuer"] == ISSUER)

        verifier, challenge = new_pkce()
        page = http.get("/v1/authorize", params=authorize_params(challenge))
        check("login page shows the DEV ONLY banner", "MOCK OKTA - DEV ONLY" in page.text)

        bad = http.get(
            "/v1/authorize",
            params=authorize_params(challenge, redirect_uri="http://evil.example/callback"),
        )
        check("unregistered redirect_uri is not followed", bad.status_code == 400)

        plain = http.get(
            "/v1/authorize", params=authorize_params(challenge, code_challenge_method="plain")
        )
        check("PKCE plain is refused", redirect_query(plain).get("error") == "invalid_request")

        silent = http.get("/v1/authorize", params=authorize_params(challenge, prompt="none"))
        check("prompt=none without a session", redirect_query(silent).get("error") == "login_required")

        code = get_code(http, challenge)
        response = exchange(http, code, verifier)
        check("code exchange succeeds", response.status_code == 200)
        check(
            "token endpoint allows the app's origin",
            response.headers.get("access-control-allow-origin") == ORIGIN,
        )
        tokens = response.json()

        access = decode(tokens["access_token"], ENV["OKTA_AUDIENCE"])
        check("access token verifies against /keys", access["sub"] == "00u-alice")
        check("access token carries groups", access["groups"] == ["Admins"])
        check("access token lasts 15 minutes", access["exp"] - access["iat"] == 900)
        identity = decode(tokens["id_token"], CLIENT_ID)
        check("id_token carries the nonce", identity["nonce"] == "nonce-456")

        info = http.get("/v1/userinfo", headers=bearer(tokens["access_token"])).json()
        check("userinfo returns the email", info.get("email") == "alice@example.com")

        silent = http.get("/v1/authorize", params=authorize_params(challenge, prompt="none"))
        check("prompt=none with a session returns a code", "code" in redirect_query(silent))

        refresh = {
            "grant_type": "refresh_token",
            "client_id": CLIENT_ID,
            "refresh_token": tokens["refresh_token"],
        }
        renewed = http.post("/v1/token", data=refresh).json()
        check("refresh rotates the token", renewed["refresh_token"] != tokens["refresh_token"])
        check("introspect: access token is active", introspect(http, renewed["access_token"])["active"])
        check("old refresh token is refused", http.post("/v1/token", data=refresh).status_code == 400)
        check(
            "reusing it revoked the newer one too",
            not introspect(http, renewed["refresh_token"])["active"],
        )

        reply = http.post("/v1/revoke", data={"client_id": CLIENT_ID, "token": renewed["access_token"]})
        check("revoke reply has no content type", "content-type" not in reply.headers)
        check("revoked access token is inactive", not introspect(http, renewed["access_token"])["active"])
        revoked = http.get("/v1/userinfo", headers=bearer(renewed["access_token"]))
        check("userinfo refuses a revoked token", revoked.status_code == 401)

        check("a used code is refused", exchange(http, code, verifier).status_code == 400)

        verifier, challenge = new_pkce()
        wrong = exchange(http, get_code(http, challenge), "x" * 64)
        check("wrong PKCE verifier is refused", wrong.json().get("error") == "invalid_grant")

        out = http.get(
            "/v1/logout",
            params={"id_token_hint": tokens["id_token"], "post_logout_redirect_uri": "http://evil.example/"},
        )
        check("unregistered logout redirect is refused", out.status_code == 400)
        out = http.get(
            "/v1/logout",
            params={"id_token_hint": tokens["id_token"], "post_logout_redirect_uri": LOGOUT_URI},
        )
        check("logout redirects back to the app", out.headers.get("location") == LOGOUT_URI)
        silent = http.get("/v1/authorize", params=authorize_params(challenge, prompt="none"))
        check("logout ended the session", redirect_query(silent).get("error") == "login_required")

        if "--quick" not in sys.argv:
            verifier, challenge = new_pkce()
            code = get_code(http, challenge)
            print("...waiting 61 s for a code to expire")
            time.sleep(61)
            check("an expired code is refused", exchange(http, code, verifier).status_code == 400)

    print(f"\n{len(failures)} failed")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
