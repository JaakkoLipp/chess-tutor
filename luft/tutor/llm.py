"""The one place that talks to a language model. Any OpenAI-compatible endpoint works; OpenRouter is the default.

The app must stay usable without it, so every failure ends in `None` and the caller falls back to words composed by code.
"""

from __future__ import annotations

import json
import logging
import time
from dataclasses import dataclass, field

import httpx

log = logging.getLogger("luft.llm")
DEFAULT_API = "https://openrouter.ai/api/v1"
DEFAULT_MODEL = "deepseek/deepseek-v4.1-flash-1214"


@dataclass
class LLM:
    api: str = DEFAULT_API
    key: str = ""
    model: str = DEFAULT_MODEL
    timeout: float = 14.0
    calls: int = 0
    seconds: float = 0.0
    cost: float = 0.0
    trouble: str = ""  # the last problem, in words for the settings page
    _http: httpx.AsyncClient | None = field(default=None, repr=False)

    @property
    def ready(self) -> bool:
        return bool(self.key and self.model)

    async def close(self) -> None:
        if self._http:
            await self._http.aclose()
            self._http = None

    async def json(self, system: str, user: str, schema: dict, temperature: float = 0.0, max_tokens: int = 500) -> dict | None:
        """One question, one JSON object in the shape of `schema`, or None. Tries twice."""
        body = {
            "model": self.model,
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
            "temperature": temperature,
            "max_tokens": max_tokens,
            "reasoning": {"enabled": False},  # a tutor who thinks for ten seconds is no conversation
            "response_format": {"type": "json_schema", "json_schema": {"name": "answer", "strict": True, "schema": schema}},
        }
        for _ in range(2):
            text = await self._ask(body)
            if text is None:
                continue
            start, end = text.find("{"), text.rfind("}")
            try:
                out = json.loads(text[start : end + 1])
            except ValueError:
                self.trouble = "The language model sent something that is not JSON."
                continue
            if isinstance(out, dict) and all(k in out for k in schema.get("required", ())):
                return out
            self.trouble = "The language model left out part of the answer."
        return None

    async def _ask(self, body: dict) -> str | None:
        if not self.ready:
            self.trouble = "No language model is set up yet."
            return None
        self._http = self._http or httpx.AsyncClient(timeout=self.timeout)
        began = time.monotonic()
        try:
            r = await self._http.post(f"{self.api.rstrip('/')}/chat/completions", json=body, headers={"Authorization": f"Bearer {self.key}", "X-Title": "Luft"})
            data = r.json()
            if r.status_code != 200 or "choices" not in data:
                # never log the request: it carries the key and the student's words
                self.trouble = f"The language model answered with an error ({r.status_code}): {str(data.get('error', {}).get('message', ''))[:160]}"
                log.warning(self.trouble)
                return None
        except (httpx.HTTPError, ValueError) as e:
            self.trouble = f"The language model could not be reached ({type(e).__name__})."
            log.warning(self.trouble)
            return None
        self.calls += 1
        self.seconds += time.monotonic() - began
        self.cost += float((data.get("usage") or {}).get("cost") or 0)
        self.trouble = ""
        return data["choices"][0]["message"].get("content") or ""
