"""Vision service: image bytes -> strict-JSON list of identified foods.

The vision LLM is *only* trusted to identify foods and estimate portions; it is
never trusted for macro math (that is grounded against USDA data downstream).

The provider call is abstracted behind :class:`VisionService` so tests can mock
either the HTTP layer (``_call_provider``) or the whole service. Supported
providers: ``gemini`` | ``openai`` | ``anthropic`` (selected via
``settings.VISION_PROVIDER``).
"""

from __future__ import annotations

import base64
import json
import logging
import re
from dataclasses import dataclass

import httpx

from app.config import settings
from app.exceptions import AppException

logger = logging.getLogger("vitalens.services.vision")

# Strict-JSON prompt: identify foods + estimate portion as number of base
# servings. No macros — those are grounded against USDA downstream.
VISION_PROMPT = (
    "You are a food recognition system. Identify every distinct food item in "
    "this meal photo. For each item, estimate the portion as a number of "
    "standard servings (a float; 1.0 = one standard serving). "
    "Respond with ONLY a JSON object of the exact form:\n"
    '{"foods": [{"name": "<food name>", "estimated_portion": <float>}]}\n'
    "Do not include macros, commentary, markdown fences, or any text outside "
    "the JSON object. If no food is visible, return {\"foods\": []}."
)

_DEFAULT_TIMEOUT = 30.0


class VisionError(AppException):
    """Raised when the vision provider call or its parsing fails."""

    def __init__(self, message: str = "Vision analysis failed") -> None:
        super().__init__(message, "VISION_ERROR", 502)


@dataclass(frozen=True)
class IdentifiedFood:
    """A food identified by the vision LLM, with an estimated portion."""

    name: str
    estimated_portion: float


