"""Diagnose recorded conversations again: the same answers, the present listener and the present rules. For tuning.

    python -m bench.tutor.again DIR [DIR ...] [--show]

Verdicts and what the model heard are kept in DIR/../again.pickle, so a second run takes a second.
"""

from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
import os
import pickle
from collections import Counter
from pathlib import Path

import chess

from bench.tutor.score import FAMILY
from luft.board import words
from luft.board.judge import judge
from luft.engine.stockfish import Analyst
from luft.tutor import diagnosis, listen
from luft.tutor.llm import LLM


def answers(r: dict) -> list[tuple[str, str, str]]:
    """(what it answers: ask, probe, split or something later; her line; the student's words), for the first talk of the game."""
    out, last, first = [], None, True
    for x in r["talk"]:
        if x["who"] == "maren":
            if x["act"] in ("kept", "close"):
                break
            if x["scene"] != "moment":
                last = None  # trying something out, or the game itself
                continue
            last, first = x, x["act"] in ("ask", "probe")
        elif last and not x["text"].startswith(("(", "[")):
            if first:
                out.append((last["act"], last["text"], x["text"]))
            elif last["act"] == "found" and any(w in last["text"].lower() for w in ("see", "seen", "saw", "news", "cross your mind", "surprise", "plans", "map", "thought")):
                out.append(("split", last["text"], x["text"]))
            else:
                out.append(("later", last["text"], x["text"]))
    return out


async def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("folders", nargs="+", type=Path)
    p.add_argument("--show", action="store_true")
    p.add_argument("--both", action="store_true")
    p.add_argument("--later", action="store_true")
    a = p.parse_args()
    store = a.folders[0].parent / "again.pickle"
    kept = pickle.loads(store.read_bytes()) if store.exists() else {}
    talks = [(f"{d.name}/{f.stem}", json.loads(f.read_text())) for d in a.folders for f in sorted(d.glob("*.json"))]
    talks = [(name, r) for name, r in talks if r.get("fen") and answers(r)]
    llm = LLM(api=os.environ["API"], key=os.environ["API_KEY"], model=os.environ["LLM"])
    came = {}  # position -> the moves that led to it, for what depends on the last one
    for line in Path(__file__).with_name("games.jsonl").read_text().splitlines():
        b = chess.Board()
        for uci in json.loads(line)["moves"]:
            b.push_uci(uci)
            came.setdefault(b.fen(), b.copy())
    gate, form = asyncio.Semaphore(12), hashlib.md5((listen.SYSTEM + json.dumps(listen.SCHEMA)).encode()).hexdigest()
    right, close, wrong, near = Counter(), Counter(), [], []

    async with Analyst(slots=4) as analyst:

        async def one(name: str, r: dict) -> None:
            board, move = came.get(r["fen"]) or chess.Board(r["fen"]), chess.Move.from_uci(r["move"])
            async with gate:
                at = (r["fen"], r["move"], len(board.move_stack))
                if at not in kept:
                    kept[at] = await judge(analyst, board, move)
                v = kept[at]
                d = diagnosis.Diagnosis()
                quick = r["error"] in ("automatic_recapture", "grabbed_material", "first_idea_only", "rushed_after_setback", "relaxed_when_winning")
                diagnosis.from_board(d, v, 2000 if quick else 9000, 9000, r["error"] == "rushed_after_setback")
                for kind, question, text in answers(r):
                    key = (form, question, text, r["move"])
                    if key not in kept:
                        kept[key] = await listen.listen(llm, text, f'The student played {words.say(board, move)}. The tutor just said: "{question}"')
                    heard = listen.second_look(kept[key]) if a.both else kept[key]
                    if kind == "split":
                        diagnosis.split(d, listen.had_seen(heard))
                    if kind in ("ask", "probe"):
                        diagnosis.from_words(d, heard, v)
                    elif a.later:
                        diagnosis.later(d, heard, v)
            right[r["error"]] += d.error == r["error"]
            close[r["error"]] += d.family == FAMILY[r["error"]]
            if d.error != r["error"] and d.family == FAMILY[r["error"]]:
                near.append(f"{name}: {r['error']} -> {d.error}")
            if d.family != FAMILY[r["error"]]:
                wrong.append((name, r["error"], d.error, [(k, t) for k, _, t in answers(r)], [(e, round(w, 1), q) for e, w, q in d.why if w > 0]))

        await asyncio.gather(*(one(*t) for t in talks))
    store.write_bytes(pickle.dumps(kept))
    if a.show:
        for name, error, found, said, why in sorted(wrong):
            print(f"\n{name}: {error} -> {found}")
            for k, t in said:
                print(f"   {k}: {t}")
            print("  ", why)
        print("\nthe right kind, and another one of the five:", *sorted(near), sep="\n   ")
    n = len(talks)
    print(f"\n{n} conversations: the kind of error {sum(close.values())} = {sum(close.values()) / n:.0%}, the exact one {sum(right.values())} = {sum(right.values()) / n:.0%}; ${llm.cost:.4f}")


if __name__ == "__main__":
    asyncio.run(main())
