"""Fix the chess test set once, before any tuning.

  python bench/chess/build_set.py POOL_DIR

300 puzzles rated 600-1000, 60 per tag, in an order that depends only on the puzzle id. A puzzle is left out when the
player was already lost BEFORE the first move: Stockfish says three pawns down or worse, or being mated. That is the same
line the Lichess puzzle generator draws ("too much of a winning position to start with").
40 per tag are open, 20 per tag are hidden until the end. Everything else becomes dev.csv, the only set used for tuning.
"""
import csv
import os
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import chess
import chess.engine

HERE = Path(__file__).parent
TAGS = ("fork", "pin", "skewer", "hangingPiece", "backRankMate")
PER_TAG, HIDDEN_PER_TAG, CANDIDATES, LOST_CP, NODES = 60, 20, 100, -300, 220_000
STOCKFISH = os.environ.get("LUFT_STOCKFISH", "/usr/games/stockfish")


def evals(rows):
    """Centipawns before the first move, from the side that is about to make it."""
    with chess.engine.SimpleEngine.popen_uci(STOCKFISH) as sf:
        sf.configure({"Threads": 1, "Hash": 64})
        out = {}
        for r in rows:
            b = chess.Board(r["fen"])
            info = sf.analyse(b, chess.engine.Limit(nodes=NODES), game=object())
            out[r["id"]] = info["score"].pov(b.turn).score(mate_score=100_000)
        return out


def write(name, rows):
    with open(HERE / name, "w", newline="") as f:
        w = csv.DictWriter(f, ["id", "tag", "fen", "moves", "rating", "themes", "url", "cp_before"]); w.writeheader(); w.writerows(rows)


def main(pool_dir):
    rows = list(csv.DictReader(open(Path(pool_dir) / "tactics.csv")))
    groups, used = {t: [] for t in TAGS}, set()
    for t in TAGS:                                      # enough candidates to survive the filter
        for r in rows:
            if t in r["themes"].split() and r["id"] not in used and len(groups[t]) < CANDIDATES:
                groups[t].append(r); used.add(r["id"])
    cand = [r for g in groups.values() for r in g]
    with ProcessPoolExecutor(os.cpu_count()) as ex:
        cp = {k: v for part in ex.map(evals, [cand[i::os.cpu_count()] for i in range(os.cpu_count())]) for k, v in part.items()}
    open_set, hidden, lost = [], [], 0
    for t, g in groups.items():
        lost += sum(cp[r["id"]] <= LOST_CP for r in g)
        good = [dict(r, tag=t, cp_before=cp[r["id"]]) for r in g if cp[r["id"]] > LOST_CP][:PER_TAG]
        assert len(good) == PER_TAG, (t, len(good))
        hidden += good[:HIDDEN_PER_TAG]; open_set += good[HIDDEN_PER_TAG:]
    test_ids = {r["id"] for r in open_set + hidden}
    dev = [dict(r, tag=next(t for t in TAGS if t in r["themes"].split()), cp_before="") for r in rows if r["id"] not in used]
    write("open.csv", open_set); write("hidden.csv", hidden); write("dev.csv", dev[:2000])
    print(f"candidates {len(cand)}, already lost {lost}, open {len(open_set)}, hidden {len(hidden)}, dev {len(dev[:2000])}, overlap {len(test_ids & {r['id'] for r in dev})}")


if __name__ == "__main__":
    main(sys.argv[1])