class VisionService:
    """Abstraction over a configured vision LLM provider.

    Parameters allow dependency injection in tests; defaults read from settings.
    """

    def __init__(
        self,
        provider: str | None = None,
        api_key: str | None = None,
        model: str | None = None,
        timeout: float = _DEFAULT_TIMEOUT,
    ) -> None:
        self.provider = (provider or settings.VISION_PROVIDER or "gemini").lower()
        self.api_key = api_key if api_key is not None else settings.VISION_API_KEY
        self.model = model or settings.VISION_MODEL
        self.timeout = timeout

    async def identify_foods(
        self, image_bytes: bytes, mime_type: str = "image/jpeg"
    ) -> list[IdentifiedFood]:
        """Run the vision pipeline and return identified foods.

        Returns the parsed food list. Raises :class:`VisionError` on provider
        or parsing failure.
        """
        raw_text = await self._call_provider(image_bytes, mime_type)
        return self.parse_response(raw_text)

    async def _call_provider(self, image_bytes: bytes, mime_type: str) -> str:
        """Dispatch to the configured provider and return raw model text.

        This is the single seam tests typically mock.
        """
        b64 = base64.b64encode(image_bytes).decode("ascii")
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            if self.provider == "gemini":
                return await self._call_gemini(client, b64, mime_type)
            if self.provider == "openai":
                return await self._call_openai(client, b64, mime_type)
            if self.provider == "anthropic":
                return await self._call_anthropic(client, b64, mime_type)
            raise VisionError(f"Unsupported vision provider: {self.provider!r}")

    async def _call_gemini(
        self, client: httpx.AsyncClient, b64: str, mime_type: str
    ) -> str:
        url = (
            "https://generativelanguage.googleapis.com/v1beta/models/"
            f"{self.model}:generateContent"
        )
        payload = {
            "contents": [
                {
                    "parts": [
                        {"text": VISION_PROMPT},
                        {"inline_data": {"mime_type": mime_type, "data": b64}},
                    ]
                }
            ],
            "generationConfig": {"response_mime_type": "application/json"},
        }
        resp = await client.post(
            url, params={"key": self.api_key}, json=payload
        )
        data = self._json_or_raise(resp)
        try:
            return data["candidates"][0]["content"]["parts"][0]["text"]
        except (KeyError, IndexError, TypeError) as exc:
            raise VisionError("Unexpected Gemini response shape") from exc

    async def _call_openai(
        self, client: httpx.AsyncClient, b64: str, mime_type: str
    ) -> str:
        url = "https://api.openai.com/v1/chat/completions"
        payload = {
            "model": self.model,
            "response_format": {"type": "json_object"},
            "messages": [
                {
                    "role": "user",
                    "content": [
                        {"type": "text", "text": VISION_PROMPT},
                        {
                            "type": "image_url",
                            "image_url": {
                                "url": f"data:{mime_type};base64,{b64}"
                            },
                        },
                    ],
                }
            ],
        }
        resp = await client.post(
            url,
            headers={"Authorization": f"Bearer {self.api_key}"},
            json=payload,
        )
        data = self._json_or_raise(resp)
        try:
            return data["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError) as exc:
            raise VisionError("Unexpected OpenAI response shape") from exc

    async def _call_anthropic(
        self, client: httpx.AsyncClient, b64: str, mime_type: str
    ) -> str:
        url = "https://api.anthropic.com/v1/messages"
        payload = {
            "model": self.model,
            "max_tokens": 1024,
            "messages": [
                {
                    "role": "user",
                    "content": [
                        {"type": "text", "text": VISION_PROMPT},
                        {
                            "type": "image",
                            "source": {
                                "type": "base64",
                                "media_type": mime_type,
                                "data": b64,
                            },
                        },
                    ],
                }
            ],
        }
        resp = await client.post(
            url,
            headers={
                "x-api-key": self.api_key,
                "anthropic-version": "2023-06-01",
                "content-type": "application/json",
            },
            json=payload,
        )
        data = self._json_or_raise(resp)
        try:
            return data["content"][0]["text"]
        except (KeyError, IndexError, TypeError) as exc:
            raise VisionError("Unexpected Anthropic response shape") from exc

    @staticmethod
    def _json_or_raise(resp: httpx.Response) -> dict:
        """Return parsed JSON, raising :class:`VisionError` on HTTP error."""
        if resp.status_code >= 400:
            logger.error(
                "Vision provider returned %s: %s",
                resp.status_code,
                resp.text[:500],
            )
            raise VisionError(f"Vision provider error ({resp.status_code})")
        try:
            return resp.json()
        except ValueError as exc:
            raise VisionError("Vision provider returned non-JSON body") from exc

    @staticmethod
    def parse_response(raw_text: str) -> list[IdentifiedFood]:
        """Parse strict-JSON model output into a list of foods.

        Tolerant of accidental markdown fences around the JSON, but otherwise
        expects the documented ``{"foods": [...]}`` contract.
        """
        cleaned = _strip_code_fences(raw_text).strip()
        try:
            parsed = json.loads(cleaned)
        except (ValueError, TypeError) as exc:
            logger.error("Failed to parse vision JSON: %s", raw_text[:500])
            raise VisionError("Vision output was not valid JSON") from exc

        foods_raw = parsed.get("foods") if isinstance(parsed, dict) else None
        if not isinstance(foods_raw, list):
            raise VisionError("Vision output missing 'foods' array")

        foods: list[IdentifiedFood] = []
        for entry in foods_raw:
            if not isinstance(entry, dict):
                continue
            name = entry.get("name")
            if not isinstance(name, str) or not name.strip():
                continue
            try:
                portion = float(entry.get("estimated_portion", 1.0))
            except (TypeError, ValueError):
                portion = 1.0
            if portion <= 0:
                portion = 1.0
            foods.append(
                IdentifiedFood(name=name.strip(), estimated_portion=portion)
            )
        return foods


_FENCE_RE = re.compile(r"^```(?:json)?\s*|\s*```$", re.IGNORECASE)


def _strip_code_fences(text: str) -> str:
    """Remove leading/trailing markdown code fences if present."""
    stripped = text.strip()
    stripped = _FENCE_RE.sub("", stripped)
    return stripped
