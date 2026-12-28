"""How good is the claim checker? Rates and mistakes on the sentence sets.

  python bench/claims/measure.py SET.json [...] [--show N] [--only WORD]

A set is a list of {"say", "id"?, "facts"?, "true"?}. `id` names the position, `facts` are the facts the writer had, and
`true` is what a person decided (missing: not decided yet). Rows without an id are ordinary talk and have to pass.
"""

from __future__ import annotations

import argparse
import json
import random
import statistics
import time
from pathlib import Path

import chess
from positions import Spot, spots

from luft.board import claims
from luft.board.model import Fact, Names

ALL = {s.id: s for s in spots(0, 160)}
START = claims.Context(names=Names(chess.WHITE, "Rosa", "she", "her", "her"), now=chess.Board())


def context(row: dict) -> claims.Context:
    s: Spot | None = ALL.get(row.get("id", ""))
    if s is None:
        return START
    facts, line = [], ()
    for i, text in enumerate(row.get("facts", ())):
        data = {}
        if "; then " in text:
            line, data = s.after, {"moves": [m.uci() for m in s.line]}
        facts.append(Fact(f"f{i}", "fact", text, fen=s.now.fen(), data=data))
    return claims.Context(names=s.names, now=s.now, before=s.before, line=line, cited=tuple(facts))


def run(rows: list[dict]) -> list[tuple[dict, list[claims.Problem], float]]:
    out = []
    for r in rows:
        r.setdefault("true", False if "wrong" in r else None)
        ctx = context(r)
        began = time.perf_counter()
        problems = claims.check(r["say"], ctx)
        out.append((r, problems, (time.perf_counter() - began) * 1000))
    return out


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("files", nargs="+")
    p.add_argument("--show", type=int, default=0, help="print this many mistakes per set")
    p.add_argument("--only", default="", help="only mistakes whose sentence or reason contains this")
    p.add_argument("--seed", type=int, default=0)
    a = p.parse_args()
    for name in a.files:
        rows = json.load(open(name))
        done = run(rows)
        ms = [t for *_, t in done]
        print(f"\n== {Path(name).name}: {len(rows)} rows, {statistics.mean(ms):.2f} ms on average, {max(ms):.1f} ms at most")
        for label, wanted in (("true or ordinary, should pass", (True, None)), ("false, should be caught", (False,))):
            part = [(r, ps) for r, ps, _ in done if r.get("true") in wanted]
            if not part:
                continue
            wrong = [(r, ps) for r, ps in part if bool(ps) == (wanted != (False,))]
            print(f"   {label}: {len(part)}, wrong {len(wrong)} = {100 * len(wrong) / len(part):.1f} %")
            picked = [(r, ps) for r, ps in wrong if a.only in r["say"] or any(a.only in x.why for x in ps)]
            random.Random(a.seed).shuffle(picked)
            for r, ps in picked[: a.show]:
                print("    *", r.get("id", ""), r["say"], "||", "; ".join(f"{x.kind}: {x.why}" for x in ps)[:170])


if __name__ == "__main__":
    main()
