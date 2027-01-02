"""Speech on this computer: Maren and the club members talk, and the student is heard.

`Voice` is what the app holds. It is cheap to make; if the model files are there it warms them up in the background,
and if they are not (`python -m luft --setup` fetches them) `ready` is False and the app carries on in text.
"""

from __future__ import annotations

import importlib.util
import logging
import threading

import numpy as np

from .. import home

log = logging.getLogger(__name__)


class Voice:
    def __init__(self, warm: bool = True) -> None:
        self._speaker = self._listener = None
        self._errors: dict[str, str] = {}
        self._loading: set[str] = set()
        try:
            from .stt import Listener
            from .tts import Speaker

            self._speaker, self._listener = Speaker(), Listener()
        except ImportError as e:
            self._errors = {"speak": str(e), "listen": str(e)}
        if warm and self._speaker:
            threading.Thread(target=self._warm, name="voice-warm", daemon=True).start()

    def _parts(self) -> dict:
        if not self._speaker:
            return {"speak": (None, (), ()), "listen": (None, (), ())}
        from . import stt, tts

        return {"speak": (self._speaker, tts.DOWNLOADS, ("phonemizer", "espeakng_loader")),
                "listen": (self._listener, stt.DOWNLOADS, ("onnx_asr",))}

    def _missing(self, downloads: tuple[str, ...], libraries: tuple[str, ...]) -> list[str]:
        files = [home.DOWNLOADS[n].path for n in downloads if not (home.MODELS / home.DOWNLOADS[n].path).exists()]
        return files + [lib for lib in libraries if importlib.util.find_spec(lib) is None]

    def _usable(self, side: str) -> bool:
        engine, downloads, libraries = self._parts()[side]
        return engine is not None and side not in self._errors and not self._missing(downloads, libraries)

    def _warm(self) -> None:
        for side in ("speak", "listen"):
            if not self._usable(side):
                continue
            self._loading.add(side)
            try:
                self._parts()[side][0].load()
            except Exception as e:  # a broken model file must not take the board down with it
                log.warning("voice (%s) did not load: %s", side, e)
                self._errors[side] = str(e)
            finally:
                self._loading.discard(side)

    @property
    def ready(self) -> bool:
        """Can the tutor be heard? Models that are still warming up count: a clip waits for them."""
        return self._usable("speak")

    def status(self) -> dict:
        out = {}
        for side, (engine, downloads, libraries) in self._parts().items():
            missing = self._missing(downloads, libraries)
            why = self._errors.get(side) or ("The speech files are missing. Start Luft again while this computer is online, and it fetches them." if missing else "")
            out[side] = {"ready": self._usable(side), "loading": side in self._loading, "loaded": bool(engine and engine.ready),
                         "missing": missing, "why": why}
        return out

    async def clip(self, text: str, who: str = "maren", pace: float = 1.0) -> tuple[bytes, str]:
        """The sentence as sound, and its MIME type."""
        if not self.ready:
            raise RuntimeError("Speech is not set up.")
        return await self._speaker.clip(text, who, pace), "audio/wav"

    async def hear(self, pcm16: bytes, rate: int = 16000) -> str:
        """What the student said, or "" when nobody spoke (or speech input is not set up)."""
        if not self._usable("listen"):
            return ""
        if rate != 16000:
            pcm16 = _resample(pcm16, rate)
        return await self._listener.listen(pcm16)


def _resample(pcm16: bytes, rate: int) -> bytes:
    """To 16 kHz, cutting what would fold back as noise."""
    audio = np.frombuffer(pcm16[: len(pcm16) // 2 * 2], "<i2").astype(np.float64)
    n = int(len(audio) * 16000 / rate) if 8000 <= rate <= 192000 else 0
    if not n:
        return b""
    spectrum = np.fft.rfft(audio)[: n // 2 + 1]
    spectrum = np.pad(spectrum, (0, n // 2 + 1 - len(spectrum)))
    return np.clip(np.fft.irfft(spectrum, n) * n / len(audio), -32768, 32767).astype("<i2").tobytes()
