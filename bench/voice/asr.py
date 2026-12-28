"""Scoring helpers: word error rate and whether the chess words survived."""

import re

from luft.voice.speech_text import for_speech, from_speech

PIECE = r"king|queen|rook|bishop|knight|pawn"


def canon(text: str) -> list[str]:
    """One spelling for both sides: squares glued, numbers in words, lower case, no punctuation."""
    t = for_speech(from_speech(text)).lower().replace("-", " ")
    t = re.sub(r"\b([a-h]) (one|two|three|four|five|six|seven|eight)\b", r"\1\2", t)
    return re.sub(r"[^a-z0-9' ]+", " ", t).split()


def chess_items(text: str) -> list[str]:
    """The squares and piece names, in order. These are what must never be lost."""
    t = " ".join(canon(text))
    found = re.findall(rf"\b(?:[a-h](?:one|two|three|four|five|six|seven|eight)|(?:{PIECE})s?)\b", t)
    return [w.rstrip("s") for w in found]


def edits(ref: list[str], hyp: list[str]) -> int:
    row = list(range(len(hyp) + 1))
    for i, r in enumerate(ref, 1):
        diag, row[0] = row[0], i
        for j, h in enumerate(hyp, 1):
            diag, row[j] = row[j], min(row[j] + 1, row[j - 1] + 1, diag + (r != h))
    return row[-1]


def wer(pairs: list[tuple[str, str]]) -> float:
    errors = sum(edits(canon(r), canon(h)) for r, h in pairs)
    return errors / max(1, sum(len(canon(r)) for r, _ in pairs))


def survival(pairs: list[tuple[str, str]]) -> float:
    return sum(chess_items(r) == chess_items(h) for r, h in pairs) / max(1, len(pairs))
