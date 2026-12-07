"""Manual-grounded retrieval and answer generation for SAHAYAK."""
from __future__ import annotations

import os
import re
import time
from pathlib import Path

import requests
from sqlalchemy import create_engine, text
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

from .documents import extract_document
from .translation import TranslationError, translate_text, translate_to_english

BASE = Path(__file__).resolve().parents[2]
indexes: dict[int, dict] = {}
LANGUAGES = {name: name for name in ("English", "Hindi", "Telugu", "Tamil", "Kannada", "Malayalam")}


def db_engine():
    url = os.getenv("DATABASE_URL")
    if not url:
        url = ("mssql+pyodbc:///?odbc_connect="
               "DRIVER%3D%7BODBC+Driver+18+for+SQL+Server%7D%3B"
               "SERVER%3Dlocalhost%5CSQLEXPRESS%3B"
               "DATABASE%3DMultilingualManualAI%3B"
               "Trusted_Connection%3Dyes%3BTrustServerCertificate%3Dyes%3B")
    return create_engine(url, pool_pre_ping=True)


def get_pages(manual_id: int):
    with db_engine().connect() as connection:
        row = connection.execute(text("SELECT path FROM dbo.Manuals WHERE id=:id"), {"id": manual_id}).mappings().first()
    if not row:
        return []
    path = Path(row["path"])
    if not path.exists():
        return []
    return extract_document(path)


def normalize_text(value: str) -> str:
    value = str(value or "").replace("\x00", " ")
    return re.sub(r"\s+", " ", value).strip()


def chunks(pages, size: int = 900, overlap: int = 140):
    """Split at headings/paragraphs, keeping each section with its instructions."""
    output = []
    heading_re = re.compile(r"^\s*(?:\d+\.\s+|[A-Z][A-Z0-9 /&()_-]{3,}$)")
    for page in pages:
        raw = str(page.get("text", "") or "").replace("\x00", " ").strip()
        if not raw:
            continue
        lines = [re.sub(r"\s+", " ", line).strip() for line in raw.splitlines()]
        sections, current = [], []
        for line in lines:
            if not line:
                if current:
                    sections.append(" ".join(current)); current = []
                continue
            if heading_re.match(line) and current:
                sections.append(" ".join(current)); current = []
            current.append(line)
        if current:
            sections.append(" ".join(current))
        # Drop a standalone all-caps document title: it otherwise attracts
        # unrelated queries such as "operating temperature".
        if len(sections) > 1 and sections[0].isupper() and len(sections[0]) < 100:
            sections = sections[1:]
        # If a PDF extractor returned a single giant line, split at numbered
        # headings and sentence boundaries without destroying heading context.
        if len(sections) <= 1 and len(raw) > size:
            sections = [normalize_text(x) for x in re.split(r"(?=\b\d+\.\s+[A-Z])", raw) if normalize_text(x)]
        for section in sections:
            section = normalize_text(section)
            if not section:
                continue
            if len(section) <= size:
                output.append({"page": page.get("page", 1), "text": section})
                continue
            start = 0
            while start < len(section):
                part = section[start:start + size].strip()
                if part:
                    output.append({"page": page.get("page", 1), "text": part})
                if start + size >= len(section):
                    break
                start += size - overlap
    return output


_STOP_WORDS = {"the", "a", "an", "is", "are", "was", "were", "what", "how", "do", "does", "i", "to", "of", "in", "on", "for", "and", "or", "should", "can", "could", "please", "me", "my", "this", "that", "with", "after", "before", "it", "be", "you", "your", "stay", "while"}
_SYNONYMS = {
    "stop": "shutdown shut down switch off turn off halt",
    "shutdown": "stop shut down switch off turn off",
    "off": "stop shutdown switch off turn off",
    "start": "switch on turn on power on begin",
    "daily": "everyday each day routine",
    "check": "inspect examine verify",
    "wear": "protective equipment ppe clothing",
    "reset": "restart recover fault reset procedure",
    "emergency": "urgent immediate emergency stop",
    "safe": "safety protective equipment guards moving parts",
    "safety": "safe protective equipment guards moving parts",
    "hear": "abnormal sound report supervisor",
    "noise": "abnormal sound report supervisor",
    "abnormal": "sound report supervisor",
    "sound": "abnormal report supervisor",
    "guard": "guards safety protective equipment",
    "guards": "guard safety protective equipment",
}

