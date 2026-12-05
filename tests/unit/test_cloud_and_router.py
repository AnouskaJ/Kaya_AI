"""Unit tests for CloudLLMExtractor, SmartModelRouter, TursoClient, and FirestoreClient."""
from __future__ import annotations

import json

import httpx

from relaygate.application.services import RelayGateService
from relaygate.domain.memory import MemoryCard
from relaygate.domain.models import EvidenceClaim, SourceSpan
from relaygate.domain.templates import template_for
from relaygate.infrastructure.cloud_db import FirestoreClient, TursoClient
from relaygate.infrastructure.cloud_llm import CloudLLMExtractor
from relaygate.infrastructure.llm_router import SmartModelRouter
from relaygate.infrastructure.ollama import (
    LocalModelError,
    OllamaHealth,
    OllamaStructuredExtractor,
)


def _sample_span(text: str = "Plain text requirement.") -> SourceSpan:
    return SourceSpan(
        id="spn_001",
        document_id="doc_001",
        document_name="spec.txt",
        locator="line 1",
        text=text,
    )


def test_smart_router_skips_llm_when_deterministic_markers_suffice():
    tagged = _sample_span("[grounding:requirement] Grounding shall be tested.")
    claim = EvidenceClaim(
        obligation_key="grounding",
        claim_type="requirement",
        value="Grounding shall be tested.",
        quote="Grounding shall be tested.",
        source_span_id="spn_001",
        confidence=0.95,
        extractor="deterministic",
    )
    router = SmartModelRouter()
    sel = router.select(
        llm_mode="auto",
        spans=[tagged],
        deterministic_claims=[claim],
    )
    assert sel.extractor is None
    assert sel.provider == "deterministic"


def test_smart_router_picks_smallest_local_model_for_low_complexity(monkeypatch):
    ollama = OllamaStructuredExtractor(model="qwen3:4b-instruct")
    monkeypatch.setattr(
        ollama,
        "health",
        lambda: OllamaHealth(reachable=True, models=("qwen3:14b", "llama3.2:1b", "qwen3:4b-instruct")),
    )
    router = SmartModelRouter(ollama_extractor=ollama)
    sel = router.select(llm_mode="auto", spans=[_sample_span()], deterministic_claims=[])
    assert sel.provider == "ollama"
    assert sel.model_name == "qwen3:4b-instruct"


def test_smart_router_explicit_provider_and_model_prefix():
    router = SmartModelRouter()
    sel = router.select(llm_mode="auto", model="gemini:gemini-2.5-flash")
    assert sel.provider == "gemini"
    assert sel.model_name == "gemini-2.5-flash"


def test_cloud_llm_gemini_extract_mocked(monkeypatch):
    payload = {
        "claims": [
            {
                "obligation_key": "grounding",
                "claim_type": "owner",
                "value": "Electrical Contractor",
                "quote": "Electrical Contractor shall install grounding.",
                "source_span_id": "spn_001",
                "confidence": 0.92,
            }
        ]
    }

    def fake_post(url, json=None, timeout=None, headers=None):
        req = httpx.Request("POST", url)
        return httpx.Response(
            200,
            json={"candidates": [{"content": {"parts": [{"text": json_module.dumps(payload)}]}}]},
            request=req,
        )

    import json as json_module

    monkeypatch.setattr(httpx, "post", fake_post)
    extractor = CloudLLMExtractor(provider="gemini", api_key="test-key")
    claims = extractor.extract(
        [_sample_span("Electrical Contractor shall install grounding.")],
        [o for o in template_for("mv_switchgear") if o.key == "grounding"],
    )
    assert len(claims) == 1
    assert claims[0].extractor.startswith("gemini:")


