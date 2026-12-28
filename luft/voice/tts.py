"""Speech out: Kokoro-82M (8-bit ONNX) on the CPU, with espeak-ng turning words into phonemes.

Everyone at the club has their own voice: a voice from the model, or a blend of two, and their own tempo.
"""

from __future__ import annotations

import asyncio
import hashlib
import io
import json
import os
import re
import threading
import wave
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from .. import home
from .speech_text import for_speech

RATE = 24000
CACHE_BYTES = 100_000_000
MAX_TOKENS = 500  # the model takes 510 phonemes at a time
MODEL = "kokoro"
A = "\x00"  # stands for the file letter "a", which espeak would otherwise read as the article


@dataclass(frozen=True)
class Voice:
    blend: tuple[tuple[str, float], ...]  # (model voice, share)
    speed: float = 1.0


def _v(name: str, speed: float = 1.0, mix: str = "", share: float = 0.0) -> Voice:
    return Voice(((name, 1 - share), (mix, share)) if mix else ((name, 1.0),), speed)


# The first voice of a blend decides the accent: names starting with "b" are British.
VOICES: dict[str, Voice] = {
    # A blend of a British and a lower American voice: lower than either alone would read as older, and it stays clear.
    "maren": _v("bf_emma", 0.85, "af_kore", 0.4),
    "pekka": _v("am_santa", 0.86),
    "rosa": _v("af_bella", 1.08),
    "tomasz": _v("am_michael", 0.92),
    "ines": _v("af_kore", 1.0),
    "kwame": _v("am_onyx", 0.9),
    "birgit": _v("bf_isabella", 0.94),
    "anton": _v("bm_daniel", 0.88),
    "leila": _v("af_nova", 1.1),
    "sorin": _v("am_fenrir", 0.95, "am_santa", 0.3),
    "mei": _v("af_river", 0.9),
    "locksmith": _v("af_sarah", 0.86),
    "magpie": _v("am_puck", 1.07),
    "juggler": _v("am_liam", 1.06, "af_sky", 0.5),
    "tailor": _v("bm_george", 0.9),
    "fencer": _v("bf_alice", 1.03),
    "whisperer": _v("af_nicole", 0.95),
    "accountant": _v("am_eric", 0.96),
    "auctioneer": _v("bm_fable", 1.25),
    "gardener": _v("bf_lily", 0.84),
}

PARTS = tuple(sorted({name for v in VOICES.values() for name, _ in v.blend}))
DOWNLOADS = (MODEL, "kokoro-vocab", *(f"kokoro-{p}" for p in PARTS))


def threads() -> int:
    return min(4, os.cpu_count() or 1)


