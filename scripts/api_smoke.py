"""Upload, list, chat and delete against the running servers, as alice and bob.

Needs mock-okta on :9000, the backend on :8000 and Ollama. Removes what it uploads.
"""

import json
import sys
import time

import httpx

import okta_smoke as okta
from backend_smoke import API, access_token
from okta_smoke import check
from sample_pdf import PAGES, pdf_bytes

ALICE_PAGES = ["The secret launch codename for the new drone is Blue Heron."]


def upload(api, user, name, data):
    return api.post("/documents", headers=user, files={"file": (name, data)})


def wait_for(api, user, document_id):
    for _ in range(120):
        for document in api.get("/documents", headers=user).json():
            if document["id"] == document_id and document["status"] != "processing":
                return document
        time.sleep(0.5)
    raise TimeoutError("the document never finished processing")


def ask(api, user, question):
    """Return (event names, answer text, sources)."""
    names, text, sources = [], "", []
    headers = {**user, "Accept": "text/event-stream"}
    with api.stream("POST", "/chat", headers=headers, json={"question": question}) as response:
        name = None
        for line in response.iter_lines():
            if line.startswith("event: "):
                name = line.removeprefix("event: ")
                names.append(name)
            elif line.startswith("data: "):
                data = json.loads(line.removeprefix("data: "))
                text += data.get("text", "") if name == "token" else ""
                sources = data["sources"] if name == "sources" else sources
    return names, text, sources


def main():
    with httpx.Client(base_url=okta.ISSUER, timeout=10) as http:
        alice, bob = (
            okta.bearer(access_token(http, f"{name}@example.com")["access_token"])
            for name in ("alice", "bob")
        )

    uploaded = []
    with httpx.Client(base_url=API, timeout=300) as api:
        try:
            check("401 without a token", api.get("/documents").status_code == 401)
            check("non-PDF is refused", upload(api, bob, "notes.txt", b"hi").status_code == 400)
            check("fake .pdf is refused", upload(api, bob, "fake.pdf", b"hi").status_code == 400)
            big = b"%PDF-" + bytes(25 * 1024 * 1024)
            check("file over 25 MB is refused", upload(api, bob, "big.pdf", big).status_code == 400)
            check("empty question is refused",
                  api.post("/chat", headers=bob, json={"question": "  "}).status_code == 400)

            response = upload(api, bob, "handbook.pdf", pdf_bytes(PAGES))
            check("upload returns 202 and processing",
                  response.status_code == 202 and response.json()["status"] == "processing")
            bob_doc = response.json()["id"]
            uploaded.append(bob_doc)
            alice_doc = upload(api, alice, "secret.pdf", pdf_bytes(ALICE_PAGES)).json()["id"]
            uploaded.append(alice_doc)
            scanned = upload(api, bob, "scanned.pdf", pdf_bytes([""])).json()["id"]
            uploaded.append(scanned)

            ready = wait_for(api, bob, bob_doc)
            check("bob's PDF is ready with 3 pages",
                  (ready["status"], ready["page_count"]) == ("ready", 3))
            check("alice's PDF is ready", wait_for(api, alice, alice_doc)["status"] == "ready")
            failed = wait_for(api, bob, scanned)
            check("scanned PDF fails with a reason",
                  failed["status"] == "failed" and "scanned" in failed["error"])

            bob_list = {d["id"] for d in api.get("/documents", headers=bob).json()}
            check("bob doesn't see alice's document", alice_doc not in bob_list)
            alice_list = {d["id"]: d for d in api.get("/documents", headers=alice).json()}
            check("alice sees bob's, with his email",
                  alice_list.get(bob_doc, {}).get("owner_email") == "bob@example.com")

            names, text, sources = ask(api, bob, "How many days of annual leave do I get?")
            print(f"      answer: {text}")
            check("tokens, then sources, then done",
                  names[-2:] == ["sources", "done"] and set(names[:-2]) == {"token"})
            check("the answer says 18", "18" in text)
            check("sources point at handbook.pdf p.2",
                  any((s["filename"], s["page"]) == ("handbook.pdf", 2) for s in sources))

            for who, user, question, other in (
                ("bob", bob, "What is the drone's launch codename?", "secret.pdf"),
                ("alice", alice, "How many days of annual leave do I get?", "handbook.pdf"),
            ):
                _, text, sources = ask(api, user, question)
                print(f"      {who}: {text}")
                check(f"{who}'s chat never uses {other}",
                      other not in {s["filename"] for s in sources}
                      and "Heron" not in (text if who == "bob" else "")
                      and "18 days" not in text)

            response = api.delete(f"/documents/{alice_doc}", headers=bob)
            check("bob gets 404 deleting alice's document", response.status_code == 404)
            response = api.delete(f"/documents/{bob_doc}", headers=alice)
            check("alice can delete bob's document", response.status_code == 204)
            _, _, sources = ask(api, bob, "How many days of annual leave do I get?")
            check("a deleted document is no longer cited", sources == [])
        finally:
            for document_id in uploaded:
                api.delete(f"/documents/{document_id}", headers=alice)
            left = {d["id"] for d in api.get("/documents", headers=alice).json()}
            check("cleanup removed the uploads", not left & set(uploaded))

    print(f"\n{len(okta.failures)} failed")
    return 1 if okta.failures else 0


if __name__ == "__main__":
    sys.exit(main())
