"""Free AI text models only: Gemini free tier first, then OpenRouter ":free" models. Never a paid model.

    ask("prompt") -> text of the first model that answers
"""
from __future__ import annotations

import logging
import os
import time

import requests

log = logging.getLogger("viral_reels.llm")

GEMINI_MODELS = [m.strip() for m in os.getenv(
    "GEMINI_MODELS", "gemini-3.8-flash,gemini-3.5-flash,gemini-flash-latest,gemini-3-flash-preview").split(",") if m.strip()]
OPENROUTER_MODELS = [m.strip() for m in os.getenv(
    "OPENROUTER_MODELS", "nvidia/nemotron-3-ultra-550b-a55b:free,google/gemma-4-31b-it:free,nvidia/nemotron-3.5-super-vl:free",
).split(",") if m.strip()]
TIMEOUT = 300  # the strong reasoning models think for minutes


class Unavailable(RuntimeError):
    """Every free model is out of quota or down: try again next run."""


_EXHAUSTED: set[str] = set()  # out of free quota in this process: skipped until the next run
_TIMEOUTS: dict[str, int] = {}


def _post(url: str, model: str, **kw) -> requests.Response:
    """429: wait out a per-minute limit (up to 3 times); a daily quota skips the model for this run.
    Brief retries on 5xx; a model that times out twice is skipped."""
    if model in _EXHAUSTED:
        raise requests.HTTPError(f"{model}: free quota exhausted earlier this run")
    for attempt in range(4):
        try:
            r = requests.post(url, timeout=TIMEOUT, **kw)
        except requests.Timeout:
            _TIMEOUTS[model] = _TIMEOUTS.get(model, 0) + 1
            if _TIMEOUTS[model] >= 2:
                _EXHAUSTED.add(model)
            raise
        if r.status_code == 429:
            # A per-minute limit clears in a minute; only a daily quota is gone for the run.
            daily = "perday" in r.text.lower().replace("-", "")  # Gemini "...PerDay...", OpenRouter "free-models-per-day"
            if not daily and attempt < 3:
                log.warning("%s rate-limited, waiting a minute", model)
                time.sleep(35 + 15 * attempt)
                continue
            _EXHAUSTED.add(model)
        elif r.status_code >= 500 and attempt < 2:
            time.sleep(15 * (attempt + 1))
            continue
        r.raise_for_status()
        return r
    raise RuntimeError("unreachable")


def _gemini(prompt: str, model: str, key: str, temperature: float, json_out: bool) -> str:
    cfg = {"temperature": temperature, "maxOutputTokens": 16384}
    if json_out:
        cfg["response_mime_type"] = "application/json"
    r = _post(f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent", model,
              headers={"x-goog-api-key": key}, json={"contents": [{"role": "user", "parts": [{"text": prompt}]}],
                                                     "generationConfig": cfg})
    return "".join(p.get("text", "") for p in r.json()["candidates"][0]["content"]["parts"])


def _openrouter(prompt: str, model: str, key: str, temperature: float) -> str:
    if not model.endswith(":free"):
        raise ValueError(f"refusing non-free OpenRouter model {model}")
    r = _post("https://openrouter.ai/api/v1/chat/completions", model, headers={"Authorization": f"Bearer {key}"},
              json={"model": model, "messages": [{"role": "user", "content": prompt}], "temperature": temperature,
                    "max_tokens": 16000})
    data = r.json()
    if "choices" not in data:
        raise requests.HTTPError(f"OpenRouter error: {str(data.get('error', data))[:300]}")
    return data["choices"][0]["message"].get("content") or ""


def ask(prompt: str, temperature: float = 0.9, json_out: bool = True, prefer: tuple[str, ...] = (),
        family: str = "gemini") -> str:
    """Text from the first free model that answers (logged, so the Actions log shows who wrote what).
    `prefer`: stronger (slower) Gemini models to try first, e.g. for the creative steps.
    `family`: which family goes first ("gemini" or "openrouter"); the other is the fallback. Writers and judges
    from different families keep a model from grading its own jokes."""
    gem, opr = [], []
    if key := os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY"):
        models = list(dict.fromkeys([*prefer, *GEMINI_MODELS]))
        gem = [(m, lambda m=m: _gemini(prompt, m, key, temperature, json_out)) for m in models]
    if key2 := os.getenv("OPENROUTER_API_KEY"):
        opr = [(m, lambda m=m: _openrouter(prompt, m, key2, temperature)) for m in OPENROUTER_MODELS]
    calls = opr + gem if family == "openrouter" else gem + opr
    for name, call in calls:
        try:
            out = call()
            log.info("answered by %s", name)
            return out
        except Exception as e:  # noqa: BLE001 — try the next free model
            log.warning("%s failed (%s), trying next", name, str(e)[:160])
    raise Unavailable("no free model available")
