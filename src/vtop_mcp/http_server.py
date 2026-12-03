"""Remote MCP over HTTP, so browser chats can reach this server.

Claude, ChatGPT and Gemini on the web cannot start a local process — they connect
out to a public HTTPS MCP endpoint and talk *streamable HTTP* to it. This module
is that endpoint: a threaded stdlib HTTP server that reuses the same
:class:`~vtop_mcp.mcp_stdio.StdioServer` dispatch as the stdio transport, so both
surfaces answer identically.

Decisions that matter for safety, because this one is reachable from the
internet:

* **A bearer token is mandatory.** Generated once, stored ``0600``, compared in
  constant time. No token, no answer.
* **Writes are off unless asked for.** Tools are *removed from the registry*
  when read-only, so they never appear in ``tools/list`` and cannot be called by
  guessing a name.
* **Single JSON responses, no server-initiated streams.** The spec allows a
  server to answer a POST with ``application/json`` instead of SSE; both Claude
  and ChatGPT accept that, and it removes an entire class of lifecycle bugs.
"""

from __future__ import annotations

import hmac
import json
import logging
import os
import secrets
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from .mcp_stdio import StdioServer, ToolSpec

log = logging.getLogger("vtop.http")

DEFAULT_PORT = 8765
WRITE_TOOLS = {"apply_leave", "submit_mess_complaint"}


def token_path():
    from .session import state_dir

    return state_dir() / "http-token"


def load_or_create_token() -> str:
    """A stable token for this installation, created on first use."""
    path = token_path()
    try:
        if path.exists():
            token = path.read_text().strip()
            if token:
                return token
    except OSError:
        pass
    token = secrets.token_urlsafe(32)
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(token + "\n")
        os.chmod(path, 0o600)
    except OSError:  # pragma: no cover - read-only home
        log.warning("could not persist the HTTP token; using it for this run only")
    return token


class McpHttpServer:
    """Serves JSON-RPC over POST /mcp, with bearer-token auth."""

    def __init__(
        self,
        *,
        tools: dict[str, ToolSpec],
        token: str,
        host: str = "127.0.0.1",
        port: int = DEFAULT_PORT,
        allow_writes: bool = False,
        name: str = "vtop",
        version: str = "0",
        instructions: str = "",
        path: str = "/mcp",
    ) -> None:
        self.token = token
        self.host = host
        self.port = port
        self.path = path
        self.allow_writes = allow_writes
        self.served_tools = {
            key: spec for key, spec in tools.items() if allow_writes or key not in WRITE_TOOLS
        }
        self.server = StdioServer(
            name=name, version=version, tools=self.served_tools, instructions=instructions
        )
        self._httpd: ThreadingHTTPServer | None = None

    # -- auth ----------------------------------------------------------------
    def authorised(self, header_value: str, api_key: str) -> bool:
        presented = ""
        if header_value.lower().startswith("bearer "):
            presented = header_value[7:].strip()
        elif api_key:
            presented = api_key.strip()
        return bool(presented) and hmac.compare_digest(presented, self.token)

    # -- dispatch ------------------------------------------------------------
    def dispatch(self, message: dict) -> dict | None:
        return self.server.handle(message)

    def _make_handler(self):
        outer = self

        class Handler(BaseHTTPRequestHandler):
            server_version = "vtop-mcp"
            protocol_version = "HTTP/1.1"

            def log_message(self, fmt, *args):  # quieter default logging
                log.debug("%s - %s", self.address_string(), fmt % args)

            # -- helpers ----------------------------------------------------
            def _send(self, status: int, payload: dict | None, extra_headers: dict | None = None):
                body = b"" if payload is None else json.dumps(payload, default=str).encode()
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                for key, value in (extra_headers or {}).items():
                    self.send_header(key, value)
                self.end_headers()
                if body:
                    self.wfile.write(body)

            def _unauthorised(self):
                self._send(401, {"error": "unauthorized"}, {"WWW-Authenticate": "Bearer"})

            # -- routes -----------------------------------------------------
            def do_GET(self):
                if self.path.rstrip("/") in ("/health", ""):
                    self._send(200, {
                        "status": "ok",
                        "server": "vtop",
                        "tools": len(outer.served_tools),
                        "writes": outer.allow_writes,
                    })
                    return
                if self.path.split("?")[0] == outer.path:
                    # We do not offer server-initiated streams.
                    self._send(405, {"error": "method not allowed"}, {"Allow": "POST, DELETE"})
                    return
                self._send(404, {"error": "not found"})

            def do_DELETE(self):
                self._send(204, None)

            def do_POST(self):
                if self.path.split("?")[0] != outer.path:
                    self._send(404, {"error": "not found"})
                    return
                if not outer.authorised(
                    self.headers.get("Authorization", ""),
                    self.headers.get("X-Api-Key", ""),
                ):
                    self._unauthorised()
                    return

                length = int(self.headers.get("Content-Length") or 0)
                raw = self.rfile.read(length) if length else b""
                try:
                    payload = json.loads(raw or b"{}")
                except json.JSONDecodeError:
                    self._send(400, {"jsonrpc": "2.0", "id": None,
                                     "error": {"code": -32700, "message": "Invalid JSON"}})
                    return

                if isinstance(payload, list):  # batch
                    responses = [
                        response
                        for response in (outer.dispatch(item) for item in payload)
                        if response is not None
                    ]
                    self._send(200, responses or None, {"Content-Type": "application/json"})
                    return

                response = outer.dispatch(payload)
                if response is None:  # a notification: accepted, nothing to say
                    self._send(202, None)
                    return
                self._send(200, response)

            def do_OPTIONS(self):
                self._send(204, None, {
                    "Allow": "POST, GET, DELETE, OPTIONS",
                    "Access-Control-Allow-Origin": "*",
                    "Access-Control-Allow-Headers": "authorization, content-type, x-api-key",
                })

        return Handler

    # -- lifecycle -----------------------------------------------------------
    def bind(self) -> int:
        """Create the listener (port 0 picks a free one) and return the port."""
        if self._httpd is None:
            self._httpd = ThreadingHTTPServer((self.host, self.port), self._make_handler())
            self._httpd.daemon_threads = True
            self.port = self._httpd.server_address[1]
        return self.port

    def serve_forever(self) -> None:
        self.bind()
        log.info("serving MCP on http://%s:%s%s", self.host, self.port, self.path)
        self._httpd.serve_forever()

    def start_background(self) -> threading.Thread:
        self.bind()
        thread = threading.Thread(target=self.serve_forever, name="vtop-http", daemon=True)
        thread.start()
        return thread

    def shutdown(self) -> None:
        if self._httpd is not None:
            self._httpd.shutdown()
            self._httpd.server_close()
            self._httpd = None
