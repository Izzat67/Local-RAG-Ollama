"""Ollama and the signing-key download are faked. Everything else is real."""

import time

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from jwt.algorithms import RSAAlgorithm
from rest_framework.test import APIClient

from api import auth
from rag import ingest, ollama, store
from sample_pdf import pdf_bytes

ISSUER = "http://issuer.test/oauth2/default"
AUDIENCE = "api://test"
KID = "test-key"
KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)


@pytest.fixture(autouse=True)
def isolated_app(settings, tmp_path, monkeypatch):
    settings.OKTA_ISSUER = ISSUER
    settings.OKTA_AUDIENCE = AUDIENCE
    settings.ADMIN_GROUPS = frozenset({"Admins"})
    settings.UPLOAD_DIR = tmp_path / "uploads"
    settings.UPLOAD_DIR.mkdir()
    settings.CHROMA_DIR = tmp_path / "chroma"
    jwk = {**RSAAlgorithm.to_jwk(KEY.public_key(), as_dict=True), "kid": KID, "use": "sig"}
    monkeypatch.setattr(jwt.PyJWKClient, "fetch_data", lambda self: {"keys": [jwk]})
    auth.jwks_client.cache_clear()
    store.collection.cache_clear()
    yield
    auth.jwks_client.cache_clear()
    store.collection.cache_clear()


def embed(text):
    """A stand-in embedding: counts of letters."""
    return [float(text.lower().count(letter)) + 0.01 for letter in "abcdefghijklmnopqrstuvwxyz"]


@pytest.fixture(autouse=True)
def fake_ollama(monkeypatch):
    """Records the prompts sent to the model. Set .answer to change the reply."""

    class Fake:
        answer = ["You get 18 days. ", "[handbook.pdf p.2]"]
        prompts = []

        def chat_stream(self, messages):
            self.prompts.append(messages)
            yield from self.answer

    fake = Fake()
    fake.prompts = []
    monkeypatch.setattr(ollama, "embed_documents", lambda texts: [embed(t) for t in texts])
    monkeypatch.setattr(ollama, "embed_query", embed)
    monkeypatch.setattr(ollama, "chat_stream", fake.chat_stream)
    return fake


@pytest.fixture(autouse=True)
def ingest_inline(monkeypatch):
    """Run ingestion in the request instead of a thread, so tests see the result."""
    monkeypatch.setattr(ingest, "start_ingest", ingest.ingest)


def mint_token(sub, groups=("Users",), key=KEY, algorithm="RS256", kid=KID, **claims):
    now = int(time.time())
    payload = {
        "iss": ISSUER,
        "aud": AUDIENCE,
        "sub": sub,
        "iat": now,
        "exp": now + 900,
        "email": f"{sub}@example.com",
        "name": sub.title(),
        "groups": list(groups),
        **claims,
    }
    return jwt.encode(payload, key, algorithm=algorithm, headers={"kid": kid})


def client_for(token):
    client = APIClient()
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {token}")
    return client


@pytest.fixture
def alice(db):
    return client_for(mint_token("alice", groups=("Admins",)))


@pytest.fixture
def bob(db):
    return client_for(mint_token("bob"))


def upload(client, name="handbook.pdf", data=None):
    from django.core.files.uploadedfile import SimpleUploadedFile

    data = pdf_bytes(["Leave: 18 days a year."]) if data is None else data
    return client.post("/api/documents", {"file": SimpleUploadedFile(name, data)}, format="multipart")
