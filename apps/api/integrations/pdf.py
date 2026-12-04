import fitz  # PyMuPDF


def extract_pdf_text(pdf_bytes: bytes, max_pages: int = 10) -> str:
    doc = fitz.open(stream=pdf_bytes, filetype="pdf")
    chunks: list[str] = []
    for i, page in enumerate(doc):
        if i >= max_pages:
            break
        chunks.append(page.get_text("text"))
    doc.close()
    return "\n".join(chunks).strip()
