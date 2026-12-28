"""Positions to solve: the student's own mistakes when they are due, positions for a theme, and quiet ones in between.

Nothing on the screen says which kind it is. A real game gives no warning either.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field

import chess

from luft.board import words
from luft.board.facts import line_facts, mistake_facts
from luft.board.judge import judge
from luft.board.model import Fact, Line, Names, Verdict
from luft.board.motifs import find_idea
from luft.lessons import cards, homework, plan, positions, skills
from luft.scenes import talk
from luft.scenes.base import CLEAR, Button, Scene, View, draw, ladder, place, play
from luft.store import memory
from luft.tutor.speak import Brief

RIGHT = 4.0  # win chance a move may lose and still count as right; the line Lichess draws as well


@dataclass
class Task:
    fen: str
    source: str  # own, theme, quiet
    skill: str
    caption: str = ""
    card: dict | None = None
    ref: str = ""
    rating: int | None = None
    names: Names | None = None
    data: dict = field(default_factory=dict)


def own(store, card: dict) -> Task:
    board = chess.Board(card["fen"])
    foe = memory.foe_name(card["foe"])
    caption = f"From your game with {foe}, {memory.when(card['at'], store.now())}." if foe else "From one of your games."
    return Task(card["fen"], "own", card["idea"], caption, card, f"m{card['mistake']}", names=_names(board.turn, card["foe"]))


def fresh(room, skill: str, n: int) -> list[Task]:
    """New positions from the library that train this skill, around the student's level and a little harder each time."""
    kinds = [k for k in plan.materials(skill) if k != "quiet"]
    out: list[Task] = [] if kinds else calm(room, n)
    for i in range(n if kinds else 0):
        kind = kinds[i % len(kinds)]
        taken = {t.ref for t in out}
        out += [Task(p["fen"], "theme", kind, ref=p["id"], rating=p["rating"]) for p in positions.themed(room.store, kind, room.rating - 60 + 50 * i, 3) if p["id"] not in taken][:1]
    return out


def calm(room, n: int) -> list[Task]:
    """Positions without a trick."""
    return [Task(p["fen"], "quiet", "quiet", ref=p["id"], rating=p["rating"]) for p in positions.quiet(room.store, room.rating, n)]


def _names(you: chess.Color, foe: str | None) -> Names:
    from luft.opponents.roster import EVERYONE

    p = EVERYONE.get(foe or "")
    return Names(you, p.name, p.he, p.him, p.his) if p else Names.colours(you)


