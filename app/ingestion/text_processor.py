"""
Text Cleaning module.
Cleans raw extracted text by removing extra spaces, blank lines, and messy characters.
"""

import re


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

    return text.strip()
