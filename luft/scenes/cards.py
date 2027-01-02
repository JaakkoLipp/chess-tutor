"""Positions to solve: the student's own mistakes when they are due, positions for a theme, and quiet ones in between.

Nothing on the screen says which kind it is. A real game gives no warning either.
"""

from __future__ import annotations

import asyncio
import json
import re
from dataclasses import dataclass, field, replace

import chess

from luft.board import hints, words
from luft.board.facts import aloud, line_facts, mistake_facts, point
from luft.board.judge import follow, judge
from luft.board.model import Fact, Line, Names, Verdict
from luft.board.motifs import find_idea
from luft.lessons import cards, homework, plan, positions, skills, today
from luft.scenes import asked, talk
from luft.scenes.base import CLEAR, Button, Scene, View, draw, ladder, place, play
from luft.scenes.explore import Explore
from luft.store import memory
from luft.tutor import compose
from luft.tutor.blow import answered
from luft.tutor.speak import Brief

RIGHT = 4.0  # win chance a move may lose and still count as right; the line Lichess draws as well
CALM = 9.0  # where there is nothing to find, every sound move is right
LONGEST = 4  # moves of their own in one position
PAUSE = 0.4  # seconds between their move and the answer to it

_POINTS_AT = re.compile(r"\b(?:king|queen|rook|bishop|knight|horse|pawn)s?\b|\b[a-h][1-8]\b", re.I)
_NO_ANSWER = ("play_on", "tell_me", "feeling", "quiet", "goal", "resign", "progress", "takeback")  # a move named with one of these is not their answer
_RIGHT_ONE = re.compile(r"\bwhat (?:should|could|would|can|do|did|must) (?:i|you|he|she|one) (?:have )?(?:play(?:ed)?|do|done)\b|\b(?:right|best|better|good|correct|winning) (?:move|one|answer|reply)\b"
                        r"|\bwhat(?:'s| is| was| would(?:'ve| have)? been) (?:the )?(?:right|better|best|correct|it)\b|\bshow me\b|\bsolution\b|\binstead\b", re.I)
_ONCE_MORE = re.compile(r"\b(?:again|once more|one more time|repeat|slow(?:er|ly)|replay)\b|\bwhy (?:was|is) (?:that|it|this|my move|mine)\b|\bwhat(?:'s| is| was) wrong\b|\bwhat (?:just )?happened\b|\b(?:didn't|don't|did not|do not) (?:get|understand|follow|see) (?:that|it|why)\b", re.I)
_ONE_MORE_TRY = re.compile(r"\b(?:try|do|have) (?:it |that |this |one )?(?:again|once more|another (?:go|try))\b|\b(?:another|second|one more) (?:try|go|chance)\b|\btake (?:it|that|my move) back\b", re.I)
_CAN_IT = re.compile(r"\b(?:can|could)(?:n't| not)\b|\b(?:can|could) (?:\w+ ){1,3}not\b|\bwhy (?:not|don't|doesn't)\b", re.I)
_WHAT_IS_IT = re.compile(r"\bmate in (?:one|two|three|four|\d|how many)\b|\bhow (?:many moves|long) (?:is|are|does|do)\b|\bis (?:it|this|that|there) (?:a |an |one of |just )?(?:\w+ )?(?:check)?(?:mate|fork|pin|skewer|tactic|trick|combination|sacrifice|quiet|calm|nothing|something|anything|win)\b|\bwhat (?:kind|sort) of (?:puzzle|position|tactic)\b", re.I)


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
    avoid: str = ""  # in a quiet position: the natural move that loses something
    answer: tuple[str, ...] = ()  # the known solution of a position from the library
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
        out += [Task(p["fen"], "theme", kind, ref=p["id"], rating=p["rating"], answer=tuple(p["moves"])) for p in positions.themed(room.store, kind, room.rating - 60 + 50 * i, 3) if p["id"] not in taken][:1]
    return out


def calm(room, n: int) -> list[Task]:
    """Positions without a trick."""
    return [Task(p["fen"], "quiet", "quiet", ref=p["id"], rating=p["rating"], avoid=p["avoid"]) for p in positions.quiet(room.store, room.rating, n)]


def _names(you: chess.Color, foe: str | None) -> Names:
    from luft.opponents.roster import EVERYONE

    p = EVERYONE.get(foe or "")
    return Names(you, p.name, p.he, p.him, p.his) if p else Names.colours(you)


