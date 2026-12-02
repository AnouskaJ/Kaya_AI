from __future__ import annotations

import json
import urllib.request

from relaygate.infrastructure.workspace import ProjectWorkspace
from relaygate.portal.server import PortalServer


def test_portal_serves_package_assurance_views_and_api(tmp_path):
    workspace = ProjectWorkspace(tmp_path / "portal-project")
    workspace.initialize("Portal Test Project")
    server = PortalServer(workspace, port=0)
    thread = server.start_background()
    port = server._server.server_address[1]
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/") as response:
            html = response.read().decode()
            assert response.status == 200
            assert "Package assurance" in html
            assert "Evidence review" in html
            assert "Knowledge review" in html
            assert "SOP checkpoints" in html
            assert "Content-Security-Policy" in response.headers

        with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/overview") as response:
            overview = json.loads(response.read())
            assert overview["project_name"] == "Portal Test Project"
            assert overview["telemetry"]["total_runs"] == 0

        with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/runs") as response:
            assert json.loads(response.read()) == []
    finally:
        server.shutdown()
        thread.join(timeout=2)
