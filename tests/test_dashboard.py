# Copyright (c) 2026 Ocean Bennett
# SPDX-License-Identifier: AGPL-3.0-only
# Additional terms: see NOTICE.md for visible attribution requirements.

from __future__ import annotations

import json
import threading
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any
from unittest import TestCase
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from open_skeleton.dashboard import create_dashboard_server
from open_skeleton.mcp_server import OpenSkeletonService


class DashboardTests(TestCase):
    def test_serves_local_read_only_summary_claims_and_coverage(self) -> None:
        with TemporaryDirectory() as temporary:
            workspace = Path(temporary)
            root = workspace / "repo"
            state = workspace / "state"
            root.mkdir()
            (root / "app.py").write_text("value = 1\n", encoding="utf-8")
            OpenSkeletonService(root, state).refresh_analysis()
            server = create_dashboard_server(root, state, port=0)
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            base = f"http://127.0.0.1:{server.server_port}"
            try:
                with urlopen(f"{base}/", timeout=5) as response:
                    html = response.read().decode("utf-8")
                    self.assertIn("Open Skeleton", html)
                    self.assertIn("Content-Security-Policy", response.headers)
                    self.assertNotIn("unsafe-inline", response.headers["Content-Security-Policy"])
                    self.assertNotIn(' style="', html)
                    self.assertNotIn(".style.", html)
                    self.assertIn("document.createElement('progress')", html)
                with urlopen(f"{base}/api/summary", timeout=5) as response:
                    summary = json.loads(response.read())
                    self.assertGreater(summary["claim_count"], 0)
                with urlopen(f"{base}/api/coverage", timeout=5) as response:
                    self.assertTrue(json.loads(response.read()))
                with self.assertRaises(HTTPError) as rejected:
                    urlopen(Request(f"{base}/api/summary", method="POST"), timeout=5)
                self.assertEqual(rejected.exception.code, 405)
                with self.assertRaises(HTTPError) as rejected_host:
                    urlopen(
                        Request(f"{base}/api/summary", headers={"Host": "evil.example"}),
                        timeout=5,
                    )
                self.assertEqual(rejected_host.exception.code, 403)
            finally:
                server.shutdown()
                server.server_close()
                thread.join(timeout=5)

    def test_rejects_non_loopback_bind(self) -> None:
        with TemporaryDirectory() as temporary:
            root = Path(temporary)
            with self.assertRaisesRegex(ValueError, "loopback"):
                create_dashboard_server(root, host="0.0.0.0", port=0)


class DashboardFindingsFromTheBrowserPassTests(TestCase):
    """What a hands-on pass in a real browser found, held so it stays found.

    The August completion audit left the visual pass open because the browser
    available then could not reach a loopback server. Done in December, it
    found four defects no HTTP test here could see: the Stale tile counted
    claims the stale filter could not list, a reader that read 0 of 0 files
    was drawn as a full 100% bar, two receipt buttons ran together as one
    string, and on a 375px phone the page was 507px wide. The layout ones were
    measured in the browser and are pinned here by the one rule each depended
    on; the stale one is a server contract and is tested through it.
    """

    def _serve(self, workspace: Path, *, edit: bool) -> tuple[Any, threading.Thread, str]:
        root = workspace / "repo"
        state = workspace / "state"
        root.mkdir()
        source = (
            "from fastapi import FastAPI\napp = FastAPI()\n@app.get('/a')\ndef a():\n    return 1\n"
        )
        (root / "app.py").write_text(source, encoding="utf-8")
        service = OpenSkeletonService(root, state)
        service.refresh_analysis()
        if edit:
            (root / "app.py").write_text(
                source + "@app.get('/b')\ndef b():\n    return 2\n", encoding="utf-8"
            )
            service.refresh_analysis()
        server = create_dashboard_server(root, state, port=0)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        return server, thread, f"http://127.0.0.1:{server.server_port}"

    def _stop(self, server: Any, thread: threading.Thread) -> None:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)

    def test_the_stale_filter_lists_what_the_stale_tile_counts(self) -> None:
        with TemporaryDirectory() as temporary:
            server, thread, base = self._serve(Path(temporary), edit=True)
            try:
                with urlopen(f"{base}/api/summary", timeout=5) as response:
                    counted = json.loads(response.read())["stale_claim_count"]
                with urlopen(f"{base}/api/claims?status=stale&limit=5000", timeout=5) as response:
                    listed = json.loads(response.read())
            finally:
                self._stop(server, thread)
        self.assertGreater(counted, 0, "the edit made nothing stale; this checks nothing")
        self.assertEqual(len(listed), counted)
        self.assertTrue(all(item["status"] == "stale" for item in listed))

    def test_the_page_keeps_the_rules_the_browser_pass_depended_on(self) -> None:
        with TemporaryDirectory() as temporary:
            server, thread, base = self._serve(Path(temporary), edit=False)
            try:
                with urlopen(f"{base}/", timeout=5) as response:
                    html = response.read().decode("utf-8")
            finally:
                self._stop(server, thread)
        # A `1fr` track cannot shrink below its longest unbreakable word, and
        # claims quote dotted identifiers in a monospace font.
        self.assertIn(".layout{display:grid;grid-template-columns:minmax(0,1fr) 340px", html)
        self.assertIn(".layout{grid-template-columns:minmax(0,1fr)}", html)
        self.assertIn("overflow-wrap:anywhere", html)
        # 0 of 0 files is not 100% of anything.
        self.assertIn("nothing eligible in this snapshot", html)
        # Stale claims are a projection, fetched as their own list.
        self.assertIn("/api/claims?status=stale", html)
        # Receipts in a container that spaces them, not appended to the card.
        self.assertIn("el('div','receipts')", html)
