import json

import pytest
from conftest import upload

from api.models import Document
from api.views import MAX_UPLOAD_BYTES
from rag import chat, ingest, ollama, store
from sample_pdf import pdf_bytes


def ask(client, question="How much leave?"):
    response = client.post(
        "/api/chat", {"question": question}, format="json", HTTP_ACCEPT="text/event-stream"
    )
    assert response.status_code == 200
    blocks = b"".join(response.streaming_content).decode().strip().split("\n\n")
    events = [block.split("\n") for block in blocks]
    return [(name[7:], json.loads(data[6:])) for name, data in events]


def test_upload_is_accepted_then_becomes_ready(bob):
    response = upload(bob, data=pdf_bytes(["one", "two"]))
    assert response.status_code == 202
    [document] = bob.get("/api/documents").json()
    assert (document["status"], document["page_count"]) == ("ready", 2)


def test_scanned_pdf_fails_with_a_reason(bob):
    upload(bob, data=pdf_bytes([""]))
    [document] = bob.get("/api/documents").json()
    assert document["status"] == "failed"
    assert "scanned" in document["error"]


def test_ollama_failure_marks_the_document_failed(bob, monkeypatch):
    def down(texts):
        raise ollama.OllamaError("Ollama is not running.")

    monkeypatch.setattr(ollama, "embed_documents", down)
    upload(bob)
    [document] = bob.get("/api/documents").json()
    assert (document["status"], document["error"]) == ("failed", "Ollama is not running.")


def test_delete_during_ingestion_leaves_no_vectors(bob, monkeypatch):
    add = store.add

    def add_then_delete(*args):
        add(*args)
        Document.objects.all().delete()

    monkeypatch.setattr(store, "add", add_then_delete)
    upload(bob)
    assert store.collection().count() == 0


def test_restart_fails_documents_left_processing(bob, monkeypatch):
    monkeypatch.setattr(ingest, "start_ingest", lambda document_id: None)
    upload(bob)
    assert ingest.fail_interrupted() == 1
    assert bob.get("/api/documents").json()[0]["status"] == "failed"


@pytest.mark.parametrize(
    ("name", "data"),
    [
        ("notes.txt", b"hello"),
        ("fake.pdf", b"hello"),
        ("renamed.txt", pdf_bytes(["x"])),
        ("big.pdf", b"%PDF-" + bytes(MAX_UPLOAD_BYTES)),
    ],
    ids=["text file", "fake pdf", "wrong extension", "too large"],
)
def test_bad_upload_is_refused(bob, name, data):
    assert upload(bob, name, data).status_code == 400
    assert not Document.objects.exists()


@pytest.mark.parametrize("question", ["", "   ", "x" * 2001])
def test_bad_question_is_refused(bob, question):
    assert bob.post("/api/chat", {"question": question}, format="json").status_code == 400


def test_chat_streams_tokens_then_sources_then_done(bob, fake_ollama):
    upload(bob)
    events = ask(bob)
    assert [name for name, _ in events] == ["token", "token", "sources", "done"]
    [source] = events[-2][1]["sources"]
    assert (source["filename"], source["page"]) == ("handbook.pdf", 1)
    # The model is given the page under the label it should cite.
    assert "[handbook.pdf p.1]\nLeave: 18 days" in fake_ollama.prompts[0][1]["content"]


def test_nothing_found_has_no_sources(bob, fake_ollama):
    upload(bob)
    fake_ollama.answer = [chat.NOT_FOUND]
    assert ask(bob)[-2] == ("sources", {"sources": []})


def test_no_documents_answers_without_the_model(bob, fake_ollama):
    assert ask(bob)[0] == ("token", {"text": chat.NOT_FOUND})
    assert fake_ollama.prompts == []


def test_failure_while_answering_becomes_an_error_event(bob, monkeypatch):
    upload(bob)

    def cut_off(messages):
        yield "You "
        raise ollama.OllamaError("Ollama failed to respond.")

    monkeypatch.setattr(ollama, "chat_stream", cut_off)
    assert ask(bob)[1:] == [("error", {"message": "Ollama failed to respond."})]
