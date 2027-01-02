"""Do all 64 squares and the piece names come out right in Maren's voice? Transcribe them back and see.

    python squares.py <models-dir>      (needs the Kokoro files, Parakeet, and onnx-asr)
"""

import io
import re
import sys
import wave
from pathlib import Path

import numpy as np

sys.path[:0] = [str(Path(__file__).parent), str(Path(__file__).resolve().parents[2])]
from asr import chess_items  # noqa: E402
from stt_bench import to16k  # noqa: E402

from luft import home  # noqa: E402
from luft.voice import tts  # noqa: E402

PIECES = ["king", "queen", "rook", "bishop", "knight", "pawn"]
CARRIERS = ["Put your finger on {}.", "Look at {} for a moment.", "The {} is where it starts."]


def main(models: Path) -> None:
    import onnx_asr

    root = models / "Kokoro-82M-v1.0-ONNX"
    home.fetch = lambda n: root / ("onnx/model_quantized.onnx" if n == "kokoro" else "tokenizer.json" if n == "kokoro-vocab" else f"voices/{n[7:]}.bin")
    speaker = tts.Speaker()
    speaker.load()
    asr = onnx_asr.load_model("nemo-parakeet-tdt-0.6b-v2", str(models / "parakeet-tdt-0.6b-v2-onnx"), quantization="int8")

    def heard(text: str) -> str:
        with wave.open(io.BytesIO(speaker.say(text))) as w:
            audio = np.frombuffer(w.readframes(w.getnframes()), "<i2").astype(np.float32) / 32768
        return asr.recognize(to16k(audio, w.getframerate()))

    cases = [(f"{f}{r}", CARRIERS[(i + r) % 3].format(f"{f}{r}")) for i, f in enumerate("abcdefgh") for r in range(1, 9)]
    cases += [(p, c.format(p)) for p in PIECES for c in ("Your {} is loose.", "Which {} do you mean?", "Move the {}.")]
    def same(out: str) -> str:  # words that sound identical, or nearly: the recogniser cannot tell them apart
        return re.sub(r"\bnight\b", "knight", re.sub(r"\brock\b", "rook", out, flags=re.I), flags=re.I)

    results = [(text, heard(text)) for _, text in cases]
    strict = sum(chess_items(out) == chess_items(text) for text, out in results)
    bad = [(text, out) for text, out in results if chess_items(same(out)) != chess_items(text)]
    for text, out in bad:
        print(f"  said: {text!r}  heard: {out!r}")
    print(f"squares and pieces: {strict}/{len(cases)} came back as written, {len(cases) - len(bad)}/{len(cases)} counting homophones")


if __name__ == "__main__":
    main(Path(sys.argv[1]))
