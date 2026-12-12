"""Write small text PDFs for trying and testing the app. Standard library only."""

import sys
import textwrap
from pathlib import Path

PAGES = [
    "Zephyr Robotics employee handbook. The company was founded in 2019 in Penang "
    "and builds warehouse robots.",
    "Leave policy. Full-time staff receive 18 days of annual leave each year. "
    "Up to 5 unused days carry over to the next year.",
    "Equipment policy. Every engineer gets a laptop, replaced every 3 years. "
    "Report a lost device to the IT desk within 24 hours.",
]


def pdf_bytes(pages):
    """One PDF page per string. An empty string gives a page without text."""
    objects = [b"<< /Type /Catalog /Pages 2 0 R >>", None]
    objects.append(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>")
    page_refs = []
    for text in pages:
        lines = [
            line.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
            for line in textwrap.wrap(text, 80)
        ]
        body = "".join(f"({line}) Tj T* " for line in lines)
        stream = f"BT /F1 11 Tf 14 TL 50 780 Td {body}ET".encode("latin-1")
        objects.append(b"<< /Length %d >>\nstream\n%s\nendstream" % (len(stream), stream))
        objects.append(
            b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] "
            b"/Resources << /Font << /F1 3 0 R >> >> /Contents %d 0 R >>" % len(objects)
        )
        page_refs.append(f"{len(objects)} 0 R")
    objects[1] = f"<< /Type /Pages /Kids [{' '.join(page_refs)}] /Count {len(pages)} >>".encode()

    output = bytearray(b"%PDF-1.4\n")
    offsets = []
    for number, content in enumerate(objects, start=1):
        offsets.append(len(output))
        output += b"%d 0 obj\n%s\nendobj\n" % (number, content)
    xref = len(output)
    output += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objects) + 1)
    output += b"".join(b"%010d 00000 n \n" % offset for offset in offsets)
    output += b"trailer\n<< /Size %d /Root 1 0 R >>\n" % (len(objects) + 1)
    output += b"startxref\n%d\n%%%%EOF\n" % xref
    return bytes(output)


if __name__ == "__main__":
    folder = Path(sys.argv[1] if len(sys.argv) > 1 else ".")
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "handbook.pdf").write_bytes(pdf_bytes(PAGES))
    (folder / "scanned.pdf").write_bytes(pdf_bytes(["", ""]))
    print(f"Wrote handbook.pdf and scanned.pdf to {folder.resolve()}")
