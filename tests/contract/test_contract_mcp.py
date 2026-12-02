from pathlib import Path

from relaygate.mcp.server import build_server
from relaygate.samples.demo import create_demo


def test_mcp_server_contract(tmp_path: Path):
    server = build_server()
    assert server.name == "RelayGate"

    # Setup demo workspace
    demo_path = tmp_path / "mcp_demo"
    create_demo(demo_path, "tagged")

    # Directly test the registered functions in FastMCP
    # 1. analyze_package_interfaces
    tool_analyze = None
    tool_evidence = None
    tool_clarify = None

    # Retrieve registered tools
    for tool in server._tool_manager.list_tools():
        if tool.name == "analyze_package_interfaces":
            tool_analyze = tool
        elif tool.name == "get_finding_evidence":
            tool_evidence = tool
        elif tool.name == "draft_interface_clarification":
            tool_clarify = tool

    assert tool_analyze is not None
    assert tool_evidence is not None
    assert tool_clarify is not None
