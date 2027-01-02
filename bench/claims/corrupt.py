"""Systematic falsehoods: take what is true, change one thing, let python-chess confirm that it is false now.

  python bench/claims/corrupt.py FIRST LAST [--per N] [--show N]

Prints every false sentence the checker accepts, and how many true sentences of the same kinds it rejects.
"""

from __future__ import annotations

import argparse
import random
from collections import Counter

from measure import START
from positions import as_fact, falsehoods, line_fact, spots, truths, word

from luft.board import claims


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("first", type=int)
    p.add_argument("last", type=int)
    p.add_argument("--per", type=int, default=40)
    p.add_argument("--show", type=int, default=30)
    a = p.parse_args()
    assert START.now is not None
    total, passed, seen, refused = Counter(), [], Counter(), []
    for i, s in enumerate(spots(a.first, a.last)):
        rng = random.Random(a.first * 1000 + i)
        true = truths(s, rng)
        # the writer knows true facts; a false sentence must not hide behind them
        cited = tuple(as_fact(s, c, k) for k, c in enumerate(rng.sample(true, min(5, len(true))))) + (line_fact(s, 90),)
        ctx = claims.Context(names=s.names, now=s.now, before=s.before, line=s.after if i % 2 else (), cited=cited)
        for c in falsehoods(s, rng, a.per):
            text = word(s, c, rng)
            total[c[0]] += 1
            if not claims.check(text[0].upper() + text[1:], ctx):
                passed.append((s.id, c[0], text))
        bare = claims.Context(names=s.names, now=s.now, before=s.before)
        for c in true:
            text = word(s, c, rng)
            seen[c[0]] += 1
            if ps := claims.check(text[0].upper() + text[1:], bare):
                refused.append((s.id, c[0], text, ps[0].why))
    print(f"false: {sum(total.values())}, accepted {len(passed)}   {dict(Counter(x[1] for x in passed))}")
    for x in passed[: a.show]:
        print("   ACCEPTED", *x, sep=" | ")
    print(f"true: {sum(seen.values())}, rejected {len(refused)} = {100 * len(refused) / sum(seen.values()):.1f} %   {dict(Counter(x[1] for x in refused))}")
    for x in refused[: a.show]:
        print("   rejected", *x, sep=" | ")


if __name__ == "__main__":
    main()
