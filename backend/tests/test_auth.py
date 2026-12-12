import time

import pytest
from conftest import client_for, mint_token
from cryptography.hazmat.primitives.asymmetric import rsa

pytestmark = pytest.mark.django_db

OTHER_KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)


def test_valid_token_returns_identity_and_role():
    response = client_for(mint_token("alice", groups=("Admins",))).get("/api/me")
    assert response.status_code == 200
    assert response.json() == {
        "sub": "alice",
        "email": "alice@example.com",
        "name": "Alice",
        "groups": ["Admins"],
        "role": "admin",
    }


def test_role_follows_the_token_not_the_database():
    client_for(mint_token("bob", groups=("Admins",))).get("/api/me")
    assert client_for(mint_token("bob")).get("/api/me").json()["role"] == "user"


@pytest.mark.parametrize(
    "token",
    [
        pytest.param(mint_token("bob", exp=int(time.time()) - 120), id="expired"),
        pytest.param(mint_token("bob", iss="http://evil.example"), id="wrong issuer"),
        pytest.param(mint_token("bob", aud="api://other"), id="wrong audience"),
        pytest.param(mint_token("bob", key=OTHER_KEY), id="bad signature"),
        pytest.param(mint_token("bob", kid="unknown"), id="unknown kid"),
        pytest.param(mint_token("bob", key=None, algorithm="none"), id="alg none"),
        pytest.param(mint_token("bob", key="k" * 32, algorithm="HS256"), id="HS256"),
        pytest.param("not-a-token", id="garbage"),
    ],
)
def test_bad_token_is_rejected(token):
    assert client_for(token).get("/api/me").status_code == 401


@pytest.mark.parametrize("path", ["/api/me", "/api/documents"])
def test_missing_token_is_rejected(client, path):
    assert client.get(path).status_code == 401


def test_chat_needs_a_token(client):
    assert client.post("/api/chat", {"question": "hi"}).status_code == 401
