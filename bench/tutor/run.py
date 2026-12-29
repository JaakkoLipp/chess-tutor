"""The tutor test: thirty simulated students play and talk with the real app.

    python -m bench.tutor.run --out DIR [--students third] [--part 1/3] [--only Aino,Ben] [--at-once 4] [--strangers]

Each student has a hidden thinking error, a manner and a past. They sit in a real room with a real game in which they make
a mistake that fits their error, they answer Maren in their own words, take back, ask questions and play on. Everything
that is said is written down; score.py then looks at it with its own eyes.

In the app all her talks are with one person, and she remembers what she has said to them. Here every student has a notebook
of their own, and the only thing they share is that memory of her lines (`Lines`). With --strangers there is none, and she
meets everybody for the first time.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import random
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path

import chess

from bench.tutor import past
from bench.tutor.students import STUDENTS, Student, candidates, drawn, flat, mind, position, speak
from luft.board import words
from luft.engine.maia import People
from luft.engine.stockfish import Analyst
from luft.home import MODELS
from luft.opponents.roster import REGULARS
from luft.room import Room
from luft.scenes.game import Game
from luft.scenes.lobby import Lobby
from luft.store.db import Store
from luft.tutor import compose
from luft.tutor.diagnosis import ERRORS
from luft.tutor.llm import LLM

QUICK = {"automatic_recapture", "grabbed_material", "first_idea_only", "rushed_after_setback", "relaxed_when_winning"}
QUESTIONS = {"trade": "is it good to trade pieces when i'm ahead?", "opening": "what opening should i play as white?", "plan": "what do i do when i don't have a plan?", "count": "how do i count who wins when everybody takes on one square?"}


class Lines:
    """What Maren has said to the other students, in a file, because the class sits in more than one process."""

    def __init__(self, path: Path | None):
        self.path, self.read, self.rows = path, 0, []

    def add(self, no: int, text: str) -> None:
        if self.path:
            with self.path.open("a") as f:
                f.write(json.dumps([no, text]) + "\n")

    def others(self, no: int) -> list[str]:
        """Newest first."""
        if self.path and self.path.exists():
            with self.path.open() as f:
                f.seek(self.read)
                while (line := f.readline()).endswith("\n"):
                    self.rows.append(json.loads(line))
                    self.read = f.tell()
        return [text for who, text in reversed(self.rows) if who != no]

    def share(self, store: Store, no: int) -> None:
        """From now on this notebook knows what has been said to the others, for one purpose: not to say it again."""
        said, recent = store.said, store.recent

        def say(who: str, text: str, *a, **k) -> int:
            if who == "maren":
                self.add(no, text)
            return said(who, text, *a, **k)

        store.said = say
        store.recent = lambda who="maren", n=60: recent(who, n) + (self.others(no) if who == "maren" and n >= compose.LATELY else [])


class Evening:
    """One student, one game, one conversation."""

    def __init__(self, s: Student, no: int, games: list[dict], library: list[dict], used: set[int], llm: LLM, voice: LLM, analyst: Analyst, people: People, lines: Lines):
        self.s, self.rng, self.games, self.library, self.used = s, random.Random(100 + no), games, library, used
        self.llm, self.voice, self.analyst, self.people = llm, voice, analyst, people
        self.talk: list[dict] = []
        self.no, self.lines = no, lines

    # -- the room ---------------------------------------------------------------------------------------------------------

    async def _sit_down(self, x: dict) -> None:
        """A fresh room with this student's past and today's game, one move before the mistake."""
        self.today = datetime(2026, 11, 2, 18, 30, tzinfo=UTC) + timedelta(days=self.no)
        clock = [self.today - timedelta(days=12)]
        store = Store(":memory:", now=lambda: clock[0])
        store.put("rating", 800)
        before = [g for i, g in enumerate(self.games) if i != x["game"] and any(m["you"] == "white" for m in g["mistakes"])]
        like = [g for g in before if any(m["idea"] == x["idea"] and m["kind"] == "allowed" and m["you"] == "white" for m in g["mistakes"])]
        games = (self.rng.sample(like, min(1, len(like))) + self.rng.sample(before, 3))[:3]
        self.rng.shuffle(games)
        for days, g in zip(sorted(self.rng.sample(range(1, 11), 3), reverse=True), games, strict=True):
            clock[0] = self.today - timedelta(days=days)
            past.game(store, g, self.rng.choice([p.id for p in REGULARS[:5]]), "white", self._talks(g))
        clock[0] = self.today
        self.lines.share(store, self.no)
        self.room = Room(store, self.analyst, self.people, self.llm, None, seed=self.no)
        self.room.tempo = 0
        self.room.listeners.add(self._heard)
        await self.room.push(Lobby(self.room))
        foe = self.rng.choice([p for p in REGULARS[:5]])
        self.foe = foe.name
        id = store.add("games", started=store.stamp(minutes=-9), foe=foe.id, foe_rating=foe.rating, you=x["you"], moves=x["moves"], curve=x["curve"])
        self.game = Game.again(self.room, id)
        await self.room.push(self.game)

    def _talks(self, g: dict) -> dict[int, tuple[str, str, str]]:
        """In about half of their old games they had a talk about one move: twice in three about the same kind of thinking."""
        at = [m["at"] for m in g["mistakes"] if m["you"] == "white" and m["idea"] != "quiet"]
        if not at or self.rng.random() < 0.5:
            return {}
        error = self.s.error if self.rng.random() < 0.67 else self.rng.choice(list(ERRORS))
        return {self.rng.choice(at): (ERRORS[error]["family"], error, self.rng.choice(ERRORS[error]["says"]))}

    async def _heard(self, m: dict) -> None:
        if m["t"] == "tutor":
            top = self.room.top
            shown = [c["fen"] for b in m["beats"] for c in b["cues"] if "fen" in c]
            here = [top.view().board.fen(), *([top.v.board.fen(), top.after.fen()] if top.name == "moment" else [])]
            of = lambda text: [f.fen for f in getattr(top, "facts", ()) if f.fen and f.text in text]  # noqa: E731  "You have lost a knight": that is so at the end of the line
            self.talk += [{"who": "maren", "text": b["text"], "by": b["by"], "act": m["act"], "scene": top.name, "fens": [*here, *shown, *of(b["text"])]} for b in m["beats"]]
        elif m["t"] == "error":
            self.talk.append({"who": "error", "text": m["text"], "act": "", "scene": self.room.top.name})

    async def _quiet(self) -> None:
        """Wait until the room has finished thinking."""
        while tasks := [t for t in self.room.tasks if not t.done()]:
            await asyncio.wait(tasks, timeout=30)

    async def say(self, text: str) -> None:
        self.talk.append({"who": "student", "text": text, "act": "", "scene": self.room.top.name})
        await self.room.handle({"t": "say", "text": text})

    async def play(self, move: chess.Move, ms: int, board: chess.Board) -> None:
        self.talk.append({"who": "student", "text": f"({words.say(board, move)})", "act": "move", "scene": self.room.top.name})
        await self.room.handle({"t": "move", "uci": move.uci(), "ms": ms})
        await self._quiet()

    async def press(self, name: str, **args) -> None:
        self.talk.append({"who": "student", "text": f"[{name}]", "act": "button", "scene": self.room.top.name})
        await self.room.handle({"t": "act", "name": name, "args": args})
        await self._quiet()

    async def tell(self, task: str) -> None:
        lines = [(t["who"], t["text"]) for t in self.talk]
        await self.say(await speak(self.voice, self.s, self.note, task, lines))

    # -- the evening --------------------------------------------------------------------------------------------------------

    async def spend(self) -> dict:
        started = time.monotonic()
        for i in candidates(self.library, self.s.error, self.rng, self.used)[:4]:
            x = self.library[i]
            self.talk = []
            await self._sit_down(x)
            board, move = position(x), chess.Move.from_uci(x["move"])
            await self.play(move, self.rng.randrange(1500, 2600) if self.s.error in QUICK else self.rng.randrange(7000, 21000), board)
            if self.room.top.name == "moment":
                break
        self.used.add(i)
        if later := self.room.top.name != "moment":  # not worth an interruption: then they talk about it after the game
            await self._give_up()
            await self.press("start_review", game=self.game.id)
            if self.room.top.name == "review":
                await self.press("next")
        moment = self.room.top
        if moment.name != "moment":
            return {"student": self.s.name, "error": self.s.error, "trouble": "she never spoke about the mistake"}
        self.note = mind(moment.v, self.s.error, await self._harmless(moment)) + (" You are playing " + self.foe + ".")
        await self._moment(moment)
        row = self.room.store.row("select * from mistakes where id=?", moment.row)
        if not later:
            await self._play_on()
        if question := QUESTIONS.get(self.s.asks):
            await self.say(question)
            await self._quiet()
        if self.room.top is self.game and not self.game.result:  # most people just get up; one in three resigns
            await (self._give_up() if self.no % 3 == 0 else self.press("leave"))
        s = self.room.store
        return {"student": self.s.name, "manner": self.s.manner, "error": self.s.error, "note": self.note, "later": later, "found": row["error"], "family": row["family"], "solved": row["solved"], "hints": row["hints"],
                "fen": moment.v.board.fen(), "move": moment.v.move.uci(), "reply": moment.v.reply.moves[0].uci() if moment.v.reply.moves else None, "you": x["you"], "foe": self.foe, "today": self.today.isoformat(), "talk": self.talk,
                "games": s.rows("select id, started, foe, you, moves, result, (select group_concat(idea) from mistakes m where m.game = g.id) as ideas from games g"), "log": moment.log,
                "why": moment.diagnosis.why, "tally": dict(self.room.writer.tally), "rejected": [list(r) for r in self.room.writer.rejected], "seconds": round(time.monotonic() - started)}

    async def _give_up(self) -> None:
        """When the game is not lost, she asks whether they are sure. They are: the evening has to end."""
        for _ in range(2):
            if self.game.result is None:
                await self.press("resign")

    async def _harmless(self, m) -> chess.Move | None:
        """The answer the student was hoping for: likely, and not a problem."""
        policy = self.people.policy(m.after, 800, 800)
        for move in sorted(policy, key=policy.get, reverse=True)[:5]:
            if not (m.v.reply.moves and move == m.v.reply.moves[0]) and 100 - (await self.analyst.lines(m.after, 1, only=(move,)))[0].win >= m.v.win_before - 6:
                return move
        return None

    async def _moment(self, m) -> None:
        """Talk until the game goes on."""
        asked = eased = False
        for _ in range(16):
            await self._quiet()
            if self.room.top.name == "explore":
                await self.press("back")
                continue
            if self.room.top is not m:
                return
            match m.stage:
                case "ask":
                    vague = self.s.manner == "vague"
                    await self.tell("The tutor asks what you were thinking. " + ("Give a vague first answer that says nothing about your real thoughts." if vague else "Answer truthfully from your note, in your own words."))
                case "probe":
                    await self.tell("Answer the follow-up question truthfully from your note, in your own words.")
                case "split":
                    await self.tell("The tutor asks whether you had seen that move before and let it go, or never saw it. Answer truthfully from your note.")
                case "why":
                    await self.tell(f"You have now found a move that works: {words.say(m.v.board, m.new)}. Say what you looked at this time that you had not looked at before.")
                case "then":  # the opponent does it anyway; every third student needs a second look
                    t = m.then
                    wrong = next((x for x in t.board.legal_moves if x != t.best.moves[0] and not t.board.gives_check(x)), None)
                    await self.play(wrong if wrong and self.no % 3 == 1 and not t.tries else t.best.moves[0], 9000, t.board)
                case "simple":
                    small = chess.Board(m.simple.fen)
                    await self.play(m.simple.line.moves[0], 6000, small)
                case "hint" if m.level < min(3, self.s.sees_at):
                    if self.no % 5 == 2 and m.level == 2 and not eased:
                        eased = True
                        await self.press("simpler")
                    elif self.rng.random() < 0.35:
                        await self.press("hint")
                    else:
                        await self.tell("You do not see it yet. Say so in your own way, or make a wrong guess without naming squares.")
                case "hint" if self.s.sees_at > 3:
                    await self.press("show")
                case "hint":
                    right = m.v.best[0].moves[0] if m.missed else m.v.reply.moves[0]
                    board = m.v.board if m.missed else m.after
                    if self.s.shows:
                        await self.play(right, 9000, board)
                    else:
                        await self.tell(f"Now you see it: {words.say(board, right)}. Say what you have seen in your own way; name the piece and the square.")
                case "retry":
                    if self.s.asks == "why_not" and not asked:
                        asked = True
                        if other := self._another(m):
                            await self.say(f"why not {words.say(m.v.board, other)}?")
                            continue
                    if self.s.slips and m.tries == 0 and (bad := await self._bad(m)):
                        await self.play(bad, 5000, m.v.board)
                    else:
                        await self.play(m.v.best[0].moves[0], 15000, m.v.board)
                case _:
                    await self.press("play_on")
        if self.room.top is m:
            await self.press("play_on")

    def _another(self, m) -> chess.Move | None:
        policy = self.people.policy(m.v.board, 800, 800)
        return next((x for x in sorted(policy, key=policy.get, reverse=True) if x not in (m.v.move, m.v.best[0].moves[0])), None)

    async def _bad(self, m) -> chess.Move | None:
        """A second try that fails as well."""
        policy = self.people.policy(m.v.board, 800, 800)
        for move in sorted(policy, key=policy.get, reverse=True)[:6]:
            if move != m.v.move and (await self.analyst.lines(m.v.board, 1, only=(move,)))[0].win < m.v.win_before - 12:
                return move
        return None

    async def _play_on(self, moves: int = 4) -> None:
        """A few more moves. When she stops them again, they keep their move."""
        for _ in range(moves):
            await self._quiet()
            if self.room.top.name == "moment":
                await self.press("play_on")
            if self.room.top is not self.game or self.game.result or self.game.board.turn != self.game.you:
                return
            policy = self.people.policy(self.game.board, 800, 800)
            move = self.rng.choices(list(policy), list(policy.values()))[0]
            await self.play(move, self.rng.randrange(6000, 20000), self.game.board.copy())
        await self._quiet()
        if self.room.top.name == "moment":
            await self.press("play_on")
            await self._quiet()


def markdown(r: dict) -> str:
    """One conversation as a page that can be read."""
    names = {"maren": "**Maren**", "student": r["student"], "error": "ERROR"}
    head = f"# {r['student']} ({r['error'].replace('_', ' ')}, {r.get('manner')})\n\n"
    if "trouble" in r:
        return head + r["trouble"] + "\n"
    b = chess.Board(r["fen"])
    head += f"Against {r['foe']}, playing {r['you']}. `{r['fen']}`, the mistake is {b.san(chess.Move.from_uci(r['move']))}.  \nMaren's finding: **{(r['found'] or '-').replace('_', ' ')}** ({(r['family'] or '-').replace('_', ' ')}).\n\n"
    return head + "\n".join(f"{names[t['who']]}: {t['text']}  " for t in r["talk"]) + "\n"


async def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("games", nargs="*")
    p.add_argument("--students", choices=("first", "second", "third"), default="first")
    p.add_argument("--out", required=True)
    p.add_argument("--part", default="1/1")
    p.add_argument("--only", default="")
    p.add_argument("--at-once", type=int, default=4)
    p.add_argument("--strangers", action="store_true", help="she does not remember what she has said to the others")
    a = p.parse_args()
    files = a.games or [Path(__file__).with_name("games_third.jsonl" if a.students == "third" else "games.jsonl")]
    games = [json.loads(line) for f in files for line in Path(f).read_text().splitlines()]
    library, used = flat(games), set()
    i, n = map(int, a.part.split("/"))
    room = STUDENTS if a.students == "first" else drawn(a.students)
    chosen = [(no, s) for no, s in enumerate(room) if (not a.only or s.name in a.only.split(",")) and no % n == i - 1]
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    gate, lines = asyncio.Semaphore(a.at_once), Lines(None if a.strangers else out / "lines.jsonl")
    model = (os.environ["API"], os.environ["API_KEY"], os.environ["LLM"])
    llm, voice = LLM(*model), LLM(*model)
    people = People(MODELS / "maia3_23m.onnx", threads=1)
    async with Analyst(slots=2) as analyst:

        async def one(no: int, s: Student) -> None:
            async with gate:
                r = await Evening(s, no + {"first": 0, "second": 100, "third": 200}[a.students], games, library, used, llm, voice, analyst, people, lines).spend()
            no += 1
            (out / f"{no:02}-{s.name}.json").write_text(json.dumps(r, default=str))
            (out / f"{no:02}-{s.name}.md").write_text(markdown(r))
            print(f"{s.name:8} {s.error:22} -> {r.get('found')} {r.get('seconds')} s {r.get('trouble', '')}", flush=True)

        await asyncio.gather(*(one(no, s) for no, s in chosen))
    print(f"tutor ${llm.cost:.4f}, students ${voice.cost:.4f}")


if __name__ == "__main__":
    asyncio.run(main())
