"""Configurable OpenAI-compatible chat-completions provider."""

from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Mapping


class ProviderError(RuntimeError):
    """Raised when an AI provider cannot produce a valid response."""


class OpenAICompatibleProvider:
    """Call an OpenAI-compatible Chat Completions endpoint."""

    provider_name = "openai-compatible"

    def __init__(
        self,
        base_url: str,
        model: str,
        api_key: str = "",
        timeout_seconds: float = 120,
        max_retries: int = 2,
    ):
        parsed = urllib.parse.urlsplit(base_url.strip())

        if parsed.scheme not in {"https", "http"} or not parsed.netloc:
            raise ProviderError("base_url must be a valid HTTP or HTTPS URL.")

        if parsed.query or parsed.fragment:
            raise ProviderError("base_url cannot contain a query or fragment.")

        if not model.strip():
            raise ProviderError("A model name is required.")

        if timeout_seconds <= 0:
            raise ProviderError("timeout_seconds must be positive.")

        if not 0 <= max_retries <= 3:
            raise ProviderError("max_retries must be between 0 and 3.")

        normalized_url = base_url.strip().rstrip("/")
        if not normalized_url.endswith("/chat/completions"):
            normalized_url += "/chat/completions"

        self.endpoint = normalized_url
        self.model_name = model.strip()
        self.api_key = api_key
        self.timeout_seconds = timeout_seconds
        self.max_retries = max_retries

    @classmethod
    def from_environment(
        cls,
        environ: Mapping[str, str] | None = None,
    ) -> "OpenAICompatibleProvider":
        """Load provider configuration without exposing credentials."""

        values = os.environ if environ is None else environ

        base_url = values.get("SPECMILL_API_BASE_URL", "").strip()
        model = values.get("SPECMILL_MODEL", "").strip()

        if not base_url:
            raise ProviderError(
                "SPECMILL_API_BASE_URL is not configured."
            )

        if not model:
            raise ProviderError("SPECMILL_MODEL is not configured.")

        try:
            timeout = float(values.get("SPECMILL_API_TIMEOUT", "120"))
            retries = int(values.get("SPECMILL_API_RETRIES", "2"))
        except ValueError as exc:
            raise ProviderError(
                "Invalid provider timeout or retry configuration."
            ) from exc

        provider = cls(
            base_url=base_url,
            model=model,
            api_key=values.get("SPECMILL_API_KEY", ""),
            timeout_seconds=timeout,
            max_retries=retries,
        )
        provider.provider_name = values.get(
            "SPECMILL_PROVIDER_NAME",
            "openai-compatible",
        )
        return provider

    @staticmethod
    def _extract_content(payload: object) -> str:
        if not isinstance(payload, dict):
            raise ProviderError("Provider returned an invalid JSON object.")

        choices = payload.get("choices")
        if not isinstance(choices, list) or not choices:
            raise ProviderError("Provider response contains no choices.")

        first = choices[0]
        if not isinstance(first, dict):
            raise ProviderError("Provider returned an invalid choice.")

        message = first.get("message")
        if not isinstance(message, dict):
            raise ProviderError("Provider response contains no message.")

        content = message.get("content")

        if isinstance(content, str) and content.strip():
            return content

        if isinstance(content, list):
            text_parts = [
                item["text"]
                for item in content
                if isinstance(item, dict)
                and isinstance(item.get("text"), str)
            ]
            combined = "".join(text_parts)
            if combined.strip():
                return combined

        raise ProviderError("Provider returned empty or unsupported content.")

    def generate(self, prompt: str) -> str:
        """Generate one response, with bounded retries for transient errors."""

        if not isinstance(prompt, str) or not prompt.strip():
            raise ProviderError("Prompt must be a non-empty string.")

        body = json.dumps({
            "model": self.model_name,
            "messages": [{"role": "user", "content": prompt}],
            "stream": False,
        }).encode("utf-8")

        headers = {
            "Content-Type": "application/json",
            "Accept": "application/json",
        }

        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"

        request = urllib.request.Request(
            self.endpoint,
            data=body,
            headers=headers,
            method="POST",
        )

        for attempt in range(self.max_retries + 1):
            try:
                with urllib.request.urlopen(
                    request,
                    timeout=self.timeout_seconds,
                ) as response:
                    raw = response.read().decode("utf-8")

                try:
                    payload = json.loads(raw)
                except json.JSONDecodeError as exc:
                    raise ProviderError(
                        "Provider returned invalid JSON."
                    ) from exc

                return self._extract_content(payload)

            except urllib.error.HTTPError as exc:
                retryable = exc.code == 429 or 500 <= exc.code <= 599

                if not retryable or attempt >= self.max_retries:
                    raise ProviderError(
                        f"Provider returned HTTP {exc.code}."
                    ) from None

            except (urllib.error.URLError, TimeoutError, OSError) as exc:
                if attempt >= self.max_retries:
                    raise ProviderError(
                        f"Provider connection failed: {type(exc).__name__}."
                    ) from None

            time.sleep(min(2 ** attempt, 4))

        raise ProviderError("Provider request exhausted its retries.")