def _tokens(text_value: str) -> set[str]:
    return {t.lower() for t in re.findall(r"[\w]+", text_value, flags=re.UNICODE) if len(t) > 1 and t.lower() not in _STOP_WORDS}

def _term_matches(query_terms: set[str], text_terms: set[str]) -> int:
    return sum(1 for term in query_terms if any(candidate == term or candidate.startswith(term) or term.startswith(candidate) for candidate in text_terms))

def _expand_query(value: str) -> str:
    terms = _tokens(value)
    additions = [syn for term, syn in _SYNONYMS.items() if term in terms]
    lowered = value.lower()
    if "shut down" in lowered:
        additions.append("stop shutdown switch off")
    if "turn off" in lowered or "switch off" in lowered:
        additions.append("stop shutdown")
    if "turn on" in lowered or "switch on" in lowered:
        additions.append("start power on")
    return value + " " + " ".join(additions)


def index_manual(manual_id: int, pages):
    manual_chunks = chunks(pages)
    if not manual_chunks:
        indexes.pop(manual_id, None)
        raise ValueError("No readable text was found in this manual. If it is a scanned PDF, install Tesseract OCR and try again.")
    texts = [item["text"] for item in manual_chunks]
    word_vectorizer = TfidfVectorizer(ngram_range=(1, 2), max_features=20000, sublinear_tf=True, strip_accents="unicode")
    char_vectorizer = TfidfVectorizer(analyzer="char_wb", ngram_range=(2, 5), max_features=30000, sublinear_tf=True)
    try:
        word_matrix = word_vectorizer.fit_transform(texts)
    except ValueError:
        word_vectorizer = TfidfVectorizer(analyzer="char", ngram_range=(2, 5), max_features=30000)
        word_matrix = word_vectorizer.fit_transform(texts)
    char_matrix = char_vectorizer.fit_transform(texts)
    indexes[manual_id] = {"word_vectorizer": word_vectorizer, "word_matrix": word_matrix,
                          "char_vectorizer": char_vectorizer, "char_matrix": char_matrix,
                          "chunks": manual_chunks}
    return len(manual_chunks)


def ensure(manual_id: int):
    if manual_id not in indexes:
        pages = get_pages(manual_id)
        if not pages:
            return None
        index_manual(manual_id, pages)
    return indexes.get(manual_id)


def _ollama_generate(prompt: str, temperature: float = 0.1, num_predict: int = 220):
    base = os.getenv("OLLAMA_BASE_URL", "http://127.0.0.1:11434").rstrip("/")
    model = os.getenv("OLLAMA_MODEL", "llama3.2:1b")
    response = requests.post(
        f"{base}/api/generate",
        json={"model": model, "prompt": prompt, "stream": False, "keep_alive": "10m",
              "options": {"temperature": temperature, "num_predict": num_predict, "num_ctx": 4096}},
        timeout=(5, 180),
    )
    response.raise_for_status()
    answer = (response.json().get("response") or "").strip()
    if not answer:
        raise RuntimeError("Ollama returned an empty answer.")
    return answer


def _detect_question_language(question: str) -> str | None:
    """Detect the source language from the script, independently of answer language."""
    ranges = {
        "Hindi": (0x0900, 0x097F),
        "Tamil": (0x0B80, 0x0BFF),
        "Telugu": (0x0C00, 0x0C7F),
        "Kannada": (0x0C80, 0x0CFF),
        "Malayalam": (0x0D00, 0x0D7F),
    }
    counts = {
        language: sum(1 for char in question if start <= ord(char) <= end)
        for language, (start, end) in ranges.items()
    }
    detected, count = max(counts.items(), key=lambda item: item[1])
    return detected if count else None


