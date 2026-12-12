import json

import pytest
from conftest import upload

from api.models import Document
from rag import store
from sample_pdf import pdf_bytes


def cited_files(client, question):
    response = client.post("/api/chat", {"question": question}, format="json")
    body = b"".join(response.streaming_content).decode()
    data = body.split("event: sources\ndata: ")[1].split("\n")[0]
    return {source["filename"] for source in json.loads(data)["sources"]}


@pytest.fixture
def documents(alice, bob):
    secret = pdf_bytes(["The launch codename is Blue Heron."])
    return {
        "alice": upload(alice, "secret.pdf", secret).json()["id"],
        "bob": upload(bob, "handbook.pdf").json()["id"],
    }


def listed(client):
    return {d["id"] for d in client.get("/api/documents").json()}


def test_user_lists_only_their_own(bob, documents):
    assert listed(bob) == {documents["bob"]}


def test_admin_lists_everything_with_owners(alice, documents):
    rows = alice.get("/api/documents").json()
    assert {(d["owner_email"], d["is_mine"]) for d in rows} == {
        ("alice@example.com", True),
        ("bob@example.com", False),
    }


def test_user_cannot_delete_someone_elses(bob, documents):
    assert bob.delete(f"/api/documents/{documents['alice']}").status_code == 404
    assert Document.objects.filter(pk=documents["alice"]).exists()


def test_admin_can_delete_anyones_and_its_vectors_go(alice, documents, settings):
    assert alice.delete(f"/api/documents/{documents['bob']}").status_code == 204
    assert store.query("leave days", "bob") == []
    assert not (settings.UPLOAD_DIR / f"{documents['bob']}.pdf").exists()


def test_search_never_crosses_owners(documents):
    hits = store.query("The launch codename is Blue Heron.", "bob")
    assert {hit.filename for hit in hits} == {"handbook.pdf"}


def test_search_requires_an_owner(documents):
    with pytest.raises(ValueError):
        store.query("codename", "")


def test_chat_uses_only_the_callers_documents(alice, bob, documents):
    assert cited_files(bob, "What is the launch codename?") == {"handbook.pdf"}
    # Admins manage all documents but chat only with their own.
    assert cited_files(alice, "How much leave?") == {"secret.pdf"}
