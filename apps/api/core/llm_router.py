import base64
import json
import time
from dataclasses import dataclass
from typing import Any

import httpx
import structlog

from core.config import get_settings

logger = structlog.get_logger()


@dataclass
class LLMResult:
    text: str
    model: str
    provider: str
    tokens_in: int = 0
    tokens_out: int = 0


class LLMRouter:
    """Dual + fallback LLM router: Groq <-> Gemini -> Ollama, with rate-limit tracking."""

    def __init__(self) -> None:
        self._rate_limited_until: dict[str, float] = {}

    def _is_limited(self, provider: str) -> bool:
        return time.time() < self._rate_limited_until.get(provider, 0)

    def mark_limited(self, provider: str, cooldown_sec: int = 60) -> None:
        self._rate_limited_until[provider] = time.time() + cooldown_sec

    async def generate(
        self,
        prompt: str,
        *,
        system: str = "",
        task: str = "fast",  # "fast" (Groq first) | "deep" (Gemini first)
        json_mode: bool = False,
        image_bytes: bytes | None = None,
    ) -> LLMResult:
        settings = get_settings()

        if image_bytes is not None:
            order = ["gemini"]
        elif task == "deep":
            order = ["gemini", "groq", "ollama"]
        else:
            order = ["groq", "gemini", "ollama"]

        errors: list[str] = []
        for provider in order:
            if self._is_limited(provider):
                errors.append(f"{provider}: rate-limited")
                continue
            try:
                if provider == "groq" and settings.GROQ_API_KEY:
                    return await self._call_groq(prompt, system=system, json_mode=json_mode)
                if provider == "gemini" and settings.GEMINI_API_KEY:
                    return await self._call_gemini(
                        prompt, system=system, json_mode=json_mode, image_bytes=image_bytes
                    )
                if provider == "ollama":
                    return await self._call_ollama(prompt, system=system, json_mode=json_mode)
            except httpx.HTTPStatusError as exc:
                if exc.response.status_code == 429:
                    self.mark_limited(provider, 60)
                errors.append(f"{provider}: HTTP {exc.response.status_code}")
                logger.warning("llm_provider_failed", provider=provider, status=exc.response.status_code)
            except Exception as exc:
                errors.append(f"{provider}: {exc}")
                logger.warning("llm_provider_error", provider=provider, error=str(exc))

        # Deterministic offline fallback so local dev/tests never crash without keys
        logger.info("llm_using_heuristic_fallback", errors=errors)
        return LLMResult(
            text=self._heuristic_fallback(prompt, json_mode=json_mode),
            model="heuristic-fallback",
            provider="local",
        )

    async def _call_groq(self, prompt: str, *, system: str, json_mode: bool) -> LLMResult:
        settings = get_settings()
        messages = []
        if system:
            messages.append({"role": "system", "content": system})
        messages.append({"role": "user", "content": prompt})

        payload: dict[str, Any] = {
            "model": "openai/gpt-oss-120b",
            "messages": messages,
            "temperature": 0.2,
        }
        if json_mode:
            payload["response_format"] = {"type": "json_object"}

        async with httpx.AsyncClient(timeout=30.0) as client:
            resp = await client.post(
                "https://api.groq.com/openai/v1/chat/completions",
                headers={"Authorization": f"Bearer {settings.GROQ_API_KEY}"},
                json=payload,
            )
            resp.raise_for_status()
            data = resp.json()

        usage = data.get("usage", {})
        return LLMResult(
            text=data["choices"][0]["message"]["content"],
            model=data.get("model", "llama-3.3-70b-versatile"),
            provider="groq",
            tokens_in=usage.get("prompt_tokens", 0),
            tokens_out=usage.get("completion_tokens", 0),
        )

    async def _call_gemini(
        self,
        prompt: str,
        *,
        system: str,
        json_mode: bool,
        image_bytes: bytes | None = None,
    ) -> LLMResult:
        settings = get_settings()
        model = "gemini-2.5-flash"
        parts: list[dict[str, Any]] = []
        if system:
            parts.append({"text": f"System instructions:\n{system}\n\n"})
        parts.append({"text": prompt})
        if image_bytes is not None:
            parts.append(
                {
                    "inline_data": {
                        "mime_type": "image/png",
                        "data": base64.b64encode(image_bytes).decode("ascii"),
                    }
                }
            )

        body: dict[str, Any] = {"contents": [{"parts": parts}]}
        if json_mode:
            body["generationConfig"] = {"responseMimeType": "application/json"}

        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={settings.GEMINI_API_KEY}"
        async with httpx.AsyncClient(timeout=45.0) as client:
            resp = await client.post(url, json=body)
            resp.raise_for_status()
            data = resp.json()

        text = data["candidates"][0]["content"]["parts"][0]["text"]
        usage = data.get("usageMetadata", {})
        return LLMResult(
            text=text,
            model=model,
            provider="gemini",
            tokens_in=usage.get("promptTokenCount", 0),
            tokens_out=usage.get("candidatesTokenCount", 0),
        )

    async def _call_ollama(self, prompt: str, *, system: str, json_mode: bool) -> LLMResult:
        settings = get_settings()
        payload: dict[str, Any] = {
            "model": "llama3.2",
            "prompt": f"{system}\n\n{prompt}" if system else prompt,
            "stream": False,
        }
        if json_mode:
            payload["format"] = "json"

        async with httpx.AsyncClient(timeout=30.0) as client:
            resp = await client.post(f"{settings.OLLAMA_BASE_URL}/api/generate", json=payload)
            resp.raise_for_status()
            data = resp.json()

        return LLMResult(
            text=data.get("response", ""),
            model=data.get("model", "ollama"),
            provider="ollama",
        )

    def _heuristic_fallback(self, prompt: str, *, json_mode: bool) -> str:
        low = prompt.lower()
        if json_mode:
            intents = []
            if any(k in low for k in ("gmail", "email", "inbox", "interview", "triage", "offer")):
                intents.append("gmail_triage")
            if any(k in low for k in ("verify", "check", "open", "hackathon", "price", "website", "form", "search")):
                intents.append("web_verify")
            if any(k in low for k in ("route", "near", "eta", "distance", "pharmacy", "office", "directions")):
                intents.append("route_plan")
            if any(k in low for k in ("github", "repo", "skill", "job", "match", "release", "library")):
                intents.append("github_intel")
            if any(k in low for k in ("watch", "monitor", "alert")):
                intents.append("monitor")
            if not intents:
                intents = ["web_verify"]
            return json.dumps({"intents": intents, "summary": prompt[:120]})
        return f"Processed request via local fallback: {prompt[:160]}"


llm_router = LLMRouter()
