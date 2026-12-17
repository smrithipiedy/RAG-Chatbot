"""
Text Cleaning module.
Cleans raw extracted text by removing extra spaces, blank lines, and messy characters.
"""

import re


MONTHS_PATTERN = (
    r"January|February|March|April|May|June|July|August|September|October|November|December"
    r"|Jan|Feb|Mar|Apr|Jun|Jul|Aug|Sep|Sept|Oct|Nov|Dec"
)


def fix_squished_dates(text: str) -> str:
    """Normalize PDF/LLM date spacing (e.g. 'July12026' or 'July 1 2026' -> 'July 1, 2026')."""
    # Replace narrow/non-breaking spaces that make digits look squished
    text = text.replace("\u202f", " ").replace("\u00a0", " ")
    text = re.sub(
        rf"\b({MONTHS_PATTERN})\s*(\d{{1,2}})\s*,?\s*(\d{{4}})\b",
        r"\1 \2, \3",
        text,
    )
    text = re.sub(rf"\b({MONTHS_PATTERN})\s*(\d{{4}})\b", r"\1 \2", text)
    return text


def clean_text(text: str) -> str:
    """Normalize whitespace and remove unnecessary characters from raw text."""
    if not text:
        return ""

    # Replace Windows line endings and tabs with standard spaces/newlines
    text = text.replace("\r\n", "\n").replace("\t", " ")

    # Collapse multiple spaces into a single space
    text = re.sub(r" +", " ", text)

    # Collapse 3 or more newlines into 2 newlines
    text = re.sub(r"\n{3,}", "\n\n", text)

    # Join wrapped lines inside paragraphs (newline after word/comma followed by lowercase)
    text = re.sub(r"(?<=[a-zA-Z0-9,])\n(?=[a-z(])", " ", text)

    text = fix_squished_dates(text)
    return text.strip()
