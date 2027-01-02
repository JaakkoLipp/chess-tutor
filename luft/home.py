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

# Speech out: Kokoro-82M (Apache-2.0), one small style file for each voice the club uses.
KOKORO = f"{HF}/onnx-community/Kokoro-82M-v1.0-ONNX/resolve/1939ad2a8e416c0acfeecc08a694d14ef25f2231"
DOWNLOADS["kokoro"] = Download("kokoro/model_quantized.onnx", f"{KOKORO}/onnx/model_quantized.onnx", "fbae9257e1e05ffc727e951ef9b9c98418e6d79f1c9b6b13bd59f5c9028a1478", 92, "Kokoro, the voices")
DOWNLOADS["kokoro-vocab"] = Download("kokoro/tokenizer.json", f"{KOKORO}/tokenizer.json", "77a02c8e164413299b4b4c403b14f8e0e1c1b727db4d46a09d6327b861060a34", 1, "Kokoro, its alphabet")
DOWNLOADS |= {
    f"kokoro-{name}": Download(f"kokoro/{name}.bin", f"{KOKORO}/voices/{name}.bin", sha256, 1, f"Kokoro, the voice {name}")
    for name, sha256 in {
        "af_bella": "f69d836209b78eb8c66e75e3cda491e26ea838a3674257e9d4e5703cbaf55c8b",
        "af_heart": "d583ccff3cdca2f7fae535cb998ac07e9fcb90f09737b9a41fa2734ec44a8f0b",
        "af_kore": "9be5221b6a941c04b561959b8ff0b06e809444dcc4ab7e75a7b23606f691819e",
        "af_nicole": "cd2191ab31b914ed7b318416b0e4440fdf392ddad9106a060819aa600a64f59a",
        "af_nova": "18778272caa0d0eebaea251c35fd635f038434f9eee5e691d02a174bd328414f",
        "af_river": "00a2bcf82b1d86e8f19902ede58c65ccf6c0e43b44b7d74fad54e5d8933c9c30",
        "af_sarah": "4409fbc125afabacc615d94db5398d847006a737b0247d6892b7a9a0007a2f0a",
        "af_sky": "4435255c9744f3f31659e0d714ab7689bf65d9e77ec1cce060f083912614f0b9",
        "am_eric": "e8b5be17edd1e3636901ce7598baafe2dc8dd8ff707a0c23bf9e461add7e2832",
        "am_fenrir": "c27989f741f7ee34d273a39d8a595cc0837d35f5ced9a29b7cc162614616df43",
        "am_liam": "52403be32fd047c6a44517cb0bcd6b134f2a18baa73e70ef41651e0eab921ade",
        "am_michael": "1d1f21dd8da39c30705cd4c75d039d265e9bc4a2a93ed09bc9e1b1225eb95ba1",
        "am_onyx": "da5d135b424164916d75a68ffb4c2abce3d7d5ccc82dd1ee6cf447ce286145e6",
        "am_puck": "fcf73c989033e9233e0b98713eca600c8c74dcc1614b37009d5450ff4a2274a0",
        "am_santa": "61150cf726ab6c5ed7a99f90a304f91f5a72c00c592e89ec94e5df11c319227a",
        "bf_alice": "08afa6ba24da61ea5e8efa139e5aadc938d83f0a6da5a900adaf763ac1da5573",
        "bf_emma": "669fe0647f9dd04fcab92f1439a40eeb4c8b4ab1f82e4996fe3d918ce4a63b73",
        "bf_isabella": "3754352c4aaa46d17f27654ab7518d65b62ad6163a0f55a5f4330c2da2c4e94f",
        "bf_lily": "5e0ee32ebe64a467124976b14e69590746f1c4ce41a12b587a50c862edfea335",
        "bm_daniel": "6b3194bbceffb746733cbc22c8f593dd44e401a71d53895a2dca891bc595a1e8",
        "bm_fable": "f889083196807b4adb15e9204252165f503b8d33d3982e681c52443c49d798f1",
        "bm_george": "c4b235a4c1f2cd3b939fed08b899ce9385638b763f7b73a59616c4fc9bd6c9bc",
    }.items()
}

# Speech in: NVIDIA Parakeet TDT 0.6B v2 (CC-BY-4.0) as 8-bit ONNX, and Silero (MIT) to tell speech from noise.
PARAKEET = f"{HF}/istupakov/parakeet-tdt-0.6b-v2-onnx/resolve/13288b36e8b7a7e90d46f10cae60d9c5ec7b1d45"
DOWNLOADS |= {
    f"parakeet-{name}": Download(f"parakeet/{name}", f"{PARAKEET}/{name}", sha256, mb, "Parakeet, the ears")
    for name, (mb, sha256) in {
        "encoder-model.int8.onnx": (636, "4aa078000b297e76b2620d1d07becfb1fd612971845fd3e27fcca35e9114d89d"),
        "decoder_joint-model.int8.onnx": (10, "097d6c656ab40d266b8030c369a4d836934cb7f3aaea7b8827a37784a1b6ee19"),
        "nemo128.onnx": (1, "52a876971ab68a567d3654ae5790234601146ca2808381204e00fdc5b99a3c07"),
        "config.json": (1, "eaab520009b972fb278a2ecdadb80661031aac7d14cda8b23b6a89eefe1ddd1c"),
        "vocab.txt": (1, "ec182b70dd42113aff6c5372c75cac58c952443eb22322f57bbd7f53977d497d"),
    }.items()
}
DOWNLOADS["vad"] = Download("silero_vad.onnx", f"{HF}/onnx-community/silero-vad/resolve/e71cae966052b992a7eca6b17738916ce0eca4ec/onnx/model.onnx", "a4a068cd6cf1ea8355b84327595838ca748ec29a25bc91fc82e6c299ccdc5808", 3, "Silero, hearing that someone speaks")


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
