"""Write the sample clips in samples/ (needs the models and, to keep them small, ffmpeg)."""

import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from luft.voice.tts import Speaker  # noqa: E402

CLIPS = {
    "maren-calm": ("maren", "Sit down. We have time. Show me how you usually start."),
    "maren-dry": ("maren", "Well. Your queen went for a walk on her own, and she met a bishop."),
    "maren-concerned": ("maren", "Stop there a moment. Before you move, what is my knight looking at?"),
    "maren-pleased": ("maren", "Yes. Rook to d1. That is a quiet move, and a very good one."),
    "rosa": ("rosa", "Qh5! Oh, don't look so surprised. She likes the fresh air."),
    "pekka": ("pekka", "Is that pawn free? It looks free. I'll have it."),
}

if __name__ == "__main__":
    speaker, folder = Speaker(), Path(__file__).parent / "samples"
    folder.mkdir(exist_ok=True)
    for name, (who, text) in CLIPS.items():
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", "-", "-c:a", "libopus", "-b:a", "32k", str(folder / f"{name}.ogg")],
                       input=speaker.say(text, who), check=True)
