"""The chess test. Each puzzle is played as if the student had made both moves, through the same code the app uses.

    python -m bench.chess.run open.csv --out results.json          the 200 open puzzles
    python -m bench.chess.run hidden.csv --out hidden.json         the 100 that were kept back; run once, at the end

First move (usually a real mistake): does Maren call it one? What idea is behind her first hint, and does the hint give the
move away? The student stays stuck, so all hints and the full explanation get said. Second move (the best reply), played
from the other side: does she stay calm? Everything she says is kept and checked by audit.py, which shares no code with
the checker inside the app.
"""

from __future__ import annotations

import argparse
import asyncio
import csv
import json
import os
import random
import time
from pathlib import Path

import chess

from bench.chess import audit
from luft.board.model import LICHESS_TAGS
from luft.engine.maia import People
from luft.engine.stockfish import Analyst
from luft.home import MODELS
from luft.room import Room
from luft.scenes.game import Game
from luft.scenes.lobby import Lobby
from luft.store.db import Store
from luft.tutor.llm import LLM

HERE = Path(__file__).parent
FIVE = {"fork", "pin", "skewer", "hangingPiece", "backRankMate"}
STUCK = ("i don't know", "it looked like a good move", "i wanted to get something going", "no idea to be honest", "it felt natural", "i thought i was attacking something", "i just wanted to make a safe move",
         "hm i saw the move and played it", "i was looking at my own pieces", "i thought they would move away")


def tags_of(idea: str) -> set[str]:
    tags = LICHESS_TAGS[idea]
    return set(tags) if not isinstance(tags, str) else {tags}


async def settle(room: Room, until, seconds: float = 300) -> None:
    """The engine counts nodes, so a busy computer changes how long this takes and not what comes out."""
    end = time.monotonic() + seconds
    while not until() and time.monotonic() < end:
        await asyncio.sleep(0.02)


async def play(fen: str, uci: str, shared: dict, seed: int, foe: str) -> tuple[Room, Game, list[dict]]:
    """A game from this position in which the student plays this one move."""
    room = Room(Store(":memory:"), shared["analyst"], shared["people"], shared["llm"], None, seed=seed)
    room.tempo, room.answers = 0.0, False
    said: list[dict] = []

    async def listen(m: dict) -> None:
        if m["t"] == "tutor":
            said.extend({"act": m["act"], "text": b["text"]} for b in m["beats"])

    room.listeners.add(listen)
    await room.push(Lobby(room))
    await room.go(Game(room, foe, chess.Board(fen).turn, fen=fen))
    game = room.top
    await room.handle({"t": "move", "uci": uci, "ms": 9000})
    await settle(room, lambda: game.watched >= 1)
    return room, game, said


async def one(row: dict, shared: dict) -> dict:
    async with shared["gate"]:
        rng = random.Random(row["id"])
        first, second = row["moves"].split()[:2]
        foe = rng.choice(["rosa", "pekka", "ines", "kwame", "anton", "leila"])
        room, game, said = await play(row["fen"], first, shared, rng.randrange(1 << 30), foe)
        v, moment = game.verdict, room.top if room.top.name == "moment" else None
        out = {"id": row["id"], "tag": row["tag"], "rating": int(row["rating"]), "themes": row["themes"], "fen": row["fen"], "first": first, "second": second, "foe": foe,
               "label": v.label, "drop": round(v.drop, 1), "flagged": v.is_mistake and bool(room.store.rows("select id from mistakes")), "stopped": moment is not None, "idea": v.idea.id, "kind": v.kind,
               "reply": [m.uci() for m in v.reply.moves[:8]], "best": [m.uci() for m in v.best[0].moves[:4]]}
        if v.is_mistake and moment is None:  # noted for later: hear what she would say about it in the talk after the game
            from luft.scenes.moment import Moment

            async with room.lock:
                await room.push(Moment(room, v, game.who, ms=9000, game=game.id))
            moment = room.top
        if moment:
            await room.handle({"t": "say", "text": rng.choice(STUCK)})
            for _ in range(3):
                if moment.stage in ("ask", "probe"):
                    await room.handle({"t": "say", "text": "i really don't know"})
            while moment.stage == "hint" and moment.level < 3:
                await room.handle({"t": "act", "name": "hint"})
            if moment.stage == "hint":
                await room.handle({"t": "act", "name": "show"})
            if room.top is moment and moment.stage == "retry":
                await room.handle({"t": "move", "uci": out["best"][0], "ms": 9000})
            if room.top is moment and moment.stage == "why":
                await room.handle({"t": "say", "text": "i looked at what they could do first"})
        out["said"] = said
        out["words"] = dict(room.writer.tally)
        for t in list(room.tasks):
            t.cancel()

        after = chess.Board(row["fen"])
        after.push_uci(first)
        room2, game2, said2 = await play(after.fen(), second, shared, rng.randrange(1 << 30), foe)
        out["alarm"] = game2.verdict.is_mistake
        out["alarm_drop"], out["alarm_label"], out["alarm_said"] = round(game2.verdict.drop, 1), game2.verdict.label, said2
        for t in list(room2.tasks):
            t.cancel()
        return out


