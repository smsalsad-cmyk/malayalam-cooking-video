"""Text AI with automatic fallbacks (all free).

Every request tries these in order and uses the first one that answers:
  1. Google Gemini models (GEMINI_API_KEY), several free models one after another
  2. Groq (GROQ_API_KEY, optional, free key)
  3. Pollinations with a key (POLLINATIONS_KEY, optional, free key)
  4. Pollinations without a key (slow: one request at a time, about 30 seconds apart)

The name of the model that answered is returned, so the app can show it.
"""

from __future__ import annotations

import json
import os
import re
import time
from typing import TypeVar

import requests
from pydantic import BaseModel, ValidationError

from . import config

T = TypeVar("T", bound=BaseModel)

GROQ_URL = "https://api.groq.com/openai/v1/chat/completions"
POLLINATIONS_KEY_URL = "https://gen.pollinations.ai/v1/chat/completions"
POLLINATIONS_FREE_URL = "https://text.pollinations.ai/openai"


def gemini_models() -> list[str]:
    """Free Gemini models to try, best first. Change with GEMINI_MODELS=a,b,c in .env."""
    raw = os.getenv("GEMINI_MODELS") or ",".join(dict.fromkeys([
        os.getenv("GEMINI_MODEL", ""), "gemini-3.5-flash-lite", "gemini-3.1-flash-lite",
        "gemini-3.6-flash", "gemini-3.8-flash", "gemini-2.5-flash-lite", "gemini-2.5-flash"]))
    return [m.strip() for m in raw.split(",") if m.strip()]


def providers() -> list[tuple[str, str]]:
    """(kind, model) pairs that will be tried, in order."""
    chain: list[tuple[str, str]] = []
    if os.getenv("GEMINI_API_KEY"):
        chain += [("gemini", m) for m in gemini_models()]
    if os.getenv("GROQ_API_KEY"):
        groq = os.getenv("GROQ_MODELS", "openai/gpt-oss-120b,openai/gpt-oss-20b")
        chain += [("groq", m.strip()) for m in groq.split(",") if m.strip()]
    if os.getenv("POLLINATIONS_KEY"):
        chain.append(("pollinations", os.getenv("POLLINATIONS_TEXT_MODEL", "openai")))
    if os.getenv("POLLINATIONS_FREE_TEXT", "1") != "0":
        chain.append(("pollinations-free", "openai"))
    return chain


class AllFailed(RuntimeError):
    pass


def _short(e: Exception) -> str:
    text = str(e)
    if "429" in text or "RESOURCE_EXHAUSTED" in text:
        return "free limit reached"
    if "404" in text or "NOT_FOUND" in text or "not found" in text.lower():
        return "model not available"
    if "API key not valid" in text or "401" in text:
        return "key not valid"
    return text.splitlines()[0][:120] if text else e.__class__.__name__


def _gemini(model: str, system: str, user, schema: type[BaseModel] | None) -> str:
    from google import genai
    from google.genai import types

    cfg = {"system_instruction": system} if system else {}
    if schema is not None:
        cfg.update(response_mime_type="application/json", response_schema=schema)
    response = genai.Client().models.generate_content(
        model=model, contents=user, config=types.GenerateContentConfig(**cfg))
    if schema is not None and isinstance(getattr(response, "parsed", None), schema):
        return response.parsed.model_dump_json()
    return response.text or ""


def _openai_style(url: str, key: str | None, model: str, system: str, user: str, want_json: bool) -> str:
    body = {"model": model, "messages": [{"role": "system", "content": system},
                                         {"role": "user", "content": user}]}
    if want_json and url == POLLINATIONS_KEY_URL:   # the others: the prompt asks for JSON
        body["response_format"] = {"type": "json_object"}
    headers = {"Authorization": f"Bearer {key}"} if key else {}
    for attempt in range(2):
        r = requests.post(url, json=body, headers=headers, timeout=180)
        if r.status_code in (402, 429) and url == POLLINATIONS_FREE_URL and attempt == 0:
            time.sleep(min(35, int(r.headers.get("Retry-After", "30") or 30)))   # free: 30 s apart
            continue
        break
    if r.status_code != 200:
        raise RuntimeError(f"HTTP {r.status_code}: {r.text[:150]}")
    return r.json()["choices"][0]["message"]["content"] or ""


