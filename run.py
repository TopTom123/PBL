"""Project entry point.

Usage:
    python run.py                       # default: localhost:8050
    python run.py --port 9000 --debug   # custom port + hot reload

Equivalent to `cd src && python app.py`, but works from any cwd and
gives IDEs (PyCharm / VS Code) a single "Run" target at the repo root.
"""
from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path


def main() -> None:
    parser = argparse.ArgumentParser(description="AI 协同开发知识图谱 Demo")
    parser.add_argument("--host", default=os.getenv("HOST", "127.0.0.1"),
                        help="Bind address (default: 127.0.0.1)")
    parser.add_argument("--port", type=int, default=int(os.getenv("PORT", "8050")),
                        help="TCP port (default: 8050)")
    parser.add_argument("--debug", action="store_true",
                        help="Enable Dash debug mode (hot reload, dev tools)")
    args = parser.parse_args()

    # Make `src/` importable as a package root so relative imports like
    # `from data.db import ...` keep working no matter where we're invoked from.
    project_root = Path(__file__).resolve().parent
    src_path = project_root / "src"
    if not src_path.is_dir():
        sys.stderr.write(f"[run.py] src/ not found at {src_path}\n")
        sys.exit(1)
    sys.path.insert(0, str(src_path))

    # Import AFTER tweaking sys.path so the package layout resolves.
    from app import app  # noqa: E402

    print(f"[run.py] starting Dash on http://{args.host}:{args.port}"
          f" (debug={args.debug})")
    app.run(host=args.host, port=args.port, debug=args.debug)


if __name__ == "__main__":
    main()
