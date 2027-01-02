"""How well does the truth layer read a mistake? Measured on dev.csv, the only set used for tuning.

  python bench/chess/tune.py                       a fixed slice, about a minute with two processes
  python bench/chess/tune.py -n 2000 --cache FILE  everything; engine answers are kept in FILE, so the next run after a
                                                   change in motifs.py takes seconds
  python bench/chess/tune.py --show 5 --tag pin    print misses

In every puzzle the first move is the mistake and the second one is the only good answer. judge() sees them one after the
other, as if a student had played both. It never sees the tags or the second move while it looks at the first.
"""

from __future__ import annotations

import argparse
import asyncio
import csv
import json
import random
import sqlite3
import time
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import chess

from luft.board.judge import judge
from luft.board.model import LICHESS_TAGS, Line
from luft.engine.stockfish import Analyst

DEV = Path(__file__).parent / "dev.csv"
TAGS = {"fork": "fork", "pin": "pin", "skewer": "skewer", "hangingPiece": "loose", "backRankMate": "backrank"}
LOST_CP = -300  # as in build_set.py: the player was already lost before the first move
TACTICS = set().union(*LICHESS_TAGS.values())


class Remembering(Analyst):
    """An Analyst that keeps its answers in a file."""

    def __init__(self, path: str, **kw):
        super().__init__(**kw)
        self.db = sqlite3.connect(path, timeout=60, isolation_level=None)
        self.db.execute("create table if not exists lines (key text primary key, val text)")

    async def lines(self, board, n=3, nodes=None, only=()):
        key = f"{board.fen()}|{n}|{nodes or self.nodes}|{' '.join(m.uci() for m in only)}"
        row = self.db.execute("select val from lines where key=?", (key,)).fetchone()
        if row:
            return tuple(Line(tuple(map(chess.Move.from_uci, moves)), cp, mate) for moves, cp, mate in json.loads(row[0]))
        out = await super().lines(board, n, nodes, only)
        self.db.execute("insert or replace into lines values (?,?)", (key, json.dumps([[[m.uci() for m in x.moves], x.cp, x.mate] for x in out])))
        return out


async def _measure(rows: list[dict], cache: str | None) -> list[dict]:
    out = []
    async with Remembering(cache, slots=1) if cache else Analyst(slots=1) as analyst:
        for r in rows:
            board = chess.Board(r["fen"])
            first, second = [chess.Move.from_uci(u) for u in r["moves"].split()[:2]]
            top = (await analyst.lines(board, 3))[0]
            if (top.mate is not None and top.mate < 0) or (top.cp is not None and top.cp <= LOST_CP):
                continue
            t = time.perf_counter()
            wrong = await judge(analyst, board, first)
            board.push(first)
            right = await judge(analyst, board, second)
            out.append({
                "row": r, "ms": 500 * (time.perf_counter() - t), "flagged": wrong.is_mistake, "alarm": right.label not in ("best", "good"),
                "idea": wrong.idea.id, "kind": wrong.kind, "drop": wrong.drop, "label2": right.label, "drop2": right.drop,
                "line": chess.Board(board.fen()).variation_san(wrong.reply.moves[:8]) if wrong.reply.moves else "",
            })
    return out


def measure(job: tuple[list[dict], str | None]) -> list[dict]:
    return asyncio.run(_measure(*job))


def slice_of(rows: list[dict], n: int, seed: int) -> list[dict]:
    """The same n puzzles every time, drawn from the whole file."""
    rows = sorted(rows, key=lambda r: r["id"])
    random.Random(seed).shuffle(rows)
    return rows[:n]


def report(results: list[dict]) -> None:
    n = len(results)
    hit, seen, confusion = Counter(), Counter(), defaultdict(Counter)
    any_tag = 0
    for x in results:
        themes = set(x["row"]["themes"].split())
        x["ok"] = any(TAGS[t] == x["idea"] for t in TAGS if t in themes)
        seen[x["row"]["tag"]] += 1
        hit[x["row"]["tag"]] += x["ok"]
        any_tag += bool(LICHESS_TAGS[x["idea"]] & themes & TACTICS)
        confusion[x["row"]["tag"]][x["idea"]] += 1

    def share(k: int, of: int = n) -> str:
        return f"{100 * k / of:5.1f} %  ({k}/{of})"

    print(f"puzzles               {n}")
    print(f"mistake flagged       {share(sum(x['flagged'] for x in results))}   target 97")
    print(f"good move, no alarm   {share(sum(not x['alarm'] for x in results))}   target 99")
    print(f"idea, five tags       {share(sum(hit.values()))}   target 93")
    print(f"idea, any tactic tag  {share(any_tag)}")
    for tag in TAGS:
        if seen[tag]:
            print(f"  {tag:14} {share(hit[tag], seen[tag])}   {dict(confusion[tag].most_common())}")
    print(f"ms per move           {sum(x['ms'] for x in results) / n:.0f}")


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("-n", type=int, default=60)
    p.add_argument("--seed", type=int, default=2026)
    p.add_argument("--file", default=DEV, help="another puzzle file with the same columns")
    p.add_argument("--procs", type=int, default=2)
    p.add_argument("--cache", help="file for the engine's answers")
    p.add_argument("--show", type=int, default=0, help="print this many misses")
    p.add_argument("--tag", choices=TAGS, help="only misses with this tag")
    a = p.parse_args()
    rows = slice_of(list(csv.DictReader(open(a.file))), a.n, a.seed)
    with ProcessPoolExecutor(a.procs) as pool:
        results = [x for part in pool.map(measure, [(rows[i::a.procs], a.cache) for i in range(a.procs)]) for x in part]
    report(results)
    misses = [x for x in results if not (x["ok"] and x["flagged"] and not x["alarm"]) and a.tag in (None, x["row"]["tag"])]
    for x in misses[: a.show]:
        r = x["row"]
        print(f"\n{r['id']}  {r['tag']}  [{r['themes']}]\n  {r['fen']}\n  {r['moves']}\n  {x['idea']} ({x['kind']}), drop {x['drop']:.0f}, then {x['label2']} {x['drop2']:.0f}: {x['line']}")


if __name__ == "__main__":
    main()
