"""Checks the HTTP transport's Bearer token, Host/Origin allowlist, SSRF guard, and input bounds.

Needs no selfoss instance: HTTP requests stop at `initialize`, which never calls it.
"""

import asyncio
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from starlette.testclient import TestClient  # noqa: E402

from selfoss_mcp import client as selfoss_client  # noqa: E402
from selfoss_mcp import server  # noqa: E402

TEST_TOKEN = "a" * 32

INITIALIZE = {
    "jsonrpc": "2.0",
    "id": 1,
    "method": "initialize",
    "params": {
        "protocolVersion": "2025-06-18",
        "capabilities": {},
        "clientInfo": {"name": "test", "version": "1"},
    },
}


class HttpSecurityTest(unittest.TestCase):
    def _build_app(self, env: dict[str, str]):
        server.mcp._session_manager = None
        argv = ["selfoss-mcp", "--transport", "http", "--host", "0.0.0.0"]
        with (
            mock.patch.dict(os.environ, env, clear=True),
            mock.patch.object(sys, "argv", argv),
            mock.patch("uvicorn.run") as run,
        ):
            server.main()
        return run.call_args.args[0]

    def test_allowlist_and_token(self) -> None:
        app = self._build_app(
            {
                "SELFOSS_URL": "http://selfoss.invalid",
                "SELFOSS_MCP_TOKEN": TEST_TOKEN,
                "SELFOSS_MCP_ALLOWED_HOSTS": "rss.example.org",
            }
        )

        base = {
            "Accept": "application/json, text/event-stream",
            "Content-Type": "application/json",
            "Authorization": f"Bearer {TEST_TOKEN}",
        }
        cases = [
            ("proxied host", {"Host": "rss.example.org"}, 200),
            ("localhost", {"Host": "127.0.0.1:8765"}, 200),
            ("other host", {"Host": "evil.example"}, 421),
            (
                "other origin",
                {"Host": "rss.example.org", "Origin": "https://evil.example"},
                403,
            ),
            ("no token", {"Host": "rss.example.org", "Authorization": ""}, 401),
            (
                "non-ASCII token",
                {"Host": "rss.example.org", "Authorization": b"Bearer \xe9"},
                401,
            ),
        ]
        with TestClient(app) as client:
            for name, headers, status in cases:
                with self.subTest(name):
                    response = client.post(
                        "/mcp", headers={**base, **headers}, json=INITIALIZE
                    )
                    self.assertEqual(response.status_code, status)
                    if status == 401:
                        self.assertEqual(
                            response.headers.get("www-authenticate"), "Bearer"
                        )

    def test_short_token_rejected(self) -> None:
        with self.assertRaises(SystemExit):
            self._build_app(
                {
                    "SELFOSS_URL": "http://selfoss.invalid",
                    "SELFOSS_MCP_TOKEN": "too-short",
                }
            )

    def test_token_loaded_from_file(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            token_file = Path(tmp) / "mcp_token"
            token_file.write_text(f"{TEST_TOKEN}\n", encoding="utf-8")
            app = self._build_app(
                {
                    "SELFOSS_URL": "http://selfoss.invalid",
                    "SELFOSS_MCP_TOKEN_FILE": str(token_file),
                    "SELFOSS_MCP_ALLOWED_HOSTS": "rss.example.org",
                }
            )
            with TestClient(app) as client:
                response = client.post(
                    "/mcp",
                    headers={
                        "Accept": "application/json, text/event-stream",
                        "Content-Type": "application/json",
                        "Host": "rss.example.org",
                        "Authorization": f"Bearer {TEST_TOKEN}",
                    },
                    json=INITIALIZE,
                )
                self.assertEqual(response.status_code, 200)

    def test_invalid_allowed_host_rejected(self) -> None:
        with self.assertRaises(SystemExit):
            self._build_app(
                {
                    "SELFOSS_URL": "http://selfoss.invalid",
                    "SELFOSS_MCP_TOKEN": TEST_TOKEN,
                    "SELFOSS_MCP_ALLOWED_HOSTS": "https://rss.example.org",
                }
            )

    def test_validate_feed_url_blocks_ssrf_and_bad_schemes(self) -> None:
        blocked = [
            "file:///etc/passwd",
            "gopher://127.0.0.1:70/",
            "http://127.0.0.1/feed.xml",
            "http://[::1]/feed.xml",
            "http://169.254.169.254/latest/meta-data/",
            "http://10.0.0.1/internal.rss",
            "https://user:pass@93.184.216.34/feed.xml",
        ]
        for url in blocked:
            with self.subTest(url=url):
                with self.assertRaises(ValueError):
                    selfoss_client.validate_feed_url(url, allow_private=False)

        self.assertEqual(
            selfoss_client.validate_feed_url(
                "https://93.184.216.34/feed.xml", allow_private=False
            ),
            "https://93.184.216.34/feed.xml",
        )
        self.assertEqual(
            selfoss_client.validate_feed_url(
                "http://127.0.0.1:8000/fibonacci.xml", allow_private=True
            ),
            "http://127.0.0.1:8000/fibonacci.xml",
        )

    def test_tool_input_bounds(self) -> None:
        with self.assertRaises(ValueError):
            asyncio.run(server.list_items(offset=-1))
        with self.assertRaises(ValueError):
            asyncio.run(server.list_items(limit=0))
        with self.assertRaises(ValueError):
            asyncio.run(server.list_items(limit=server.MAX_LIST_ITEMS + 1))
        with self.assertRaises(ValueError):
            asyncio.run(server.mark_read([]))
        with self.assertRaises(ValueError):
            asyncio.run(server.mark_read(list(range(server.MAX_MARK_READ_IDS + 1))))


if __name__ == "__main__":
    unittest.main()
