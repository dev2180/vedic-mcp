"""Command line: `vedic-mcp` starts a local server; add it to Claude/ChatGPT as a custom connector (see README)."""
import argparse
import os
import secrets

from vedic_mcp import __version__


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(prog="vedic-mcp", description="Vedic astrology MCP server (Lahiri, whole-sign, Swiss Ephemeris).")
    ap.add_argument("--host", default="127.0.0.1", help="interface to listen on (default 127.0.0.1, this machine only)")
    ap.add_argument("--port", type=int, default=7860, help="port (default 7860)")
    ap.add_argument("--version", action="version", version=f"vedic-mcp {__version__}")
    args = ap.parse_args(argv)
    shown = "127.0.0.1" if args.host in ("0.0.0.0", "::") else args.host  # nosec B104 - display only; the bind default is 127.0.0.1
    base = f"http://{shown}:{args.port}"
    os.environ.setdefault("VEDIC_BASE_URL", base)                      # animation links point at this machine
    os.environ.setdefault("ORCID_CLIENT_SECRET", secrets.token_hex(32))  # signs animation links for this run only
    print(f"Vedic MCP {__version__}  UI: {base}   MCP endpoint: {base}/gradio_api/mcp/")
    from vedic_mcp.app import main as run
    run(local=True, host=args.host, port=args.port)


if __name__ == "__main__":
    main()
