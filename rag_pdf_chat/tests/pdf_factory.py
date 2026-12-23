"""Build tiny, valid PDF files in memory for the tests.

No PDF library is needed to *write* a simple PDF: it is a text format made of
numbered objects plus a cross-reference table giving each object's byte offset.
Keeping it dependency-free (no Odoo import either) means the tests do not need
fixture files.
"""


def _escape(text):
    return text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def make_pdf(pages):
    """Return the bytes of a PDF with one page per item of ``pages``.

    :param list[str] pages: text of each page; ``\\n`` starts a new line and an
        empty string gives a page without any text
    :rtype: bytes
    """
    page_count = len(pages)
    font_id = 3 + 2 * page_count
    objects = {
        1: "<< /Type /Catalog /Pages 2 0 R >>",
        2: "<< /Type /Pages /Kids [%s] /Count %d >>" % (
            " ".join(f"{3 + 2 * i} 0 R" for i in range(page_count)), page_count),
        font_id: "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    }
    for index, text in enumerate(pages):
        page_id, content_id = 3 + 2 * index, 4 + 2 * index
        lines = [line for line in text.split("\n")]
        operations = ["BT", "/F1 12 Tf", "72 720 Td", "14 TL"]
        for line in lines:
            if line:
                operations.append(f"({_escape(line)}) Tj")
            operations.append("T*")
        operations.append("ET")
        stream = "\n".join(operations) if text else ""
        objects[page_id] = (
            "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
            f"/Resources << /Font << /F1 {font_id} 0 R >> >> /Contents {content_id} 0 R >>"
        )
        objects[content_id] = f"<< /Length {len(stream.encode('latin-1'))} >>\nstream\n{stream}\nendstream"

    output = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
    offsets = {}
    for obj_id in sorted(objects):
        offsets[obj_id] = len(output)
        output += f"{obj_id} 0 obj\n{objects[obj_id]}\nendobj\n".encode("latin-1")
    xref_offset = len(output)
    size = max(objects) + 1
    output += f"xref\n0 {size}\n0000000000 65535 f \n".encode()
    for obj_id in range(1, size):
        output += f"{offsets[obj_id]:010d} 00000 n \n".encode()
    output += f"trailer\n<< /Size {size} /Root 1 0 R >>\nstartxref\n{xref_offset}\n%%EOF\n".encode()
    return bytes(output)
