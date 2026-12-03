"""The MCP surface, exercised over real stdio by the SDK's own client.

These spawn `python -m vtop_mcp.mcp_server` and speak the protocol to it, so a
regression in the wiring (wrong transport, a stray print to stdout, a tool that
raises before returning) fails here rather than in a chat session.

No test touches the live portal: the protocol tests only list tools, and the
error path points the server at an empty state directory.
"""

from __future__ import annotations

import asyncio
import os
import sys

import pytest
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

EXPECTED_TOOLS = {
    "session_status",
    "semesters",
    "timetable",
    "classes_today",
    "week",
    "exams",
    "marks",
    "grades",
    "profile",
    "fees",
    "list_screens",
    "read_screen",
    "library_dues",
    "transfers",
    "submit_mess_complaint",
    "apply_leave",
    "write_status",
    "cgpa",
    "courses",
    "attendance",
    "assignments",
    "events",
    "feedback",
    "proctor_message",
}


def _speak(action, *, env_overrides: dict[str, str] | None = None):
    """Start the server, initialize, run ``action(session)``, return its result."""
    params = StdioServerParameters(
        command=sys.executable,
        args=["-m", "vtop_mcp.mcp_server"],
        env={**os.environ, "VTOP_KEEPALIVE_SECONDS": "0", **(env_overrides or {})},
    )

    async def runner():
        async with stdio_client(params) as (read, write):
            async with ClientSession(read, write) as session:
                await session.initialize()
                return await action(session)

    return asyncio.run(runner())


def test_tools_are_registered():
    async def action(session):
        return await session.list_tools()

    listed = _speak(action)
    names = {tool.name for tool in listed.tools}
    assert names == EXPECTED_TOOLS


def test_every_tool_has_a_description():
    async def action(session):
        return await session.list_tools()

    listed = _speak(action)
    missing = [tool.name for tool in listed.tools if not (tool.description or "").strip()]
    assert missing == []


def test_missing_session_is_a_clean_tool_error(tmp_path):
    """No session on disk must be a readable error, not a crash or a traceback."""

    async def action(session):
        return await session.call_tool("cgpa", {})

    result = _speak(action, env_overrides={"VTOP_STATE_DIR": str(tmp_path)})
    assert result.is_error is True
    text = " ".join(getattr(block, "text", "") for block in result.content)
    assert "login" in text.lower()


def test_attendance_accepts_a_threshold(tmp_path):
    """The one tool with an argument must accept it before it reaches the network."""

    async def action(session):
        tools = await session.list_tools()
        attendance = next(tool for tool in tools.tools if tool.name == "attendance")
        return attendance.input_schema

    schema = _speak(action)
    assert "threshold" in schema.get("properties", {})
