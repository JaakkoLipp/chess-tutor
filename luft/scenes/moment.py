"""One mistake, from "what were you thinking?" to a better move the student can explain. The heart of Luft.

    ask ─► (probe) ─► hint 1 ─► 2 ─► 3 ─► show ─┐
                        │                       ├─► (split) ─► retry ─► why ─► back to the game
                        └─► simple ─► found ────┘

She always asks before she explains. Then she says plainly that the move costs something, and leaves the finding to the
student: each hint gives away a little more, and only when they are still stuck. They can answer in words or by moving the
opponent's piece, take the move back or play on at any time. What happens next is decided here, by code; the language
model only finds the words. The order follows references/human-coaching.md.
"""

from __future__ import annotations

import chess

from luft.board import words
from luft.board.facts import mistake_facts
from luft.board.judge import judge
from luft.board.model import MATE_GAIN, Fact, Names, Verdict
from luft.board.motifs import find_idea
from luft.board.simplify import library, simplify
from luft.scenes import talk
from luft.scenes.base import CLEAR, Button, Scene, View, draw, ladder, place, play
from luft.store import memory
from luft.tutor import answers, compose, diagnosis, glossary
from luft.tutor.listen import Heard
from luft.tutor.speak import Brief

GIVES_IT_AWAY = r"\b(mistakes?|wrong|blunders?|bad|careful|trouble|danger\w*|problems?|unfortunate\w*|are you sure|oops|regret|threat\w*|miss(?:ed|ing)?|overlook\w*|costs? you|los(?:e|es|ing|t))\b"


def _cap(s: str) -> str:
    return s[:1].upper() + s[1:]


def _share(percent: float) -> str:
    """35 -> 'about one in three'. Honest and easy to hear."""
    return next(text for limit, text in ((22, "about one in five"), (29, "about one in four"), (40, "about one in three"), (57, "about half"), (72, "about two in three"), (101, "most")) if percent < limit)


