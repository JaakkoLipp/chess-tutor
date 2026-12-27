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


HF = "https://huggingface.co"
DOWNLOADS: dict[str, Download] = {
    # Community ONNX conversion of the official Maia-3 weights (CSSLab, AGPL-3.0). Pinned by hash.
    "maia": Download("maia3_23m.onnx", f"{HF}/cemoss17/maia3-onnx/resolve/main/maia3_23m.onnx", "6d3431354b6ff7487da940dc60e166dc29bb3d16b5b5a6302f8f62862d27080f", 93, "Maia-3 23M, the opponents"),
    "maia-large": Download("maia3_79m.onnx", f"{HF}/cemoss17/maia3-onnx/resolve/main/maia3_79m.onnx", "49396a696aca6c7be1e691b0ccf4f878adeb3b97c57084c01527c529c3077a35", 314, "Maia-3 79M, slightly more human, slower"),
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