def _query_for_retrieval(question: str, language: str) -> tuple[str, str | None]:
    # Detect the language the user actually typed. The selected output language
    # is not necessarily the same (e.g. Hindi question, English answer).
    source_language = _detect_question_language(question)
    if source_language is None:
        return question, None
    try:
        translated = translate_to_english(question, source_language)
        return normalize_text(translated), None
    except Exception as exc:
        # Do not silently pretend the untranslated query was translated.
        # Character matching may still find a result, but diagnostics retain
        # the reason the English-manual search could not be normalized.
        return question, str(exc)


def retrieve(item, question: str, language: str = "English", top_k: int = 4):
    retrieval_question, translation_warning = _query_for_retrieval(question, language)
    expanded_question = _expand_query(retrieval_question)
    word_q = item["word_vectorizer"].transform([expanded_question])
    char_q = item["char_vectorizer"].transform([expanded_question])
    word_scores = cosine_similarity(word_q, item["word_matrix"])[0]
    char_scores = cosine_similarity(char_q, item["char_matrix"])[0]
    q_tokens = _tokens(retrieval_question)
    # Canonicalize common natural-language expressions to the manual's wording.
    if "safe" in q_tokens:
        q_tokens.discard("safe"); q_tokens.add("safety")
    if "operating" in q_tokens:
        q_tokens.discard("operating"); q_tokens.add("operate")
    if {"abnormal", "sound"}.issubset(q_tokens) or {"noise"}.issubset(q_tokens):
        q_tokens.discard("hear"); q_tokens.discard("noise")
        q_tokens.update({"abnormal", "sound", "report"})
    lowered_query = retrieval_question.lower()
    if "shut down" in lowered_query or "turn off" in lowered_query or "switch off" in lowered_query:
        q_tokens.difference_update({"shut", "down", "turn", "off", "switch"})
        q_tokens.add("stop")
    if "turn on" in lowered_query or "switch on" in lowered_query:
        q_tokens.difference_update({"turn", "on", "switch"})
        q_tokens.add("start")
    lexical_scores = []
    heading_scores = []
    for chunk in item["chunks"]:
        tokens = _tokens(chunk["text"])
        lexical_scores.append(_term_matches(q_tokens, tokens) / max(1, len(q_tokens)))
        heading = " ".join(chunk["text"].split()[:7])
        heading_tokens = _tokens(heading)
        heading_scores.append(_term_matches(q_tokens, heading_tokens) / max(1, len(q_tokens)))
    # Heading alignment helps distinguish STOPPING from SAFETY when both
    # mention the word STOP. Query coverage also rejects unsupported specifics.
    import numpy as np
    lexical_scores = np.asarray(lexical_scores, dtype=float)
    heading_scores = np.asarray(heading_scores, dtype=float)
    combined = (0.48 * word_scores) + (0.18 * char_scores) + (0.20 * lexical_scores) + (0.14 * heading_scores)
    order = combined.argsort()[::-1]
    results = []
    seen = set()
    for idx in order:
        score = float(combined[idx])
        chunk = item["chunks"][int(idx)]
        fingerprint = (chunk["page"], chunk["text"][:100])
        if fingerprint in seen:
            continue
        seen.add(fingerprint)
        results.append({"page": chunk["page"], "text": chunk["text"], "score": score,
                        "word_score": float(word_scores[idx]), "char_score": float(char_scores[idx]),
                        "lexical_score": float(lexical_scores[idx]), "heading_score": float(heading_scores[idx])})
        if len(results) >= top_k:
            break
    best = results[0]["score"] if results else 0.0
    return results, best, retrieval_question, translation_warning


def is_relevant(selected: list[dict], best_score: float) -> bool:
    """Reject weak matches and questions whose key terms are absent."""
    if not selected or best_score < 0.075:
        return False
    top = selected[0]
    return top.get("lexical_score", 0.0) >= 0.65


