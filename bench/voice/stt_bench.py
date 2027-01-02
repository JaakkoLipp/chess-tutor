"""Compare speech input engines on chess talk spoken by synthetic voices.

    python stt_bench.py build <models-dir> <set-dir>            # every utterance, three speakers, clean and noisy
    python stt_bench.py run <engine> <models-dir> <set-dir>     # WER, squares-and-pieces survival, time, memory

Speakers are model voices: American and British, foreign-language voices reading English, non-native speakers from
a Piper voice trained on them, and a rough Finnish accent made by swapping sounds. None of this replaces a person.
"""

import io
import json
import resource
import sys
import time
import wave
from pathlib import Path

import numpy as np
import onnxruntime as ort

sys.path[:0] = [str(Path(__file__).parent), str(Path(__file__).resolve().parents[2])]
from asr import survival, wer  # noqa: E402
from utterances import UTTERANCES  # noqa: E402

from luft.voice.speech_text import for_speech, from_speech  # noqa: E402

THREADS = 2
ENGLISH = ["af_heart", "am_michael", "bf_emma", "bm_george", "af_nova", "am_puck", "bm_fable", "af_sky"]
FOREIGN = ["ff_siwis", "if_sara", "im_nicola", "em_alex", "pf_dora", "hm_omega"]
# Sounds a Finnish speaker tends to swap: no w, th, z, sh or voiced stops at the start of a word.
FINNISH = str.maketrans({"θ": "t", "ð": "d", "w": "v", "z": "s", "ʒ": "s", "ʃ": "s", "b": "p", "ɹ": "r", "ʧ": "s", "ʤ": "j"})