class Moment(Scene):
    name = "moment"

    def __init__(self, room, verdict: Verdict, names: Names, *, ms: int | None = None, usual_ms: int | None = None, game: int | None = None,
                 source: str = "game", row: int | None = None, setback: bool = False, share: float | None = None):
        super().__init__(room)
        self.v, self.who, self.ms, self.game, self.source, self.row = verdict, names, ms, game, source, row
        self.after = verdict.board.copy()
        self.after.push(verdict.move)
        self.facts: list[Fact] = mistake_facts(verdict, names, ms)
        self.share = share  # how many out of a hundred at this level play the same move
        self.diagnosis = diagnosis.Diagnosis()
        diagnosis.from_board(self.diagnosis, verdict, ms, usual_ms, setback)
        self.stage, self.level, self.hints, self.tries = "ask", 0, 0, 0
        self.probed = self.told = self.solved = self.reminded = False
        self.words = ""  # how the student explained the move, in their own words
        self.simple = None
        self.second: Verdict | None = None  # the latest second try that did not work
        self.new: chess.Move | None = None  # the move they play instead
        self.log = [("stage", "ask")]

    # -- what the student sees ------------------------------------------------------------------------------------------

    @property
    def names(self) -> Names:
        return self.who

    @property
    def game_id(self) -> int | None:
        return self.game

    @property
    def missed(self) -> bool:
        """The student walked past something of their own; nobody punishes the move."""
        return self.v.kind == "missed"

    @property
    def scene_board(self) -> chess.Board:
        """The full position the current question is about."""
        return self.v.board if self.missed else self.after

    def view(self) -> View:
        you, foe = chess.COLOR_NAMES[self.who.you], chess.COLOR_NAMES[not self.who.you]
        if self.stage == "simple":
            small = chess.Board(self.simple.fen)
            return View(small, self.who.you, chess.COLOR_NAMES[small.turn], "simple", "Fewer pieces, same idea. Play the move.")
        if self.stage == "retry":
            return View(self.v.board, self.who.you, you, "game", "One move earlier. Your turn.")
        if self.stage == "why":
            new = self.v.board.copy()
            new.push(self.new)
            return View(new, self.who.you)
        if self.stage == "hint":
            return View(self.scene_board, self.who.you, you if self.missed else foe, "game", "Tell me, or play it." if self.missed else f"Tell me, or move {self.who.foe}'s piece to show me.")
        return View(self.after, self.who.you)

    def buttons(self) -> list[Button]:
        match self.stage:
            case "ask" | "probe" | "split":
                return [Button("takeback", "Take it back"), Button("play_on", "Keep my move")]
            case "why":
                return [Button("play_on", "Play on", "primary")]
            case "simple":
                return [Button("hint", "A hint"), Button("back", "Back to my position", "primary")]
            case "retry":
                return [*([Button("show", "Show me")] if self.tries >= 2 or self.told else []), Button("play_on", "Keep the old move")]
        more = Button("hint", "Another hint", "primary") if self.level < 3 else Button("show", "Show me", "primary")
        easier = [Button("simpler", "Fewer pieces")] if self.level >= 2 and self.simple is None else []
        return [more, *easier, Button("takeback", "Take it back"), Button("play_on", "Keep my move")]

    # -- the question ---------------------------------------------------------------------------------------------------

    async def enter(self) -> None:
        v, store = self.v, self.room.store
        if self.row is None:
            self.row = store.add(
                "mistakes", game=self.game, ply=v.board.ply(), at=store.stamp(), source=self.source, fen=v.board.fen(), played=v.move.uci(),
                reply=v.reply.moves[0].uci() if v.reply.moves else None, better=v.best[0].moves[0].uci(), idea=v.idea.id, kind=v.kind,
                win_before=v.win_before, win_after=v.win_after, ms=self.ms)
        store.set("mistakes", self.row, told=1)
        await self.room.look("leaning", True)
        known, secret = ladder(self.facts, 0)
        await self._tell(
            "ask", "ask", "You have stopped the game after their move. Find out what they were thinking when they played it. You are curious, nothing more: do not say or hint that anything is wrong with the move, and do not comment on it.",
            facts=known, secret=secret, ask=True, words=22, forbid=GIVES_IT_AWAY, fallback=self._lines("ask"), cues=[[]])

    async def _tell(self, act: str, angle: str, job: str, *, cues=None, now: chess.Board | None = None, stage: str | None = None, blind: bool = False, **more):
        """Say something about this moment. `stage` is the one that begins when it has been said. `blind`: not about the board."""
        said = await self.room.tell(Brief(act=act, angle=angle, job=job, names=self.who, now=None if blind else now or self.after, before=None if blind else self.v.board, **more), cues=cues)
        if stage:
            self.stage = stage
            self.log.append(("stage", stage))
        self.room.face = "listening" if self.stage in ("ask", "probe", "split", "hint", "simple", "why") else "calm"
        await self.room.show()
        return said

    def _lines(self, kind: str) -> tuple[str, ...]:
        b, m = self.v.board, self.v.move
        return compose.lines(kind, move=words.say(b, m), piece=chess.piece_name(b.piece_type_at(m.from_square)), foe=self.who.foe, he=self.who.he, him=self.who.him, his=self.who.his)

    def _fresh_line(self, kind: str) -> str:
        recent = set(self.room.store.recent(n=40))
        options = [x for x in self._lines(kind) if x not in recent] or list(self._lines(kind))
        return self.room.rng.choice(options)

    def _context(self) -> str:
        last = self.room.store.recent(n=1)
        return f"The student played {words.say(self.v.board, self.v.move)}. The tutor just said: \"{last[0] if last else ''}\""

    # -- what they say ----------------------------------------------------------------------------------------------------

    async def on_say(self, text: str) -> None:
        heard = await self.room.hear(text, self._context(), self.after, self.v.board)
        match self.stage:
            case "ask" | "probe":
                return await self._thinking(heard)
            case "split":
                return await self._was_it_seen(heard)
            case "why":
                return await self._in_their_words(heard)
        if await self._wish(heard):
            return
        if (named := self._own_move(heard)) and (self.stage == "retry" or self.missed):
            return await self._again(named)
        if self.stage == "retry":
            return await talk.reply(self, heard)
        await self._answer(heard)

    def _own_move(self, heard: Heard) -> chess.Move | None:
        return next((m for x in heard.mentions for m in x.own_moves if m in self.v.board.legal_moves), None)

    def _foe_move(self, heard: Heard) -> chess.Move | None:
        return next((m for x in heard.mentions for m in x.foe_moves if m in self.after.legal_moves), None)

    async def _wish(self, heard: Heard) -> bool:
        """The student wants something other than to answer."""
        match heard.intent:
            case "takeback" | "play_on":
                await self.on_act(heard.intent, {})
            case "tell_me":
                await (self._show() if self.level >= 2 or self.stage == "retry" else self._hint(heard))
            case "simpler":
                await self._simpler(heard)
            case "hint" | "no_idea":
                await (self._nudge(heard) if self.stage == "retry" else self._hint(heard))
            case "why_not" if not self._own_move(heard) and not self._foe_move(heard) and not any(m.illegal for m in heard.mentions):
                await self._hint(heard)  # "why, what is wrong with it?"
            case "why_not" | "question" | "goal" | "quiet" | "resign" | "feeling":
                await talk.reply(self, heard)
            case _:
                return False
        return True

    async def _thinking(self, heard: Heard) -> None:
        """They have answered the question about their thinking, or have chosen not to."""
        if heard.intent in ("takeback", "play_on", "resign", "quiet", "goal") or (heard.intent == "question" and glossary.find(heard.text)) or (heard.intent == "why_not" and self._own_move(heard)):
            await self._wish(heard)
            return
        if not self.words and heard.reasons:
            self.words = heard.text
        diagnosis.from_words(self.diagnosis, heard, self.v)
        self._save()
        # Perhaps they have seen it themselves while they were talking.
        if not self.missed and (heard.problem or self._foe_move(heard)) and await answers.assess(self.room.llm, self.v, heard, self._truth()) == "found":
            return await self._found(heard, alone=True)
        if not self.probed and not self.diagnosis.clear and heard.mood not in ("frustrated", "tired") and heard.intent != "tell_me":
            self.probed = True
            known, secret = ladder(self.facts, 0)
            options = tuple(q.format(foe=self.who.foe, piece=chess.piece_name(self.v.board.piece_type_at(self.v.move.from_square))) for q in diagnosis.question(self.diagnosis))
            await self._tell("probe", "probe", f"You do not understand their thinking yet. Ask one short follow-up that settles this: {' / '.join(options[:2])} Do not say or hint that anything is wrong.",
                             facts=known, secret=secret, heard=heard.text, ask=True, words=24, forbid=GIVES_IT_AWAY, fallback=options, cues=[[]], stage="probe")
            return
        await self._hint(heard)

    # -- hints ------------------------------------------------------------------------------------------------------------

    def _truth(self) -> list[Fact]:
        """The answer in words, to compare the student's answer with."""
        return [f for f in self.facts if f.reveals == 4 and "move" in f.data][:1] + [f for f in self.facts if f.reveals in (2, 3)]

    def _plainly(self) -> list[Fact]:
        """That the move fails is said straight away. Why, and what instead, is theirs to find."""
        cost = self.room.rng.choice(compose.MISSED if self.missed else compose.FATAL if self.v.idea.gain >= MATE_GAIN else compose.COST)
        out = [Fact("cost", "verdict", cost, 1, self.after.fen())]
        if self.share and self.share >= 30:
            out.append(Fact("people", "people", f"{_cap(_share(self.share))} of the players at your level choose the same move here.", 1, self.v.board.fen(), data={"share": self.share}))
        return out

    async def _hint(self, heard: Heard | None = None, part: bool = False) -> None:
        if self.stage == "simple":
            return await self._point()
        if self.level >= 3:
            return await self._show()
        self.level, self.hints = self.level + 1, self.hints + 1
        known, secret = ladder(self.facts, self.level)
        fresh = [f for f in known if f.reveals == self.level]
        past: tuple = ()
        job = {
            1: "First say plainly, in half a sentence, what the first fact says about their move. Then give them one general thing to look for, and end with a question they can answer by looking at the board.",
            2: "They are still looking. Give them a little more, then ask again in a different way.",
            3: "They are stuck. Tell them what the facts say and ask for the last step only.",
        }[self.level]
        if self.level == 1:
            fresh = self._plainly() + fresh
            if self.v.kind == "allowed":
                past = tuple(memory.similar(self.room.store, self.v.idea.id, self.game))
        if part:
            job = "They have found a part of it. Take what they said as true only as far as the facts say so, and ask for the part that is missing."
        if past:
            job += " You may bring in the memory in a few words, if it helps them see it."
        if self.missed:
            job += " This is about a chance they had themselves, before they moved."
        said = await self._tell(f"hint{self.level}", "hint", job, facts=tuple(fresh), known=known, memories=past, secret=secret, must=tuple(f.id for f in fresh if f.kind not in ("verdict", "people")), heard=heard.text if heard else "", ask=True, words=34,
                                now=self.scene_board, cues=[[CLEAR, *draw(fresh)] if self.level >= 2 else [CLEAR]], stage="hint")
        self.reminded |= any(s.memories for s in said)

    async def _answer(self, heard: Heard) -> None:
        """They say what the opponent can do, or what they walked past."""
        verdict = await answers.assess(self.room.llm, self.v, heard, self._truth())
        if verdict == "found":
            return await self._found(heard)
        if verdict == "partly" and self.level < 3:
            return await self._hint(heard, part=True)
        if (theirs := self._foe_move(heard)) and not self.missed:
            return await self._other(theirs, heard)
        await self._hint(heard)

    async def on_move(self, move: chess.Move, ms: int) -> None:
        if self.stage == "simple":
            return await self._simple_move(move)
        if self.stage == "retry" or self.missed:
            return await self._again(move)
        if answers.by_board(self.v, move):
            return await self._found(None)
        await self._other(move, None)

    async def _other(self, move: chess.Move, heard: Heard | None) -> None:
        """They show another move of the opponent. Is it just as strong, does it hurt a little, or not at all?"""
        line = (await self.room.analyst.lines(self.after, 1, only=(move,)))[0]
        mine = 100 - line.win
        if mine <= self.v.win_after + 5:
            # Not the engine's first choice, but it does the same damage. Then it is a right answer.
            self.v = Verdict(self.v.board, self.v.move, self.v.win_before, mine, self.v.label, self.v.best, line, find_idea(self.after, line), "allowed", self.v.standing)
            self.facts = mistake_facts(self.v, self.who, self.ms)
            return await self._found(heard)
        harmless = mine >= self.v.win_before - 5
        told = _cap(words.say(self.after, move, self.who))
        fact = Fact("other", "line", f"{told} is possible, but it does not hurt you." if harmless else f"{told} is possible and you would not like it, but there is something stronger.", 1, self.after.fen(),
                    data={"move": move.uci(), "win": mine})
        known, secret = ladder(self.facts, self.level)
        await self._tell("not_that", "hint", "They show you a move of the opponent, but it is not the one you mean. Say what is true about it and send them looking again.", facts=(fact,), known=(fact, *known), secret=secret,
                         heard=heard.text if heard else f"({told}, played on the board)", ask=None, words=26, fallback=self._lines("not_that") if harmless else (fact.text,),
                         cues=[[CLEAR, play(self.after, move), {"do": "wait", "ms": 900}, place(self.after, "game")]], stage="hint")

    # -- found, or shown --------------------------------------------------------------------------------------------------

    async def _found(self, heard: Heard | None, alone: bool = False) -> None:
        """They have seen it. Confirm it; if it is still unclear how the move came about, ask the best question there is."""
        blow = [f for f in self.facts if f.reveals == 4 and "move" in f.data][:1]
        if self.missed:
            return await self._tell("found", "found", "They have seen what they had. Confirm it in a few words and let them play it on the board.", facts=tuple(self._truth()), heard=heard.text if heard else "", ask=None, words=20,
                                    now=self.v.board, fallback=self._lines("found"), cues=[[CLEAR]], stage="retry")
        past = () if self.reminded else tuple(memory.similar(self.room.store, self.v.idea.id, self.game))
        self.reminded |= bool(past)
        unclear = not self.diagnosis.clear and not alone and self.words
        cues = [[CLEAR, play(self.after, self.v.reply.moves[0]), *draw(blow)]]
        job = "They have found it. First line: confirm it in a few plain words with the fact." + (" You may connect it with the memory." if past else "")
        if unclear:
            job += " Second line: ask whether that move had crossed their mind before and they let it go, or whether it is news to them."
            second, cues, then, then_board = self._fresh_line("split"), [*cues, []], "split", None
        else:
            second = self._fresh_line("again")
            job += f" Second line: the pieces are back where they were before their move; hand it over to them, in words of your own, not these: {second}"
            cues, then, then_board = [*cues, [CLEAR, place(self.v.board, "game")]], "retry", self.v.board
        await self._tell("found", "found", job, facts=tuple(blow), known=tuple(self.facts), memories=past, heard=heard.text if heard else f"(they play {self.who.foe}'s move on the board)", ask=True if unclear else None,
                         praise="they saw it without any help" if alone else "", words=24, lines=2, exactly=True, then=then_board, fallback=(f"{self._fresh_line('found')}\n{second}",), cues=cues, stage=then)

    async def _was_it_seen(self, heard: Heard) -> None:
        if heard.intent in ("takeback", "play_on"):
            await self._wish(heard)
            return
        low = heard.text.lower()
        unseen = {"unseen", "own_side", "carried_on", "guard"} & set(heard.reasons) or any(w in low for w in ("news", "didn't see", "didnt see", "not see", "never", "no ", "nope", "missed", "surprise"))
        diagnosis.split(self.diagnosis, not unseen)
        self._save()
        await self._tell("again", "found", "You know now how it happened. A word about what they said if you like, no judgement. Then hand the position back: the pieces stand where they were before their move.",
                         heard=heard.text, ask=None, words=22, now=self.v.board, fallback=self._lines("again"), cues=[[CLEAR, place(self.v.board, "game")]], stage="retry")

    async def _show(self) -> None:
        """Play it out, move by move, and then let them try again. In the second try, show the better move."""
        if self.stage == "retry" or self.missed:
            return await self._show_better()
        self.told = True
        steps = [f for f in self.facts if f.reveals == 4 and f.kind in ("answer", "line", "count")]
        cues, after, board = [], [], self.after
        for f in steps:
            beat = [CLEAR]
            if (uci := f.data.get("move")) and (m := chess.Move.from_uci(uci)) in board.legal_moves:
                beat.append(play(board, m))
                board = board.copy()
                board.push(m)
            cues.append([*beat, *draw([f])])
            after.append(board)
        await self._tell("show", "tell", "Show them what the opponent can do, move by move, while you slide the pieces.", steps=tuple(steps), facts=tuple(steps), ask=False, words=22, after=tuple(after), cues=cues)
        await self._tell("again", "found", "You have put the pieces back to where they were before their move. Hand it over to them in a few words.", words=16, ask=None, now=self.v.board, fallback=self._lines("again"),
                         cues=[[CLEAR, place(self.v.board, "game")]], stage="retry")

    async def _show_better(self) -> None:
        self.told = True
        move = self.v.best[0].moves[0]
        better = tuple(f for f in self.facts if f.kind == "better") or (Fact("better", "better", f"{_cap(words.say(self.v.board, move))} was the better move.", 4, self.v.board.fen(), data={"move": move.uci()}),)
        after = self.v.board.copy()
        after.push(move)
        await self._tell("better", "tell", "They would like to know what you would have played. Tell them, with the reason if there is one in the facts.", facts=better, ask=False, words=30, lines=2, now=after, cues=[[CLEAR, play(self.v.board, move), *draw(better)], []])
        self.new = move
        await self._close()

    # -- the second try -----------------------------------------------------------------------------------------------------

    async def _again(self, move: chess.Move) -> None:
        if move == self.v.move and not self.missed:
            return await self._insists()
        second = await judge(self.room.analyst, self.v.board, move)
        if second.label in ("best", "good") or (second.label == "inaccuracy" and second.drop < 0.5 * self.v.drop):
            self.new, self.solved = move, True
            return await self._right()
        self.tries, self.second = self.tries + 1, second
        await self._nudge(None)

    async def _insists(self) -> None:
        self.tries += 1
        await self._tell("insists", "ask", "They have played the same move again. Ask, truly curious, what makes them trust it. They may keep it if they want.", ask=True, words=22, now=self.v.board, facts=ladder(self.facts, 0)[0],
                         heard="(they play the same move again)", fallback=self._lines("insists"), cues=[[]], stage="retry")

    async def _nudge(self, heard: Heard | None) -> None:
        """They do not know what to play instead, or the second try has a hole of its own."""
        if self.second is None:
            facts = tuple(f for f in self.facts if f.reveals == 1)
            await self._tell("nudge", "hint", "They have the position before their move again and do not know what to play. Remind them what they have to deal with, and ask what they could do about it. Do not name a move.", facts=facts,
                             known=tuple(f for f in self.facts if f.kind != "better"), secret=tuple(f for f in self.facts if f.kind == "better"), heard=heard.text if heard else "", ask=True, words=28, now=self.after, cues=[[CLEAR]], stage="retry")
            return
        facts = mistake_facts(self.second, self.who, None)
        known, secret = ladder(facts, 1 if self.tries < 2 else 2)
        after = self.second.board.copy()
        after.push(self.second.move)
        await self._tell("nudge", "hint", "They tried another move, and it has a hole too. Say so plainly, with the fact, without saying which move does it, and let them look before they choose again.", facts=tuple(f for f in known if f.reveals), known=known,
                         secret=secret, heard=heard.text if heard else "", ask=None, words=30, now=after, cues=[[CLEAR, play(self.v.board, self.second.move), {"do": "wait", "ms": 1500}, place(self.v.board, "game")]], stage="retry")
        self.second = None

    async def _right(self) -> None:
        """A move without a reason is worth little. Ask what they looked at this time; their own sentence goes into the notebook."""
        solved = await self._why_it_works(self.new)
        after = self.v.board.copy()
        after.push(self.new)
        said_before = self.room.store.value("select count(*) from said where act='why' and game is ? and game is not null", self.game)
        if self.room.mood in ("frustrated", "tired") or said_before >= 2:
            return await self._close(solved)
        alone = self.hints <= 1 and self.tries == 0 and not self.told
        ask = self._fresh_line("why")
        await self._tell("why", "close", f"They have found a move that works. First line: say what it does about the danger, from the fact if there is one. Second line: ask them, in words of your own: {ask}",
                         facts=(solved,) if solved else (), known=tuple(self.facts), ask=True, words=22, lines=2, now=after, praise="they solved it with one general hint" if alone and self.v.idea.gain >= 3 else "",
                         fallback=(f"{solved.text if solved else self.room.rng.choice(('That holds.', 'That stands.', 'Nothing wrong with that one.'))}\n{ask}",), cues=[[CLEAR, play(self.v.board, self.new)], []], stage="why")

    async def _in_their_words(self, heard: Heard) -> None:
        if heard.intent in ("play_on", "no_idea", "tell_me", "feeling", "takeback") or len(heard.text.split()) < 3:
            return await self._close()
        if heard.intent in ("question", "why_not"):
            return await talk.reply(self, heard)
        if "?" in heard.text or len(heard.text.split()) > 45:  # they are still thinking aloud: that is no sentence to keep
            return await self._close(heard=heard)
        s = self.room.store
        s.add("notes", at=s.stamp(), kind="takeaway", text=heard.text, source=f"mistake {self.row}")
        habit = diagnosis.fact(self.diagnosis)
        self._save()
        await self._tell("kept", "close", "They have put into words what they looked at this time, and you have written that sentence down. Tell them so, in your own way and in a few words. Do not repeat or judge their sentence, and say nothing about the position.",
                         known=(habit,), heard=heard.text, ask=False, words=18, blind=True, fallback=self._lines("kept"), cues=[[CLEAR]])
        await self._done()

    async def _close(self, solved: Fact | None = None, heard: Heard | None = None) -> None:
        """One thought to keep, then the game goes on."""
        habit = diagnosis.fact(self.diagnosis)
        self._save()
        s = self.room.store
        s.add("notes", at=s.stamp(), kind="habit", text=habit.data["habit"], source=f"mistake {self.row}")
        await self._tell("close", "close", ("Tell them in plain words how their first move came about, and leave them one small habit against it, from the fact." if habit.data["clear"] else "Leave them one small habit, from the fact. Do not claim to know how their move came about.") + " This is a farewell to this moment: no question.",
                         facts=tuple(f for f in (solved, habit) if f), heard=heard.text if heard else "", ask=False, words=28, lines=2, fallback=(habit.text,), cues=[[CLEAR], []])
        await self._done()

    async def _done(self) -> None:
        self._save()
        await self.room.pop(move=self.new, solved=self.solved)

    async def _why_it_works(self, move: chess.Move) -> Fact | None:
        """What has become of the blow, now that they play this instead?"""
        if self.missed:
            return next((f for f in self.facts if f.kind in ("better", "answer")), None) if move == self.v.best[0].moves[0] else None
        board = self.v.board.copy()
        board.push(move)
        blow = self.v.reply.moves[0]
        their, square = f"{self.who.foe}'s {chess.piece_name(self.after.piece_type_at(blow.from_square))}", chess.square_name(blow.to_square)
        does = f"take on {square}" if self.after.is_capture(blow) else f"go to {square}"
        if blow not in board.legal_moves:
            if blow.to_square == self.v.move.to_square and board.piece_at(blow.to_square) is None:
                piece = chess.piece_name(self.after.piece_type_at(blow.to_square))
                return Fact("solved", "line", f"This time your {piece} is not on {chess.square_name(blow.to_square)}, so there is nothing to take there.", 4, board.fen(), data={"move": blow.uci(), "legal": False})
            return Fact("solved", "line", f"{their} can no longer {does}.", 4, board.fen(), data={"move": blow.uci(), "legal": False})
        line = (await self.room.analyst.lines(board, 1, only=(blow,)))[0]
        if 100 - line.win >= self.v.win_before - 6:
            return Fact("solved", "line", f"{their} can still {does}, but it does not hurt you any more.", 4, board.fen(), data={"move": blow.uci(), "legal": True, "win": 100 - line.win})
        return None

    # -- something simpler ----------------------------------------------------------------------------------------------------

    async def _simpler(self, heard: Heard | None = None) -> None:
        if self.stage == "simple":
            return await self._point()
        await self.room.look("thinking", True)
        self.simple = self.simple or await simplify(self.room.analyst, self.scene_board, self.v.best[0] if self.missed else self.v.reply, self.v.idea)
        if self.simple is None:
            if self.v.idea.id == "quiet":
                return await self._hint(heard)
            self.simple = library(self.v.idea.id, self.scene_board.turn, self.room.rng.randrange(8))
        small = chess.Board(self.simple.fen)
        set_up = "You have cleared the board and kept only the pieces that matter." if self.simple.removed else "You have set up a small position of your own with the same idea; it is not theirs, and you say so."
        mover = "them" if small.turn == self.who.you else self.who.foe
        await self._tell("simple", "hint", f"{set_up} Ask them to find the move for {mover} here, on the board.", facts=(Fact("simple", "simple", self.simple.caption, 1, self.simple.fen),), ask=True, words=30,
                         now=small, heard=heard.text if heard else "", cues=[[CLEAR, place(small, "simple")]], stage="simple")

    async def _point(self) -> None:
        """A hint in the simple position is a ring, not a speech."""
        targets = self.simple.idea.targets or (self.simple.line.moves[0].to_square,)
        await self._tell("point", "hint", "You draw a ring around what matters. Ask what can reach it, in a few words.", ask=True, words=12, now=chess.Board(self.simple.fen), fallback=self._lines("point"),
                         cues=[[{"do": "ring", "squares": [chess.square_name(s) for s in targets], "tone": "danger"}]])

    async def _simple_move(self, move: chess.Move) -> None:
        small = chess.Board(self.simple.fen)
        if move != self.simple.line.moves[0] and (await self.room.analyst.lines(small, 1, only=(move,)))[0].win < self.simple.line.win - 5:
            return await self._point()
        self.level = max(self.level, 2)
        known, secret = ladder(self.facts, self.level)
        await self._tell("simple_found", "found", "They have found it with fewer pieces. The full position is back on the board now. Ask them to find the same thing there.", facts=tuple(f for f in known if f.reveals == 1), known=known, secret=secret, ask=True,
                         words=24, lines=2, now=self.scene_board, heard="(they find the move in the small position)", cues=[[CLEAR, play(small, move)], [CLEAR, place(self.scene_board, "game")]], stage="hint")

    # -- buttons ----------------------------------------------------------------------------------------------------------------

    async def on_act(self, name: str, args: dict) -> bool:
        match name:
            case "takeback" if self.stage not in ("retry", "why"):
                known, secret = ladder(self.facts, 0)
                await self._tell("takeback", "chat", "They take their move back. You have put the pieces back. Before they choose again, give them one short thing to do first: look at the board from the opponent's side.", facts=known, secret=secret, ask=None, words=22,
                                 now=self.v.board, fallback=self._lines("takeback"), cues=[[CLEAR, place(self.v.board, "game")]], stage="retry")
            case "play_on" if self.stage == "why":
                await self._done()
            case "play_on":
                self.new, self.solved = None, False
                await self._tell("resume", "chat", "They want to keep their move and play on. That is fine with you; you will talk about it after the game. A few words.", ask=False, words=16, secret=ladder(self.facts, 0)[1], fallback=self._lines("resume"), cues=[[CLEAR]])
                await self._done()
            case "hint":
                await (self._nudge(None) if self.stage == "retry" else self._hint(None))
            case "show":
                await self._show()
            case "simpler":
                await self._simpler()
            case "back":
                self.stage = "hint" if self.level else "ask"
                await self.room.show()
            case _:
                return False
        return True

    def _save(self) -> None:
        d = self.diagnosis
        self.room.store.set("mistakes", self.row, family=d.family, error=d.error, words=self.words, hints=self.hints, solved=int(self.solved))

    async def resume(self, result: dict) -> None:
        """Back from trying something out."""
        await self.room.show()
