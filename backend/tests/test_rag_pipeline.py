from io import BytesIO

from reportlab.pdfgen import canvas

from app.rag.chunking import chunk_pages
from app.rag.extractors import clean_text, extract_document


def test_cleaning_and_configurable_chunking_preserve_overlap():
    source = "\n\n".join(
        ["Returns are accepted within thirty days." * 5, "Keep the original receipt." * 5]
    )
    cleaned = clean_text(f"\ufeff{source}\x00\r\n\r\n")
    chunks = chunk_pages([(None, cleaned)], chunk_size=100, overlap=20)

    assert len(chunks) > 2
    assert all(0 < len(chunk.content) <= 100 for chunk in chunks)
    assert all(
        left.char_end > right.char_start for left, right in zip(chunks, chunks[1:], strict=False)
    )
    assert all(chunk.chunk_index == index for index, chunk in enumerate(chunks))
    assert "\x00" not in cleaned


def test_pdf_text_extraction_preserves_page_references():
    buffer = BytesIO()
    pdf = canvas.Canvas(buffer)
    pdf.drawString(72, 720, "Returns are accepted within thirty days.")
    pdf.showPage()
    pdf.drawString(72, 720, "Keep the original receipt.")
    pdf.save()

    pages = extract_document("returns.pdf", buffer.getvalue(), max_pdf_pages=10)

    assert [page.page_number for page in pages] == [1, 2]
    assert "thirty days" in pages[0].text
    assert "original receipt" in pages[1].text


def test_text_and_markdown_extraction_supports_utf8():
    extracted = extract_document(
        "returns.md", b"# Returns\n\nItems are returnable within 30 days.", max_pdf_pages=10
    )
    assert extracted[0].page_number is None
    assert "returnable" in extracted[0].text
