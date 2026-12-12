import base64
import hashlib
from datetime import timedelta
from urllib.parse import parse_qs, urlsplit

import jwt
import pytest
from django.utils import timezone

from oidc import keys
from oidc.models import AuthCode

pytestmark = pytest.mark.django_db

CLIENT_ID = "test-client"
REDIRECT = "http://app.test/callback"
VERIFIER = "v" * 64
CHALLENGE = base64.urlsafe_b64encode(hashlib.sha256(VERIFIER.encode()).digest()).decode()[:43]
V1 = "/oauth2/default/v1"


@pytest.fixture(autouse=True)
def test_settings(settings, tmp_path):
    settings.OKTA_CLIENT_ID = CLIENT_ID
    settings.OKTA_REDIRECT_URIS = [REDIRECT]
    settings.DEV_PASSWORD = "test-password"
    settings.VAR_DIR = tmp_path
    keys.private_key.cache_clear()
    keys.public_jwk.cache_clear()
    yield
    keys.private_key.cache_clear()
    keys.public_jwk.cache_clear()


def params(**changes):
    return {
        "client_id": CLIENT_ID,
        "response_type": "code",
        "redirect_uri": REDIRECT,
        "scope": "openid profile groups offline_access",
        "state": "s1",
        "code_challenge": CHALLENGE,
        "code_challenge_method": "S256",
        **changes,
    }


def redirected(response):
    query = parse_qs(urlsplit(response.headers["Location"]).query)
    return {name: values[0] for name, values in query.items()}


def authorize(client, password="test-password", **changes):
    query = "&".join(f"{name}={value}" for name, value in params(**changes).items())
    return client.post(
        f"{V1}/authorize?{query}", {"username": "bob@example.com", "password": password}
    )


def exchange(client, code, **changes):
    return client.post(
        f"{V1}/token",
        {
            "grant_type": "authorization_code",
            "client_id": CLIENT_ID,
            "redirect_uri": REDIRECT,
            "code": code,
            "code_verifier": VERIFIER,
            **changes,
        },
    )


def refresh(client, token):
    return client.post(
        f"{V1}/token", {"grant_type": "refresh_token", "client_id": CLIENT_ID, "refresh_token": token}
    )


def active(client, token):
    return client.post(f"{V1}/introspect", {"client_id": CLIENT_ID, "token": token}).json()["active"]


def signed_in(client):
    return exchange(client, redirected(authorize(client))["code"]).json()


def test_code_flow_issues_a_token_that_verifies_against_the_jwks(client):
    tokens = signed_in(client)
    [jwk] = client.get(f"{V1}/keys").json()["keys"]
    claims = jwt.decode(
        tokens["access_token"], jwt.PyJWK(jwk).key, algorithms=["RS256"], audience="api://default"
    )
    assert jwt.get_unverified_header(tokens["access_token"])["kid"] == jwk["kid"]
    assert claims["groups"] == ["Users"]


def test_wrong_password_shows_the_form_again(client):
    response = authorize(client, password="nope")
    assert response.status_code == 200
    assert b"Wrong email or password" in response.content


def test_unregistered_redirect_uri_is_not_followed(client):
    response = client.get(f"{V1}/authorize", params(redirect_uri="http://evil.test/"))
    assert response.status_code == 400
    assert "Location" not in response.headers


def test_plain_pkce_is_refused(client):
    response = client.get(f"{V1}/authorize", params(code_challenge_method="plain"))
    assert redirected(response)["error"] == "invalid_request"


@pytest.mark.parametrize(
    "changes",
    [{"code_verifier": "x" * 64}, {"redirect_uri": "http://app.test/other"}],
    ids=["PKCE mismatch", "redirect_uri mismatch"],
)
def test_mismatched_exchange_is_refused(client, changes):
    code = redirected(authorize(client))["code"]
    assert exchange(client, code, **changes).json()["error"] == "invalid_grant"


def test_expired_code_is_refused(client):
    code = redirected(authorize(client))["code"]
    AuthCode.objects.update(expires_at=timezone.now() - timedelta(seconds=1))
    assert exchange(client, code).status_code == 400


def test_reusing_a_code_revokes_what_it_issued(client):
    code = redirected(authorize(client))["code"]
    tokens = exchange(client, code).json()
    assert exchange(client, code).status_code == 400
    assert refresh(client, tokens["refresh_token"]).status_code == 400


def test_refresh_rotates_and_reuse_revokes_the_family(client):
    first = signed_in(client)["refresh_token"]
    second = refresh(client, first).json()["refresh_token"]
    assert second != first
    assert refresh(client, first).status_code == 400
    assert refresh(client, second).status_code == 400


def test_revoked_access_token_is_inactive(client):
    access = signed_in(client)["access_token"]
    assert active(client, access)
    reply = client.post(f"{V1}/revoke", {"client_id": CLIENT_ID, "token": access})
    assert "Content-Type" not in reply.headers
    assert not active(client, access)
    response = client.get(f"{V1}/userinfo", HTTP_AUTHORIZATION=f"Bearer {access}")
    assert response.status_code == 401
