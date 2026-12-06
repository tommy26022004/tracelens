import json

import httpx
import pytest
from pydantic import BaseModel

from app.core.config import settings
from app.core.llm import GroqLLM, get_llm, set_default_provider
from app.explainability.summary import extract_citations


class ExampleResult(BaseModel):
    answer: str


def test_groq_generate_text_uses_chat_completions() -> None:
    captured: dict[str, object] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["url"] = str(request.url)
        captured["authorization"] = request.headers["Authorization"]
        captured["body"] = json.loads(request.content)
        return httpx.Response(
            200,
            json={"choices": [{"message": {"content": "hello"}}]},
        )

    client = httpx.Client(
        transport=httpx.MockTransport(handler),
        base_url="https://api.groq.com/openai/v1",
        headers={"Authorization": "Bearer test-key"},
    )
    provider = GroqLLM(api_key="test-key", model="test-model", client=client)

    assert provider.generate_text("Hi") == "hello"
    assert captured["url"] == "https://api.groq.com/openai/v1/chat/completions"
    assert captured["authorization"] == "Bearer test-key"
    assert captured["body"] == {
        "model": "test-model",
        "messages": [{"role": "user", "content": "Hi"}],
        "temperature": 0.1,
    }


def test_groq_generate_structured_validates_response() -> None:
    captured: dict[str, object] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["body"] = json.loads(request.content)
        return httpx.Response(
            200,
            json={"choices": [{"message": {"content": '{"answer":"yes"}'}}]},
        )

    client = httpx.Client(
        transport=httpx.MockTransport(handler),
        base_url="https://api.groq.com/openai/v1",
    )
    provider = GroqLLM(api_key="test-key", model="test-model", client=client)

    assert provider.generate_structured("Question", ExampleResult) == ExampleResult(answer="yes")
    body = captured["body"]
    assert isinstance(body, dict)
    response_format = body["response_format"]
    assert response_format == {"type": "json_object"}
    assert body["temperature"] == 0.0
    assert '"answer"' in body["messages"][0]["content"]


def test_groq_regenerates_schema_invalid_json_once() -> None:
    prompts: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        prompt = json.loads(request.content)["messages"][0]["content"]
        prompts.append(prompt)
        content = '{"wrong":"value"}' if len(prompts) == 1 else '{"answer":"yes"}'
        return httpx.Response(200, json={"choices": [{"message": {"content": content}}]})

    client = httpx.Client(transport=httpx.MockTransport(handler), base_url="https://api.groq.com/openai/v1")
    provider = GroqLLM(api_key="test-key", client=client)

    assert provider.generate_structured("Question", ExampleResult) == ExampleResult(answer="yes")
    assert len(prompts) == 2
    assert "answer" in prompts[1]
    assert "failed schema validation" in prompts[1]


def test_groq_retries_rate_limit_using_retry_after() -> None:
    attempts = 0
    delays: list[float] = []

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal attempts
        attempts += 1
        if attempts == 1:
            return httpx.Response(429, headers={"retry-after": "0"})
        return httpx.Response(
            200,
            json={"choices": [{"message": {"content": "recovered"}}]},
        )

    client = httpx.Client(
        transport=httpx.MockTransport(handler),
        base_url="https://api.groq.com/openai/v1",
    )
    provider = GroqLLM(
        api_key="test-key",
        model="test-model",
        client=client,
        sleep_fn=delays.append,
    )

    assert provider.generate_text("Hi") == "recovered"
    assert attempts == 2
    assert delays == [0.0]


def test_groq_uses_secondary_key_after_primary_rate_limit() -> None:
    authorizations: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        authorization = request.headers["Authorization"]
        authorizations.append(authorization)
        if authorization == "Bearer primary-key":
            return httpx.Response(429, json={"error": {"message": "Rate limit exceeded"}})
        return httpx.Response(200, json={"choices": [{"message": {"content": "recovered"}}]})

    client = httpx.Client(transport=httpx.MockTransport(handler), base_url="https://api.groq.com/openai/v1")
    provider = GroqLLM(
        api_key="primary-key",
        secondary_api_key="secondary-key",
        client=client,
        sleep_fn=lambda delay: None,
    )

    assert provider.generate_text("Hi") == "recovered"
    assert authorizations == ["Bearer primary-key", "Bearer secondary-key"]


