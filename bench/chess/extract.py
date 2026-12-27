"""One pass over the Lichess puzzle database (CC0) into small seeded pools, so nothing else has to read 6 million rows.

  python bench/chess/extract.py lichess_db_puzzle.csv.zst OUT_DIR

Writes tactics.csv (near 800, one of the five test tags) and app.csv (what the app itself serves).
"""
import csv
import hashlib
import heapq
import io
import sys
from collections import defaultdict
from pathlib import Path

import zstandard

TAGS = ("fork", "pin", "skewer", "hangingPiece", "backRankMate")
APP = TAGS + ("mateIn1", "mateIn2", "discoveredAttack", "trappedPiece", "deflection", "attraction", "defensiveMove",
              "endgame", "pawnEndgame", "rookEndgame", "promotion", "opening", "exposedKing", "smotheredMate", "advancedPawn",
              "capturingDefender", "quietMove", "doubleCheck")
FIELDS = ("id", "fen", "moves", "rating", "themes", "url")


def rank(pid: str) -> str:
    """A fixed random order that depends only on the puzzle id."""
    return hashlib.sha1(f"luft-2026:{pid}".encode()).hexdigest()


def main(src: str, out: str) -> None:
    keep: dict[str, dict] = {"tactics": defaultdict(list), "app": defaultdict(list)}

    def offer(pool, key, size, row):
        heap = keep[pool][key]
        item = (-int(rank(row["id"])[:12], 16), row["id"], row)
        if len(heap) < size:
            heapq.heappush(heap, item)
        elif item > heap[0]:
            heapq.heapreplace(heap, item)

    stream = zstandard.ZstdDecompressor().stream_reader(open(src, "rb"))
    for r in csv.reader(io.TextIOWrapper(stream, encoding="utf8")):
        if r[0] == "PuzzleId" or int(r[4]) > 100 or int(r[5]) < 80 or int(r[6]) < 100:
            continue
        rating, themes = int(r[3]), r[7].split()
        row = dict(zip(FIELDS, (r[0], r[1], r[2], rating, r[7], r[8]), strict=True))
        if 600 <= rating <= 1000:
            for t in TAGS:
                if t in themes:
                    offer("tactics", t, 800, row)
        if 400 <= rating < 1800 and int(r[5]) >= 88 and int(r[6]) >= 500:
            for t in APP:
                if t in themes:
                    offer("app", (t, rating // 200), 170, row)
    for pool, groups in keep.items():
        rows = {row["id"]: row for heap in groups.values() for _, _, row in heap}
        with open(Path(out) / f"{pool}.csv", "w", newline="") as f:
            w = csv.DictWriter(f, FIELDS); w.writeheader()
            w.writerows(sorted(rows.values(), key=lambda x: rank(x["id"])))
        print(pool, len(rows))


if __name__ == "__main__":
    main(*sys.argv[1:3])
