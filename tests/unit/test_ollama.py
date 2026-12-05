import httpx
import pytest

from relaygate.domain.memory import MemoryCard, MemoryStatus
from relaygate.domain.models import InterfaceKind, Obligation, SourceSpan
from relaygate.infrastructure.ollama import LocalModelError, OllamaStructuredExtractor


def test_health_check_success(monkeypatch):
    def mock_get(url, timeout):
        req = httpx.Request("GET", url)
        return httpx.Response(200, json={"models": [{"name": "qwen3:4b-instruct"}]}, request=req)

    monkeypatch.setattr(httpx, "get", mock_get)
    extractor = OllamaStructuredExtractor()
    health = extractor.health()
    assert health.reachable is True
    assert "qwen3:4b-instruct" in health.models


def test_health_check_failure(monkeypatch):
    def mock_get(url, timeout):
        raise httpx.ConnectError("Connection refused")

    monkeypatch.setattr(httpx, "get", mock_get)
    extractor = OllamaStructuredExtractor()
    health = extractor.health()
    assert health.reachable is False
    assert "Connection refused" in (health.reason or "")


def test_default_timeout_can_cover_slow_local_inference(monkeypatch):
    monkeypatch.delenv("RELAYGATE_OLLAMA_TIMEOUT_SECONDS", raising=False)
    assert OllamaStructuredExtractor().timeout_seconds == 240


def test_extract_mocked_success(monkeypatch):
    captured = {}
    json_response = {
        "message": {
            "content": """{
                "claims": [
                    {
                        "obligation_key": "grounding",
                        "claim_type": "owner",
                        "value": "Electrical contractor",
                        "source_span_id": "s1",
                        "quote": "Electrical contractor shall install grounding",
                        "confidence": 0.95
                    }
                ]
            }"""
        }
    }

    def mock_post(url, json, timeout):
        captured["payload"] = json
        req = httpx.Request("POST", url)
        return httpx.Response(200, json=json_response, request=req)

    monkeypatch.setattr(httpx, "post", mock_post)
    extractor = OllamaStructuredExtractor()
    obligation = Obligation(
        key="grounding",
        interface_kind=InterfaceKind.ELECTRICAL,
        title="Grounding",
        required_outcome="Continuity",
        keywords=["grounding"],
    )
    span = SourceSpan(
        id="s1",
        document_id="d1",
        document_name="f.txt",
        locator="line 1",
        text="Electrical contractor shall install grounding",
    )
    memory_card = MemoryCard(
        project_id="Demo",
        title="Grounding responsibility precedent",
        content="Prior review requires named grounding ownership.",
        source_attribution="approved demo context",
        status=MemoryStatus.APPROVED,
    )
    claims = extractor.extract([span], [obligation], memory_context=[memory_card])
    assert len(claims) == 1
    assert claims[0].value == "Electrical contractor"
    assert claims[0].extractor == f"ollama/{extractor.model}"
    prompt = captured["payload"]["messages"][1]["content"]
    assert memory_card.content in prompt
    assert "Never create a claim from memory" in prompt


def test_extract_invalid_json_raises_local_model_error(monkeypatch):
    def mock_post(url, json, timeout):
        req = httpx.Request("POST", url)
        return httpx.Response(200, json={"message": {"content": "Not JSON"}}, request=req)

    monkeypatch.setattr(httpx, "post", mock_post)
    extractor = OllamaStructuredExtractor()
    obligation = Obligation(
        key="grounding",
        interface_kind=InterfaceKind.ELECTRICAL,
        title="Grounding",
        required_outcome="Continuity",
        keywords=["grounding"],
    )
    span = SourceSpan(
        id="s1",
        document_id="d1",
        document_name="f.txt",
        locator="line 1",
        text="Sample",
    )
    with pytest.raises(LocalModelError):
        extractor.extract([span], [obligation])