class Speaker:
    def __init__(self) -> None:
        self._session = None
        self._vocab: dict[str, int] = {}
        self._styles: dict[str, np.ndarray] = {}
        self._lock = threading.Lock()  # espeak keeps global state, and loading must happen once
        # One clip at a time, in the order asked: the first beat is ready first.
        self._queue = ThreadPoolExecutor(1, "voice")

    @property
    def ready(self) -> bool:
        return self._session is not None

    def load(self) -> None:
        with self._lock:
            if self._session is not None:
                return
            import espeakng_loader
            import onnxruntime as ort
            from phonemizer.backend.espeak.wrapper import EspeakWrapper

            EspeakWrapper.set_library(espeakng_loader.get_library_path())
            EspeakWrapper.set_data_path(espeakng_loader.get_data_path())
            self._vocab = json.loads(home.fetch("kokoro-vocab").read_text(encoding="utf-8"))["model"]["vocab"]
            parts = {p: np.fromfile(home.fetch(f"kokoro-{p}"), np.float32).reshape(-1, 256) for p in PARTS}
            self._styles = {who: sum(share * parts[p] for p, share in v.blend) for who, v in VOICES.items()}
            options = ort.SessionOptions()
            options.intra_op_num_threads = threads()
            # Idle threads must not spin: Stockfish and the opponent want these cores too.
            options.add_session_config_entry("session.intra_op.allow_spinning", "0")
            self._session = ort.InferenceSession(str(home.fetch(MODEL)), options, providers=["CPUExecutionProvider"])

    def voices(self) -> list[str]:
        return list(VOICES)

    def say(self, text: str, voice: str = "maren", pace: float = 1.0) -> bytes:
        """A WAV file (mono, 16-bit). `pace` above 1 is faster."""
        self.load()
        who = voice if voice in VOICES else "maren"
        spec = VOICES[who]
        speed = float(np.clip(spec.speed * pace, 0.5, 2.0))
        lang = "en-gb" if spec.blend[0][0].startswith("b") else "en-us"
        pieces = [np.zeros(0, np.float32)]
        for chunk in _chunks(self._phonemes(for_speech(text, letter_a=A), lang)):
            ids = [self._vocab[p] for p in chunk if p in self._vocab]
            if not ids:
                continue
            style = self._styles[who][len(ids) - 1][None]  # the model has one style vector per length
            feed = {"input_ids": np.array([[0, *ids, 0]], np.int64), "style": style.astype(np.float32),
                    "speed": np.array([speed], np.float32)}
            pieces.append(_trim(self._session.run(None, feed)[0].squeeze()))
        return to_wav(np.concatenate(pieces))

    async def clip(self, text: str, voice: str = "maren", pace: float = 1.0) -> bytes:
        """`say` off the event loop, remembered on disk."""
        return await asyncio.get_running_loop().run_in_executor(self._queue, self._cached, text, voice, pace)

    def _cached(self, text: str, voice: str, pace: float) -> bytes:
        spec = VOICES.get(voice, VOICES["maren"])
        key = hashlib.sha256(f"1|{spec}|{pace:.2f}|{for_speech(text)}".encode()).hexdigest()[:32]
        path = home.HOME / "voice" / f"{key}.wav"
        if path.exists():
            path.touch()
            return path.read_bytes()
        data = self.say(text, voice, pace)
        path.parent.mkdir(parents=True, exist_ok=True)
        part = path.with_suffix(".part")
        part.write_bytes(data)
        part.replace(path)
        _prune(path.parent, CACHE_BYTES)
        return data

    def _phonemes(self, spoken: str, lang: str) -> str:
        import phonemizer

        with self._lock:
            parts = [phonemizer.phonemize(p, lang, preserve_punctuation=True, with_stress=True).strip() if p.strip() else ""
                     for p in spoken.split(A)]
        return re.sub(r" +(?=[,.!?;:…])", "", " ˈeɪ ".join(parts)).strip()


def _chunks(phonemes: str) -> list[str]:
    """Split at sentence ends, then at spaces, so that no piece is longer than the model accepts."""
    out: list[str] = []
    for sentence in re.split(r"(?<=[.!?…]) ", phonemes):
        while len(sentence) > MAX_TOKENS:
            cut = sentence.rfind(" ", 0, MAX_TOKENS)
            cut = cut if cut > 0 else MAX_TOKENS
            out.append(sentence[:cut])
            sentence = sentence[cut:].strip()
        if out and len(out[-1]) + len(sentence) < MAX_TOKENS:
            out[-1] = f"{out[-1]} {sentence}"
        else:
            out.append(sentence)
    return out


def _trim(audio: np.ndarray, keep: float = 0.08) -> np.ndarray:
    """Cut the dead air the model leaves at both ends, keeping a breath."""
    loud = np.flatnonzero(np.abs(audio) > 0.01)
    if not len(loud):
        return audio[:0]
    pad = int(keep * RATE)
    return audio[max(0, loud[0] - pad): loud[-1] + pad]


def to_wav(audio: np.ndarray, rate: int = RATE) -> bytes:
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes((np.clip(audio, -1, 1) * 32767).astype("<i2").tobytes())
    return buffer.getvalue()


def _prune(folder: Path, limit: int) -> None:
    """Drop the clips used longest ago until the folder fits."""
    files = sorted(folder.glob("*.wav"), key=lambda p: p.stat().st_mtime, reverse=True)
    total = 0
    for f in files:
        total += f.stat().st_size
        if total > limit:
            f.unlink(missing_ok=True)
