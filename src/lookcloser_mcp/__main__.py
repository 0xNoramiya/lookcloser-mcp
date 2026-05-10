"""CLI entrypoint: `python -m lookcloser_mcp` (stdio) or `--http [--port N]`."""

from __future__ import annotations

import argparse

from .server import run_http, run_stdio


def main() -> None:
    parser = argparse.ArgumentParser(prog="lookcloser-mcp")
    parser.add_argument(
        "--http",
        action="store_true",
        help="Run over Streamable HTTP instead of stdio (for remote MCP).",
    )
    parser.add_argument("--port", type=int, default=8080)
    parser.add_argument("--host", default="0.0.0.0")
    args = parser.parse_args()
    if args.http:
        run_http(port=args.port, host=args.host)
    else:
        run_stdio()


if __name__ == "__main__":
    main()
