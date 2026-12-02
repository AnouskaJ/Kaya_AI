from relaygate.domain.models import LocalExtractionResponse


def test_ollama_json_schema_contract():
    schema = LocalExtractionResponse.model_json_schema()
    assert schema["type"] == "object"
    assert "properties" in schema
    assert "claims" in schema["properties"]

    claims_def = schema["properties"]["claims"]
    assert claims_def["type"] == "array"
    assert claims_def["maxItems"] == 6

    # Verify claim draft definition
    defs = schema.get("$defs", {})
    assert "EvidenceClaimDraft" in defs
    draft_def = defs["EvidenceClaimDraft"]
    required_fields = draft_def.get("required", [])
    expected = [
        "obligation_key",
        "claim_type",
        "value",
        "source_span_id",
        "quote",
        "confidence",
    ]
    for field in expected:
        assert field in required_fields
