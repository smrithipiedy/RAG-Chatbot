"""
Document Ingestion module.
Loads all supported documents (PDF, DOCX, TXT) from the data folder into a Pandas DataFrame.
"""

from pathlib import Path
import pandas as pd

from app.config import DATA_DIR
from app.ingestion.pdf_parser import extract_text

SUPPORTED_EXTENSIONS = {".pdf", ".docx", ".txt", ".xlsx", ".xls"}


def load_documents(data_dir: Path = DATA_DIR) -> pd.DataFrame:
    """
    Scan `data_dir` for PDF, DOCX, and TXT files and extract their text.

    Returns a Pandas DataFrame with columns:
        - filename: name of the file
        - filepath: full path as a string
        - file_type: file extension (e.g. .pdf, .txt)
        - text: extracted raw text
    """
    if not data_dir.exists():
        data_dir.mkdir(parents=True, exist_ok=True)
        return pd.DataFrame(columns=["filename", "filepath", "file_type", "text"])

    records = []
    for file_path in sorted(data_dir.iterdir()):
        if file_path.is_file() and file_path.suffix.lower() in SUPPORTED_EXTENSIONS:
            raw_text = extract_text(file_path)
            if raw_text.strip():
                records.append(
                    {
                        "filename": file_path.name,
                        "filepath": str(file_path),
                        "file_type": file_path.suffix.lower(),
                        "text": raw_text,
                    }
                )

    return pd.DataFrame(records, columns=["filename", "filepath", "file_type", "text"])
