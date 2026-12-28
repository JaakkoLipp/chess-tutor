"""Where things live, and how the models get there.

Everything personal or downloaded sits in one folder (LUFT_HOME, default ./data): the database, the models, the audio.
"""

from __future__ import annotations

import hashlib
import os
import platform
import shutil
from dataclasses import dataclass
from pathlib import Path

import httpx

HOME = Path(os.environ.get("LUFT_HOME", "data")).resolve()
MODELS = HOME / "models"


@dataclass(frozen=True)
class Download:
    path: str  # below MODELS
    url: str
    sha256: str
    mb: int
    what: str
    needed: bool = True  # fetched on the first start; the others only when they are asked for


HF = "https://huggingface.co"
DOWNLOADS: dict[str, Download] = {
    # Community ONNX conversion of the official Maia-3 weights (CSSLab, AGPL-3.0). Pinned by hash.
    "maia": Download("maia3_23m.onnx", f"{HF}/cemoss17/maia3-onnx/resolve/main/maia3_23m.onnx", "6d3431354b6ff7487da940dc60e166dc29bb3d16b5b5a6302f8f62862d27080f", 93, "Maia-3 23M, the opponents"),
    "maia-large": Download("maia3_79m.onnx", f"{HF}/cemoss17/maia3-onnx/resolve/main/maia3_79m.onnx", "49396a696aca6c7be1e691b0ccf4f878adeb3b97c57084c01527c529c3077a35", 314, "Maia-3 79M, slightly more human, slower", needed=False),
}


def fetch(name: str, progress=None) -> Path:
    """Return the local file, downloading it once. The hash is checked before the file is trusted."""
    d = DOWNLOADS[name]
    target = MODELS / d.path
    if target.exists():
        return target
    target.parent.mkdir(parents=True, exist_ok=True)
    part, digest, done = target.with_suffix(target.suffix + ".part"), hashlib.sha256(), 0
    with httpx.stream("GET", d.url, follow_redirects=True, timeout=60) as r, open(part, "wb") as f:
        r.raise_for_status()
        total = int(r.headers.get("content-length", 0)) or d.mb * 1_000_000
        for chunk in r.iter_bytes(1 << 20):
            f.write(chunk); digest.update(chunk); done += len(chunk)
            if progress:
                progress(name, done, total)
    if d.sha256 and digest.hexdigest() != d.sha256:
        part.unlink()
        raise RuntimeError(f"{d.what}: the download does not match its checksum. Try again.")
    part.rename(target)
    return target


def stockfish() -> str:
    """The Stockfish to use: LUFT_STOCKFISH, one we downloaded, or one that is installed."""
    exe = "stockfish.exe" if platform.system() == "Windows" else "stockfish"
    for c in (os.environ.get("LUFT_STOCKFISH"), MODELS / exe, shutil.which("stockfish"), "/usr/games/stockfish", "/opt/homebrew/bin/stockfish"):
        if c and Path(c).exists():
            return str(c)
    raise RuntimeError("Stockfish is missing. Install it (for example `apt install stockfish` or `brew install stockfish`) or set LUFT_STOCKFISH.")


def setup(say=lambda text: None) -> None:
    """Fetch everything the app needs and does not have yet. Says what it is doing, because the first time takes a while."""
    stockfish()
    for name, d in DOWNLOADS.items():
        if d.needed and not (MODELS / d.path).exists():
            say(f"Fetching {d.what} ({d.mb} MB) ...")
            fetch(name)


def certificate(address: str | None) -> dict:
    """A self-signed certificate for this computer, made once. Phones need https before they allow the microphone."""
    key, cert = HOME / "tls" / "key.pem", HOME / "tls" / "cert.pem"
    if not cert.exists():
        import datetime
        import ipaddress

        from cryptography import x509
        from cryptography.hazmat.primitives import hashes, serialization
        from cryptography.hazmat.primitives.asymmetric import ec
        from cryptography.x509.oid import NameOID

        private = ec.generate_private_key(ec.SECP256R1())
        name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "Luft")])
        names: list = [x509.DNSName("localhost"), x509.IPAddress(ipaddress.ip_address("127.0.0.1"))]
        if address:
            names.append(x509.IPAddress(ipaddress.ip_address(address)))
        now = datetime.datetime.now(datetime.UTC)
        built = (x509.CertificateBuilder().subject_name(name).issuer_name(name).public_key(private.public_key()).serial_number(x509.random_serial_number())
                 .not_valid_before(now - datetime.timedelta(days=1)).not_valid_after(now + datetime.timedelta(days=825))
                 .add_extension(x509.SubjectAlternativeName(names), critical=False).sign(private, hashes.SHA256()))
        cert.parent.mkdir(parents=True, exist_ok=True)
        key.write_bytes(private.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()))
        key.chmod(0o600)
        cert.write_bytes(built.public_bytes(serialization.Encoding.PEM))
    return {"ssl_keyfile": str(key), "ssl_certfile": str(cert)}
