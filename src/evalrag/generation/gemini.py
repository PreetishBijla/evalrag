"""A small Gemini client over plain HTTP, so every part of the request is visible."""
import json
import os
import time
import urllib.error
import urllib.request
from dataclasses import dataclass

MODEL = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite")
URL = "https://generativelanguage.googleapis.com/v1beta/models/{}:generateContent"
RETRY_STATUS = {429, 500, 502, 503, 504}  # rate limit or a temporary server problem


class GenerationError(Exception):
    pass


@dataclass
class Generation:
    text: str
    prompt_tokens: int
    completion_tokens: int


def generate(system: str, prompt: str, attempts: int = 3) -> Generation:
    key = os.getenv("GEMINI_API_KEY")
    if not key:
        raise GenerationError("GEMINI_API_KEY is not set in the server's terminal")
    body = json.dumps(
        {
            "systemInstruction": {"parts": [{"text": system}]},
            "contents": [{"role": "user", "parts": [{"text": prompt}]}],
            "generationConfig": {"maxOutputTokens": 1024},
        }
    ).encode()
    # The key goes in a header, never in the URL, so it does not end up in logs.
    request = urllib.request.Request(
        URL.format(MODEL), body, {"Content-Type": "application/json", "x-goog-api-key": key}
    )

    for attempt in range(1, attempts + 1):
        try:
            with urllib.request.urlopen(request, timeout=30) as response:
                return parse(json.load(response))
        except urllib.error.HTTPError as error:
            if error.code not in RETRY_STATUS or attempt == attempts:
                detail = error.read().decode(errors="replace")[:300]
                raise GenerationError(f"Gemini returned {error.code}: {detail}") from error
        except OSError as error:  # no connection or timed out
            if attempt == attempts:
                raise GenerationError(f"could not reach Gemini: {error}") from error
        time.sleep(2**attempt)  # wait 2s, then 4s
    raise GenerationError("no attempts were made")


def parse(data: dict) -> Generation:
    try:
        parts = data["candidates"][0]["content"]["parts"]
    except (KeyError, IndexError) as error:
        raise GenerationError("Gemini returned no answer") from error
    text = "".join(p.get("text", "") for p in parts if not p.get("thought")).strip()
    if not text:
        raise GenerationError("Gemini returned an empty answer")
    usage = data.get("usageMetadata", {})
    return Generation(
        text,
        usage.get("promptTokenCount", 0),
        # Thinking tokens are billed as output too.
        usage.get("candidatesTokenCount", 0) + usage.get("thoughtsTokenCount", 0),
    )
