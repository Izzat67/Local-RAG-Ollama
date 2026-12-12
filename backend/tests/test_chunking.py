import pytest

from rag.chunking import chunk_pages
from rag.pdf import Page, PdfError, ScannedPdfError, read_pages
from sample_pdf import pdf_bytes

WORDS = [f"w{i}" for i in range(25)]


def test_a_chunk_never_crosses_a_page():
    chunks = chunk_pages([Page(1, "one two"), Page(2, "three four")], size=10, overlap=2)
    assert [(c.page, c.text) for c in chunks] == [(1, "one two"), (2, "three four")]


def test_long_pages_overlap_and_lose_nothing():
    chunks = chunk_pages([Page(1, " ".join(WORDS))], size=10, overlap=3)
    parts = [c.text.split() for c in chunks]
    assert all(len(part) <= 10 for part in parts)
    assert all(a[-3:] == b[:3] for a, b in zip(parts, parts[1:]))
    assert parts[0] + [word for part in parts[1:] for word in part[3:]] == WORDS
    assert [c.index for c in chunks] == list(range(len(chunks)))


def test_empty_pages_are_skipped_but_keep_the_numbering():
    chunks = chunk_pages([Page(1, ""), Page(2, "text"), Page(3, "   ")])
    assert [(c.index, c.page) for c in chunks] == [(0, 2)]


def test_reads_page_numbers(tmp_path):
    path = tmp_path / "a.pdf"
    path.write_bytes(pdf_bytes(["first", "", "third"]))
    assert [(p.number, p.text) for p in read_pages(path)] == [(1, "first"), (2, ""), (3, "third")]


@pytest.mark.parametrize(
    ("data", "error"), [(pdf_bytes(["", ""]), ScannedPdfError), (b"%PDF-broken", PdfError)]
)
def test_unreadable_pdfs_raise(tmp_path, data, error):
    path = tmp_path / "a.pdf"
    path.write_bytes(data)
    with pytest.raises(error):
        read_pages(path)
