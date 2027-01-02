"""How long speech takes on this computer, with the installed app code and downloaded models.

    python bench/voice/timing.py [threads]
"""

import io
import resource
import sys
import time
import wave
from pathlib import Path

import numpy as np

sys.path[:0] = [str(Path(__file__).parent), str(Path(__file__).resolve().parents[2])]
from sentences import TEN_WORDS, TUTOR  # noqa: E402

from luft.voice import _resample, stt, tts  # noqa: E402


def seconds(wav: bytes) -> tuple[float, bytes, int]:
    with wave.open(io.BytesIO(wav)) as w:
        return w.getnframes() / w.getframerate(), w.readframes(w.getnframes()), w.getframerate()


def main(threads: int) -> None:
    tts.threads = stt.threads = lambda: threads
    speaker, listener = tts.Speaker(), stt.Listener()
    t0 = time.perf_counter()
    speaker.load()
    print(f"speech out loads in {time.perf_counter() - t0:.1f} s")
    t0 = time.perf_counter()
    listener.load()
    print(f"speech in loads in {time.perf_counter() - t0:.1f} s")
    speaker.say("Ready.")

    firsts = []
    for _ in range(5):
        t0 = time.perf_counter()
        speaker.say(TEN_WORDS)
        firsts.append(time.perf_counter() - t0)
    spent, spoken, per, clips = 0.0, 0.0, [], []
    for text in TUTOR:
        t0 = time.perf_counter()
        wav = speaker.say(text)
        per.append(time.perf_counter() - t0)
        length, pcm, rate = seconds(wav)
        spent, spoken = spent + per[-1], spoken + length
        clips.append((length, _resample(pcm, rate)))
    print(f"ten-word sentence: {1000 * np.median(firsts):.0f} ms; per spoken sentence: median {np.median(per):.2f} s, "
          f"worst {max(per):.2f} s; real-time factor {spent / spoken:.2f}")

    four = []
    for length, pcm in clips:
        t0 = time.perf_counter()
        listener.transcribe(pcm)
        if 3.0 < length < 5.0:
            four.append(time.perf_counter() - t0)
    print(f"transcribing 3-5 s of speech: median {1000 * np.median(four):.0f} ms over {len(four)} clips")
    print(f"peak memory with both loaded: {resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024:.0f} MB")


if __name__ == "__main__":
    main(int(sys.argv[1]) if len(sys.argv) > 1 else 2)
