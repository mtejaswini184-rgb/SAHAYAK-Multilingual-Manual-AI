"""Reliable translation adapter for SAHAYAK.

Priority: local Ollama (no API key), Google public endpoint, MyMemory.
A failed translation raises TranslationError; source-language text is never
silently labelled as translated output.
"""
from __future__ import annotations

import json
import os
import re
from urllib.parse import urlencode
from urllib.request import Request, urlopen

import requests

LANG_CODES = {
    "English": "en", "Hindi": "hi", "Telugu": "te",
    "Tamil": "ta", "Kannada": "kn", "Malayalam": "ml",
}
LANG_NAMES = {v: k for k, v in LANG_CODES.items()}


class TranslationError(RuntimeError):
    pass


def language_code(language: str) -> str:
    return LANG_CODES.get(language, "en")


def _chunks(value: str, size: int = 450):
    text = str(value or "").strip()
    while text:
        if len(text) <= size:
            yield text
            break
        cut = max(text.rfind("\n", 0, size), text.rfind(". ", 0, size), text.rfind(" ", 0, size))
        if cut < size // 2:
            cut = size
        else:
            cut += 1
        yield text[:cut].strip()
        text = text[cut:].strip()


def _translate_ollama(text: str, source: str, target: str) -> str:
    base = os.getenv("OLLAMA_BASE_URL", "http://127.0.0.1:11434").rstrip("/")
    model = os.getenv("OLLAMA_MODEL", "llama3.2:1b")
    source_name = LANG_NAMES.get(source, source)
    target_name = LANG_NAMES.get(target, target)
    prompt = (
        f"Translate the text from {source_name} to {target_name}. "
        "This is workplace/manual content. Preserve every number, unit, "
        "button name, warning, product name and step order. Do not summarize, "
        "add advice, or answer questions. Return only the translation.\n\n"
        f"TEXT:\n{text}"
    )
    response = requests.post(
        f"{base}/api/generate",
        json={"model": model, "prompt": prompt, "stream": False,
              "options": {"temperature": 0, "num_predict": 700}},
        timeout=(5, 90),
    )
    response.raise_for_status()
    result = (response.json().get("response") or "").strip()
    if not result:
        raise TranslationError("Ollama returned an empty translation")
    return result


def _translate_google(text: str, source: str, target: str) -> str:
    url = "https://translate.googleapis.com/translate_a/single?" + urlencode(
        {"client": "gtx", "sl": source, "tl": target, "dt": "t", "q": text}
    )
    req = Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urlopen(req, timeout=15) as response:
        data = json.loads(response.read().decode("utf-8"))
    result = "".join(part[0] for part in data[0] if part and part[0]).strip()
    if not result:
        raise TranslationError("Google returned an empty translation")
    return result


def _translate_mymemory(text: str, source: str, target: str) -> str:
    url = "https://api.mymemory.translated.net/get?" + urlencode(
        {"q": text, "langpair": f"{source}|{target}"}
    )
    req = Request(url, headers={"User-Agent": "SAHAYAK/2.1"})
    with urlopen(req, timeout=20) as response:
        data = json.loads(response.read().decode("utf-8"))
    result = ((data.get("responseData") or {}).get("translatedText") or "").strip()
    if not result or result.lower() in {"please contact us", "error"}:
        raise TranslationError("MyMemory translation failed")
    return result


def translate_text(text: str, target_language: str, source_language: str = "English") -> str:
    """Translate text or raise TranslationError rather than mislabeling it."""
    text = str(text or "").strip()
    if not text:
        return text
    source = language_code(source_language) if source_language in LANG_CODES else source_language
    target = language_code(target_language)
    if source == target:
        return text
    if target not in LANG_CODES.values() or source not in LANG_CODES.values():
        raise TranslationError(f"Unsupported translation pair: {source}->{target}")

    translated_pieces = []
    failures = []
    for piece in _chunks(text):
        result = None
        # Public translation endpoints generally produce stronger Indic-language
        # translations than a compact local model. Ollama remains the offline fallback.
        for name, translator in (
            ("Google", _translate_google),
            ("MyMemory", _translate_mymemory),
            ("Ollama", _translate_ollama),
        ):
            try:
                result = translator(piece, source, target)
                break
            except Exception as exc:
                failures.append(f"{name}: {exc}")
        if result is None:
            raise TranslationError(
                f"Could not translate {LANG_NAMES.get(source, source)} to "
                f"{LANG_NAMES.get(target, target)}. Check Ollama or internet access. "
                + " | ".join(failures[-3:])
            )
        translated_pieces.append(result)
    return "\n".join(translated_pieces)


def translate_to_english(text: str, source_language: str) -> str:
    """Translate a user question into English for manual retrieval."""
    if source_language == "English":
        return text
    return translate_text(text, "English", source_language)
