"""
Text Extraction module.
Extracts raw text from PDF (using PyMuPDF), DOCX (using python-docx), and TXT files.
"""

from pathlib import Path
import pymupdf
from docx import Document


def extract_text_from_pdf(file_path: Path) -> str:
    """Extract text from every page of a PDF file using PyMuPDF."""
    text_parts = []
    with pymupdf.open(file_path) as pdf:
        for page_number, page in enumerate(pdf, start=1):
            page_text = page.get_text("text")
            if page_text.strip():
                text_parts.append(f"[Page {page_number}]\n{page_text}")
    return "\n".join(text_parts)


def extract_text_from_docx(file_path: Path) -> str:
    """Extract text from all paragraphs of a DOCX file."""
    doc = Document(file_path)
    paragraphs = [p.text for p in doc.paragraphs if p.text.strip()]
    return "\n".join(paragraphs)


def extract_text_from_txt(file_path: Path) -> str:
    """Read plain text from a TXT file."""
    return file_path.read_text(encoding="utf-8", errors="ignore")


def extract_text(file_path: Path) -> str:
    """Choose the right extractor based on the file extension."""
    suffix = file_path.suffix.lower()
    if suffix == ".pdf":
        return extract_text_from_pdf(file_path)
    if suffix == ".docx":
        return extract_text_from_docx(file_path)
    if suffix == ".txt":
        return extract_text_from_txt(file_path)
    raise ValueError(f"Unsupported file type: {suffix}")
