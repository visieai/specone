"""Run the API: ``python -m notes_api --port 8000 --data notes.json``."""

from __future__ import annotations

import argparse

from .server import create_server
from .store import NoteStore


def main() -> None:
    parser = argparse.ArgumentParser(description="Notes JSON API")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument(
        "--data", help="JSON file to persist notes to (default: in memory)"
    )
    args = parser.parse_args()

    server = create_server(args.host, args.port, store=NoteStore(path=args.data))
    print(f"Notes API listening on http://{args.host}:{server.server_port}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