_MY_MOVE = re.compile(r"\b(?:wrong|bad) (?:with|about) (?:my|mine|it|that)\b|\bwhy (?:is|was|isn't|wasn't) (?:my|mine)\b|\bwhat about my\b", re.I)
_HOW_TO_SEE = re.compile(r"\bhow (?:could|can|should|do|would|am|was) i\b.{0,20}\b(?:seen?|known?|spot|spotted|find|found|notice|noticed|see)\b|\bwhat (?:should|must|do|could) i (?:have )?(?:look|looked|check|checked)\b", re.I)
_HABIT = {"trapped": "threats", "defender": "loose", "promotion": "endgame", "quiet": "planning"}


class Cards(Scene):
    name = "cards"
    offered = False  # that they may try one again

    def __init__(self, room, tasks: list[Task], title: str = "Your positions", *, inside: int | None = None, quick: bool = False):
        """`inside` is the lesson this belongs to. `quick`: one try each, to see where the student stands."""
        super().__init__(room)
        self.tasks, self.title, self.inside, self.quick = tasks, title, inside, quick
        self.at, self.wrong, self.hints, self.level = 0, 0, 0, 0
        self.done, self.right = False, 0
        self.found: list[str] = []  # the ideas behind their right moves in this position
        self.named: set[str] = set()  # what she has called by its name already
        self.ms = 0
        self.slip = ""  # the idea behind their first wrong move in this position
        self.log: list[dict] = []
        self.facts: list[Fact] = []
        self.board = chess.Board(tasks[0].fen) if tasks else chess.Board()
        self.tried: chess.Board | None = None  # their move on the board, while she looks at it
        self.heading = title
        self.slipped: tuple[chess.Board, Fact] | None = None  # where their last wrong move led, and what the other side does then
        self._clear()

    def _clear(self) -> None:
        """Nothing has been said yet about how this position ended."""
        self.mine: chess.Move | None = None  # the move that ended it
        self.seen: list[chess.Board] = []  # every position she has shown since, beginning with the one they had to solve
        self.told: tuple[Brief, list] | None = None  # what she said about it, for whoever wants to see it once more
        self.open = False  # they lost something, and have not been told what was better: they may try it again
        self.retry = False  # they are doing just that, and it does not count any more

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
        return View(self.tried or self.board, you, chess.COLOR_NAMES[you] if free and not self.tried else None, "puzzle", self.task.caption if self.tasks else "")

    def buttons(self) -> list[Button]:
        if not self.tasks or self.at >= len(self.tasks):
            return [Button("leave", "Done", "primary")]
        if self.done:
            return [Button("next", "Next" if self.at + 1 < len(self.tasks) else "Finish", "primary"), *([Button("again", "Try it again")] if self.open else [])]
        if self.quick:
            return [Button("show", "I don't see it")]
        return [Button("hint", "A hint"), Button("show", "Show me"), *([] if self.inside else [Button("leave", "Stop here")])]

    def extra(self) -> dict:
        return {"cards": {"title": self.title, "done": self.at, "total": len(self.tasks), "right": self.right, "log": self.log}}

    # -- the flow -------------------------------------------------------------------------------------------------------

    async def enter(self) -> None:
        if not self.tasks:
            await self.room.show()
            self.room.offer = "start_game", {"opponent": today.near(self.room.rating).id}
            return await asked.say(self, "nothing_due", asked.line(self, "nothing_due"))
        await self._deal(first=True)

    async def _deal(self, first: bool = False) -> None:
        self.board = chess.Board(self.task.fen)
        self.wrong = self.hints = self.level = self.ms = 0
        self.done, self.facts, self.found = False, [], []
        self.slipped = self.fell = self.miss = None
        self._clear()
        await self.room.show()
        self.room.spawn(self.room.analyst.lines(self.board.copy(), 3))
        if first and not self.quick:
            await asked.say(self, "deal", asked.line(self, "cards_open"))

    async def on_move(self, move: chess.Move, ms: int, asked: bool = False) -> None:
        """`asked`: they only ask about the move. If it is right it counts, if not it costs them nothing."""
        if self.done:
            return await self.room.show()
        self.tried = self.board.copy()
        self.tried.push(move)
        await self.room.look("thinking", True)
        v = await judge(self.room.analyst, self.board, move)
        self.room.face, self.room.busy, self.tried = "calm", False, None
        self.ms += ms
        if v.drop < (CALM if self.calm else RIGHT) or v.label == "best":
            return await self._right(v)
        if asked and self.quick:  # "why not the king there?" is a question, and she shows what comes of it. Their one try is still theirs
            return await self.room.push(Explore(self.room, self.board, move, self.names))
        await self._not_yet(v, asked)

    @property
    def calm(self) -> bool:
        """Nothing to win here, or a moment of their own in which they have to avoid something. Any sound move will do."""
        return "quiet" in (self.task.source, self.task.skill) or bool(self.task.card) and self.task.card.get("kind") == "allowed"

    def _pick(self, options) -> str:
        return self.room.pick(options)

    async def _right(self, v: Verdict) -> None:
        """Right. When the point of it is still to come, the other side answers and they play on, as they would in a game."""
        before = self.board.copy()
        self.board.push(v.move)
        await self.room.show()
        best = await self._told(before, v.best[0])
        mine = best if best.moves[0] == v.move else await follow(self.room.analyst, before, Line((v.move, *v.reply.moves), v.best[0].cp, v.best[0].mate))
        idea = find_idea(before, mine)
        self.found.append(idea.id)
        wins = not self.calm and idea.id != "quiet" and idea.gain >= 1
        steps = line_facts(before, mine, self.names, since=chess.Board(self.task.fen)) if wins or len(self.found) > 1 else []
        left = sum("move" in f.data for f in steps)
        if wins and idea.id == "promotion" and idea.ply:  # that can take many moves, and each of them is easy
            steps = [Fact("runs", "line", f"{steps[0].text} {self._gets_through(mine, idea)}", 4, self.board.fen(), arrows=steps[0].arrows, tone="good", data=steps[0].data)]
        elif wins and left >= 3 and len(self.found) < LONGEST:
            await asyncio.sleep(PAUSE)
            answer, start = steps[1], self.board.copy()
            self.board.push(mine.moves[1])
            self.facts, self.level, self.slipped = [], 0, None
            await self.room.tell(Brief(act="goes_on", job="", by_hand=True, facts=(answer,), names=self.names, now=self.board, before=start, fallback=tuple(f"{answer.text} {x}" for x in hints.usable(compose.LINES["and_now"], {"last"} if left == 3 else set()))), cues=[[CLEAR]])
            return await self.room.show()
        await self._solved(v, before, steps, find_idea(before, best))

    def _gets_through(self, line: Line, idea) -> str:
        """The pawn that becomes a queen a few moves later, and where it stands now."""
        square = line.moves[idea.ply].from_square
        for m in reversed(line.moves[1 : idea.ply]):
            square = m.from_square if m.to_square == square else square
        return self._pick(compose.lines("gets_through", it="it" if square == line.moves[0].to_square else f"your pawn on {chess.square_name(square)}"))

    async def _solved(self, v: Verdict, before: chess.Board, steps: list[Fact], there) -> None:
        task, clean = self.task, self.wrong == 0 and self.hints == 0
        self.done, self.open = True, False
        self.mine, self.seen, self.told = v.move, [before, self.board.copy()], None
        self._record(self.wrong == 0, self.ms)
        self.room.face = "amused" if clean and task.source == "own" else "calm"
        await self.room.show()
        past = None
        if why := await self._averted(v):
            why = point(before, v.move, self.names) or why
            facts, text = (why,), why.text
        elif steps:
            took = before.piece_type_at(v.move.to_square)
            news = lambda f: f.kind == "count" and f.data["got"] and not f.data["lost"] and f.data["got"] != ({chess.piece_name(took): 1} if took else None)  # noqa: E731
            facts = (steps[0], *(f for f in steps[1:] if ", mate" not in steps[0].text and news(f)))  # what it comes to, when the move itself does not say it
            text = " ".join(f.text for f in facts)
            if len(facts) == 1 and not before.is_capture(v.move) and not self.board.is_check():
                text += f" {self._pick(compose.BEST if v.move == v.best[0].moves[0] else compose.LINES['as_good'])}"
            if len(self.found) > 1 and (name := self.found[0]) not in self.named and f"named_{name}" in compose.LINES:
                self.named.add(name)
                text += "\n" + self._pick(compose.LINES[f"named_{name}"])
        elif avoided := await self._avoided(before, v.move):
            facts, text = (avoided,), avoided.text
        elif does := point(before, v.move, self.names):  # no trick, but a move that wants something
            facts, text = (does,), does.text
        else:
            calm = task.source != "theme" and (there.id == "quiet" or there.gain < 1) and not (len(v.best) > 1 and v.best[0].win - v.best[1].win >= 8)  # one move was clearly better than all others: that is no quiet position
            facts = (Fact("quiet" if calm else "also", "verdict", self._pick(compose.LINES["quiet_solved" if calm else "as_good"]), 4, before.fen()),)
            text = facts[0].text
        if task.source == "own" and clean and task.card and task.card.get("foe"):
            past = memory.of(self.room.store, task.card["mistake"])
            text += "\n" + self._pick([x.format(when=past.when, When=past.when[:1].upper() + past.when[1:], foe=past.foe, Foe=past.foe) for x in compose.REDEEMED])
        await self.room.tell(Brief(act="solved", job="", by_hand=True, facts=facts, recall=past, names=self.names, now=self.board, before=before, fallback=(text,)))
        await self.room.show()

    async def _averted(self, v: Verdict) -> Fact | None:
        """An old mistake of their own: what has become of the blow that they walked into then?"""
        c = self.task.card
        if not c or c.get("kind") != "allowed" or not c.get("reply"):
            return None
        was = chess.Board(self.task.fen)
        was.push_uci(c["played"])
        return await answered(self.room.analyst, self.room.rng, self.names, was, chess.Move.from_uci(c["reply"]), self.board, v.win_before - 6)

    async def _told(self, board: chess.Board, best: Line) -> Line:
        """The engine's line, long enough to explain. If it hides the trick, the solution that came with the position shows it."""
        best = await follow(self.room.analyst, board, best)
        answer = tuple(chess.Move.from_uci(u) for u in self.task.answer)
        if answer and board.fen() == chess.Board(self.task.fen).fen() and answer[0] == best.moves[0] and find_idea(board, best).id == "quiet":
            return Line(answer, best.cp, best.mate)
        return best

    async def _avoided(self, before: chess.Board, move: chess.Move) -> Fact | None:
        """There was nothing to win, but there was something to walk into."""
        trap = self.fell or (chess.Move.from_uci(self.task.avoid) if self.task.avoid else None)
        if trap in (None, move) or not (v := await judge(self.room.analyst, before, trap)).is_mistake:
            return None
        that = words.say(before, trap)
        That = that[:1].upper() + that[1:] + ("," if ", " in that else "")  # "Queen takes b7, check, would have been a mistake."
        text = self._pick([t.format(that=that, That=That) for t in compose.AVOIDED])
        if v.kind == "allowed" and (blow := next((f for f in mistake_facts(v, self.names) if f.id == "answer"), None)):  # and why
            text += f" This is what happens then: {blow.text}"
        return Fact("avoided", "verdict", text, 4, before.fen(), data={"move": trap.uci(), "proof": [["worse", v.win_before, v.win_after]]})

    async def _not_yet(self, v: Verdict, asked: bool = False) -> None:
        """Show what happens after it, and let them look again."""
        self.wrong, self.slip = self.wrong + (not asked), v.idea.id
        after = self.board.copy()
        after.push(v.move)
        self.facts = mistake_facts(v, self.names, None)
        if self.quick:
            return await self._noted(v, after)
        shown, back = [CLEAR, play(self.board, v.move)], [{"do": "wait", "ms": 900}, CLEAR, place(self.board, "puzzle")]
        if v.idea.id == "quiet" and not (v.plain and v.kind == "allowed"):
            facts = (Fact("slow", "verdict", self._pick(compose.SLOWLY), 1, after.fen()),)
            text = facts[0].text
        elif v.kind == "allowed" and v.reply.moves and (answer := [f for f in self.facts if f.reveals == 4 and f.data.get("move")][:1]):
            shown += [{"do": "wait", "ms": 450}, play(after, v.reply.moves[0]), *draw(answer)]
            facts, text = tuple(answer), answer[0].text
            self.slipped = after, answer[0]
        else:
            facts = (Fact("more", "verdict", compose.walks_past(self._pick, v, self.names.foe), 1, self.board.fen()),)
            text = facts[0].text
        await self.room.tell(Brief(act="not_yet", job="", by_hand=True, facts=facts, names=self.names, now=after, before=self.board, fallback=(f"{text}\n{self._pick(compose.LINES['look_again'])}",)), cues=[shown, back])
        await self.room.show()

    async def _noted(self, v: Verdict, after: chess.Board) -> None:
        """In the first lesson a miss is just information. Say what happens then, or what was there, and go on."""
        self._record(False, None)
        self.done, self.mine, self.miss = True, v.move, v
        best = await self._told(self.board, v.best[0])
        there = find_idea(self.board, best)
        if v.kind == "allowed" and v.reply.moves and (self.calm or there.id == "quiet" or there.gain < 1):  # where there was something to find, that is what they want to know
            start, line, steps, shown = after, v.reply, [], [CLEAR, play(self.board, v.move), {"do": "wait", "ms": 450}]
            self.open = True
        else:
            start, line, steps, shown = self.board, best, [Fact("more", "verdict", self._pick(compose.filled(compose.MISSED, foe=self.names.foe)), 1, self.board.fen())], [CLEAR, {"do": "wait", "ms": 300}, place(self.board, "puzzle")]
        told = [f for f in line_facts(start, line, self.names, since=self.board) if not (f.kind == "count" and ("nobody" in f.text or f.data["mate"]))]
        steps += told if len(told) <= (5 if line.mate and abs(line.mate) <= 3 else 3) else [told[0], *(f for f in told[1:] if f.kind == "count")]
        cues, board, self.seen = [], start, [self.board.copy(), *([after] if start is after else [])]
        for i, f in enumerate(steps):
            beat = list(shown) if i == 0 else [CLEAR]
            if (uci := f.data.get("move")) and (m := chess.Move.from_uci(uci)) in board.legal_moves:
                beat.append(play(board, m))
                board = board.copy()
                board.push(m)
                self.seen.append(board)
            cues.append([*beat, *draw([f])])
        self.told = Brief(act="noted", job="", by_hand=True, steps=tuple(steps), facts=tuple(steps), names=self.names, now=after, before=self.board), cues
        await self.room.tell(self.told[0], cues=cues)
        if self.open and not self.offered:
            self.offered = True
            await asked.say(self, "try_it_again", asked.line(self, "try_it_again"))
        await self.room.show()

    def held_back(self) -> tuple[tuple[Fact, ...], tuple[Fact, ...]]:
        if self.done:
            return (), ()
        known, secret = ladder(self.facts, self.level)
        if self.slipped:  # they have seen what goes wrong, so only the better move is left to find
            return (*known, self.slipped[1]), tuple(f for f in secret if f.kind == "better")
        return known, secret

    async def prepare(self) -> None:
        if not self.facts and not self.done:
            self.facts = await self._chance()

    def rephrase(self) -> str:
        if self.done or not self.level:
            return "" if self.done else self._pick(compose.LINES["puzzle_again"])
        fact = next((f for f in self.facts if f.reveals == self.level), None)
        if not fact:
            return self._pick(compose.LINES[f"calm_{self.level}"])
        return self._pick(fact.data["ask"] if self.level == 1 else aloud(fact))

    def answer_to_it(self) -> Fact | None:
        return self.slipped[1] if self.slipped and not self.done else None

    async def _hint(self) -> None:
        if not self.facts:
            self.facts = await self._chance()
        self.level, self.hints = min(3, self.level + 1), self.hints + 1
        known, secret = ladder(self.facts, self.level)
        fact = next((f for f in known if f.reveals == self.level), None)
        if fact:
            text = self.room.first_hint(fact, self._pick(fact.data["ask"])) if self.level == 1 else self._pick(aloud(fact))
        elif self.level < 3 and (was := self._then()):  # they have been here before
            text = was
        else:  # nothing to find here. The first hint does not say so: in a game nobody would
            text = self._pick(compose.LINES[f"calm_{self.level}"])
        await self.room.tell(Brief(act=f"hint{self.level}", job="", by_hand=True, facts=(fact,) if fact else (), known=known, secret=secret, names=self.names, now=self.board, before=self.board, fallback=(text,)),
                             cues=[[CLEAR, *draw((fact,))] if fact and self.level >= 2 else [CLEAR]])
        await self.room.show()

    def _then(self) -> str:
        """An old moment of their own: what they played in that game is a better hint than any question out of a book."""
        c, board = self.task.card, self.board
        if not c or c.get("kind") != "allowed" or not c.get("reply") or board.fen() != self.task.fen:
            return ""
        played = chess.Move.from_uci(c["played"])
        after = board.copy(stack=False)
        after.push(played)
        if self.level == 1:
            return asked.line(self, "own_then", move=words.say(board, played), foe=self.names.foe)
        return asked.line(self, "own_then_answer", move=words.say(board, played), reply=words.say(after, chess.Move.from_uci(c["reply"])), foe=self.names.foe)

    async def _chance(self) -> list[Fact]:
        """The hint ladder for a position nobody has moved in yet."""
        lines = await self.room.analyst.lines(self.board, 3)
        lines = (await self._told(self.board, lines[0]), *lines[1:])
        idea = find_idea(self.board, lines[0])
        if idea.id == "quiet" or idea.gain < 1:
            return []
        other = next((line for line in lines[1:]), lines[0])
        v = Verdict(self.board, other.moves[0], lines[0].win, other.win, "mistake", lines, Line(other.moves[1:] or (), None, None), idea, "missed")
        return [f for f in mistake_facts(v, self.names, None) if f.reveals]

    async def _show(self) -> None:
        self._record(False, None)
        self.done, self.open = True, False
        await self._play_best(self.board)

    async def _play_best(self, start: chess.Board) -> None:
        """The best move in `start`, and what comes of it."""
        self.board = start.copy()
        best = (await self.room.analyst.lines(self.board, 3))[0]
        steps = line_facts(self.board, await self._told(self.board, best), self.names)
        if steps[-1].kind == "count" and not steps[-1].data["got"] and not steps[-1].data["lost"] and not steps[-1].data["mate"]:  # nothing is won: then what the move does is all there is to say
            aim = point(self.board, best.moves[0], self.names)
            steps = [replace(steps[0], text=aim.text if aim else steps[0].text, arrows=aim.arrows if aim else ()), Fact("nothing", "verdict", asked.line(self, "nothing_to_win"), 0)]
        self.mine, self.seen = best.moves[0], [self.board.copy()]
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
        self.seen += boards
        self.told = Brief(act="show", angle="tell", steps=tuple(steps), facts=tuple(steps), by_hand=True, names=self.names, now=start, before=start, after=tuple(boards), job=""), cues
        await self.room.tell(self.told[0], cues=cues)
        await self.room.show()

    def _record(self, clean: bool, ms: int | None) -> None:
        if self.retry:
            return
        self.right += clean and not self.hints
        t, s = self.task, self.room.store
        # A calm position tests whether they see what the other side is up to, unless they simply had no plan.
        skill = t.skill if t.source != "quiet" else "planning" if self.wrong and self.slip == "quiet" else "threats"
        s.add("attempts", at=s.stamp(), source=t.source, ref=t.ref, skill=skill, rating=t.rating, right=int(clean), ms=ms, hints=self.hints, lesson=self.inside)
        skills.learn(s, skill, clean and not self.hints, t.rating or self.room.rating)
        if t.card:
            cards.answered(s, t.card, clean, self.hints)
        self.log.append({"source": t.source, "right": clean and not self.hints, "clean": clean, "solved": ms is not None})

    async def on_say(self, text: str) -> None:
        if self.done:
            return await self._afterwards(text)
        heard = await self.room.hear(text, "They are solving a position. The tutor waits for their move.", self.board, tried=self.slipped[0] if self.slipped else None)
        if heard.hearsay or heard.intent == "question":
            await self.prepare()
        if (named := words.definite(heard.mentions, self.board, foe=False)) and heard.intent not in _NO_ANSWER:  # "can my queen take it?" is an answer with a question mark
            return await self.on_move(named, 0, asked=heard.intent == "why_not" or "?" in text)
        if not named and _WHAT_IS_IT.search(text):  # "is it mate in one?"
            return await asked.say(self, "not_telling", asked.line(self, "not_telling"))
        if not named and heard.intent in ("why_not", "answers", "explains") and words.open_ended(heard.mentions, self.board):
            await self.room.tell(Brief(act="where_to", job="", by_hand=True, names=self.names, now=self.board, fallback=compose.LINES["which_square"]))
            return await self.room.show()
        if heard.intent == "standing":
            return await asked.standing(self, self.board, silent=True)
        if self.quick and heard.intent == "no_idea":  # the same as the button
            return await self._show()
        if heard.intent in ("hint", "no_idea", "simpler", "threat", "was_it_ok"):
            return await self._hint()
        if heard.intent == "tell_me":
            return await self._show()
        if heard.intent == "play_on":
            await self.on_act("next", {})
            return
        if heard.intent in ("answers", "explains", "chat") and not named and not heard.hearsay and len(text.split()) <= 9 and _POINTS_AT.search(text):  # "the rook on h7?"
            return await asked.say(self, "play_it", asked.line(self, "play_it"))
        await talk.reply(self, heard)

    async def _afterwards(self, text: str) -> None:
        """This position is over, and they want to know more: what was right, what about another move, show me that again."""
        boards = self.seen or [self.board]
        heard = await self.room.hear(text, "A position has just been solved or shown, and the student says something about it.", *boards)
        if self.open and (_ONE_MORE_TRY.search(text) or heard.intent == "takeback"):
            return await self._once_more()
        if heard.intent == "play_on":
            return bool(await self.on_act("next", {})) or None
        for board in boards:  # "why can't the king just take it?" is about the position after the capture
            move = words.definite(heard.mentions, board)
            if move and not (board is boards[0] and move == self.mine):
                if _CAN_IT.search(text) and not re.search(r"\bwhy not\b", text, re.I):
                    await asked.say(self, "it_can", asked.line(self, "it_can"))
                return await self.room.push(Explore(self.room, board, move, self.names))
        said = text.replace("\u2019", "'")
        if self.miss and _MY_MOVE.search(said):
            return await self.room.push(Explore(self.room, boards[0], self.miss.move, self.names))
        if _HOW_TO_SEE.search(said):
            idea = self.miss.idea.id if self.miss else self.found[0] if self.found else find_idea(boards[0], (await self.room.analyst.lines(boards[0], 1))[0]).id
            return await asked.say(self, "how_to_see", asked.line(self, "how_to_see", habit=plan.GOALS[_HABIT.get(idea, idea if idea in plan.GOALS else "calculation")][1]))
        if self.told and _ONCE_MORE.search(said) and not _RIGHT_ONE.search(said):
            await self.room.tell(self.told[0], cues=self.told[1])
            return await self.room.show()
        if _RIGHT_ONE.search(said) or heard.intent in ("tell_me", "hint", "no_idea"):
            if self.open:
                self.open = False
                return await self._play_best(boards[0])
            if self.told:
                await self.room.tell(self.told[0], cues=self.told[1])
                return await self.room.show()
            return await asked.say(self, "yours_was_it", asked.line(self, "yours_was_it"))
        await talk.reply(self, heard)

    async def _once_more(self) -> None:
        """The same position, for them alone: it has been counted already."""
        self.board, self.done, self.open, self.retry = self.seen[0].copy(), False, False, True
        self.wrong = self.hints = self.level = 0
        self.facts, self.found, self.fell = [], [], self.mine
        await self.room.show()
        await asked.say(self, "look_again", asked.line(self, "look_again"))

    async def on_act(self, name: str, args: dict) -> bool:
        match name:
            case "again" if self.done and self.open:
                await self._once_more()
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
        await self.room.show()
        await asked.say(self, "cards_done", " ".join(self._score()))

    def _score(self) -> list[str]:
        """How it went, what comes back tomorrow, and what that means for the homework."""
        n, right, s = len(self.log), self.right, self.room.store
        fill = {"n": words.number(n), "N": words.number(n).capitalize(), "right": words.number(right), "Right": words.number(right).capitalize()}
        kind = "none" if not n else "all" if right == n > 1 else "one" if right == n else "shown" if n == 1 else "some" if right else "zero"
        out = [asked.line(self, f"score_{kind}", **fill)]
        if back := sum(x["source"] == "own" and not x["clean"] for x in self.log):
            out.append(asked.line(self, "back_tomorrow" if n == 1 else "back_tomorrow_more"))
        if right and (task := homework.open_task(s)) and task["kind"] == "positions" and task["done"] < task["target"]:
            left = task["target"] - homework.progress(s, task)
            if left <= 0 or not back:
                out.append(asked.line(self, "homework_left", left=words.number(left)) if left > 0 else asked.line(self, "homework_done"))
        return out

    async def _leave(self) -> None:
        await self.room.home()

    async def resume(self, result: dict) -> None:
        await self.room.show()
