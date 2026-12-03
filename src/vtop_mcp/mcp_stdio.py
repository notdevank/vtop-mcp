"""A small MCP stdio server: JSON-RPC 2.0, one message per line.

The official `mcp` package would do this, but it is a dependency — and this
server only needs four methods. Newline-delimited JSON-RPC is the whole
transport.

stdout carries protocol messages and nothing else. Every human-facing line goes
to stderr, which is why logging is configured that way in the entry point.
"""

from __future__ import annotations

import json
import logging
import sys
import traceback
from dataclasses import dataclass
from typing import Any, Callable

log = logging.getLogger("vtop.mcp")

DEFAULT_PROTOCOL_VERSION = "2025-06-18"
PARSE_ERROR = -32700
INVALID_REQUEST = -32600
METHOD_NOT_FOUND = -32601
INVALID_PARAMS = -32602
INTERNAL_ERROR = -32603


@dataclass(slots=True)
class ToolSpec:
    name: str
    description: str
    schema: dict
    handler: Callable[..., Any]


class StdioServer:
    """Serves tools over stdin/stdout until stdin closes."""

    def __init__(
        self,
        *,
        name: str,
        version: str,
        tools: dict[str, ToolSpec],
        instructions: str = "",
    ) -> None:
        self.name = name
        self.version = version
        self.tools = tools
        self.instructions = instructions

    # -- dispatch ------------------------------------------------------------
    def handle(self, message: dict) -> dict | None:
        method = message.get("method")
        request_id = message.get("id")
        params = message.get("params") or {}

        if method == "initialize":
            requested = params.get("protocolVersion") or DEFAULT_PROTOCOL_VERSION
            return self._result(request_id, {
                "protocolVersion": requested,
                "capabilities": {"tools": {"listChanged": False}},
                "serverInfo": {"name": self.name, "version": self.version},
                "instructions": self.instructions,
            })

        if method in ("notifications/initialized", "notifications/cancelled"):
            return None  # notifications never get a response

        if method == "ping":
            return self._result(request_id, {})

        if method == "tools/list":
            return self._result(request_id, {
                "tools": [
                    {
                        "name": spec.name,
                        "description": spec.description,
                        "inputSchema": spec.schema,
                    }
                    for spec in self.tools.values()
                ]
            })

        if method == "tools/call":
            name = params.get("name")
            arguments = params.get("arguments") or {}
            spec = self.tools.get(name)
            if spec is None:
                return self._error(request_id, INVALID_PARAMS, f"Unknown tool: {name}")
            try:
                result = spec.handler(**arguments)
            except TypeError as error:
                return self._error(request_id, INVALID_PARAMS, str(error))
            except Exception as error:  # tool failures are content, not crashes
                log.info("tool %s failed: %s", name, error)
                return self._result(request_id, {
                    "content": [{"type": "text", "text": str(error) or type(error).__name__}],
                    "isError": True,
                })
            return self._result(request_id, {
                "content": [{"type": "text", "text": json.dumps(result, ensure_ascii=False, indent=2, default=str)}],
                "isError": False,
            })

        if request_id is None:
            return None  # unknown notification: ignore, per spec
        return self._error(request_id, METHOD_NOT_FOUND, f"Unsupported method: {method}")

    @staticmethod
    def _result(request_id, payload: dict) -> dict:
        return {"jsonrpc": "2.0", "id": request_id, "result": payload}

    @staticmethod
    def _error(request_id, code: int, message: str) -> dict:
        return {"jsonrpc": "2.0", "id": request_id, "error": {"code": code, "message": message}}

    # -- loop ----------------------------------------------------------------
    def serve(self, stdin=None, stdout=None) -> None:
        stdin = stdin or sys.stdin
        stdout = stdout or sys.stdout
        for line in stdin:
            line = line.strip()
            if not line:
                continue
            try:
                message = json.loads(line)
            except json.JSONDecodeError:
                stdout.write(json.dumps(self._error(None, PARSE_ERROR, "Invalid JSON")) + "\n")
                stdout.flush()
                continue

            try:
                response = self.handle(message)
            except Exception as error:  # pragma: no cover - defensive
                log.error("dispatch failed: %s\n%s", error, traceback.format_exc())
                response = self._error(message.get("id"), INTERNAL_ERROR, "Internal error")

            if response is not None:
                stdout.write(json.dumps(response, ensure_ascii=False, default=str) + "\n")
                stdout.flush()