def to16k(wav: np.ndarray, sr: int) -> np.ndarray:
    n = int(len(wav) * 16000 / sr)
    spec = np.fft.rfft(wav)
    return (np.fft.irfft(spec[: n // 2 + 1], n) * n / len(wav)).astype(np.float32)


def noisy(clean: np.ndarray, snr_db: float, rng: np.random.Generator) -> np.ndarray:
    """A room: low rumble and hiss under the voice."""
    spec = np.fft.rfft(rng.standard_normal(len(clean)))
    noise = np.fft.irfft(spec / np.sqrt(np.arange(1, len(spec) + 1)), len(clean))
    noise += 0.2 * noise.std() * rng.standard_normal(len(clean))
    level = np.sqrt((clean[np.abs(clean) > 0.02] ** 2).mean() / (noise**2).mean() / 10 ** (snr_db / 10))
    return np.clip(clean + level * noise, -1, 1).astype(np.float32)


def build(models: Path, out: Path) -> None:
    from piper import PiperVoice, SynthesisConfig

    from luft import home
    from luft.voice import tts

    root = models / "Kokoro-82M-v1.0-ONNX"
    home.fetch = lambda n: root / ("onnx/model_quantized.onnx" if n == "kokoro" else "tokenizer.json" if n == "kokoro-vocab" else f"voices/{n[7:]}.bin")
    tts.threads = lambda: THREADS
    tts.VOICES.update({name: tts._v(name) for name in ENGLISH + FOREIGN})
    tts.PARTS = tuple(sorted({p for v in tts.VOICES.values() for p, _ in v.blend}))
    speaker = tts.Speaker()
    speaker.load()
    l2 = PiperVoice.load(next((models / "piper-voices").rglob("en_US-l2arctic-medium.onnx")))
    english_phonemes = speaker._phonemes

    def kokoro(text: str, voice: str, speed: float, accent: bool) -> tuple[np.ndarray, int]:
        speaker._phonemes = (lambda t, lang: english_phonemes(t, lang).translate(FINNISH)) if accent else english_phonemes
        with wave.open(io.BytesIO(speaker.say(text, voice, speed))) as w:
            return np.frombuffer(w.readframes(w.getnframes()), "<i2").astype(np.float32) / 32768, w.getframerate()

    out.mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(7)
    meta = []
    for i, text in enumerate(UTTERANCES):
        for j, kind in enumerate(["english", ["foreign", "finnish"][i % 2], "l2"]):
            speed = float(rng.uniform(0.85, 1.2))
            if kind == "l2":
                config = SynthesisConfig(speaker_id=int(rng.integers(l2.config.num_speakers)), length_scale=1 / speed)
                chunks = list(l2.synthesize(for_speech(text), config))
                wav, sr = np.concatenate([c.audio_float_array for c in chunks]), chunks[0].sample_rate
                voice = f"l2arctic-{config.speaker_id}"
            else:
                pool = FOREIGN if kind == "foreign" else ENGLISH
                voice = pool[(i + j) % len(pool)]
                wav, sr = kokoro(text, voice, speed, kind == "finnish")
            clean = np.pad(to16k(wav, sr), 3200)
            snr = [15, 10, 5][(i + j) % 3]
            for name, audio in (("clean", clean), ("noisy", noisy(clean, snr, rng))):
                file = f"{name}-{i:02d}-{j}.pcm"
                (audio * 32767).astype("<i2").tofile(out / file)
                meta.append({"file": file, "text": text, "set": name, "kind": kind, "voice": voice})
    (out / "set.json").write_text(json.dumps(meta))
    print(len(meta), "clips")


def engine(name: str, models: Path):
    so = ort.SessionOptions()
    so.intra_op_num_threads = THREADS
    if name.startswith("parakeet"):
        import onnx_asr

        model = onnx_asr.load_model("nemo-parakeet-tdt-0.6b-v2", str(models / "parakeet-tdt-0.6b-v2-onnx"), quantization="int8", sess_options=so)
        return model.recognize
    if name == "moonshine-base":
        return moonshine(models / "moonshine-base-ONNX", so)
    if name.startswith("whisper"):
        from faster_whisper import WhisperModel

        folder = {"base": "faster-whisper-base.en", "small": "faster-whisper-small.en", "distil": "faster-distil-whisper-small.en"}
        size, *flags = name.split("-")[1:]
        model = WhisperModel(str(models / folder[size]), device="cpu", compute_type="int8", cpu_threads=THREADS)
        prompt = "Chess talk: knight f3, rook a1 to d1, bishop takes f7, queen h5, pawn e4, check, castle." if "prompt" in flags else None

        def transcribe(audio):
            segments, _ = model.transcribe(audio, language="en", beam_size=1, initial_prompt=prompt, condition_on_previous_text=False)
            return " ".join(s.text.strip() for s in segments)

        return transcribe
    raise SystemExit(f"unknown engine {name}")


def moonshine(root: Path, so) -> object:
    """Greedy decoding of the merged ONNX export: one encoder pass, then one token at a time with cached attention."""
    from tokenizers import Tokenizer

    encoder = ort.InferenceSession(str(root / "onnx/encoder_model.onnx"), so)
    decoder = ort.InferenceSession(str(root / "onnx/decoder_model_merged.onnx"), so)
    tokens = Tokenizer.from_file(str(root / "tokenizer.json"))
    past = [i.name for i in decoder.get_inputs() if i.name.startswith("past_key_values")]
    wanted = [o.name for o in decoder.get_outputs()]
    shape = {i.name: i.shape for i in decoder.get_inputs()}

    def transcribe(audio):
        hidden = encoder.run(None, {"input_values": audio[None]})[0]
        cache = {n: np.zeros((1, shape[n][1], 0, shape[n][3]), np.float32) for n in past}
        ids = [1]
        for step in range(int(len(audio) / 16000 * 6.5) + 4):
            feed = {"input_ids": np.array([ids[-1:]], np.int64), "encoder_hidden_states": hidden, "use_cache_branch": np.array([step > 0]), **cache}
            out = dict(zip(wanted, decoder.run(None, feed), strict=True))
            for n in past:
                new = out[n.replace("past_key_values", "present")]
                if step == 0 or "decoder" in n:  # attention over the audio is computed once
                    cache[n] = new
            ids.append(int(out["logits"][0, -1].argmax()))
            if ids[-1] == 2:
                break
        return tokens.decode(ids, skip_special_tokens=True).strip()

    return transcribe


def run(name: str, models: Path, folder: Path) -> None:
    before = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    transcribe = engine(name, models)
    meta = json.loads((folder / "set.json").read_text())
    heard, seconds, spent, four = [], 0.0, 0.0, []
    for m in meta:
        audio = np.fromfile(folder / m["file"], "<i2").astype(np.float32) / 32768
        t0 = time.perf_counter()
        heard.append(transcribe(audio))
        took = time.perf_counter() - t0
        spent, seconds = spent + took, seconds + len(audio) / 16000
        if 3.0 < len(audio) / 16000 < 5.0:
            four.append(took)
    result = {"engine": name, "rtf": round(spent / seconds, 3), "ms_4s": round(1000 * float(np.median(four or [0]))),
              "rss_mb": round((resource.getrusage(resource.RUSAGE_SELF).ru_maxrss - before) / 1024)}
    for part in ("clean", "noisy"):
        pairs = [(m["text"], h) for m, h in zip(meta, heard, strict=True) if m["set"] == part]
        result[part] = {"wer": round(wer(pairs), 3), "chess_ok": round(survival(pairs), 3)}
    for kind in ("english", "foreign", "finnish", "l2"):
        result[kind] = round(survival([(m["text"], h) for m, h in zip(meta, heard, strict=True) if m["kind"] == kind and m["set"] == "clean"]), 3)
    (folder / f"{name}.tsv").write_text("".join(f"{m['set']}\t{m['kind']}\t{m['voice']}\t{m['text']}\t{h}\t{from_speech(h)}\n" for m, h in zip(meta, heard, strict=True)))
    print(json.dumps(result), flush=True)


if __name__ == "__main__":
    mode, *rest = sys.argv[1:]
    if mode == "build":
        build(Path(rest[0]), Path(rest[1]))
    else:
        run(rest[0], Path(rest[1]), Path(rest[2]))
