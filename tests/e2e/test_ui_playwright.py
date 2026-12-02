"""Playwright end-to-end UI tests for RelayGate Control Tower & Mind Memory Portal.

Exercises all interactive UI flows in a real Chromium browser against the
FastAPI backend (`relaygate.api.app`) and static Vercel frontend (`frontend/index.html`):
1. Overview & Run Gate Analysis (`provider=deterministic`)
2. Mind Memory: propose new context -> verify pending -> approve -> verify approved
3. SOP Compliance: evaluate `SOP-MV-01` on `MV-SWGR-A`
4. Agent Chat (MCP tool routing): send natural-language instruction -> verify tool call
5. Light / Dark theme toggle
"""

from __future__ import annotations

import functools
import http.server
import socket
import threading
from pathlib import Path

import pytest

playwright_sync = pytest.importorskip("playwright.sync_api")
fastapi = pytest.importorskip("fastapi")
uvicorn = pytest.importorskip("uvicorn")


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


@pytest.fixture()
def live_servers(tmp_path):
    from relaygate.api.app import create_app

    api_port = _free_port()
    ui_port = _free_port()

    app = create_app(project_path=tmp_path / "e2e_ws")
    config = uvicorn.Config(app, host="127.0.0.1", port=api_port, log_level="warning")
    api_server = uvicorn.Server(config)
    api_thread = threading.Thread(target=api_server.run, daemon=True)
    api_thread.start()

    # Wait until API is accepting connections
    import httpx

    for _ in range(40):
        try:
            r = httpx.get(f"http://127.0.0.1:{api_port}/health", timeout=0.5)
            if r.status_code == 200:
                break
        except httpx.HTTPError:
            import time

            time.sleep(0.1)

    frontend_dir = Path(__file__).resolve().parents[2] / "frontend"
    handler = functools.partial(
        http.server.SimpleHTTPRequestHandler, directory=str(frontend_dir)
    )
    # Silence HTTP server logs during tests
    handler_cls = type(
        "_QuietHandler",
        (http.server.SimpleHTTPRequestHandler,),
        {
            "__init__": lambda self, *a, **kw: http.server.SimpleHTTPRequestHandler.__init__(
                self, *a, directory=str(frontend_dir), **kw
            ),
            "log_message": lambda self, *a: None,
        },
    )
    del handler
    ui_server = http.server.ThreadingHTTPServer(("127.0.0.1", ui_port), handler_cls)
    ui_thread = threading.Thread(target=ui_server.serve_forever, daemon=True)
    ui_thread.start()

    try:
        yield f"http://127.0.0.1:{ui_port}", f"http://127.0.0.1:{api_port}"
    finally:
        api_server.should_exit = True
        ui_server.shutdown()
        ui_server.server_close()


def test_playwright_e2e_all_portal_actions(live_servers):
    ui_url, api_url = live_servers
    with playwright_sync.sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_page()
        page.goto(ui_url, wait_until="networkidle")

        # Connect frontend to the live test FastAPI server
        page.fill("#apiBase", api_url)
        page.click("button:has-text('Connect')")
        page.wait_for_selector("#findingsBody tr")

        # 1. Run Gate Analysis
        page.select_option("#providerSelect", "deterministic")
        page.click("button:has-text('Run Gate Analysis')")
        page.wait_for_selector("#metrics .badge")
        assert "HOLD" in page.inner_text("#metrics")

        # 2. Mind Memory: propose + approve
        page.click("aside button:has-text('Mind Memory')")
        page.fill("#memTitle", "Apex DCIM exclusion")
        page.fill("#memContent", "Apex Electrical excludes DCIM gateways on MV bids.")
        page.select_option("#memScope", "vendor")
        page.fill("#memTarget", "Apex Electrical")
        page.click("button:has-text('+ Propose')")
        page.wait_for_selector("#memoryBody button:has-text('Approve')")
        page.click("#memoryBody button:has-text('Approve')")
        page.wait_for_selector("#memoryBody .approved")
        assert "APPROVED" in page.inner_text("#memoryBody")

        # 3. SOP Compliance check
        page.click("aside button:has-text('SOP Compliance')")
        page.click("button:has-text('Evaluate SOP-MV-01')")
        page.wait_for_selector("#sopResult table")
        assert "SOP-MV-01" in page.inner_text("#sopResult")

        # 4. Agent Chat (Natural Language -> MCP tool)
        page.click("aside button:has-text('Agent Chat')")
        page.fill("#chatInput", "check SOP compliance for MV-SWGR-A")
        page.click("#chat button:has-text('Send')")
        page.wait_for_selector("#chatLog .msg.bot:nth-child(3)")
        chat_text = page.inner_text("#chatLog")
        assert "evaluate_sop_compliance" in chat_text

        # 5. Theme toggle
        page.click("button:has-text('Theme')")
        assert page.get_attribute("html", "data-theme") == "dark"

        browser.close()