class Cards(Scene):
    name = "cards"

    def __init__(self, room, tasks: list[Task], title: str = "Your positions", *, inside: int | None = None, quick: bool = False):
        """`inside` is the lesson this belongs to. `quick`: one try each, to see where the student stands."""
        super().__init__(room)
        self.tasks, self.title, self.inside, self.quick = tasks, title, inside, quick
        self.at, self.wrong, self.hints, self.level = 0, 0, 0, 0
        self.done, self.right = False, 0
        self.slip = ""  # the idea behind their first wrong move in this position
        self.log: list[dict] = []
        self.facts: list[Fact] = []
        self.board = chess.Board(tasks[0].fen) if tasks else chess.Board()

    @classmethod
    def due(cls, room) -> Cards:
        """What is waiting: their own moments, and for the homework some new ones when there are not enough of those."""
        s = room.store
        mine = [own(s, c) for c in cards.due(s)]
        if (task := homework.open_task(s)) and task["kind"] == "positions" and (short := task["target"] - homework.progress(s, task) - len(mine)) > 0:
            mine += fresh(room, json.loads(task["data"])["skill"], short)
        return cls(room, cards.mix(mine, calm(room, 3), room.rng))

    @classmethod
    def theme(cls, room, skill: str) -> Cards:
        """Practice on one subject, a little harder each time. Calm positions stay in: knowing the subject is hint enough."""
        return cls(room, [*fresh(room, skill, 1), *cards.mix(fresh(room, skill, 5)[1:], calm(room, 2), room.rng)], plan.GOALS[skill][0].capitalize())

    # -- what the student sees ------------------------------------------------------------------------------------------

    @property
    def task(self) -> Task:
        return self.tasks[min(self.at, len(self.tasks) - 1)]

    @property
    def names(self) -> Names:
        start = chess.Board(self.task.fen) if self.tasks else chess.Board()
        return self.task.names or Names.colours(start.turn) if self.tasks else Names(chess.WHITE)

    def view(self) -> View:
        you = self.names.you
        free = self.tasks and not self.done and self.at < len(self.tasks)
        return View(self.board, you, chess.COLOR_NAMES[you] if free else None, "puzzle", self.task.caption if self.tasks else "")

    def buttons(self) -> list[Button]:
        if not self.tasks or self.at >= len(self.tasks):
            return [Button("leave", "Done", "primary")]
        if self.done:
            return [Button("next", "Next" if self.at + 1 < len(self.tasks) else "Finish", "primary")]
        if self.quick:
            return [Button("show", "I don't see it")]
        return [Button("hint", "A hint"), Button("show", "Show me"), *([] if self.inside else [Button("leave", "Stop here")])]

    def extra(self) -> dict:
        return {"cards": {"title": self.title, "done": self.at, "total": len(self.tasks), "right": self.right, "log": self.log}}

    # -- the flow -------------------------------------------------------------------------------------------------------

    async def enter(self) -> None:
        if not self.tasks:
            await self.room.show()
            return await self.room.tell(Brief(act="nothing_due", ask=None, words=22, job="They want to look at their old positions, but none is due today. Tell them so, and suggest a game instead.",
                                              fallback=("Nothing is due today. Play a game and give me something to work with.",)))
        await self._deal(first=True)

    async def _deal(self, first: bool = False) -> None:
        self.board = chess.Board(self.task.fen)
        self.wrong = self.hints = self.level = 0
        self.done, self.facts = False, []
        await self.room.show()
        self.room.spawn(self.room.analyst.lines(self.board.copy(), 3))
        if first and not self.quick:
            await self.room.tell(Brief(act="deal", ask=None, words=30, names=self.names, now=self.board, facts=(Fact("rule", "general", "Some of these positions have something in them and some have nothing. You are not told which.", 0),),
                                       job=f"You put the first of {words.number(len(self.tasks))} positions on the board. They are to move, as in a game. Tell them the rule in your own words, briefly.",
                                       fallback=("Your move, as in a game. Some of these have something in them, some have nothing. I am not saying which.",)))
            await self.room.show()

    async def on_move(self, move: chess.Move, ms: int) -> None:
        if self.done:
            return await self.room.show()
        await self.room.look("thinking", True)
        v = await judge(self.room.analyst, self.board, move)
        self.room.busy = False
        if v.drop < RIGHT or v.label == "best":
            return await self._solved(v, ms)
        await self._not_yet(v)

    async def _solved(self, v: Verdict, ms: int) -> None:
        before, task = self.board.copy(), self.task
        self.board.push(v.move)
        self.done, self.right = True, self.right + (self.wrong == 0 and self.hints == 0)
        clean = self.wrong == 0
        self._record(clean, ms)
        await self.room.show()
        mine = v.best[0] if v.best[0].moves[0] == v.move else Line((v.move, *v.reply.moves), v.best[0].cp, v.best[0].mate)
        idea, there = find_idea(before, mine), find_idea(before, v.best[0])
        past = tuple(memory.similar(self.room.store, task.skill, None, 1)) if task.source == "own" else ()
        if idea.id != "quiet" and idea.gain >= 1:
            steps = line_facts(before, Line(mine.moves[: idea.ply + 2], mine.cp, mine.mate), self.names)
            facts = tuple(f for f in steps if f.id == steps[0].id or f.kind == "count")
            job = "They have found the move. Say in one or two short lines what it does, from the facts. Do not call it anything."
        elif there.id == "quiet" or there.gain < 1:
            facts = (Fact("quiet", "verdict", "Nothing was going on in this position. A calm move was all it needed.", 4, before.fen()),)
            job = "They have played a sound move in a position where there was nothing to win. Tell them there was nothing to find, and that this is worth knowing too."
        else:
            facts = (Fact("also", "verdict", "This move is just as good as the one the position is known for.", 4, before.fen()),)
            job = "They have found another way that is just as good. Say so in a few words."
        await self.room.tell(Brief(act="solved", angle="found", facts=facts, memories=past, ask=False, words=26, lines=2, names=self.names, now=self.board, before=before, job=job,
                                   praise="this is a position they got wrong in their own game" if task.source == "own" and clean else "", fallback=(" ".join(f.text for f in facts),)))
        await self.room.show()

    async def _not_yet(self, v: Verdict) -> None:
        """Show what happens after it, and let them look again."""
        self.wrong, self.slip = self.wrong + 1, v.idea.id
        after = self.board.copy()
        after.push(v.move)
        self.facts = mistake_facts(v, self.names, None)
        cues = [[CLEAR, play(self.board, v.move)], [{"do": "wait", "ms": 700}, CLEAR, place(self.board, "puzzle")]]
        if self.quick:
            return await self._noted(v, cues[0])
        if v.kind == "allowed" and v.reply.moves:
            answer = [f for f in self.facts if f.reveals == 4 and f.data.get("move")][:1]
            cues[0] += [{"do": "wait", "ms": 350}, play(after, v.reply.moves[0]), *draw(answer)]
            facts, secret = tuple(answer), tuple(f for f in self.facts if f.kind == "better")
            job = "They tried a move that does not work. First line: say what the other side does then, from the fact. Second line: the pieces are back, let them look again. No hint about the right move."
        else:
            known, secret = ladder(self.facts, 1)
            facts = tuple(f for f in known if f.reveals == 1)
            job = "Their move is playable but walks past something they had. First line: point at it in general words with the fact. Second line: the pieces are back, let them look again."
        await self.room.tell(Brief(act="not_yet", angle="hint", facts=facts, secret=secret, ask=None, words=26, lines=2, exactly=True, names=self.names, now=after, before=self.board, job=job,
                                   fallback=((facts[0].text if facts else "There is more in it.") + "\nLook again.",)), cues=cues)
        await self.room.show()

    async def _noted(self, v: Verdict, cue: list[dict]) -> None:
        """In the first lesson a miss is just information. Say what happens then, and go on."""
        after = self.board.copy()
        after.push(v.move)
        answer = [f for f in self.facts if f.reveals == 4 and f.data.get("move")][:1]
        if v.kind == "allowed" and v.reply.moves:
            cue = [*cue, {"do": "wait", "ms": 350}, play(after, v.reply.moves[0]), *draw(answer)]
            job = "They played a move that does not work. Say what the other side does then, from the fact, without any judgement, and leave it there."
        else:
            cue = [*cue, {"do": "wait", "ms": 500}, place(self.board, "puzzle"), play(self.board, v.best[0].moves[0]), *draw(answer)]
            job = "They played a quiet move and walked past something they had. Say what it was, from the fact, without any judgement, and leave it there."
        self._record(False, None)
        self.done = True
        await self.room.tell(Brief(act="noted", angle="tell", facts=tuple(answer), ask=False, words=24, names=self.names, now=after, before=self.board, after=(after,), job=job, fallback=tuple(f.text for f in answer) or ("There was more in it.",)), cues=[cue])
        await self.room.show()

    async def _hint(self, heard: str = "") -> None:
        if not self.facts:
            self.facts = await self._chance()
        self.level, self.hints = min(3, self.level + 1), self.hints + 1
        known, secret = ladder(self.facts, self.level)
        fresh = tuple(f for f in known if f.reveals == self.level)
        if not fresh:
            fresh = (Fact("calm", "verdict", "Look at what each side can take or threaten right now.", 1),)
        await self.room.tell(Brief(act=f"hint{self.level}", angle="hint", facts=fresh, known=known, secret=secret, heard=heard, ask=True, words=32, names=self.names, now=self.board, before=self.board,
                                   job="Give them a hint for this position from the facts, and end with a question. Do not say whether there is something to win unless the facts say so."), cues=[draw(fresh) if self.level >= 2 else []])
        await self.room.show()

    async def _chance(self) -> list[Fact]:
        """The hint ladder for a position nobody has moved in yet."""
        lines = await self.room.analyst.lines(self.board, 3)
        idea = find_idea(self.board, lines[0])
        if idea.id == "quiet" or idea.gain < 1:
            return []
        other = next((line for line in lines[1:]), lines[0])
        v = Verdict(self.board, other.moves[0], lines[0].win, other.win, "mistake", lines, Line(other.moves[1:] or (), None, None), idea, "missed")
        return [f for f in mistake_facts(v, self.names, None) if f.reveals]

    async def _show(self) -> None:
        lines = await self.room.analyst.lines(self.board, 3)
        best = lines[0]
        idea = find_idea(self.board, best)
        steps = line_facts(self.board, Line(best.moves[: max(1, idea.ply + 1)], best.cp, best.mate), self.names)
        self._record(False, None)
        self.done = True
        cues, boards, board = [], [], self.board
        for f in steps:
            beat = [CLEAR]
            if (uci := f.data.get("move")) and (m := chess.Move.from_uci(uci)) in board.legal_moves:
                beat.append(play(board, m))
                board = board.copy()
                board.push(m)
            cues.append([*beat, *draw([f])])
            boards.append(board)
        start, self.board = self.board, board
        await self.room.tell(Brief(act="show", angle="tell", steps=tuple(steps), facts=tuple(steps), ask=False, words=22, names=self.names, now=start, before=start, after=tuple(boards), job="They want to see it. Play it out and say what happens, move by move."), cues=cues)
        await self.room.show()

    def _record(self, clean: bool, ms: int | None) -> None:
        t, s = self.task, self.room.store
        # A calm position tests whether they see what the other side is up to, unless they simply had no plan.
        skill = t.skill if t.source != "quiet" else "planning" if self.wrong and self.slip == "quiet" else "threats"
        s.add("attempts", at=s.stamp(), source=t.source, ref=t.ref, skill=skill, rating=t.rating, right=int(clean), ms=ms, hints=self.hints, lesson=self.inside)
        skills.learn(s, skill, clean and not self.hints, t.rating or self.room.rating)
        if t.card:
            cards.answered(s, t.card, clean, self.hints)
        self.log.append({"source": t.source, "right": clean and not self.hints})

    async def on_say(self, text: str) -> None:
        heard = await self.room.hear(text, "They are solving a position. The tutor waits for their move.", self.board)
        if self.done:
            return await (self.on_act("next", {}) if heard.intent == "play_on" else talk.reply(self, heard))
        named = [m for x in heard.mentions for m in x.own_moves if m in self.board.legal_moves]
        if heard.intent == "why_not" and named:
            return await talk.reply(self, heard)
        if named and heard.intent in ("answers", "explains"):
            return await self.on_move(named[0], 0)
        if heard.intent in ("hint", "no_idea", "simpler"):
            return await self._hint(text)
        if heard.intent == "tell_me":
            return await self._show()
        if heard.intent == "play_on":
            await self.on_act("next", {})
            return
        await talk.reply(self, heard)

    async def on_act(self, name: str, args: dict) -> bool:
        match name:
            case "hint" if not self.done:
                await self._hint()
            case "show" if not self.done:
                await self._show()
            case "next":
                self.at += 1
                if self.at >= len(self.tasks):
                    return bool(await self._finish()) or True
                await self._deal()
            case "leave":
                await self._leave()
            case _:
                return False
        return True

    async def _finish(self) -> None:
        self.done = True
        if self.inside:
            return await self.room.pop(done=self.log)
        n = len(self.log)
        fact = Fact("score", "result", f"You solved {words.number(self.right)} of {words.number(n)} at the first try.", 0, data={"right": self.right, "total": n})
        await self.room.show()
        await self.room.tell(Brief(act="cards_done", facts=(fact,), ask=None, words=28, names=self.names, job="The positions are done. Say how it went, plainly, with the fact.", fallback=(fact.text,)))
        await self.room.show()

    async def _leave(self) -> None:
        await self.room.home()

    async def resume(self, result: dict) -> None:
        await self.room.show()
