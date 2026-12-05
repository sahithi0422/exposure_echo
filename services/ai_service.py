"""
Gemini-powered report classification.

Design rules:
* The API key never leaves the Flask backend.
* Gemini is optional. Any error (missing key, timeout, bad JSON, unknown
  category) quietly falls back to the keyword classifier.
* Only the report description is sent to Gemini. Photographs are never sent.
"""

import json
import logging

from services.fallback_classifier import (
    ALLOWED_CATEGORIES,
    classify_report as keyword_classify,
)

logger = logging.getLogger(__name__)

_JSON_INSTRUCTION = """You classify community environmental observations for a
community reporting platform. This is NOT a scientific pollution measurement.

Return ONLY a JSON object with exactly these keys:
{
  "category": one of ["Air Pollution", "Water Pollution", "Noise Pollution", "Dust Pollution", "Waste Dumping", "Other"],
  "summary": a neutral one-sentence summary (maximum 240 characters),
  "keywords": an array of 3 to 6 short lowercase keywords
}

Do not add markdown, code fences, explanations, or extra keys.
Do not claim that pollution is confirmed or measured.

Report description:
"""


def _build_prompt(description):
    # Keep the prompt bounded even if someone submits a very long report.
    safe_description = (description or "")[:2000]
    return _JSON_INSTRUCTION + '"""' + safe_description + '"""'


def _call_gemini(description, api_key, model, timeout_ms=15000):
    """
    Make the real Gemini call. Kept in its own function so automated tests can
    replace it with a fake without needing a live API key.
    """
    from google import genai
    from google.genai import types

    client = genai.Client(
        api_key=api_key,
        http_options=types.HttpOptions(timeout=timeout_ms),
    )
    response = client.models.generate_content(
        model=model,
        contents=_build_prompt(description),
        config=types.GenerateContentConfig(
            response_mime_type="application/json",
            temperature=0.2,
        ),
    )
    return response.text


def _extract_json(text):
    """Tolerate code fences or surrounding prose from the model."""
    if not text:
        raise ValueError("Gemini returned an empty response")

    cleaned = text.strip()
    if cleaned.startswith("```"):
        cleaned = cleaned.strip("`")
        if cleaned.lower().startswith("json"):
            cleaned = cleaned[4:]
        cleaned = cleaned.strip()

    start = cleaned.find("{")
    end = cleaned.rfind("}")
    if start == -1 or end == -1 or end <= start:
        raise ValueError("Gemini response did not contain a JSON object")
    return json.loads(cleaned[start:end + 1])


def _normalise_category(value):
    """Accept minor case/whitespace variations but nothing outside the list."""
    if not isinstance(value, str):
        raise ValueError("Gemini category was not a string")
    cleaned = " ".join(value.strip().split()).lower()
    for category in ALLOWED_CATEGORIES:
        if cleaned == category.lower():
            return category
    # A couple of common synonyms the model might produce.
    synonyms = {
        "air": "Air Pollution",
        "water": "Water Pollution",
        "noise": "Noise Pollution",
        "dust": "Dust Pollution",
        "waste": "Waste Dumping",
        "waste dumping / garbage": "Waste Dumping",
    }
    if cleaned in synonyms:
        return synonyms[cleaned]
    raise ValueError(f"Unknown category from Gemini: {value!r}")


def _validate_ai_result(payload):
    category = _normalise_category(payload.get("category"))

    summary = payload.get("summary")
    if not isinstance(summary, str) or not summary.strip():
        raise ValueError("Gemini summary was missing or empty")
    summary = " ".join(summary.split())[:300]

    raw_keywords = payload.get("keywords")
    if not isinstance(raw_keywords, list):
        raise ValueError("Gemini keywords were not a list")
    keywords = []
    for item in raw_keywords:
        if isinstance(item, str):
            word = " ".join(item.lower().split())[:40]
            if word and word not in keywords:
                keywords.append(word)
    if not keywords:
        raise ValueError("Gemini returned no usable keywords")

    return {
        "category": category,
        "summary": summary,
        "keywords": keywords[:8],
        "source": "Gemini AI",
    }


def _fallback(description, reason):
    result = keyword_classify(description)
    if reason:
        logger.warning("Gemini unavailable, using keyword fallback: %s", reason)
    return result


def classify_report(description, api_key="", model="gemini-2.5-flash", timeout_ms=15000):
    """
    Classify a report with Gemini when possible, otherwise use keyword rules.

    Always returns a usable dict; never raises for API problems.
    """
    description = (description or "").strip()
    if not description:
        return _fallback("", "empty description")

    if not api_key:
        return _fallback(description, "no GEMINI_API_KEY configured")

    try:
        raw_text = _call_gemini(description, api_key, model, timeout_ms)
        payload = _extract_json(raw_text)
        return _validate_ai_result(payload)
    except Exception as exc:  # noqa: BLE001 - a failed AI call must never lose a report
        return _fallback(description, exc)
