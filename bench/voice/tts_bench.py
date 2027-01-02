"""Compare speech output engines on this machine. Run in a scratch environment that has the candidates installed:

    python tts_bench.py synth <engine> <models-dir> <out-dir>     # one engine per process, so memory is its own
    python tts_bench.py score <models-dir> <out-dir> <engine>...  # WER (Parakeet) and naturalness (UTMOS)

<models-dir> holds one Hugging Face snapshot per folder, named after the repository.
"""

import json
import os
import resource
import sys
import time
from pathlib import Path

import numpy as np
import onnxruntime as ort

sys.path[:0] = [str(Path(__file__).parent), str(Path(__file__).resolve().parents[2])]
from sentences import TEN_WORDS, TUTOR  # noqa: E402

from luft.voice.speech_text import for_speech  # noqa: E402

THREADS = 2
_Session = ort.InferenceSession


def _two_threads(path, sess_options=None, *args, **kwargs):
    """Every library builds its own session; this holds them all to the same budget."""
    so = sess_options or ort.SessionOptions()
    so.intra_op_num_threads, so.inter_op_num_threads = THREADS, 1
    return _Session(path, so, *args, **kwargs)


ort.InferenceSession = _two_threads


def kokoro(models: Path, file: str, voice: str = "af_heart"):
    from kokoro_onnx import Kokoro

    root = models / "Kokoro-82M-v1.0-ONNX"
    style = np.fromfile(root / f"voices/{voice}.bin", np.float32).reshape(-1, 1, 256)
    np.savez("/tmp/_voices.npz", x=style[:1])
    vocab = json.loads((root / "tokenizer.json").read_text())["model"]["vocab"]
    k = Kokoro.from_session(ort.InferenceSession(str(root / "onnx" / file)), "/tmp/_voices.npz", vocab_config={"vocab": vocab})
    lang = "en-gb" if voice.startswith("b") else "en-us"

    def say(text):
        return k.create(text, voice=style, speed=1.0, lang=lang)

    return say, [root / "onnx" / file, root / f"voices/{voice}.bin"]


def supertonic(models: Path, steps: int, voice: str = "F3"):
    from supertonic import TTS

    root = models / "supertonic-3"
    tts = TTS(model_dir=root, auto_download=False, intra_op_num_threads=THREADS, inter_op_num_threads=1)
    style = tts.get_voice_style(voice)

    def say(text):
        wav, _ = tts.synthesize(text, style, total_steps=steps, lang="en")
        return wav.squeeze(), tts.sample_rate

    return say, list((root / "onnx").iterdir())


def kitten(models: Path, folder: str, voice: str = "expr-voice-2-f"):
    from kittentts import KittenTTS

    root = models / folder
    model = next(root.glob("*.onnx"))
    k = KittenTTS(str(model), str(root / "voices.npz"))
    # Version 0.8 keeps one style vector per text length in each voice.
    table = k._voices[voice]

    def say(text):
        k._voices = {voice: table[min(len(text), len(table) - 1)][None]}
        return k.generate(text, voice=voice, speed=1.0).squeeze()[:-5000], 24000

    return say, [model, root / "voices.npz"]


def piper(models: Path, name: str):
    from piper import PiperVoice

    model = next((models / "piper-voices").rglob(f"{name}.onnx"))
    v = PiperVoice.load(model)

    def say(text):
        chunks = list(v.synthesize(text))
        return np.concatenate([c.audio_float_array for c in chunks]), chunks[0].sample_rate

    return say, [model]


def pocket(models: Path):
    root = models / "pocket-tts-onnx"
    sys.path.insert(0, str(root))
    from pocket_tts_onnx import PocketTTSOnnx

    tts = PocketTTSOnnx(models_dir=str(root / "onnx"), device="cpu")
    voice = str(root / "reference_sample.wav")

    def say(text):
        return tts.generate(text, voice=voice), tts.sample_rate

    return say, [p for p in (root / "onnx/english_2026-04").glob("*") if "int8" in p.name or p.suffix != ".onnx"]


ENGINES = {
    "kokoro-fp32": lambda m: kokoro(m, "model.onnx"),
    "kokoro-fp16": lambda m: kokoro(m, "model_fp16.onnx"),
    "kokoro-int8": lambda m: kokoro(m, "model_quantized.onnx"),
    "kokoro-q8f16": lambda m: kokoro(m, "model_q8f16.onnx"),
    "supertonic3-5": lambda m: supertonic(m, 5),
    "supertonic3-8": lambda m: supertonic(m, 8),
    "kitten-mini": lambda m: kitten(m, "kitten-tts-mini-0.8"),
    "kitten-nano": lambda m: kitten(m, "kitten-tts-nano-0.8-fp32"),
    "piper-lessac": lambda m: piper(m, "en_US-lessac-medium"),
    "piper-cori": lambda m: piper(m, "en_GB-cori-high"),
    "piper-ryan": lambda m: piper(m, "en_US-ryan-high"),
    "pocket-int8": pocket,
}


