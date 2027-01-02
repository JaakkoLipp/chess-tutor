"""Speech in: Parakeet (8-bit ONNX) writes down what was said; Silero first decides whether anyone spoke at all.

A recogniser asked to transcribe a fan or a chair will sometimes invent a word, and the tutor would answer it.
"""

from __future__ import annotations

import asyncio
import os
import threading
from concurrent.futures import ThreadPoolExecutor

import numpy as np

from .. import home
from .speech_text import from_speech

RATE = 16000
FRAME, CONTEXT = 512, 64  # what Silero reads at a time, at 16 kHz
SPEECH = 0.5
PARTS = tuple(name for name in home.DOWNLOADS if name.startswith("parakeet-"))
DOWNLOADS = (*PARTS, "vad")


def threads() -> int:
    return min(4, os.cpu_count() or 1)


class Listener:
    def __init__(self) -> None:
        self._model = None
        self._vad = None
        self._lock = threading.Lock()
        self._queue = ThreadPoolExecutor(1, "hear")

    @property
    def ready(self) -> bool:
        return self._model is not None

    def load(self) -> None:
        with self._lock:
            if self._model is not None:
                return
            import onnx_asr
            import onnxruntime as ort

            options = ort.SessionOptions()
            options.intra_op_num_threads = threads()
            # Idle threads must not spin: Stockfish and the opponent want these cores too.
            options.add_session_config_entry("session.intra_op.allow_spinning", "0")
            folder = [home.fetch(name) for name in PARTS][0].parent
            self._vad = ort.InferenceSession(str(home.fetch("vad")), options, providers=["CPUExecutionProvider"])
            self._model = onnx_asr.load_model("nemo-parakeet-tdt-0.6b-v2", folder, quantization="int8",
                                              sess_options=options, providers=["CPUExecutionProvider"])

    def transcribe(self, pcm16_16khz_mono: bytes) -> str:
        """What was said, with squares written as "f3". Silence and noise give ""."""
        audio = np.frombuffer(pcm16_16khz_mono[: len(pcm16_16khz_mono) // 2 * 2], "<i2").astype(np.float32) / 32768
        if len(audio) < RATE // 5:
            return ""
        self.load()
        if not self._spoken(audio):
            return ""
        return from_speech(self._model.recognize(audio, sample_rate=RATE).strip())

    async def listen(self, pcm: bytes) -> str:
        return await asyncio.get_running_loop().run_in_executor(self._queue, self.transcribe, pcm)

    def _spoken(self, audio: np.ndarray) -> bool:
        """At least a short syllable's worth of frames that sound like a voice."""
        state = np.zeros((2, 1, 128), np.float32)
        context = np.zeros(CONTEXT, np.float32)
        voiced = 0
        for start in range(0, len(audio), FRAME):
            frame = audio[start:start + FRAME]
            frame = np.pad(frame, (0, FRAME - len(frame))).astype(np.float32)
            probability, state = self._vad.run(None, {"input": np.concatenate([context, frame])[None], "state": state,
                                                      "sr": np.array(RATE, np.int64)})
            context = frame[-CONTEXT:]
            voiced += float(probability[0, 0]) > SPEECH
            if voiced >= 4:  # about an eighth of a second
                return True
        return False
