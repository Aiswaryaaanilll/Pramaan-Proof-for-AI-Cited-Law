"""Calls Gemini and saves every reply in cache/, so the same question never uses quota twice."""
import hashlib
import json
import os
import time

import httpx

from .config import CONFIG, ROOT

CACHE = ROOT / "cache"
URL = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
RETRY_WAITS = (5, 15, 30)  # seconds, for "too many requests" and server errors


class LLMError(RuntimeError):
    """The model could not be reached or gave no answer. Never saved, never a verdict."""


def complete(prompt: str, schema: dict) -> str:
    """Return the model's JSON reply as text, from cache/ if this exact call was made before."""
    model = CONFIG["model"]
    call = json.dumps([model, prompt, schema], sort_keys=True)
    path = CACHE / f"{hashlib.sha256(call.encode()).hexdigest()}.json"
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8"))["reply"]

    reply = _call_gemini(model, prompt, schema)
    record = {"model": model, "prompt": prompt, "reply": reply}
    partial = path.with_suffix(".tmp")
    partial.write_text(json.dumps(record, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    partial.replace(path)  # so an interrupted run never leaves half a file
    return reply


def _call_gemini(model: str, prompt: str, schema: dict) -> str:
    key = os.environ.get("GEMINI_API_KEY")
    if not key:
        raise LLMError("GEMINI_API_KEY is missing from .env")
    body = {
        "contents": [{"role": "user", "parts": [{"text": prompt}]}],
        "generationConfig": {"responseMimeType": "application/json", "responseSchema": schema},
    }
    for wait in (*RETRY_WAITS, None):
        try:
            response = httpx.post(
                URL.format(model=model), headers={"x-goog-api-key": key}, json=body, timeout=60
            )
        except httpx.TransportError as error:
            problem = f"Could not reach Gemini: {error}"
        else:
            if response.status_code == 200:
                return _reply_text(response.json())
            problem = f"Gemini error {response.status_code}: {response.text[:300]}"
            busy = response.status_code == 429 or response.status_code >= 500
            if not busy or "PerDay" in response.text:  # waiting won't bring back a daily quota
                break
        if wait is not None:
            time.sleep(wait)
    raise LLMError(problem)


def _reply_text(data: dict) -> str:
    candidate = (data.get("candidates") or [{}])[0]
    parts = candidate.get("content", {}).get("parts", [])
    text = "".join(p.get("text", "") for p in parts if not p.get("thought"))
    if candidate.get("finishReason") != "STOP" or not text:
        why = candidate.get("finishReason") or data.get("promptFeedback")
        raise LLMError(f"Gemini gave no complete answer: {why}")
    return text
