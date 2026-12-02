"""Contract tests: verify new MCP tools are registered in build_server()."""
from __future__ import annotations


def test_seven_tools_registered():
    from relaygate.mcp.server import build_server

    server = build_server()
    tools = [t.name for t in server._tool_manager.list_tools()]

    expected = {
        "analyze_package_interfaces",
        "get_finding_evidence",
        "draft_interface_clarification",
        "query_mind_memory",
        "propose_memory_context",
        "evaluate_sop_compliance",
        "get_vendor_risk_insights",
    }
    assert expected.issubset(set(tools)), f"Missing tools: {expected - set(tools)}"


def test_memory_tools_have_descriptions():
    from relaygate.mcp.server import build_server

    server = build_server()
    tool_map = {t.name: t for t in server._tool_manager.list_tools()}

    for name in ("query_mind_memory", "propose_memory_context", "evaluate_sop_compliance", "get_vendor_risk_insights"):
        tool = tool_map[name]
        assert tool.description, f"Tool {name!r} has no description"