def _not_found(language: str, score: float, model: str):
    message = "The selected manual does not contain enough information to answer this question."
    if language != "English":
        try:
            message = translate_text(message, language, "English")
        except Exception:
            message = "The manual does not contain enough information. Translation is temporarily unavailable; please retry when Ollama or internet translation is available."
    return {"answer": message, "source_page": None, "confidence": score,
            "output_language": language, "ollama_model": model, "grounded": False}


def answer_question(manual_id: int, question: str, language: str):
    started = time.perf_counter()
    language = language if language in LANGUAGES else "English"
    model = os.getenv("OLLAMA_MODEL", "llama3.2:1b")
    item = ensure(manual_id)
    if not item:
        return _not_found(language, 0.0, model)

    selected, best_score, retrieval_question, translation_warning = retrieve(item, question, language, top_k=4)
    print(f"[RAG] translated query={retrieval_question!r}; score={best_score:.4f}")
    if translation_warning:
        print(f"[RAG] query translation fallback: {translation_warning}")

    # Conservative gate: a query with no lexical overlap is rejected even if
    # character similarity is misleading. Tuned against the included demo manual.
    top = selected[0] if selected else None
    if not is_relevant(selected, best_score):
        return _not_found(language, best_score, model)

    # Keep a compact, diverse context. Prefer different pages/sections and
    # avoid stuffing near-duplicate chunks into a small local model.
    chosen = []
    used_pages = set()
    for chunk in selected:
        if chunk["page"] not in used_pages or len(chosen) < 2:
            chosen.append(chunk)
            used_pages.add(chunk["page"])
        if len(chosen) == 3:
            break
    context = "\n\n".join(f"[Page {c['page']}] {c['text']}" for c in chosen)[:4200]

    prompt = f"""You are SAHAYAK, a careful workplace manual assistant.
Answer the question using ONLY the manual excerpts below. Do not use general knowledge.
If the excerpts do not explicitly contain the answer, reply exactly: NOT_FOUND
If only part is supported, give only that supported part. Never invent steps, settings, causes, limits, numbers or warnings.
Keep the answer short, clear and operational. Preserve button labels, numbers, units and order.
Write the answer in English. It will be translated separately into the user's chosen language.

QUESTION: {retrieval_question}

MANUAL EXCERPTS:
{context}

ANSWER (English only):"""
    extractive_fallback = False
    try:
        english_answer = _ollama_generate(prompt, temperature=0.0, num_predict=220)
    except Exception as exc:
        # A model outage should not destroy access to a manual. Fall back to
        # the exact retrieved excerpt, explicitly identifying it as an excerpt.
        print(f"[RAG] Ollama unavailable; returning retrieved manual excerpt: {exc}")
        english_answer = "Manual excerpt: " + top["text"]
        extractive_fallback = True

    english_answer = re.sub(r"^(answer|response)\s*:\s*", "", english_answer, flags=re.I).strip()
    if "NOT_FOUND" in english_answer.upper() or not english_answer:
        return _not_found(language, best_score, model)

    # Guard against unsupported numeric values introduced by generation.
    context_numbers = set(re.findall(r"\d+(?:\.\d+)?", context))
    answer_numbers = set(re.findall(r"\d+(?:\.\d+)?", english_answer))
    if not answer_numbers.issubset(context_numbers):
        print("[RAG] Generated answer contained unsupported numeric values; using source excerpt.")
        english_answer = "Manual excerpt: " + top["text"]
        extractive_fallback = True

    if language != "English":
        try:
            final_answer = translate_text(english_answer, language, "English")
        except TranslationError as exc:
            raise RuntimeError(f"The manual answer was found, but translation into {language} failed. {exc}") from exc
    else:
        final_answer = english_answer

    elapsed = time.perf_counter() - started
    print(f"[RAG] answer generated in {elapsed:.2f}s; page={top['page']}; score={best_score:.3f}")
    return {"answer": final_answer, "source_page": top["page"], "confidence": round(best_score, 4),
            "output_language": language, "ollama_model": model, "grounded": True,
            "retrieval_language": "English", "extractive_fallback": extractive_fallback}


def clear_index(manual_id: int):
    indexes.pop(manual_id, None)
