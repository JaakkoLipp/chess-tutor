"""`luft` or `python -m luft`: fetch what is missing, start the server, open the browser."""

from __future__ import annotations

import argparse
import logging
import os
import socket
import sys
import threading
import webbrowser
from pathlib import Path

import uvicorn


def lan_address() -> str | None:
    """The address other devices in the house can use."""
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        try:
            s.connect(("10.255.255.255", 1))  # no packet is sent; it only picks the interface
            return s.getsockname()[0]
        except OSError:
            return None


def read_env(path: Path) -> None:
    """KEY=value lines from .env. What is already set outside wins."""
    if path.exists():
        for line in path.read_text(encoding="utf-8").splitlines():
            key, sign, value = line.partition("=")
            if sign and not key.lstrip().startswith("#"):
                os.environ.setdefault(key.strip(), value.strip().strip("\"'"))


def main() -> None:
    read_env(Path(".env"))
    from luft import home  # reads LUFT_HOME, so it comes after .env

    p = argparse.ArgumentParser(prog="luft", description="A private chess tutor on your own computer.")
    p.add_argument("--port", type=int, default=8011)
    p.add_argument("--lan", action="store_true", help="also answer other devices in your home network")
    p.add_argument("--https", action="store_true", help="use a self-signed certificate; phones only allow the microphone over https")
    p.add_argument("--no-browser", action="store_true")
    p.add_argument("--setup", action="store_true", help="download the models and stop")
    a = p.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)

    home.setup(print)
    if a.setup:
        return
    host = "0.0.0.0" if a.lan else "127.0.0.1"
    tls = home.certificate(lan_address()) if a.https else {}
    scheme = "https" if a.https else "http"
    url = f"{scheme}://localhost:{a.port}"
    print(f"\n  Maren is waiting at {url}" + (f"\n  In your home network: {scheme}://{lan_address()}:{a.port}" if a.lan and lan_address() else "") + "\n", file=sys.stderr)
    if not a.no_browser:
        threading.Timer(1.5, webbrowser.open, [url]).start()
    uvicorn.run("luft.app:app", host=host, port=a.port, log_level="warning", **tls)


if __name__ == "__main__":
    main()
