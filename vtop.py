#!/usr/bin/env python3
"""Zero-install launcher: run from a checkout, no dependencies, no packaging.

    python vtop.py cgpa
    python vtop.py mcp          # runs the MCP server on stdio

Everything else works the same as the installed `vtop` command; this file just
puts `src/` on the path so a clone is runnable as-is.
"""

from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "src"))


def main() -> int:
    if len(sys.argv) > 1 and sys.argv[1] == "mcp":
        from vtop_mcp.mcp_server import main as serve

        serve()
        return 0

    from vtop_mcp.cli import main as cli

    return cli()


if __name__ == "__main__":
    raise SystemExit(main())
