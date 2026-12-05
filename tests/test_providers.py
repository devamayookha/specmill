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