"""One mistake, from "what were you thinking?" to a better move the student can explain. The heart of Luft.

    ask ─► (probe) ─► hint 1 ─► 2 ─► 3 ─► show ─┐
                        │                       ├─► (split) ─► retry ─► why, or then ─► back to the game
                        └─► simple ─► found ────┘

She always asks before she explains. Then she says plainly that the move costs something, and leaves the finding to the
student: each hint gives away a little more, and only when they are still stuck. If the opponent can still play the same
thing after their better move and it only fails to one good answer, she plays it and asks for that answer ("then"). They
can answer in words or by moving the opponent's piece, take the move back or play on at any time. What happens next is
decided here, by code; the language model only finds the words. The order follows references/human-coaching.md.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, replace

import chess

from luft.board import words
from luft.board.credit import credit
from luft.board.facts import mistake_facts, safe_because
from luft.board.judge import follow, judge
from luft.board.model import MATE_GAIN, VALUE, Fact, Line, Names, Verdict
from luft.board.motifs import find_idea
from luft.board.simplify import library, simplify
from luft.scenes import talk
from luft.scenes.base import CLEAR, Button, Scene, View, draw, ladder, place, play
from luft.store import memory
from luft.store.memory import Memory
from luft.tutor import answers, compose, diagnosis, glossary
from luft.tutor.blow import answered
from luft.tutor.listen import Heard, had_seen
from luft.tutor.speak import Brief

# In the question about their thinking: nothing that tells them what she thinks of the move, and no answer that has not been played yet.
GIVES_IT_AWAY = (r"\bwhat did (?:she|he|they|[A-Z]\w+) (?:do|play|answer|reply|say)\b|\b(mistakes?|wrong|blunders?|bad|careful|trouble|danger\w*|problems?|unfortunate\w*|are you sure|oops|regret|threat\w*|miss(?:ed|ing)?|overlook\w*|costs? you|los(?:e|es|ing|t))\b", "it tells them what you think of the move")
# When they have found it: she hands the position back herself, in the next sentence.
HANDS_OVER = (r"\b(?:your (?:move|turn)|try (?:it |that )?again|have another (?:go|look|try)|what (?:now|next|instead)|what (?:would|will|do|could) you play|go on|play on)\b", "do not hand the move back to them yet, only confirm what they found")


_PIECES = re.compile(r"\b(?:queen|rook|bishop|knight|pawn)\b")
LOOKED = re.compile(r"\b(whether|safe|unsafe|protect\w*|defend\w*|guard\w*|count\w*|threat\w*|reply|answer|(?:can|could|would|will|might) (?:he|she|they|it|\w+ (?:take|capture|check|hit))|"
                    r"(?:what|where) (?:he|she|they|it|\w+)(?:'s|'d|'ll)? (?:can|could|would|will|wants?|does|do|threatens?|take\w*)|(?:he|she|they) (?:take|can|could|would)|instead of|this time)\b|"
                    r"\b(?:look\w*|check\w*|watch\w*|saw|see\w*|think\w*|thought) (?:at |about |of |on )?(?:all )?(?:his|her|their|the opponent'?s?|(?!it's|that's|what's|let's|there's)\w+'s) \w+", re.I)


def _cap(s: str) -> str:
    return s[:1].upper() + s[1:]


def _share(percent: float) -> str:
    """35 -> 'about one in three'. Honest and easy to hear."""
    return next(text for limit, text in ((22, "about one in five"), (29, "about one in four"), (40, "about one in three"), (57, "about half"), (72, "about two in three"), (101, "most")) if percent < limit)


@dataclass
class Then:
    """The opponent plays the same thing against the better move. It fails, but only to one good answer."""

    board: chess.Board
    best: Line
    facts: list[Fact]  # the hint ladder to that answer
    tries: int = 0


def telling(ms: int | None, usual: int | None) -> bool:
    """Is the time they took worth a remark? Twelve seconds are nothing to talk about."""
    return bool(ms) and (ms < (min(5000, 0.4 * usual) if usual else 3000) or ms > max(45_000, 2.5 * (usual or 0)))


class Moment(Scene):
    name = "moment"

    def __init__(self, room, verdict: Verdict, names: Names, *, ms: int | None = None, usual_ms: int | None = None, game: int | None = None,
                 source: str = "game", row: int | None = None, setback: bool = False, share: float | None = None):
        super().__init__(room)
        self.v, self.who, self.ms, self.game, self.source, self.row = verdict, names, ms, game, source, row
        self.after = verdict.board.copy()
        self.after.push(verdict.move)
        self.facts: list[Fact] = mistake_facts(verdict, names, ms if telling(ms, usual_ms) else None)
        self.share = share  # how many out of a hundred at this level play the same move
        self.diagnosis = diagnosis.Diagnosis()
        diagnosis.from_board(self.diagnosis, verdict, ms, usual_ms, setback)
        self.stage, self.level, self.hints, self.tries, self.nudges = "ask", 0, 0, 0, 0
        self.probed = self.told = self.seen = self.solved = self.simple_done = False
        self.halves: set[str] = set()  # the parts of the answer they have found and been told are right
        self.begged = False  # they asked what the move was worth, and she asked them to go first
        self.words = ""  # how the student explained the move, in their own words
        self.asking = ""  # the question of the latest hint
        self.plain = False  # she has said that the move fails
        self.reasons: dict[str, str] = {}  # and the reasons in it, the most important first
        self.simple = None
        self.then: Then | None = None
        self.second: Verdict | None = None  # the latest second try that did not work
        self.new: chess.Move | None = None  # the move they play instead
        self.past: Memory | None = None  # an old mistake of the same kind that she has brought up in this talk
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
        if self.stage == "then":
            return View(self.then.board, self.who.you, you, "whatif", f"Suppose {self.who.foe} does it anyway. Your answer?")
        if self.stage == "hint":
            return View(self.scene_board, self.who.you, you if self.missed else foe, "game", "Tell me, or play it." if self.missed else f"Tell me, or move {self.who.foe}'s piece to show me.")
        return View(self.after, self.who.you)

    @property
    def later(self) -> bool:
        """They talk about it after the game; there is no move to keep any more."""
        return self.source == "review"

    def buttons(self) -> list[Button]:
        again, keep = ("Let me try again", "Next") if self.later else ("Take it back", "Keep my move")
        on = "Go on" if self.later else "Play on"
        match self.stage:
            case "ask" | "probe" | "split":
                return [Button("takeback", again), Button("play_on", keep)]
            case "why":
                return [Button("play_on", on, "primary")]
            case "then":
                return [Button("show", "Show me") if self.then.tries else Button("hint", "A hint"), Button("play_on", on)]
            case "simple":
                return [Button("hint", "A hint"), Button("back", "Back to my position", "primary")]
            case "retry":
                return [*([Button("show", "Show me")] if self.tries >= 2 or self.told else []), Button("play_on", keep if self.later else "Keep the old move")]
        more = Button("hint", "Another hint", "primary") if self.level < 3 else Button("show", "Show me", "primary")
        easier = [Button("simpler", "Fewer pieces")] if self.level >= 2 and not self.simple_done and self.v.idea.id != "quiet" else []
        return [more, *easier, Button("takeback", again), Button("play_on", keep)]

    # -- the question ---------------------------------------------------------------------------------------------------

    async def enter(self) -> None:
        v, store = self.v, self.room.store
        if self.row is None:
            self.row = memory.note(store, v, self.source, self.game, self.ms)
        store.set("mistakes", self.row, told=1)
        await self.room.look("leaning", True)
        known, secret = ladder(self.facts, 0)
        if self.room.rng.random() < 0.45 and (kind := self._character()):  # a question that only fits this move
            taken = v.board.piece_type_at(v.move.to_square)
            await self._tell("ask", "ask", "", by_hand=True, facts=known, cues=[[]], fallback=(self._fresh_line(kind, square=chess.square_name(v.move.to_square), taken=chess.piece_name(taken) if taken else ""),))
            return
        when = "ask_later" if self.later else "ask_now"
        await self._tell(
            "ask", when if self.room.rng.random() < 0.35 else "ask", f"{'The game is over, and the two of you are looking at one move of it.' if self.later else 'They have just played this move.'} Find out what they were thinking when they played it. You are curious, nothing more: do not say or hint that anything is wrong with the move, and do not comment on it.",
            facts=known, secret=secret, ask=True, words=22, forbid=GIVES_IT_AWAY, fallback=self._lines("ask") + self._lines(when), cues=[[]])

    async def _tell(self, act: str, angle: str, job: str, *, cues=None, now: chess.Board | None = None, stage: str | None = None, blind: bool = False, **more):
        """Say something about this moment. `stage` is the one that begins when it has been said. `blind`: not about the board."""
        played = more.pop("played", self.v.move)
        said = await self.room.tell(Brief(act=act, angle=angle, job=job, names=self.who, now=None if blind else now or self.after, before=None if blind else self.v.board, played=None if blind else played, **more), cues=cues)
        if stage:
            self.stage = stage
            self.log.append(("stage", stage))
        self.room.face = "listening" if self.stage in ("ask", "probe", "split", "hint", "simple", "why") else "calm"
        await self.room.show()
        return said

    def _lines(self, kind: str, **more: str) -> tuple[str, ...]:
        b, m = self.v.board, self.v.move
        return compose.lines(kind, **{"move": words.say(b, m), "piece": chess.piece_name(b.piece_type_at(m.from_square)), "foe": self.who.foe, "he": self.who.he, "him": self.who.him, "his": self.who.his} | more)

    def _fresh_line(self, kind: str, **more: str) -> str:
        return self.room.pick(self._lines(kind, **more))

    def _shuffled(self, kind: str) -> list[str]:
        return self.room.rng.sample(options := self._lines(kind), len(options))

    def _context(self) -> str:
        last = self.room.store.recent(n=1)
        return f"The student played {words.say(self.v.board, self.v.move)}. The tutor just said: \"{last[0] if last else ''}\""

    def _character(self) -> str:
        """What is special about the move they played, so that she can ask about that. Nothing about what it was worth."""
        b, m = self.v.board, self.v.move
        piece, side = b.piece_type_at(m.from_square), 1 if b.turn else -1
        ahead = side * (chess.square_rank(m.to_square) - chess.square_rank(m.from_square))
        home = chess.square_rank(m.from_square) == (0 if b.turn else 7)
        return ("ask_in_check" if b.is_check() else "ask_castles" if b.is_castling(m) else "ask_takes" if b.piece_type_at(m.to_square) else "ask_check" if b.gives_check(m) else "ask_queen" if piece == chess.QUEEN
                else "ask_king" if piece == chess.KING else "ask_pawn" if piece == chess.PAWN and not b.is_en_passant(m) else "ask_back" if ahead < 0 else "ask_out" if home and piece in (chess.KNIGHT, chess.BISHOP) else "")

    # -- what they say ----------------------------------------------------------------------------------------------------

    async def on_say(self, text: str) -> None:
        heard = await self.room.hear(text, self._context(), self.after, self.v.board)
        if self.stage not in ("ask", "probe"):
            diagnosis.later(self.diagnosis, heard, self.v)
        match self.stage:
            case "ask" | "probe":
                return await self._thinking(heard)
            case "split":
                return await self._was_it_seen(heard)
            case "why":
                return await self._in_their_words(heard)
            case "then":
                return await self._then_said(heard)
        if self.stage == "hint" and not self.missed and heard.intent in ("question", "why_not") and answers.takes_back(self.v, heard.text):
            return await self._answer(heard)
        named = self._own_move(heard) if self.stage == "retry" or self.missed else None
        if named and heard.intent in ("question", "was_it_ok", "threat", "standing", "no_idea", "hint"):  # "bishop to b4, that's check, right?" is an answer with a question mark
            return await self._again(named)
        if await self._wish(heard):
            return
        if named:
            return await self._again(named)
        if (self.stage == "retry" or self.missed) and heard.intent not in ("chat", "feeling") and words.open_ended(heard.mentions, self.v.board):
            return await self._tell("where_to", "hint", "", by_hand=True, now=self.v.board, fallback=self._lines("which_square"), cues=[[]])
        if self.stage == "retry":
            return await talk.reply(self, heard)
        await self._answer(heard)

    def _own_move(self, heard: Heard) -> chess.Move | None:
        return words.definite(heard.mentions, self.v.board, foe=False)

    def _foe_move(self, heard: Heard) -> chess.Move | None:
        return words.definite(heard.mentions, self.after, foe=True)

    async def _wish(self, heard: Heard) -> bool:
        """The student wants something other than to answer."""
        match heard.intent:
            case "takeback" | "play_on":
                await self.on_act(heard.intent, {})
            case "tell_me":
                await (self._show() if self.level >= 2 or self.stage == "retry" else self._hint(heard))
            case "simpler":
                await self._simpler(heard)
            case "hint" | "no_idea" | "was_it_ok" | "threat":
                await (self._nudge(heard) if self.stage == "retry" else self._hint(heard))
            case "why_not" if not self._own_move(heard) and not self._foe_move(heard) and not any(m.illegal for m in heard.mentions):
                await self._hint(heard)  # "why, what is wrong with it?"
            case "why_not" | "question" | "goal" | "quiet" | "resign" | "feeling" | "standing" | "progress":
                await talk.reply(self, heard)
            case _:
                return False
        return True

    async def _thinking(self, heard: Heard) -> None:
        """They have answered the question about their thinking, or have chosen not to."""
        if heard.intent in ("takeback", "play_on", "resign", "quiet", "goal") or (heard.intent == "question" and glossary.find(heard.text)) or (heard.intent == "why_not" and self._own_move(heard)):
            await self._wish(heard)
            return
        if heard.intent in ("was_it_ok", "threat", "standing") and not heard.reasons and not self.words and not self.begged:
            self.begged = True
            return await self._tell("first_you", "ask", "", by_hand=True, fallback=self._lines("first_you"), cues=[[]], stage=self.stage)
        if not self.words and heard.reasons:
            self.words = heard.text
        self.reasons |= {k: q for k, q in heard.reasons.items() if k not in self.reasons}
        diagnosis.from_words(self.diagnosis, heard, self.v)
        self._save()
        # Perhaps they have seen it themselves while they were talking.
        if not self.missed and (heard.problem or self._foe_move(heard)):
            seen = await answers.assess(self.room.llm, self.v, heard, self._truth(), strict=True, names=self.who)
            if seen.verdict == "found":
                return await self._found(heard, alone=True, barred=seen.barred)
        if not self.probed and not self.diagnosis.clear and heard.mood not in ("frustrated", "tired") and heard.intent != "tell_me":
            self.probed = True
            known, secret = ladder(self.facts, 0)
            taken = self.v.board.piece_type_at(self.v.move.to_square)
            fill = {"foe": self.who.foe, "piece": chess.piece_name(self.v.board.piece_type_at(self.v.move.from_square)), "taken": chess.piece_name(taken) if taken else "piece"}
            text = self.room.pick([q.format(**fill) for q in diagnosis.question(self.diagnosis)])
            await self._tell("probe", "probe", "", by_hand=True, facts=known, secret=secret, fallback=(text,), cues=[[]], stage="probe")
            return
        if not self.missed and self.v.idea.id != "quiet" and (theirs := self._foe_move(heard)):  # "I thought he would go there": what if he did?
            return await self._other(theirs, heard, first=self._plainly())
        await self._hint(heard)

    # -- hints ------------------------------------------------------------------------------------------------------------

    def held_back(self) -> tuple[tuple[Fact, ...], tuple[Fact, ...]]:
        return ladder(self.facts, 4 if self.stage in ("retry", "then", "why") else self.level)

    def rephrase(self) -> str:
        """The same question once more, in other words."""
        if self.stage == "hint":  # the hint they already have, asked another way; never the next one
            fact = next(f for f in self.facts if f.reveals == self.level)
            question = self.room.pick([q for q in fact.data["ask"] if q != self.asking] or fact.data["ask"])
            return f"{fact.text} {question}" if self.level >= 2 else question
        if self.stage == "simple":
            small = chess.Board(self.simple.fen)
            return self._fresh_line("simple_again", who="you" if small.turn == self.who.you else self.who.foe)
        return self._fresh_line({"ask": "ask_simply", "probe": "ask_simply"}.get(self.stage, f"{self.stage}_again"))

    def _truth(self) -> list[Fact]:
        """The answer in words, to compare the student's answer with."""
        return [f for f in self.facts if f.reveals == 4 and "move" in f.data][:1] + [f for f in self.facts if f.reveals in (2, 3)]

    def _plainly(self) -> str:
        """That the move fails is said straight away and only once, with what was right about the idea. Why, and what instead, is theirs to find."""
        if self.plain:
            return ""
        self.plain = True
        quiet = self.v.idea.id == "quiet"
        text = self.room.pick(compose.UNUSED if quiet and self.missed else compose.UNEASY if quiet else compose.MISSED if self.missed else compose.FATAL if self.v.idea.gain >= MATE_GAIN else compose.COST)
        if right := credit(self.v, self.reasons, self.who, self.words):  # they have been heard, and then comes the trouble
            return f"{self._fresh_line(right[0], **right[1])} {text}"
        if self.share and self.share >= 30 and self.room.rng.random() < 0.5:
            share = _share(self.share)
            text += " " + self.room.pick([x.format(share=share, Share=_cap(share)) for x in compose.SHARE])
        return text

    def _connects(self) -> str:
        """"This is the same as on Tuesday." Said when they know what "this" is; before that it would be the answer. Now and then,
        not in every talk: a tutor who says it every time is a nag."""
        room = self.room
        if self.past or (self.v.kind != "allowed" or self.v.idea.id == "quiet") and not self.v.plain or self.game in room.recalled or any(" against " in t for t in room.store.recent(n=40)) or room.rng.random() > 0.85:
            return ""
        self.past = next((m for m in memory.similar(room.store, self.v.plain or self.v.idea.id, self.game) if m.foe), None)
        if not self.past:
            return ""
        room.recalled.add(self.game)
        return compose.connect(self.past, room.rng, room.store.recent(n=compose.FAR))

    async def _hint(self, heard: Heard | None = None, part: bool = False, first: str = "") -> None:
        """The next step of the ladder. Every word of a hint is written by hand: it has to be clear at once, and it may not say
        a hair more than it should. What the student has just said is answered before it, by whoever found something in it."""
        if self.stage == "simple":
            return await self._point()
        if self.level >= 3:
            return await self._show()
        self.level, self.hints = self.level + 1, self.hints + 1
        known, secret = ladder(self.facts, self.level)
        fact = next(f for f in known if f.reveals == self.level)
        back = [place(self.scene_board, "game")] if self.stage == "retry" else []
        question, first = self.room.pick(fact.data["ask"]), first or (self._fresh_line("partly") if part else "")
        self.asking = question
        if self.level >= 2:
            text = f"{fact.text} {question}"
        elif not self.missed and self.v.idea.id != "quiet" and self.room.rng.random() < 0.35:  # what kind of trouble it is, straight away: that says already that the move fails
            right = credit(self.v, self.reasons, self.who, self.words)
            text = f"{self._fresh_line(right[0], **right[1])} {fact.text} {question}" if right else f"{fact.text} {question}"
        else:
            first, text = f"{first} {self._plainly()}".strip(), question  # nothing in front of it when she has said it already
        rings = draw((fact,)) if self.level >= 2 else []
        await self._tell(f"hint{self.level}", "hint", "", by_hand=True, facts=(fact,), known=known, secret=secret, now=self.scene_board, fallback=(f"{first}\n{text}" if first else text,),
                         cues=[[CLEAR, *back], rings] if first else [[CLEAR, *back, *rings]], stage="hint")

    async def _answer(self, heard: Heard) -> None:
        """They say what the opponent can do, or what they walked past."""
        h, slip = heard.hearsay, ""
        if h and not h.true:  # they see something that is not there: that comes first
            a = answers.parts(self.v, h.meant) if h.meant and not self.missed else None
            if not a or not (a.targets or a.striker):
                return await talk.reply(self, replace(heard, intent="chat"))
            heard, slip = replace(heard, text=re.sub(re.escape(h.said.rstrip(".")), lambda _: h.meant, heard.text, flags=re.I), hearsay=None), h.fact  # the right square, and the wrong name for what stands on it
        if h and h.true and h.mine and not self.missed and self.level < 3:  # it is so, and it is their own side of the board again
            return await self._hint(heard, first=self._fresh_line("so_it_is"))
        back = None if self.missed else answers.takes_back(self.v, heard.text)
        if back and not answers.complete(self.v, back[1], answers.parts(self.v, back[1]), self.level >= 2):
            return await self._takes_back(*back)
        a = await answers.assess(self.room.llm, self.v, heard, self._truth(), shown=self.level >= 2, names=self.who)
        if a.verdict == "found":
            return await self._found(heard, barred=a.barred, slip=slip)
        if slip:
            return await self._half(a, slip) or await talk.reply(self, replace(heard, intent="chat", hearsay=h))
        if a.barred and not self.missed:
            return await self._barred(a.barred)
        if a.verdict == "partly" and await self._half(a):
            return
        if a.wrong and a.wrong not in self.halves:  # the right square, and a piece that cannot get there
            self.halves.add(a.wrong)
            return await self._tell("not_by", "hint", "", by_hand=True, facts=tuple(ladder(self.facts, self.level)[0]), fallback=(f"{a.wrong} {self._fresh_line('who_else')}",), now=self.scene_board, cues=[[CLEAR]], stage="hint")
        if a.verdict == "partly" and self.level < 3:
            return await self._hint(heard, part=True)
        if (theirs := self._foe_move(heard)) and not self.missed:
            return await self._other(theirs, heard)
        await self._hint(heard, first=self._not_it(a) if a.verdict == "other" and "?" not in heard.text[:-1] and not heard.reasons and len(heard.text.split()) <= 24 else "")

    async def _takes_back(self, back: answers.Back, rest: str) -> None:
        """"I just take back with the pawn." Is there such a pawn? And if there is, who is ahead when the taking is over?"""
        square, piece = chess.square_name(back.square), chess.piece_name(back.kind or (back.can or (chess.PAWN,))[0])
        if self.level < 2 and square not in self.halves and back.square not in answers.parts(self.v, rest).targets:
            return await self._tell("back", "hint", "", by_hand=True, fallback=self._lines("back_where"), cues=[[CLEAR]], stage="hint")
        kind = "back_yes" if back.kind in back.can or back.can and not back.kind else "back_other" if back.can else "back_no" if back.kind else "back_none"
        text = self._fresh_line(kind, piece=piece, square=square, other=chess.piece_name(back.can[0]) if back.can else "")
        self.level = max(self.level, 2)
        self.halves.add(square)
        await self._tell("back", "hint", "", by_hand=True, facts=(Fact("back", "hint", text, 2, self.after.fen()),), fallback=(text,), now=self.scene_board,
                         cues=[[CLEAR, {"do": "ring", "squares": [square], "tone": "danger"}]], stage="hint")

    def _not_it(self, a: answers.Answer) -> str:
        """They name a piece that has nothing to do with it. If it is one of theirs, say why it is safe."""
        if a.safe and not self.missed and (why := safe_because(self.after, a.safe[0], self.who)):
            return why.text
        return self._fresh_line("not_it", piece=a.stray) if a.stray else ""

    async def _barred(self, why: Fact) -> None:
        """The piece they name is pinned, or its king is in check. That is worth knowing, and it is no reason for the next hint."""
        piece = chess.piece_name(self.after.piece_type_at(chess.parse_square(why.data["from"])))
        text = f"{self._fresh_line('barred', piece=piece, because=why.data['because'])} {self._fresh_line('who_else')}"
        await self._tell("barred", "hint", "", by_hand=True, facts=(why,), fallback=(text,), cues=[[CLEAR, *draw((why,))], []], stage="hint")

    async def _half(self, a: answers.Answer, slip: str = "") -> bool:
        """They have a part of the answer. Say that it is right, and ask for the other part."""
        board, blow = answers.scene(self.v)
        takes, pair = board.is_capture(blow), len(self.v.idea.targets) >= 2
        new = {chess.square_name(s) for s in a.targets} - self.halves
        if new and (self.level < 2 or pair):
            hit = [chess.parse_square(s) for s in sorted(new, key=lambda s: -(board.piece_type_at(chess.parse_square(s)) % 6))]  # the queen first, the king last
            square, yours = hit[0], board.color_at(hit[0]) == self.who.you
            every = pair and {chess.square_name(s) for s in self.v.idea.targets} <= self.halves | new
            named = [f"{chess.piece_name(board.piece_type_at(s))} on {chess.square_name(s)}" for s in hit]
            yes = self._fresh_line("half_both", first=named[0], second=named[1]) if yours and every and len(hit) == 2 else self._fresh_line("half_theirs" if not yours else "half_target" if every or not pair else "half_pair", piece=named[0])
            more = self._fresh_line("what_else" if pair and not every and a.striker and not self.missed else "who_else" if a.wrong else "which_yours" if self.missed else "who_takes" if takes and square == blow.to_square else "which_move")
            if a.wrong:
                self.halves.add(a.wrong)
                more = f"{a.wrong} {more}"
            self.halves |= new
            cues = [[CLEAR, {"do": "ring", "squares": [chess.square_name(s) for s in hit], "tone": "danger"}], []]
            if not pair:
                self.level = max(self.level, 2)  # they know by themselves now what the second hint would say
        elif a.striker and "striker" not in self.halves:
            self.halves.add("striker")
            piece = chess.piece_name(board.piece_type_at(blow.from_square))
            yes, more = self._fresh_line("half_striker_yours" if self.missed else "half_striker", piece=piece), self._fresh_line("where_to_yours" if self.missed else "where_to")
            cues = [[CLEAR, {"do": "ring", "squares": [chess.square_name(blow.from_square)], "tone": "danger"}], []]
        else:
            return False
        await self._tell("half", "hint", "", by_hand=True, facts=tuple(ladder(self.facts, self.level)[0]), fallback=(f"{slip or yes} {more}",), now=self.scene_board, cues=cues, stage="hint")
        return True

    async def on_move(self, move: chess.Move, ms: int) -> None:
        if self.stage == "simple":
            return await self._simple_move(move)
        if self.stage == "then":
            return await self._then_move(move)
        if self.stage == "retry" or self.missed:
            return await self._again(move)
        if answers.by_board(self.v, move):
            return await self._found(None)
        await self._other(move, None)

    async def _other(self, move: chess.Move, heard: Heard | None, first: str = "") -> None:
        """They show another move of the opponent. Is it just as strong, does it hurt a little, or not at all?"""
        line = await follow(self.room.analyst, self.after, (await self.room.analyst.lines(self.after, 1, only=(move,)))[0])
        mine = 100 - line.win
        if mine <= self.v.win_after + 5:
            # Not the engine's first choice, but it does the same damage. Then it is a right answer.
            self.v = Verdict(self.v.board, self.v.move, self.v.win_before, mine, self.v.label, self.v.best, line, find_idea(self.after, line), "allowed", self.v.standing)
            self.facts = mistake_facts(self.v, self.who, self.ms)
            return await self._found(heard)
        harmless = mine >= self.v.win_before - 5
        told = _cap(words.say(self.after, move, self.who))
        why = safe_because(self.after, move.to_square, self.who) if harmless and self.after.is_capture(move) else None
        subject = told + ("," if ", " in told else "")  # "Rook to e8, check, does not hurt you."
        says = compose.lines("harmless_because", that=told, why=why.text) if why else compose.lines("harmless" if harmless else "weaker", **{"that": told, "that,": subject}, he=self.who.he, him=self.who.him, his=self.who.his)
        shown = [CLEAR, play(self.after, move), {"do": "wait", "ms": 900}, place(self.after, "game")]
        await self._tell("not_that", "hint", "", by_hand=True, first=first, fallback=says,
                         facts=(Fact("other", "line", f"{told} is possible.", 1, self.after.fen(), data={"move": move.uci(), "win": mine, "harmless": harmless}),),
                         cues=[[CLEAR], shown] if first else [shown], stage="hint")

    # -- found, or shown --------------------------------------------------------------------------------------------------

    async def _found(self, heard: Heard | None, alone: bool = False, barred: Fact | None = None, slip: str = "") -> None:
        """They have seen it. Confirm it; if it is still unclear how the move came about, ask the best question there is."""
        self.seen = True
        blow = [f for f in self.facts if f.reveals == 4 and "move" in f.data][:1]
        if self.missed:
            return await self._tell("found", "found", "They have seen what they had. Confirm it in a few words and let them play it on the board.", facts=tuple(self._truth()), heard=heard.text if heard else "", ask=None, words=20,
                                    now=self.v.board, fallback=self._lines("found"), cues=[[CLEAR]], stage="retry")
        unclear = not self.diagnosis.clear and not alone and self.words
        last, connected = self._fresh_line("split" if unclear else "again"), "" if unclear else self._connects()
        if connected:
            last = f"{connected} {last}"
        if barred:
            last = f"{self._fresh_line('barred_too', piece=chess.piece_name(self.after.piece_type_at(chess.parse_square(barred.data['from']))), because=barred.data['because'])} {last}"
        # They played it on the board, or said it straight out: that needs no more than a nod. A question wants an answer to it.
        shown = heard is None and not alone or heard is not None and "?" not in heard.text and not slip and self.room.rng.random() < 0.5
        # One move that hits two things is only half told when the second one is left out, unless they said it themselves.
        rest = [w for w in dict.fromkeys(_PIECES.findall(" ".join(re.split(r"(?<=\.) ", blow[0].text)[1:]))) if w not in (heard.text.lower() if heard else "")] if blow else []
        await self._tell("found", "found", "They have found it. Confirm it in a few plain words with the fact.", by_hand=shown, first=slip, forbid=HANDS_OVER, facts=tuple(blow), known=tuple(self.facts), recall=self.past if connected else None, heard=heard.text if heard else "", ask=False,
                         praise="they saw it without any help" if alone else "", words=26 if rest else 20, last=last, need=(rf"\b{rest[0]}\b", f"say the second half of the fact too, about the {rest[0]}") if rest else ("", ""), fallback=tuple(f"{yes} {blow[0].text}" if blow else yes for yes in self._shuffled("found")),
                         cues=[[CLEAR, play(self.after, self.v.reply.moves[0]), *draw(blow)], [] if unclear else [CLEAR, place(self.v.board, "game")]], stage="split" if unclear else "retry")

    async def _was_it_seen(self, heard: Heard) -> None:
        if heard.intent in ("takeback", "play_on", "quiet", "goal", "resign"):
            await self._wish(heard)
            return
        seen = had_seen(heard)
        diagnosis.split(self.diagnosis, seen)
        self._save()
        nod = "" if seen is None else self._fresh_line("had_seen" if seen else "had_not_seen")  # they have been honest with her; that wants an answer
        await self._hand_back("again", " ".join(x for x in (nod, self._connects()) if x))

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
        await self._tell("show", "tell", "", by_hand=True, steps=tuple(steps), facts=tuple(steps), after=tuple(after), cues=cues)
        await self._hand_back("again", self._connects())

    async def _hand_back(self, how: str, connected: str = "") -> None:
        """The pieces go back to before their move, and it is their turn."""
        await self._tell(how, "found", "", by_hand=True, now=self.v.board, fallback=(f"{connected} {self._fresh_line(how)}".strip(),), recall=self.past if connected else None,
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
        if (self.v.board.fen(), move.uci()) in self.room.played_out:
            self.second = None
            return await self._tell("nudge", "hint", "", by_hand=True, now=self.v.board, fallback=(f"{self._fresh_line('seen_it_fail')} {self._fresh_line('look_again')}",),
                                    cues=[[CLEAR, play(self.v.board, move), {"do": "wait", "ms": 500}, place(self.v.board, "game")]], stage="retry")
        await self._nudge(None)

    async def _insists(self) -> None:
        self.tries += 1
        await self._tell("insists", "ask", "", by_hand=True, now=self.v.board, fallback=self._lines("insists"), cues=[[]], stage="retry")

    async def _nudge(self, heard: Heard | None = None) -> None:
        """They do not know what to play instead, or the second try has a hole of its own."""
        if second := self.second:
            self.second = None
            known, _ = ladder(mistake_facts(second, self.who, None), 1 if self.tries < 2 else 2)
            fact, after = max((f for f in known if f.reveals), key=lambda f: f.reveals), second.board.copy()
            after.push(second.move)
            no = self.room.pick(compose.AS_WELL if second.kind == "allowed" else compose.NOT_YET)
            return await self._tell("nudge", "hint", "", by_hand=True, facts=(fact,), known=known, now=after, played=second.move, fallback=(f"{no}\n{fact.text} {self.room.pick(fact.data['ask'])}",),
                                    cues=[[CLEAR, play(self.v.board, second.move)], [{"do": "wait", "ms": 300}]], stage="retry")
        if self.missed:
            return await self._hint(heard)
        if not (self.told or self.seen):  # they took the move back before they knew what was wrong with it
            return await self._hint(heard, first=self._fresh_line("back_to_it"))
        self.nudges += 1
        better = self.v.best[0].moves[0]
        if self.nudges > 2:
            return await self._show_better()
        text = self._fresh_line("deal") if self.nudges == 1 else self._fresh_line("deal_piece", piece=chess.piece_name(self.v.board.piece_type_at(better.from_square)), square=chess.square_name(better.from_square))
        await self._tell("nudge", "hint", "", by_hand=True, now=self.v.board, fallback=(text,), cues=[[CLEAR] if self.nudges == 1 else [CLEAR, {"do": "ring", "squares": [chess.square_name(better.from_square)], "tone": "idea"}]], stage="retry")

    async def _right(self) -> None:
        """They have a move that works. What comes now depends on the position and on what has been said before: the opponent plays
        the old idea all the same, or they say how they found it, or she says how the first move came about, or they just play on."""
        solved = await self._why_it_works(self.new)
        weary = self.room.mood in ("frustrated", "tired")
        if self.then and not weary:
            return await self._and_then(solved)
        after = self.v.board.copy()
        after.push(self.new)
        lead = solved.text if solved and (solved.data.get("legal", True) or self.room.rng.random() < 0.6) else self._fresh_line("safe")
        if not self.told and self.tries == 0 and self.hints <= 1 and self.v.idea.gain >= 3 and self.room.rng.random() < 0.4:
            lead += f" {self._fresh_line('alone' if not self.hints else 'alone_after_one')}"
        asked = self.room.store.value("select count(*) from said where act='why' and game is ? and game is not null", self.game)
        if not weary and not asked and (not self.diagnosis.clear or self._named() or self.room.rng.random() < 0.7):
            return await self._tell("why", "close", "", by_hand=True, facts=(solved,) if solved else (), now=after, fallback=(f"{lead}\n{self._fresh_line('why')}",), cues=[[CLEAR, play(self.v.board, self.new)], []], stage="why")
        await self._close(lead)

    def _named(self) -> int:
        """How often has she told them about this thinking error today? Counts the lines, so that "the second time today" is true.
        9 when it was a short while ago and on another day: once more would be a sermon."""
        about, s = [a[:-1].lower() for a in diagnosis.ERRORS[self.diagnosis.error]["about_you"]], self.room.store
        rows = s.rows("select text, at from said where who = 'maren' order by id desc limit 200")
        hits = [i for i, r in enumerate(rows) if any(a in r["text"].lower() for a in about)]
        today = [i for i in hits if memory.when(rows[i]["at"], s.now()) == "earlier today"]
        return len(today) if today or not hits or hits[0] > 60 else 9

    async def _in_their_words(self, heard: Heard) -> None:
        """How they found it. Their sentence goes into the notebook without a word about it; what she says is about the first move, or nothing much."""
        if heard.intent in ("play_on", "no_idea", "tell_me", "feeling", "takeback") or len(heard.text.split()) < 3:
            return await self._close()
        if heard.intent in ("question", "why_not"):
            return await talk.reply(self, heard)
        sentence = compose.essence(heard.text, LOOKED)
        if not sentence or words.invented(sentence, self._boards(), self.who.you):  # still thinking aloud, or about a piece that is not there: nothing to keep
            return await self._close(heard=heard)
        s = self.room.store
        how = diagnosis.fact(self.diagnosis, self.room.pick)
        if self._same_again(heard):
            habit = how.data["habit"]
            s.add("notes", at=s.stamp(), kind="habit", text=habit, source=f"mistake {self.row}")
            await self._tell("close", "close", "", by_hand=True, fallback=compose.lines("still", habit=habit), cues=[[CLEAR]])
            return await self._done()
        s.add("notes", at=s.stamp(), kind="takeaway", text=sentence, source=f"mistake {self.row}")
        self._save()
        about, times = how.data["about"], self._named()
        if how.data["clear"] and times < 2:  # their sentence says how it is done; the other half is what went wrong the first time
            text = self._fresh_line("second_time" if times else "named", about=about[:1].lower() + about[1:], family=compose.FAMILY[how.data["family"]])
        else:
            text = self._fresh_line("kept")
        await self._tell("kept", "close", "", by_hand=True, facts=(how,), fallback=(text,), cues=[[CLEAR]])
        await self._done()

    def _boards(self) -> list[chess.Board]:
        """Every position this talk can be about."""
        out = [self.v.board, self.after]
        for start, moves in ((self.after, self.v.reply.moves[:4]), (self.v.board, (self.new, *self.v.reply.moves[:1]) if self.new else ())):
            board = start.copy(stack=False)
            for m in moves:
                if m not in board.legal_moves:
                    break
                board.push(m)
                out.append(board.copy(stack=False))
        return out

    @staticmethod
    def _same_again(heard: Heard) -> bool:
        """They tell me again what they wanted, and nothing about whether it is safe."""
        return bool(heard.reasons) and set(heard.reasons) <= {"attack", "king", "own_side", "aimless", "vague", "first_look"} and not LOOKED.search(heard.text)

    async def _close(self, lead: str = "", heard: Heard | None = None) -> None:
        """One thought to keep, then the game goes on. When she has said it a short while ago, the game just goes on."""
        habit = diagnosis.fact(self.diagnosis, self.room.pick)
        self._save()
        s = self.room.store
        s.add("notes", at=s.stamp(), kind="habit", text=habit.data["habit"], source=f"mistake {self.row}")
        # Whatever else is said, first they hear that the new move is right.
        fresh = self.solved and self.stage not in ("why", "then")
        first = "" if not fresh else lead or self._fresh_line("safe")
        if self._named():
            if first:
                await self._tell("close", "close", "", by_hand=True, now=self.after, fallback=(first,), cues=[[CLEAR, play(self.v.board, self.new)]])
            return await self._done()
        await self._tell("close", "close", "", by_hand=True, first=first, facts=(habit,), fallback=(self._parting(habit),), cues=[[CLEAR, play(self.v.board, self.new)] if fresh else [CLEAR], []])
        await self._done()

    def _parting(self, how: Fact) -> str:
        """How the first move came about, a habit against it, or both. It is about the student, so every word of it is written by hand."""
        about, habit = how.data["about"], how.data["habit"]
        return habit if not how.data["clear"] else self.room.rng.choice((f"{about} {habit}", f"{about} {habit}", about))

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
        fact = await answered(self.room.analyst, self.room.rng, self.who, self.after, blow, board, self.v.win_before - 6, self.v.idea.targets)
        busy = VALUE.get(self.v.board.piece_type_at(move.to_square), 0) >= 3 and blow.to_square != move.to_square  # they have just lost a piece and will want to take back
        if fact and fact.data["legal"] and not busy:
            await self._prepare(board, blow)
        return fact

    # -- "and if he does it anyway?" -----------------------------------------------------------------------------------------

    async def _prepare(self, board: chess.Board, blow: chess.Move) -> None:
        """Is there something they have to know, in case the opponent does it all the same?"""
        there = board.copy()
        there.push(blow)
        if there.legal_moves.count() < 3:
            return
        lines = await self.room.analyst.lines(there, 3)
        lines = (await follow(self.room.analyst, there, lines[0]), *lines[1:])
        idea = find_idea(there, lines[0])
        if lines[0].win - lines[1].win < 7 or idea.id == "quiet" or idea.gain < 1:
            return
        v = Verdict(there, lines[1].moves[0], lines[0].win, lines[1].win, "mistake", tuple(lines), Line(lines[1].moves[1:], None, None), idea, "missed")
        self.then = Then(there, lines[0], [f for f in mistake_facts(v, self.who, None) if f.reveals])

    async def _and_then(self, solved: Fact) -> None:
        """It can still be played, and it only fails to a good answer. Better they find that now than on the next move."""
        board = self.v.board.copy()
        board.push(self.new)
        await self._tell("then", "hint", "", by_hand=True, facts=(solved,), now=board, fallback=(f"{solved.data['still']}\n{self._fresh_line('then')}",),
                         cues=[[CLEAR, play(self.v.board, self.new)], [play(board, self.then.board.peek())]], stage="then")

    async def _then_said(self, heard: Heard) -> None:
        if move := words.definite(heard.mentions, self.then.board):
            return await self._then_move(move)
        if heard.intent in ("play_on", "takeback"):
            return await self._close()
        if heard.intent in ("question", "quiet", "goal", "resign"):
            return await talk.reply(self, heard)
        await (self._then_show() if self.then.tries or heard.intent == "tell_me" else self._then_hint())

    async def _then_move(self, move: chess.Move) -> None:
        t = self.then
        v = await judge(self.room.analyst, t.board, move)
        if v.label == "best" or v.drop < 4:
            answer = next(f for f in t.facts if f.reveals == 4)
            fact = answer if move == t.best.moves[0] else Fact("also", "verdict", self._fresh_line("as_good"), 4, t.board.fen())
            yes = f"{self._fresh_line('found')} {fact.text}" if fact is answer else fact.text
            await self._tell("then_found", "found", "", by_hand=True, facts=(fact,), known=tuple(t.facts), now=t.board, fallback=(yes,), cues=[[CLEAR, play(t.board, move), *draw((fact,))]])
            return await self._close()
        if t.tries:
            return await self._then_show()
        await self._then_hint(move)

    async def _then_hint(self, tried: chess.Move | None = None) -> None:
        """One hint is enough here: what kind of thing to look for."""
        t = self.then
        t.tries += 1
        hint = next(f for f in t.facts if f.reveals == 1)
        text = f"{hint.text} {self.room.pick(hint.data['ask'])}"
        if tried:
            text = f"{self._fresh_line('look_again')}\n{text}"
        cues = [[CLEAR, play(t.board, tried), {"do": "wait", "ms": 500}, place(t.board, "whatif")], []] if tried else [[CLEAR]]
        await self._tell("then_hint", "hint", "", by_hand=True, facts=(hint,), known=(hint,), secret=tuple(f for f in t.facts if f.reveals > 1), now=t.board, fallback=(text,), cues=cues, stage="then")

    async def _then_show(self) -> None:
        t = self.then
        answer = next(f for f in t.facts if f.reveals == 4)
        await self._tell("then_shown", "tell", "", by_hand=True, facts=(answer,), known=tuple(t.facts), now=t.board, fallback=(answer.text,), cues=[[CLEAR, play(t.board, t.best.moves[0]), *draw((answer,))]])
        await self._close()

    # -- something simpler ----------------------------------------------------------------------------------------------------

    async def _simpler(self, heard: Heard | None = None) -> None:
        if self.stage == "simple":
            return await self._point()
        await self.room.look("thinking", True)
        self.simple = self.simple or await simplify(self.room.analyst, self.scene_board, self.v.best[0] if self.missed else self.v.reply, self.v.idea)
        if self.simple_done:  # they have solved it with fewer pieces; seeing it again does not help
            return await (self._hint(heard) if self.level < 3 else self._show())
        if self.simple is None:
            if self.v.idea.id == "quiet":
                return await self._hint(heard)
            self.simple = library(self.v.idea.id, self.scene_board.turn, self.room.rng.randrange(8))
        small = chess.Board(self.simple.fen)
        kind = ("simple" if self.simple.removed else "example") + ("_yours" if small.turn == self.who.you else "")
        await self._tell("simple", "hint", "", by_hand=True, now=small, fallback=compose.lines(kind, who=self.who.foe), cues=[[CLEAR, place(small, "simple")]], stage="simple")

    async def _point(self) -> None:
        """A hint in the simple position is a ring, not a speech."""
        targets = self.simple.idea.targets or (self.simple.line.moves[0].to_square,)
        await self._tell("point", "hint", "", by_hand=True, fallback=self._lines("point"),
                         cues=[[{"do": "ring", "squares": [chess.square_name(s) for s in targets], "tone": "danger"}]])

    async def _simple_move(self, move: chess.Move) -> None:
        small = chess.Board(self.simple.fen)
        if move != self.simple.line.moves[0] and (await self.room.analyst.lines(small, 1, only=(move,)))[0].win < self.simple.line.win - 5:
            return await self._point()
        self.level, self.simple_done = max(self.level, 2), True
        await self._tell("simple_found", "found", "", by_hand=True, now=self.scene_board, fallback=self._lines("simple_found"),
                         cues=[[CLEAR, play(small, move), {"do": "wait", "ms": 900}, place(self.scene_board, "game")]], stage="hint")

    # -- buttons ----------------------------------------------------------------------------------------------------------------

    async def on_act(self, name: str, args: dict) -> bool:
        match name:
            case "takeback" if self.stage not in ("retry", "why", "then"):
                await self._hand_back("takeback")
            case "play_on" if self.stage in ("why", "then"):
                await self._done()
            case "hint" if self.stage == "then":
                await self._then_hint()
            case "show" if self.stage == "then":
                await self._then_show()
            case "play_on":
                self.new, self.solved = None, False
                await self._tell("resume", "chat", "", by_hand=True, fallback=self._lines("leave_it" if self.later else "resume"), cues=[[CLEAR]])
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
