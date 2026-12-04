from __future__ import annotations

import json
import re
from typing import Any

import requests
from .secrets import get_secret


class AIEngine:
    """Hybrid provider: configured OpenAI-compatible API first, then local Ollama."""

    def __init__(self, db):
        self.db = db

    def _openai(self, messages: list[dict[str, str]]) -> str | None:
        key = get_secret("cloud_api_key")
        if not key:
            return None
        base = self.db.get_setting("cloud_base_url", "https://api.openai.com/v1").rstrip("/")
        model = self.db.get_setting("cloud_model", "gpt-4o-mini")
        response = requests.post(
            base + "/chat/completions",
            headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
            json={"model": model, "messages": messages, "temperature": 0.35},
            timeout=75,
        )
        response.raise_for_status()
        return response.json()["choices"][0]["message"]["content"].strip()

    def _ollama(self, messages: list[dict[str, str]]) -> str | None:
        base = self.db.get_setting("ollama_url", "http://127.0.0.1:11434").rstrip("/")
        model = self.db.get_setting("ollama_model", "qwen2.5:7b")
        response = requests.post(
            base + "/api/chat",
            json={"model": model, "messages": messages, "stream": False},
            timeout=120,
        )
        response.raise_for_status()
        return response.json()["message"]["content"].strip()

    def complete(self, messages: list[dict[str, str]]) -> tuple[str | None, str]:
        mode = self.db.get_setting("ai_mode", "hybrid")
        errors = []
        order = ["cloud", "local"] if mode == "hybrid" else [mode]
        for provider in order:
            try:
                result = self._openai(messages) if provider == "cloud" else self._ollama(messages)
                if result:
                    return result, provider
            except Exception as exc:
                errors.append(f"{provider}: {exc}")
        return None, "; ".join(errors)

    def json_result(self, prompt: str, context: str = "") -> dict[str, Any] | None:
        system = (
            "You are a structured extraction engine. Return valid JSON only, no markdown. "
            "Use Persian text naturally. Schema depends on the user request."
        )
        answer, _ = self.complete([
            {"role": "system", "content": system + ("\nContext: " + context if context else "")},
            {"role": "user", "content": prompt},
        ])
        if not answer:
            return None
        match = re.search(r"\{.*\}", answer, re.S)
        if not match:
            return None
        try:
            return json.loads(match.group(0))
        except json.JSONDecodeError:
            return None
