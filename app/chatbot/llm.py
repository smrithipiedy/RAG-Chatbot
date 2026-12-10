"""
LLM Answer Generation module.
Sends the grounded prompt to the Groq API.
"""

import requests

from app.config import GROQ_API_KEY, GROQ_BASE_URL, GROQ_MODEL


def generate_answer(prompt: str) -> str:
    """Send the prompt to Groq's chat completions API and return the text answer."""
    if not GROQ_API_KEY or GROQ_API_KEY.startswith("your_"):
        raise RuntimeError("GROQ_API_KEY is not set in your .env file.")

    url = f"{GROQ_BASE_URL.rstrip('/')}/chat/completions"
    headers = {
        "Authorization": f"Bearer {GROQ_API_KEY}",
        "Content-Type": "application/json",
    }
    payload = {
        "model": GROQ_MODEL,
        "messages": [{"role": "user", "content": prompt}],
        "temperature": 0.0,
    }

    try:
        response = requests.post(url, headers=headers, json=payload, timeout=60)
        response.raise_for_status()
        data = response.json()
        return data["choices"][0]["message"]["content"].strip()
    except requests.HTTPError as exc:
        detail = exc.response.text if exc.response is not None else str(exc)
        raise RuntimeError(f"Groq API error ({exc.response.status_code}): {detail}") from exc
    except requests.RequestException as exc:
        raise RuntimeError(f"Groq API request failed: {exc}") from exc
