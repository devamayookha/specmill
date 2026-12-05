"""Configurable OpenAI-compatible chat-completions provider."""

from __future__ import annotations

import json
import os
import subprocess
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Mapping


class ProviderError(RuntimeError):
    """Raised when an AI provider cannot produce a valid response."""


class ClaudeCodeCLIProvider:
    """Use an authenticated Claude Code CLI in non-interactive, tool-disabled mode."""

    provider_name = "claude-code"

    def __init__(
        self,
        binary: str = "claude",
        model: str = "",
        timeout_seconds: float = 600,
        max_output_tokens: int = 16000,
        runner=None,
    ):
        if not binary.strip():
            raise ProviderError("A Claude Code executable is required.")
        if timeout_seconds <= 0:
            raise ProviderError("timeout_seconds must be positive.")
        if max_output_tokens < 256:
            raise ProviderError("max_output_tokens must be at least 256.")
        self.binary = binary
        self.model = model.strip()
        self.timeout_seconds = timeout_seconds
        self.max_output_tokens = max_output_tokens
        self.runner = runner or subprocess.run
        self.last_run: dict[str, object] = {}

    @classmethod
    def from_environment(cls, environ: Mapping[str, str] | None = None):
        values = os.environ if environ is None else environ
        try:
            timeout = float(values.get("SPECMILL_CLAUDE_TIMEOUT", "600"))
            max_tokens = int(values.get("SPECMILL_CLAUDE_MAX_OUTPUT_TOKENS", "16000"))
        except ValueError as exc:
            raise ProviderError("Invalid Claude Code timeout or output-token configuration.") from exc
        return cls(
            binary=values.get("SPECMILL_CLAUDE_BINARY", "claude"),
            model=values.get("SPECMILL_MODEL", ""),
            timeout_seconds=timeout,
            max_output_tokens=max_tokens,
        )

    def generate(self, prompt: str) -> str:
        """Send the full prompt through stdin to avoid Windows command-line length limits."""
        if not isinstance(prompt, str) or not prompt.strip():
            raise ProviderError("Prompt must be a non-empty string.")

        command = [
            self.binary,
            "-p",
            "--output-format", "json",
            "--tools", "",
            "--max-turns", "1",
            "--no-session-persistence",
        ]
        if self.model:
            command.extend(["--model", self.model])

        environment = os.environ.copy()
        environment["CLAUDE_CODE_MAX_OUTPUT_TOKENS"] = str(self.max_output_tokens)

        try:
            with tempfile.TemporaryDirectory(prefix="specmill-claude-") as workdir:
                result = self.runner(
                    command,
                    input=prompt,
                    capture_output=True,
                    text=True,
                    timeout=self.timeout_seconds,
                    cwd=workdir,
                    env=environment,
                    check=False,
                )
        except subprocess.TimeoutExpired as exc:
            raise ProviderError(
                f"Claude Code timed out after {self.timeout_seconds:g} seconds."
            ) from exc
        except FileNotFoundError as exc:
            raise ProviderError(
                f"Claude Code executable was not found: {self.binary}"
            ) from exc
        except OSError as exc:
            raise ProviderError(
                f"Claude Code could not be started: {type(exc).__name__}."
            ) from exc

        if result.returncode != 0:
            detail = (result.stderr or result.stdout or "").strip()[-500:]
            raise ProviderError(
                f"Claude Code exited with status {result.returncode}: {detail}"
            )

        raw = (result.stdout or "").strip()
        if not raw:
            raise ProviderError("Claude Code returned an empty response.")

        try:
            envelope = json.loads(raw)
        except json.JSONDecodeError as exc:
            raise ProviderError("Claude Code returned an invalid JSON envelope.") from exc

        if not isinstance(envelope, dict):
            raise ProviderError("Claude Code returned an invalid response envelope.")

        response = envelope.get("result")
        if envelope.get("is_error") is True:
            detail = str(response or envelope.get("error") or "unspecified CLI error")[-500:]
            raise ProviderError(f"Claude Code reported an error: {detail}")

        if not isinstance(response, str) or not response.strip():
            raise ProviderError("Claude Code response envelope contains no result text.")

        self.last_run = {
            "duration_ms": envelope.get("duration_ms"),
            "num_turns": envelope.get("num_turns"),
            "total_cost_usd": envelope.get("total_cost_usd"),
            "is_error": False,
        }
        return response.strip()


def provider_from_environment(environ: Mapping[str, str] | None = None):
    """Select the configured provider without requiring API settings for Claude Code."""
    values = os.environ if environ is None else environ
    selected = values.get("SPECMILL_PROVIDER", "openai-compatible").strip().casefold()

    if selected in {"claude-code", "claude"}:
        return ClaudeCodeCLIProvider.from_environment(values)
    if selected in {"openai-compatible", "openai"}:
        return OpenAICompatibleProvider.from_environment(values)

    raise ProviderError(
        "Unsupported SPECMILL_PROVIDER. Use 'claude-code' or 'openai-compatible'."
    )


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