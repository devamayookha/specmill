import io
import json
import urllib.request

import pytest

from specmill.providers import (
    OpenAICompatibleProvider,
    ProviderError,
)


def test_environment_configuration():
    provider = OpenAICompatibleProvider.from_environment({
        "SPECMILL_API_BASE_URL": "https://example.com/v1",
        "SPECMILL_MODEL": "test-model",
        "SPECMILL_API_KEY": "test-secret",
    })

    assert provider.endpoint == "https://example.com/v1/chat/completions"
    assert provider.model_name == "test-model"


def test_missing_environment_configuration():
    with pytest.raises(ProviderError, match="BASE_URL"):
        OpenAICompatibleProvider.from_environment({})


def test_standard_chat_completion_response(monkeypatch):
    provider = OpenAICompatibleProvider(
        base_url="https://example.com/v1",
        model="test-model",
        api_key="test-secret",
        max_retries=0,
    )

    def fake_urlopen(request, timeout):
        assert request.full_url.endswith("/chat/completions")
        assert request.get_header("Authorization") == "Bearer test-secret"
        assert timeout == 120

        return io.BytesIO(json.dumps({
            "choices": [{
                "message": {"content": "generated response"}
            }]
        }).encode("utf-8"))

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)

    assert provider.generate("test prompt") == "generated response"


def test_list_content_response():
    result = OpenAICompatibleProvider._extract_content({
        "choices": [{
            "message": {
                "content": [
                    {"type": "text", "text": '{"candidates":'},
                    {"type": "text", "text": ' []}'},
                ]
            }
        }]
    })

    assert result == '{"candidates": []}'


def test_empty_prompt_rejected():
    provider = OpenAICompatibleProvider(
        base_url="https://example.com/v1",
        model="test-model",
    )

    with pytest.raises(ProviderError, match="Prompt"):
        provider.generate("")


def test_invalid_provider_response_rejected():
    with pytest.raises(ProviderError, match="no choices"):
        OpenAICompatibleProvider._extract_content({"choices": []})


def test_claude_code_cli_provider_uses_headless_mode_and_stdin():
    import subprocess

    from specmill.providers import ClaudeCodeCLIProvider

    observed = {}

    def fake_runner(command, **kwargs):
        observed["command"] = command
        observed["kwargs"] = kwargs
        return subprocess.CompletedProcess(command, 0, stdout=json.dumps({
            "type": "result", "subtype": "success", "is_error": False,
            "result": '{"ok": true}', "duration_ms": 42, "num_turns": 1,
            "total_cost_usd": 0.0
        }), stderr="")

    provider = ClaudeCodeCLIProvider(
        model="sonnet",
        max_output_tokens=2048,
        runner=fake_runner,
    )
    assert provider.generate('produce {"ok": true}') == '{"ok": true}'
    command = observed["command"]
    kwargs = observed["kwargs"]
    assert command[:3] == ["claude", "-p", "--output-format"]
    assert command[command.index("--output-format") + 1] == "json"
    assert "--no-session-persistence" in command
    assert "--model" in command and command[command.index("--model") + 1] == "sonnet"
    assert "--tools" in command and command[command.index("--tools") + 1] == ""
    assert "--max-turns" in command and command[command.index("--max-turns") + 1] == "1"
    assert kwargs["input"] == 'produce {"ok": true}'
    assert kwargs["env"]["CLAUDE_CODE_MAX_OUTPUT_TOKENS"] == "2048"
    assert kwargs["timeout"] == 600
    assert provider.last_run["num_turns"] == 1


def test_claude_code_provider_reports_missing_binary():
    from specmill.providers import ClaudeCodeCLIProvider

    def missing_runner(*args, **kwargs):
        raise FileNotFoundError("claude")

    provider = ClaudeCodeCLIProvider(runner=missing_runner)
    with pytest.raises(ProviderError, match="executable was not found"):
        provider.generate("prompt")


def test_provider_selector_supports_claude_code():
    from specmill.providers import ClaudeCodeCLIProvider, provider_from_environment

    provider = provider_from_environment({
        "SPECMILL_PROVIDER": "claude-code",
        "SPECMILL_MODEL": "sonnet",
    })
    assert isinstance(provider, ClaudeCodeCLIProvider)
    assert provider.model == "sonnet"


def test_provider_selector_rejects_unknown_backend():
    from specmill.providers import provider_from_environment

    with pytest.raises(ProviderError, match="Unsupported SPECMILL_PROVIDER"):
        provider_from_environment({"SPECMILL_PROVIDER": "unknown"})



def test_claude_code_provider_rejects_error_envelope():
    import subprocess

    from specmill.providers import ClaudeCodeCLIProvider

    def fake_runner(command, **kwargs):
        return subprocess.CompletedProcess(
            command, 0,
            stdout=json.dumps({
                "type": "result", "subtype": "error", "is_error": True,
                "result": "authentication required"
            }),
            stderr=""
        )

    provider = ClaudeCodeCLIProvider(runner=fake_runner)
    with pytest.raises(ProviderError, match="authentication required"):
        provider.generate("prompt")


def test_claude_code_provider_rejects_invalid_envelope():
    import subprocess

    from specmill.providers import ClaudeCodeCLIProvider

    def fake_runner(command, **kwargs):
        return subprocess.CompletedProcess(command, 0, stdout="not json", stderr="")

    provider = ClaudeCodeCLIProvider(runner=fake_runner)
    with pytest.raises(ProviderError, match="invalid JSON envelope"):
        provider.generate("prompt")
