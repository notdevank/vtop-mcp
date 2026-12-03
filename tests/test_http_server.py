"""The remote MCP transport: auth, tool filtering and JSON-RPC over HTTP.

These talk to a real socket on an ephemeral port, because the interesting
failures here are transport-level: a missing header, a 404 path, a batch, a
notification that must not get a body.
"""

from __future__ import annotations

import http.client
import json

import pytest

from vtop_mcp import http_server
from vtop_mcp.mcp_server import server as registrar

TOKEN = "test-token-abc123"


@pytest.fixture()
def served():
    instance = http_server.McpHttpServer(
        tools=registrar.tools,
        token=TOKEN,
        host="127.0.0.1",
        port=0,
        allow_writes=False,
        name="vtop",
        version="9.9.9",
    )
    port = instance.bind()
    thread = instance.start_background()
    yield instance, port
    instance.shutdown()


def call(port: int, payload, token: str | None = TOKEN, path: str = "/mcp"):
    connection = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
    headers = {"Content-Type": "application/json"}
    if token is not None:
        headers["Authorization"] = f"Bearer {token}"
    body = json.dumps(payload) if not isinstance(payload, bytes) else payload
    connection.request("POST", path, body=body, headers=headers)
    response = connection.getresponse()
    raw = response.read()
    connection.close()
    return response.status, (json.loads(raw) if raw else None)


def test_requires_a_token(served):
    _, port = served
    status, payload = call(port, {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}}, token=None)
    assert status == 401
    status, _ = call(port, {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}}, token="wrong")
    assert status == 401


def test_initialize_echoes_the_protocol_version(served):
    _, port = served
    status, payload = call(port, {
        "jsonrpc": "2.0", "id": 1, "method": "initialize",
        "params": {"protocolVersion": "2025-06-18", "capabilities": {}},
    })
    assert status == 200
    result = payload["result"]
    assert result["protocolVersion"] == "2025-06-18"
    assert result["serverInfo"] == {"name": "vtop", "version": "9.9.9"}


def test_tools_list_hides_writes_by_default(served):
    _, port = served
    status, payload = call(port, {"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}})
    names = {tool["name"] for tool in payload["result"]["tools"]}
    assert "cgpa" in names
    assert "apply_leave" not in names
    assert "submit_mess_complaint" not in names


def test_tools_list_with_writes_enabled(served):
    instance, port = served
    instance.served_tools = registrar.tools  # what --allow-writes builds
    instance.server.tools = registrar.tools
    _, payload = call(port, {"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}})
    names = {tool["name"] for tool in payload["result"]["tools"]}
    assert "apply_leave" in names


def test_tool_call_returns_content(served):
    _, port = served
    status, payload = call(port, {
        "jsonrpc": "2.0", "id": 3, "method": "tools/call",
        "params": {"name": "write_status", "arguments": {}},
    })
    assert status == 200
    result = payload["result"]
    assert result["isError"] is False
    assert "writes_enabled" in result["content"][0]["text"]


def test_unknown_tool_is_an_error_request(served):
    _, port = served
    status, payload = call(port, {
        "jsonrpc": "2.0", "id": 4, "method": "tools/call",
        "params": {"name": "nope", "arguments": {}},
    })
    assert status == 200
    assert payload["error"]["code"] == -32602


def test_notification_gets_no_body(served):
    _, port = served
    status, payload = call(port, {"jsonrpc": "2.0", "method": "notifications/initialized"})
    assert status == 202
    assert payload is None


def test_batch_requests(served):
    _, port = served
    status, payload = call(port, [
        {"jsonrpc": "2.0", "id": 5, "method": "ping"},
        {"jsonrpc": "2.0", "id": 6, "method": "tools/list", "params": {}},
    ])
    assert status == 200
    assert [item["id"] for item in payload] == [5, 6]


def test_health_needs_no_token(served):
    instance, port = served
    connection = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
    connection.request("GET", "/health")
    response = connection.getresponse()
    body = json.loads(response.read())
    connection.close()
    assert response.status == 200
    assert body["status"] == "ok"
    assert body["writes"] is False


def test_wrong_path_is_404(served):
    _, port = served
    status, _ = call(port, {"jsonrpc": "2.0", "id": 7, "method": "ping"}, path="/nope")
    assert status == 404


def test_invalid_json_is_a_parse_error(served):
    _, port = served
    status, payload = call(port, b"{not json")
    assert status == 400
    assert payload["error"]["code"] == -32700


def test_token_is_persisted_private(tmp_path, monkeypatch):
    monkeypatch.setenv("VTOP_STATE_DIR", str(tmp_path))
    first = http_server.load_or_create_token()
    second = http_server.load_or_create_token()
    assert first == second
    assert oct(http_server.token_path().stat().st_mode)[-3:] == "600"