def report(results: list[dict]) -> dict:
    n = len(results)
    flagged = [r for r in results if r["flagged"]]
    calm = [r for r in results if not r["alarm"]]
    strict = [r for r in results if tags_of(r["idea"]) & set(r["themes"].split()) & FIVE]
    loose = [r for r in results if tags_of(r["idea"]) & set(r["themes"].split())]
    leaks, false = [], []
    for r in results:
        a = audit.look(r)
        leaks += [(r["id"], *x) for x in a["leaks"]]
        false += [(r["id"], *x) for x in a["false"]]
    words: dict[str, int] = {}
    for r in results:
        for k, c in r["words"].items():
            words[k] = words.get(k, 0) + c
    by_tag = {t: f"{sum(r in strict for r in results if r['tag'] == t)}/{sum(r['tag'] == t for r in results)}" for t in sorted(FIVE)}
    return {"puzzles": n, "first move flagged": f"{len(flagged)}/{n} = {100 * len(flagged) / n:.1f} %", "stopped the game for it": sum(r["stopped"] for r in results), "second move without alarm": f"{len(calm)}/{n} = {100 * len(calm) / n:.1f} %",
            "idea of first hint is one of the five tags of the puzzle": f"{len(strict)}/{n} = {100 * len(strict) / n:.1f} %", "idea is any tactic tag of the puzzle": f"{len(loose)}/{n} = {100 * len(loose) / n:.1f} %", "by tag": by_tag,
            "sentences": sum(len(r["said"]) + len(r["alarm_said"]) for r in results), "first hints that give something away": len(leaks), "false statements found by the audit": len(false), "leaks": leaks, "false": false, "who wrote the words": words,
            "not flagged": [(r["id"], r["label"], r["drop"]) for r in results if not r["flagged"]], "alarms": [(r["id"], r["alarm_label"], r["alarm_drop"]) for r in results if r["alarm"]],
            "idea missed": [(r["id"], r["tag"], r["idea"]) for r in results if r not in strict]}


async def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("set")
    p.add_argument("--out", required=True)
    p.add_argument("--part", default="0/1", help="which share of the set to run, for example 0/4")
    p.add_argument("--first", type=int, default=0)
    p.add_argument("--at-once", type=int, default=10)
    a = p.parse_args()
    rows = list(csv.DictReader(open(HERE / a.set)))[: a.first or None]
    i, of = map(int, a.part.split("/"))
    rows = rows[i::of]
    began = time.time()
    async with Analyst(slots=1 if of > 1 else 2) as analyst:
        llm = LLM(os.environ["API"], os.environ["API_KEY"], os.environ["LLM"])
        shared = {"analyst": analyst, "people": People(MODELS / "maia3_23m.onnx", threads=1), "llm": llm, "gate": asyncio.Semaphore(a.at_once)}
        results = await asyncio.gather(*(one(r, shared) for r in rows))
    Path(a.out).write_text(json.dumps(results, indent=1, ensure_ascii=False))
    print(json.dumps(report(results), indent=1, ensure_ascii=False))
    print(f"{time.time() - began:.0f} s, {llm.calls} calls, ${llm.cost:.4f}")


if __name__ == "__main__":
    asyncio.run(main())
