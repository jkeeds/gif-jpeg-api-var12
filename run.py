"""Start the Bottle app with file or SQLite data storage."""

import argparse
import configparser
from pathlib import Path
from socketserver import ThreadingMixIn
from wsgiref.simple_server import WSGIServer, make_server

from src.api import create_app
from src.service import ConversionService
from src.storage import FileStore, SQLiteStore


class ThreadingWSGIServer(ThreadingMixIn, WSGIServer):
    """Handle HTTP requests in separate threads."""
    daemon_threads = True


ROOT = Path(__file__).resolve().parent


def load_auth(config_path):
    """Read HTTP Basic credentials from the application configuration file."""
    config = configparser.ConfigParser()
    if not config.read(config_path, encoding="utf-8"):
        raise FileNotFoundError(f"Configuration file not found: {config_path}")
    return config["auth"]["username"], config["auth"]["password"]


def main(argv=None):
    """Configure and start the HTTP server."""
    parser = argparse.ArgumentParser(description="GIF to JPEG HTTP API")
    parser.add_argument("--backend", choices=("file", "sqlite"),
                        default="file")
    parser.add_argument("--config", type=Path, default=ROOT / "config.ini")
    parser.add_argument("--test-mode", action="store_true")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8000)
    args = parser.parse_args(argv)
    username, password = load_auth(args.config)
    folder = ROOT / "data"
    backend_path = folder / (
        "database.sqlite3" if args.backend == "sqlite" else "records.json"
    )
    store = SQLiteStore(backend_path) if args.backend == "sqlite" else (
        FileStore(backend_path)
    )
    service = ConversionService(
        store, folder / "uploads", folder / "outputs", args.test_mode,
    )
    try:
        app = create_app(service, username, password)
        server = make_server(
            args.host, args.port, app,
            server_class=ThreadingWSGIServer,
        )
        print(f'Server listening on http://{args.host}:{args.port}/')
        server.serve_forever()
    finally:
        service.close()


if __name__ == "__main__":
    main()