def rss_mb() -> float:
    return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024


def synth(engine: str, models: Path, out: Path) -> None:
    import soundfile as sf

    before, t0 = rss_mb(), time.perf_counter()
    say, files = ENGINES[engine](models)
    say("Ready.")
    load = time.perf_counter() - t0
    firsts = []
    for _ in range(3):
        t0 = time.perf_counter()
        say(for_speech(TEN_WORDS))
        firsts.append(time.perf_counter() - t0)
    folder = out / engine
    folder.mkdir(parents=True, exist_ok=True)
    spent = seconds = 0.0
    for i, text in enumerate(TUTOR):
        t0 = time.perf_counter()
        wav, sr = say(for_speech(text))
        spent += time.perf_counter() - t0
        seconds += len(wav) / sr
        sf.write(folder / f"{i:02d}.wav", wav, sr, subtype="PCM_16")
    result = {
        "engine": engine, "load_s": round(load, 2), "first_audio_ms": round(1000 * float(np.median(firsts))),
        "rtf": round(spent / seconds, 3), "rss_mb": round(rss_mb() - before),
        "size_mb": round(sum(f.stat().st_size for f in files) / 1e6), "load_average": os.getloadavg()[0],
    }
    (folder / "speed.json").write_text(json.dumps(result))
    print(json.dumps(result), flush=True)


def pitch(wav: np.ndarray, sr: int) -> np.ndarray:
    """Autocorrelation pitch track of the voiced frames, in semitones. Crude, but the same for every engine."""
    size, hop = int(0.04 * sr), int(0.01 * sr)
    out = []
    for a in range(0, len(wav) - size, hop):
        x = wav[a:a + size] - wav[a:a + size].mean()
        if np.sqrt((x * x).mean()) < 0.02:
            continue
        spec = np.fft.rfft(x, 2 * size)
        ac = np.fft.irfft(spec * np.conj(spec))[:size]
        lo, hi = int(sr / 400), int(sr / 70)
        lag = lo + int(np.argmax(ac[lo:hi]))
        if ac[lag] > 0.45 * ac[0]:
            out.append(12 * np.log2(sr / lag / 55))
    return np.array(out)


def to16k(wav: np.ndarray, sr: int) -> np.ndarray:
    n = int(len(wav) * 16000 / sr)
    spec = np.fft.rfft(wav)
    return (np.fft.irfft(spec[: n // 2 + 1], n) * n / len(wav)).astype(np.float32)


def score(models: Path, out: Path, engines: list[str]) -> None:
    import onnx_asr
    import soundfile as sf
    from asr import survival, wer

    so = ort.SessionOptions()
    asr = onnx_asr.load_model("nemo-parakeet-tdt-0.6b-v2", str(models / "parakeet-tdt-0.6b-v2-onnx"), quantization="int8", sess_options=so)
    mos_model = ort.InferenceSession(str(models / "utmos-onnx/utmos22_strong.onnx"))
    for engine in engines:
        pairs, moses, spreads, pauses, rates = [], [], [], [], []
        for i, text in enumerate(TUTOR):
            wav, sr = sf.read(out / engine / f"{i:02d}.wav", dtype="float32")
            wav = np.pad(wav, (0, max(0, sr // 5 - len(wav))))  # an engine that said nothing scores as silence
            w16 = to16k(wav, sr)
            pairs.append((text, asr.recognize(w16)))
            moses.append(float(mos_model.run(None, {"wave": w16[None]})[0][0]))
            f0 = pitch(wav, sr)
            if len(f0) > 10:
                spreads.append(float(np.percentile(f0, 90) - np.percentile(f0, 10)))
            hop = sr // 50
            loud = np.array([np.sqrt((wav[a:a + hop] ** 2).mean()) for a in range(0, len(wav) - hop, hop)]) > 0.01
            voiced = np.flatnonzero(loud)
            pauses.append(float((~loud[voiced[0]:voiced[-1]]).mean()) if len(voiced) > 1 else 0.0)
            rates.append(len(for_speech(text).split()) / (len(wav) / sr) * 60)
        result = {
            "engine": engine, "wer": round(wer(pairs), 3), "chess_ok": round(survival(pairs), 3),
            "utmos": round(float(np.mean(moses)), 2), "utmos_min": round(min(moses), 2),
            "pitch_range_st": round(float(np.mean(spreads)), 1), "pause_share": round(float(np.mean(pauses)), 3),
            "words_per_min": round(float(np.mean(rates))),
        }
        (out / engine / "score.json").write_text(json.dumps(result))
        (out / engine / "heard.txt").write_text("".join(f"{r}\t{h}\n" for r, h in pairs))
        print(json.dumps(result), flush=True)


if __name__ == "__main__":
    mode, *rest = sys.argv[1:]
    if mode == "synth":
        synth(rest[0], Path(rest[1]), Path(rest[2]))
    else:
        score(Path(rest[0]), Path(rest[1]), rest[2:])
