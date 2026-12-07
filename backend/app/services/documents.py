"""Document extraction for SAHAYAK: PDF, DOC, DOCX and TXT."""
from __future__ import annotations
import shutil
import subprocess
import tempfile
import os
from pathlib import Path
import fitz
from docx import Document

try:
    import pytesseract
    from PIL import Image
    import io
except Exception:
    pytesseract = None
    Image = None
    io = None

SUPPORTED_EXTENSIONS = {".pdf", ".doc", ".docx", ".txt"}


def _text_pages(text: str, page_size: int = 5000):
    text = (text or "").replace("\x00", "").strip()
    if not text:
        return []
    pages = []
    for start in range(0, len(text), page_size):
        chunk = text[start:start + page_size].strip()
        if chunk:
            pages.append({"page": len(pages) + 1, "text": chunk})
    return pages


def _read_text_file(path: Path) -> str:
    raw = path.read_bytes()
    for encoding in ("utf-8-sig", "utf-16", "cp1252", "latin-1"):
        try:
            return raw.decode(encoding)
        except UnicodeDecodeError:
            continue
    raise ValueError("The TXT file encoding could not be detected.")


def extract_pdf(path: Path):
    """Extract embedded text; OCR image-only pages when Tesseract is installed."""
    pages = []
    tesseract_ready = bool(pytesseract and Image and shutil.which("tesseract"))
    with fitz.open(path) as doc:
        for number, page in enumerate(doc, start=1):
            text = page.get_text("text").strip()
            if not text and tesseract_ready:
                try:
                    pix = page.get_pixmap(matrix=fitz.Matrix(2, 2), alpha=False)
                    image = Image.open(io.BytesIO(pix.tobytes("png")))
                    text = pytesseract.image_to_string(image, lang=os.getenv("TESSERACT_LANG", "eng")).strip()
                except Exception as exc:
                    raise RuntimeError(f"OCR failed on PDF page {number}: {exc}") from exc
            if text:
                pages.append({"page": number, "text": text})
    if not pages and not tesseract_ready:
        raise RuntimeError("This PDF appears to be scanned/image-only. Install Tesseract OCR and its language data, then retry.")
    return pages


def extract_docx(path: Path):
    doc = Document(path)
    parts = []
    for paragraph in doc.paragraphs:
        value = paragraph.text.strip()
        if value:
            parts.append(value)
    for table in doc.tables:
        for row in table.rows:
            values = [cell.text.strip() for cell in row.cells]
            line = " | ".join(v for v in values if v)
            if line:
                parts.append(line)
    return _text_pages("\n".join(parts))


def _find_converter():
    for command in ("soffice", "libreoffice", "antiword"):
        found = shutil.which(command)
        if found:
            return command
    return None


def extract_doc(path: Path):
    converter = _find_converter()
    if not converter:
        raise RuntimeError(
            "Old .doc files require LibreOffice (soffice) or antiword on this PC. "
            "Install LibreOffice and restart SAHAYAK. PDF, DOCX and TXT work directly."
        )

    if converter == "antiword":
        result = subprocess.run(
            [converter, str(path)], capture_output=True, text=True,
            encoding="utf-8", errors="replace"
        )
        if result.returncode != 0:
            raise RuntimeError(result.stderr.strip() or "antiword could not read the DOC file.")
        return _text_pages(result.stdout)

    with tempfile.TemporaryDirectory(prefix="sahayak_doc_") as temp_dir:
        temp_path = Path(temp_dir)
        result = subprocess.run(
            [converter, "--headless", "--convert-to", "txt:Text", "--outdir", str(temp_path), str(path)],
            capture_output=True, text=True, encoding="utf-8", errors="replace"
        )
        if result.returncode != 0:
            raise RuntimeError(result.stderr.strip() or result.stdout.strip() or "LibreOffice could not convert the DOC file.")
        txt_files = list(temp_path.glob("*.txt"))
        if not txt_files:
            raise RuntimeError("LibreOffice did not produce readable text from the DOC file.")
        return _text_pages(_read_text_file(txt_files[0]))


def extract_txt(path: Path):
    return _text_pages(_read_text_file(path))


def extract_document(path: Path):
    extension = path.suffix.lower()
    if extension == ".pdf":
        return extract_pdf(path)
    if extension == ".docx":
        return extract_docx(path)
    if extension == ".doc":
        return extract_doc(path)
    if extension == ".txt":
        return extract_txt(path)
    raise ValueError("Unsupported file type. Use PDF, DOC, DOCX, or TXT.")