def _ask(kind: str, model: str, system: str, user: str, schema: type[BaseModel] | None) -> str:
    if kind == "gemini":
        return _gemini(model, system, user, schema)
    if schema is not None:
        system += ("\n\nReply with only one JSON object (no other text, no markdown) that matches "
                   "this JSON schema:\n" + json.dumps(schema.model_json_schema()))
    if kind == "groq":
        return _openai_style(GROQ_URL, os.getenv("GROQ_API_KEY"), model, system, user, schema is not None)
    if kind == "pollinations":
        return _openai_style(POLLINATIONS_KEY_URL, os.getenv("POLLINATIONS_KEY"), model, system, user,
                             schema is not None)
    return _openai_style(POLLINATIONS_FREE_URL, None, model, system, user, schema is not None)


def _parse(text: str, schema: type[T]) -> T:
    text = text.strip()
    text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text)
    start, end = text.find("{"), text.rfind("}")
    if start < 0 or end < start:
        raise ValueError("no JSON in the answer")
    return schema.model_validate_json(text[start:end + 1])


def _label(kind: str, model: str) -> str:
    return {"gemini": model, "groq": f"Groq {model}", "pollinations": f"Pollinations {model}",
            "pollinations-free": "Pollinations (no key)"}[kind]


def ask_json(system: str, user: str, schema: type[T]) -> tuple[T, str]:
    """Structured answer from the first model that works. Returns (answer, model name)."""
    errors = []
    for kind, model in providers():
        try:
            return _parse(_ask(kind, model, system, user, schema), schema), _label(kind, model)
        except (ValidationError, ValueError, KeyError) as e:
            errors.append(f"{_label(kind, model)}: bad answer ({str(e).splitlines()[0][:80]})")
        except Exception as e:  # network, limit, missing model: try the next one
            errors.append(f"{_label(kind, model)}: {_short(e)}")
    raise AllFailed(_all_failed(errors))


def ask_text(system: str, user: str) -> tuple[str, str]:
    """Plain text answer from the first model that works. Returns (text, model name)."""
    errors = []
    for kind, model in providers():
        try:
            text = " ".join((_ask(kind, model, system, user, None) or "").split()).strip('"')
            if text:
                return text, _label(kind, model)
            errors.append(f"{_label(kind, model)}: empty answer")
        except Exception as e:
            errors.append(f"{_label(kind, model)}: {_short(e)}")
    raise AllFailed(_all_failed(errors))


def describe_image(data: bytes, mime_type: str, prompt: str) -> tuple[str, str]:
    """Only Gemini can look at pictures for free, so this tries the Gemini models only."""
    if not os.getenv("GEMINI_API_KEY"):
        raise AllFailed("Reference pictures need a free GEMINI_API_KEY in the .env file.")
    from google import genai
    from google.genai import types

    errors = []
    for model in gemini_models():
        try:
            r = genai.Client().models.generate_content(
                model=model, contents=[types.Part.from_bytes(data=data, mime_type=mime_type), prompt])
            text = " ".join((r.text or "").split())
            if text:
                return text, model
            errors.append(f"{model}: empty answer")
        except Exception as e:
            errors.append(f"{model}: {_short(e)}")
    raise AllFailed(_all_failed(errors))


def _all_failed(errors: list[str]) -> str:
    if not errors:
        return "No text AI is set up. Add a free GEMINI_API_KEY in the .env file."
    return "Every AI model failed. " + " | ".join(errors[-6:]) + \
        ". Wait a minute and try again, or add a free GROQ_API_KEY or POLLINATIONS_KEY in .env."