def test_cloud_extractor_retries_transient_503(monkeypatch):
    extractor = CloudLLMExtractor(provider="gemini", api_key="test-key", max_retries=2)
    attempts = 0
    delays = []

    def fake_post(url, headers=None, json=None, timeout=None):
        nonlocal attempts
        attempts += 1
        req = httpx.Request("POST", url)
        if attempts < 3:
            return httpx.Response(503, request=req)
        return httpx.Response(200, json={"ok": True}, request=req)

    monkeypatch.setattr(httpx, "post", fake_post)
    monkeypatch.setattr("relaygate.infrastructure.cloud_llm.time.sleep", delays.append)
    result = extractor._post_json("https://example.test", headers={}, payload={})

    assert result == {"ok": True}
    assert attempts == 3
    assert len(delays) == 2


def test_cloud_extractor_does_not_retry_non_transient_http_error(monkeypatch):
    extractor = CloudLLMExtractor(provider="gemini", api_key="test-key", max_retries=4)
    attempts = 0

    def fake_post(url, headers=None, json=None, timeout=None):
        nonlocal attempts
        attempts += 1
        return httpx.Response(400, request=httpx.Request("POST", url))

    monkeypatch.setattr(httpx, "post", fake_post)
    try:
        extractor._post_json("https://example.test", headers={}, payload={})
    except httpx.HTTPStatusError as error:
        assert error.response.status_code == 400
    else:
        raise AssertionError("Expected a non-transient HTTP error")
    assert attempts == 1


def test_cloud_extraction_falls_back_to_healthy_ollama(monkeypatch):
    obligation = template_for("mv_switchgear")[0]
    span = _sample_span(f"{obligation.keywords[0]} shall be checked.")
    cloud = CloudLLMExtractor(provider="gemini", api_key="test-key", max_retries=0)
    local = OllamaStructuredExtractor(model="qwen3:4b-instruct")
    progress = []

    def raise_cloud_error(*args, **kwargs):
        raise LocalModelError("Gemini returned HTTP 503")

    monkeypatch.setattr(cloud, "extract", raise_cloud_error)
    monkeypatch.setattr(
        local,
        "health",
        lambda: OllamaHealth(reachable=True, models=(local.model,)),
    )
    monkeypatch.setattr(local, "extract", lambda *args, **kwargs: [])

    service = object.__new__(RelayGateService)
    service.local_extractor = local
    claims, rejected, failed, providers = service._extract_local_claims(
        [span],
        [obligation],
        "required",
        extractor=cloud,
        progress_callback=progress.append,
    )

    assert claims == []
    assert rejected == 0
    assert failed == []
    assert providers == ["ollama"]
    assert any("switching to local Ollama" in step for step in progress)


def test_turso_client_executes_pipeline(monkeypatch):
    captured = {}

    def fake_post(url, headers=None, json=None, timeout=None):
        captured["url"] = url
        captured["body"] = json
        req = httpx.Request("POST", url)
        return httpx.Response(
            200,
            json={
                "results": [
                    {
                        "type": "ok",
                        "response": {
                            "result": {
                                "cols": [{"name": "cnt"}],
                                "rows": [[{"type": "integer", "value": "3"}]],
                            }
                        },
                    }
                ]
            },
            request=req,
        )

    monkeypatch.setattr(httpx, "post", fake_post)
    client = TursoClient(database_url="libsql://demo-org.turso.io", auth_token="tok")
    assert client.configured
    rows = client.execute("SELECT 3 AS cnt")
    assert captured["url"] == "https://demo-org.turso.io/v2/pipeline"
    assert rows == [{"cnt": 3}]


def test_firestore_client_upserts_memory_card(monkeypatch):
    called = {}

    def fake_patch(url, headers=None, params=None, json=None, timeout=None):
        called["url"] = url
        called["fields"] = json["fields"]
        req = httpx.Request("PATCH", url)
        return httpx.Response(200, json={}, request=req)

    monkeypatch.setattr(httpx, "patch", fake_patch)
    fs = FirestoreClient(project_id="demo-proj", api_key="key123")
    card = MemoryCard(project_id="P", title="T", content="C", source_attribution="Test")
    fs.upsert_memory_card(card)
    assert f"relaygate_memories/{card.id}" in called["url"]
    assert called["fields"]["title"]["stringValue"] == "T"
    assert json.dumps(called["fields"])  # serializable