def test_groq_uses_secondary_key_after_tpm_limit() -> None:
    authorizations: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        authorization = request.headers["Authorization"]
        authorizations.append(authorization)
        if authorization == "Bearer primary-key":
            return httpx.Response(413, json={"error": {"message": "Tokens per minute (TPM) exceeded"}})
        return httpx.Response(200, json={"choices": [{"message": {"content": "recovered"}}]})

    client = httpx.Client(transport=httpx.MockTransport(handler), base_url="https://api.groq.com/openai/v1")
    provider = GroqLLM(api_key="primary-key", secondary_api_key="secondary-key", client=client)

    assert provider.generate_text("Hi") == "recovered"
    assert authorizations == ["Bearer primary-key", "Bearer secondary-key"]


def test_groq_does_not_rotate_keys_for_invalid_request() -> None:
    authorizations: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        authorizations.append(request.headers["Authorization"])
        return httpx.Response(400, json={"error": {"message": "Invalid request"}})

    client = httpx.Client(transport=httpx.MockTransport(handler), base_url="https://api.groq.com/openai/v1")
    provider = GroqLLM(api_key="primary-key", secondary_api_key="secondary-key", client=client)

    with pytest.raises(RuntimeError, match="Groq API error 400"):
        provider.generate_text("Hi")
    assert authorizations == ["Bearer primary-key"]


def test_groq_retries_transient_json_generation_failure() -> None:
    attempts = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal attempts
        attempts += 1
        if attempts == 1:
            return httpx.Response(400, json={"error": {"message": "Failed to generate JSON. Please adjust your prompt."}})
        return httpx.Response(200, json={"choices": [{"message": {"content": "recovered"}}]})

    client = httpx.Client(transport=httpx.MockTransport(handler), base_url="https://api.groq.com/openai/v1")
    provider = GroqLLM(api_key="test-key", model="test-model", client=client, sleep_fn=lambda delay: None)

    assert provider.generate_text("Hi") == "recovered"
    assert attempts == 2


def test_groq_uses_schema_validated_fallback_after_json_mode_failure() -> None:
    formats = []

    def handler(request: httpx.Request) -> httpx.Response:
        payload = json.loads(request.content)
        formats.append(payload.get("response_format"))
        if payload.get("response_format"):
            return httpx.Response(400, json={"error": {"message": "Failed to generate JSON"}})
        return httpx.Response(200, json={"choices": [{"message": {"content": '{"answer":"yes"}'}}]})

    client = httpx.Client(transport=httpx.MockTransport(handler), base_url="https://api.groq.com/openai/v1")
    provider = GroqLLM(api_key="test-key", client=client, sleep_fn=lambda delay: None)

    assert provider.generate_structured("Question", ExampleResult) == ExampleResult(answer="yes")
    assert len(formats) == 5
    assert formats[-1] is None


def test_groq_retries_json_validation_failure_then_uses_plain_mode() -> None:
    formats = []

    def handler(request: httpx.Request) -> httpx.Response:
        payload = json.loads(request.content)
        formats.append(payload.get("response_format"))
        if payload.get("response_format"):
            return httpx.Response(400, json={"error": {"message": "Failed to validate JSON"}})
        return httpx.Response(200, json={"choices": [{"message": {"content": '{"answer":"yes"}'}}]})

    client = httpx.Client(transport=httpx.MockTransport(handler), base_url="https://api.groq.com/openai/v1")
    provider = GroqLLM(api_key="test-key", client=client, sleep_fn=lambda delay: None)

    assert provider.generate_structured("Question", ExampleResult) == ExampleResult(answer="yes")
    assert len(formats) == 5
    assert formats[-1] is None


def test_groq_retries_tpm_request_limit() -> None:
    attempts = 0
    delays: list[float] = []

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal attempts
        attempts += 1
        if attempts < 4:
            return httpx.Response(
                413,
                json={"error": {"message": "Limit exceeded on tokens per minute (TPM)"}},
            )
        return httpx.Response(
            200,
            json={"choices": [{"message": {"content": "recovered"}}]},
        )

    client = httpx.Client(
        transport=httpx.MockTransport(handler),
        base_url="https://api.groq.com/openai/v1",
    )
    provider = GroqLLM(
        api_key="test-key",
        model="test-model",
        client=client,
        sleep_fn=delays.append,
    )

    assert provider.generate_text("Hi") == "recovered"
    assert attempts == 4
    assert delays == [30.0, 30.0, 30.0]


def test_get_llm_selects_groq(monkeypatch) -> None:  # type: ignore[no-untyped-def]
    set_default_provider(None)
    monkeypatch.setattr(settings, "llm_provider", "groq")

    assert isinstance(get_llm(), GroqLLM)

    set_default_provider(None)


def test_severity_labels_are_not_treated_as_citations() -> None:
    text = "WARNING: missing evidence [WARNING] [doc-1:summary:0]"

    assert extract_citations(text) == ["doc-1:summary:0"]
