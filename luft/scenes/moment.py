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

from luft.board import hints, lookup, words
from luft.board.credit import credit, saw_right
from luft.board.facts import aloud, mistake_facts, safe_because, taken_back, why_it_holds
from luft.board.hearsay import had_protector
from luft.board.judge import follow, judge
from luft.board.leaks import given_away
from luft.board.model import MATE_GAIN, VALUE, Fact, Line, Names, Verdict
from luft.board.motifs import exchange, find_idea, lined_up
from luft.board.simplify import library, simplify
from luft.scenes import talk
from luft.scenes.base import CLEAR, Button, Scene, View, draw, ladder, place, play
from luft.store import memory
from luft.store.memory import Memory
from luft.tutor import answers, compose, diagnosis, glossary, looks, style
from luft.tutor.blow import answered
from luft.tutor.listen import LAUGH, Heard, had_seen, owned_up
from luft.tutor.speak import Brief

_PIECES = re.compile(r"\b(?:queen|rook|bishop|knight|pawn)\b")
_ASKS_WHO = re.compile(r"\b(?:who|what kind of piece|which (?:other )?piece|which of \S+ pieces|which one|what (?:could|do|does) [^.?!]{0,40} with)\b", re.I)  # her question is which piece does it
_ELSEWHERE = re.compile(r"\b(?:busy|focus\w*|staring|obsess\w*|(?:look|think)(?:ed|ing)? (?:only |just )?(?:at|about|of)|only (?:saw|looked|thought))\b", re.I)  # "I was so busy with my queen": that is not what the fork hits
_NAMED = re.compile(r"\b(?:[a-h][1-8]|king|queen|rook|bishop|knight|pawn)\b")
_WAY = re.compile(r"\b(?:along|on|down|up|across) (?:the|that|a|this|one of the) (?:\w+ )?(diagonal|file|row|rank|column)s?\b[^.?!]*\?", re.I)  # "you mean like along the diagonal?"
_SURE = re.compile(r"\b(?:for sure|surely|definitely|certainly|obviously|of course)\b", re.I)
_NO_RETAKE = tuple(hints.fill(t, {"who": "you"}) for t in hints.NO_RETAKE)
_HIS = re.compile(r"\b(?:his|her|their|theirs|(?!it's|that's|what's|let's)\w+'s)\b", re.I)
_TELLS = re.compile(r"\b(?:was|were|did|didn['\u2019]?t|wanted|liked|thought|had|got|saw|moved|played|took|because|so i)\b", re.I)
_ASKED_WHAT = re.compile(r"\bwhat (?:was|is|were) (?:the|your) question\b", re.I)
_MEANING = re.compile(r"\bwhat (?:do |did )?you mean\b(?! is\b)|\b(?:do not|don't|didn't) (?:get|understand) (?:the question|what you(?:'re| are) asking)\b|\bwhat(?:'s| does| is) [^.?!]{0,30}\bmean\b", re.I)
_SEARCHES = re.compile(r"\b(?:which|what(?! (?:do|did) you mean\b)|who|where)\b[^.?!]*\b(?:pieces?|(?:am|did|do|can) i|(?:is|does|can|could) (?:he|she|it)|attack\w*|takes?|hits?|miss\w*|wrong|overrat\w*|protect\w*|defend\w*)\b[^.?!]*\?$", re.I)
_FINE = re.compile(r"\b(?:enough|fine|good|free|safe|ok(?:ay)?|works?|worked|winning)\b", re.I)
_TURNS = re.compile(r"\b(?:not|no|never|\w+n't|this time|now|again|before|first|earlier|instead|but|only)\b", re.I)
_I_WIN = re.compile(r"\bi(?:'d| would|'ll| will|'m| am)? (?:just |still |even |actually |basically |then |also |really )*(?:win|won|get|gain|up|be up|come out ahead)\b(?! (?:it|that|why|what|how|there|to|the idea)\b)", re.I)  # "and that means I just win a piece?"
_EVEN = re.compile(r"\b(?:it|that|i|we|all|everything)(?:'?s|'?m|'?re| is| am| are|'d be| would be)? (?:still |just |all |quite |pretty |then )*(?:fine|ok(?:ay)?|even|equal|fair|good|alright|safe|no problem|not (?:so |that |too )?bad)\b", re.I)  # "and then it's fine, isn't it?"
_COSTS = re.compile(r"\b(?:los(?:e|es|ing|t)|for free|for nothing|gone|down a|win(?:s|ning)?|costs?)\b", re.I)
_WHICH_PIECE = re.compile(r"\b(?:which|what) (?:piece|one|pawn)(?: \w+)? (?:are we|do you mean|did you mean|you mean|are you (?:talking|asking) about|is it about|we(?:'re| are)? (?:looking|talking))\b", re.I)
_YOU_MEAN = re.compile(r"\byou(?:'re| are) (?:saying|telling me)\b|\b(?:do |so )?you mean\b", re.I)
_ASKS_SUM = re.compile(r"\bwho (?:is ahead|has more|is up)\b|\bwhat have you got when\b|\bcount what (?:each|is gone)\b|\bis that enough\b|\bhow does that end\b|\bgood trade for you\b", re.I)  # her question was who is ahead when the taking stops
# They speak of it by themselves: "it trades down and I'm fine", "am I just down a piece at the end of it?"
_ON_THE_SUM = re.compile(r"\b(?:trad|swap|exchang)\w*\b[^.?!]{0,30}\b(?:i'?m|it'?s|i am|it is) (?:\w+ )?(?:fine|ok(?:ay)?|even|equal)\b|\bcomes? out (?:even|equal|ok(?:ay)?|fine|ahead)\b|\b(?:is it|is that) (?:\w+ )?bad for me\b|\bam i (?:\w+ ){0,2}(?:down|losing|behind)\b", re.I)
_IS_IT_BAD = re.compile(r"\b(?:is it|is that) (?:\w+ )?bad for me\b|\bam i (?:\w+ ){0,2}(?:down|losing|behind)\b", re.I)
_ME_AHEAD = re.compile(r"\b(?:i|we|me)(?:'m| am|'d be|'ve got| have| would be| should be| come| do)?(?: \w+){0,2}? (?:ahead|up|more(?! (?:\w+ly |and more )?(?:confus|lost|unsure|worried|nervous))|winning|better|fine|ok(?:ay)?|even)\b|\b(?:it|that)(?:'s| is) (?:\w+ )?(?:even|equal|level|the same)\b|^\W*(?:me|i do|i am|even|equal|about even)\W*$"
                       r"|\b(?:(?:don'?t|can'?t) see|not seeing) (?:where|how|why|that|what) i(?:'m| am|'d be| would be| would)? (?:\w+ )?(?:los\w+|worse|behind|down|giv\w+ (?:up|away))\b|\bwhat am i (?:\w+ )?(?:losing|giving (?:up|away))\b", re.I)
_NOT_ME = (r"\bnot me\b|^\W*(?:(?:probably|i guess|maybe|um+|uh+|wait|oh|hm+|well|yeah)[\s,.]+)*(?:not|no|nope)\b(?! (?:idea|clue|sure|really sure|that))|(?<!what )\bam i (?:\w+ ){0,2}(?:down|behind|losing|worse)\b|(?<!what )(?<!where )(?<!how )(?<!why )(?<!that )\bi(?:'m| am|'d be| would be) (?:\w+ )?(?:not (?:ahead|up)|behind|down|losing)\b|\bi (?:lose|have less)\b"
           r"|\b(?:he|she|they|{foe})(?:'s|'re| is| are| has| have| would be| gets?| comes?) (?:\w+ ){0,3}?(?:ahead|up|more|better|something(?! (?:that|which|to|there|on|in|from|sneaky)\b))\b|\b(?:he|she|they|{foe}) (?:wins?|does|do|is|are|has|have)\W*$|^\W*(?:probably |i guess |maybe )*(?:him|her|them|he|she|they|{foe})\W*$")
_FOR_FREE = re.compile(r"\b(?:for free|for nothing|hanging|undefended|unprotected|(?:any|no)thing to (?:take|capture) (?:it )?back with|nothing (?:protects|can)|no ?body (?:protects|can)|(?:can'?t|cannot|couldn'?t|not) (?:even )?(?:take (?:it |him |her )?back|recapture|retake))\b", re.I)
_ON_CHESS = re.compile(r"\b(?:kings?|queens?|rooks?|bishops?|knights?|pawns?|pieces?|squares?|board|check|mate|moves?|moved|tak(?:e|es|en|ing)|took|threat\w*|attack\w*|protect\w*|guard\w*|defend\w*|pin\w*|fork\w*|trap\w*|saw|see|seen|look\w*|miss\w*|forgot|[a-h][1-8])\b", re.I)
LOOKED = re.compile(r"\bcheck(?:ed|ing) (?:if|whether|what|which|who|where|that|for|all|every|each)\b|\b(?:his|her|their|(?!it's|that's|what's|let's|there's)\w+'s) (?:\w+ )?(?:king|queen|rook|bishop|knight|pawn|piece)s? (?:can|could|would|might|will)\b|\b(whether|safe|unsafe|protect\w*|defend\w*|guard\w*|count\w*|threat\w*|reply|answer|(?:can|could|would|will|might) (?:he|she|they|it|\w+ (?:take|capture|check|hit))|"
                    r"(?:what|where) (?:he|she|they|it|\w+)(?:'s|'d|'ll)? (?:can|could|would|will|wants?|does|do|threatens?|take\w*)|(?:he|she|they) (?:take|can|could|would)|instead of|this time)\b|"
                    r"\b(?:look\w*|check\w*|watch\w*|saw|see\w*|think\w*|thought) (?:at |about |of |on )?(?:all )?(?:his|her|their|the opponent'?s?|(?!it's|that's|what's|let's|there's)\w+'s) \w+", re.I)


_EACH_ONE = re.compile(r"\b(?:do|should|must) i (?:\w+ )?(?:need to |have to )?(?:go through|check|look at|count|try) (?:every|all|each)\b", re.I)  # "Do I need to go through every capture?"
_SMALL = frozenset("which what where when your them they could would does with that this there from have take takes taken piece pieces king queen rook bishop knight pawn after before move moves right only thing something".split())


def _twice(question: str, before: str) -> bool:
    """Would it sound like what she has just said, once more?"""
    a, b = ({w for w in re.findall(r"[a-z]{4,}", style.nameless(t).lower()) if w not in _SMALL} for t in (question, before))
    return len(a & b) >= 2


def _cap(s: str) -> str:
    return s[:1].upper() + s[1:]


def _on_the_sum(text: str, foe: str) -> bool | None:
    """Who is ahead when the taking stops? True when they say that it is not them, False when they think so or ask, None when they do not speak of it."""
    not_me, out = re.compile(_NOT_ME.replace("{foe}", re.escape(foe)), re.I), None
    for s in re.split(r"(?<=[.?!\u2026])\s+", text.replace("\u2019", "'")):
        out = True if not_me.search(s) else False if _ME_AHEAD.search(s) else out
    return out


# "What can she take?" "She just moves the king out of the check, I guess." She does not have to.
_FED_UP = re.compile(r"\bgoing (?:(?:round|around) )?in circles\b|\bget to the point\b|\b(?:just|please) (?:say it|spit it out)\b|\bstop (?:asking|quizzing|with (?:the|all the|these|your) questions)\b|\b(?:just )?get on with it\b|\bi (?:just |already )+(?:said|told you)\b[^.?!]*\b(?:not know|don'?t know|no idea|didn'?t know)\b|\b(?:enough|too many|no more|so many|another|all these) questions?\b|"
                     r"\bwhat (?:does |do |has |have )?(?:this|that|it|any of this)(?:'s| is)?(?: have| got)*(?: got)? to do with\b|\bwaste of time\b|\bpointless\b", re.I)
_ASKS_YOURS = re.compile(r"\b(?:of your pieces|your pieces?|of yours)\b", re.I)  # her question is which of their pieces is in danger
_NOT_THAT = re.compile(r"^(?:That (?:was|is) not it|Not that one)\b")
_ASKS_GUARD = re.compile(r"\b(?:which of your pieces|who|what)\b[^.?!]{0,20}\b(?:protects?|look(?:s|ing)? after|holding|keeps)\b", re.I)  # her question is which of their own pieces protects it
_SHUT = re.compile(r"\s*[^.?!]*\bking cannot get away from the edge, because its own pieces are in the way\.")
_ONLY_THE_CHECK = re.compile(r"\b(?:moves?|steps?|runs?|puts?|walks?|gets?) (?:with )?(?:the|his|her|their) king\b|\b(?:his|her|their|the) king (?:just |simply |can |could |then )*(?:moves?|steps?|goes|runs?|walks?)\b|\b(?:just |simply |can |could )*blocks? (?:it|that|the check|with)\b|\bout of (?:the )?check\b", re.I)


def _names(text: str, kind: chess.PieceType, square: chess.Square | None) -> bool:
    """Is this piece in the old story? Without a square when they speak of one that is gone from the board."""
    return bool(re.search(rf"\b{chess.piece_name(kind)}{'' if square is None else ' on ' + chess.square_name(square)}\b", text))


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
                 source: str = "game", row: int | None = None, setback: bool = False, share: float | None = None, already: str = ""):
        super().__init__(room)
        self.already = already  # what they said about the move when they named it in the review: nobody is asked twice
        self.v, self.who, self.ms, self.game, self.source, self.row = verdict, names, ms, game, source, row
        self.after = verdict.board.copy()
        self.after.push(verdict.move)
        self.facts: list[Fact] = mistake_facts(verdict, names, ms if telling(ms, usual_ms) else None)
        self.share = share  # how many out of a hundred at this level play the same move
        self.diagnosis = diagnosis.Diagnosis()
        diagnosis.from_board(self.diagnosis, verdict, ms, usual_ms, setback)
        self.stage, self.level, self.hints, self.tries, self.nudges = "ask", 0, 0, 0, 0
        self.probed = self.told = self.seen = self.solved = self.simple_done = self.fed_up = False
        self.which: chess.PieceType | None = None  # "it is about a knight. Which one?"
        self.halves: set[str] = set()  # the parts of the answer they have found and been told are right
        self.tried: set[chess.Move] = set()  # the other moves of the opponent that she has said something about
        self.begged = False  # they asked what the move was worth, and she asked them to go first
        self.words = ""  # how the student explained the move, in their own words
        self.latest = ""  # the last thing they said
        self.asking = ""  # the question of the latest hint
        self.plain = False  # she has said that the move fails
        self.reasons: dict[str, str] = {}  # and the reasons in it, the most important first
        self.simple = None
        self.then: Then | None = None
        self.second: Verdict | None = None  # the latest second try that did not work
        self.new: chess.Move | None = None  # the move they play instead
        self.past: Memory | None = None  # an old mistake of the same kind, or with the same thinking error, that she has brought up in this talk
        self.at_the_end = False  # she keeps that for the end of the talk
        self.traced = False  # she has said how the blow became possible
        self.about = ""  # the thinking error her second question was about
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
            return View(self.v.board, self.who.you, you, "game", "Before your move. Try another one.")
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
        if self.already:
            await self.room.show()
            return await self.on_say(self.already)
        await self.room.look("leaning", True)
        rng, taken = self.room.rng, v.board.piece_type_at(v.move.to_square)
        kind = self._character() if rng.random() < 0.6 else "ask" if rng.random() < 0.6 else "ask_later" if self.later else "ask_now"
        line = self._fresh_line(kind, square=chess.square_name(v.move.to_square), taken=chess.piece_name(taken) if taken else "")
        await self._tell("ask", "ask", "", by_hand=True, facts=ladder(self.facts, 0)[0], cues=[[]], fallback=(line,))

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
        said = words.say(b, m)
        return compose.lines(kind, **{"move": said.removesuffix(", check"), "Move": _cap(said), "piece": chess.piece_name(b.piece_type_at(m.from_square)), "foe": self.who.foe, "he": self.who.he, "him": self.who.him, "his": self.who.his} | more)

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
        return ("ask_promotes" if m.promotion else "ask_in_check" if b.is_check() else "ask_castles" if b.is_castling(m) else "ask_takes" if b.piece_type_at(m.to_square) else "ask_check" if b.gives_check(m) else "ask_queen" if piece == chess.QUEEN
                else "ask_king" if piece == chess.KING else "ask_pawn" if piece == chess.PAWN else "ask_back" if ahead < 0 else "ask_out" if home and piece in (chess.KNIGHT, chess.BISHOP) else "ask_piece")

    # -- what they say ----------------------------------------------------------------------------------------------------

    async def on_say(self, text: str) -> None:
        self.latest = text = self._after_the_echo(text)
        if self.stage == "hint" and self.level >= 2 and _WHICH_PIECE.search(text):  # she has named it, and they have lost it again
            fact = next(f for f in self.facts if f.reveals == 2)
            self.asking = self.room.pick(aloud(fact))
            return await self._tell("again", "hint", "", by_hand=True, facts=(fact,), fallback=(self.asking,), now=self.scene_board, cues=[[CLEAR, *draw((fact,))]], stage="hint")
        heard = await self.room.hear(text, self._context(), *([self.view().board] if self.stage == "why" else []), self.after, self.v.board)
        if self.stage == "hint" and _FED_UP.search(text) and not answers.has_it(self.v, heard, self.who, self.level >= 2):  # no more questions, then
            self.fed_up = True
            return await self._show(self._fresh_line("no_more_questions"))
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
        if (self.stage == "hint" and not self.missed and self.v.idea.gain >= 1 and (_ASKS_SUM.search(self.asking) or _ON_THE_SUM.search(text)) and (sees := _on_the_sum(text, self.who.foe)) is not None
                and not answers.has_it(self.v, heard, self.who, self.level >= 2)):
            return await self._hint(heard, first=self._fresh_line("sum" if not sees else "sum_bad" if _IS_IT_BAD.search(text) else "sum_right"))
        # The answer to her question comes first, also when there is a question mark behind it.
        if self.stage == "hint" and not self.missed and heard.intent not in ("takeback", "play_on", "quiet", "resign", "goal") and (answers.has_it(self.v, heard, self.who, self.level >= 2) or self._back(heard.text)):
            return await self._answer(heard)
        if self.stage == "hint" and _MEANING.search(text):
            return await self._explain(text, heard)
        if self.stage == "hint" and not self.missed and _EACH_ONE.search(text) and (n := sum(self.after.is_capture(m) for m in self.after.legal_moves)):
            return await self._tell("again", "hint", "", by_hand=True, facts=tuple(ladder(self.facts, self.level)[0]), now=self.scene_board, cues=[[]], stage="hint",
                                    fallback=self._lines("each_capture", them="There is one" if n == 1 else f"There are {words.number(n)}"))
        if self.stage == "hint" and self._has_the_hand(heard):  # "the rook and the bishop. Maybe the rook?": there is no bishop, and the rook it is
            ghost, piece = (h := heard.hearsay) and not h.true and h.ghost, chess.piece_name(self.after.piece_type_at(self.v.reply.moves[0].from_square))
            if await self._half(answers.Answer("partly", striker=True), f"{h.fact} {self._fresh_line('half_striker', piece=piece)}" if ghost else ""):
                return
        if self.stage == "hint" and self.which and (square := answers.which_one(self.v, text, self.which)) is not None:
            return await self._that_one(square, heard)
        if self.stage == "hint" and self.level >= 2 and not self.missed and self.v.idea.id in ("defender", "loose") and _ASKS_GUARD.search(self.asking):
            if own := answers.own_guard(self.v, text):
                return await self._own_guard(*own)
            if answers.nothing_guards(self.v, text) is False and "guarded" not in self.halves:
                self.halves.add("guarded")
                self.asking = says = self._fresh_line("something_does", square=chess.square_name(self.v.idea.targets[-1]))
                return await self._tell("not_by", "hint", "", by_hand=True, facts=tuple(ladder(self.facts, self.level)[0]), fallback=(says,), now=self.scene_board, cues=[[CLEAR]], stage="hint")
        if self.stage == "hint" and (guard := answers.names_guard(self.v, text)) is not None and not answers.has_it(self.v, heard, self.who, self.level >= 2) and await self._half(answers.Answer("partly", frozenset({guard}))):
            return
        if self.stage == "hint" and "later" not in self.halves and (late := answers.finisher(self.v, text)):
            self.halves.add("later")
            return await self._tell("half", "hint", "", by_hand=True, facts=tuple(ladder(self.facts, self.level)[0]), fallback=self._lines("half_later", piece=chess.piece_name(late[0])), now=self.scene_board,
                                    cues=[[CLEAR, {"do": "ring", "squares": [chess.square_name(late[1])], "tone": "danger"}]], stage="hint")
        if self.stage == "hint" and self.level >= 2 and "short" not in self.halves and (kind := answers.gives_up_on(self.v, text)):
            self.halves.add("short")
            return await self._tell("half", "hint", "", by_hand=True, facts=tuple(ladder(self.facts, self.level)[0]), fallback=self._lines("it_does", piece=chess.piece_name(kind)), now=self.scene_board, cues=[[CLEAR]], stage="hint")
        if self.stage == "hint" and self.level >= 2 and "short" not in self.halves and (kind := answers.passed_over(self.v, text)):  # "I looked at the rook and the pawn. Is it the queen?"
            self.halves.add("short")
            says = f"{self._misses(heard, answers.Answer('none'))} {self._fresh_line('look_once_more', piece=chess.piece_name(kind))}".strip()
            return await self._tell("half", "hint", "", by_hand=True, facts=tuple(ladder(self.facts, self.level)[0]), fallback=(says,), now=self.scene_board, cues=[[CLEAR]], stage="hint")
        if self.stage == "hint" and self.missed and (letter := answers.free_file(self.v, text, self.asking)) and "way" not in self.halves:  # "there is my rook. Isn't the pawn in the way?"
            self.halves.add("way")
            free, best = self._fresh_line("no_pawn_there", file=letter), chess.piece_name(self.v.board.piece_type_at(self.v.best[0].moves[0].from_square))
            if answers.parts(self.v, text).striker and await self._half(answers.Answer("partly", striker=True), f"{self._fresh_line('half_striker_yours', piece=best)} {free}"):
                return
            return await self._hint(heard, first=free)
        if self.stage == "hint" and self.missed and (h := heard.hearsay) and h.empty is not None:  # "what stands in the way of your pawn?" "Something on e6." Nothing does
            return await self._tell("weighed", "hint", "", by_hand=True, facts=tuple(ladder(self.facts, self.level)[0]), fallback=self._lines("free_way", fact=h.fact), now=self.scene_board, cues=[[CLEAR, {"do": "ring", "squares": [chess.square_name(h.empty)], "tone": "idea"}]], stage="hint")
        named = self._own_move(heard) if (self.stage == "retry" or self.missed) and not (heard.hearsay and heard.hearsay.reach) else None  # "the pawn takes my knight on f6" is no move of theirs
        if named and heard.intent in ("question", "was_it_ok", "threat", "standing", "no_idea", "hint"):  # "bishop to b4, that's check, right?" is an answer with a question mark
            return await self._again(named, heard)
        if await self._wish(heard):
            return
        if named:
            return await self._again(named, heard)
        if (self.stage == "retry" or self.missed and not answers.pushes(heard.text)) and heard.intent not in ("chat", "feeling") and words.open_ended(heard.mentions, self.v.board):
            return await self._tell("where_to", "hint", "", by_hand=True, now=self.v.board, fallback=self._lines("which_square"), cues=[[]])
        if self.stage == "retry":
            if not self.missed and (back := answers.takes_back(self.v, heard.text)) and await self._played_back(back[0]):
                return
            if heard.intent in ("chat", "answers", "explains") and not heard.hearsay and "?" not in heard.text and _ON_CHESS.search(heard.text):
                return await self._tell("instead", "hint", "", by_hand=True, now=self.v.board, fallback=self._lines("instead"), cues=[[]], stage="retry")
            return await talk.reply(self, heard)
        await self._answer(heard)

    async def _own_guard(self, kind: chess.PieceType, does: bool) -> None:
        """"What protects your knight?" "The bishop, maybe?" That bishop is one of theirs, and the board says whether it does."""
        fill = {"piece": chess.piece_name(kind), "square": chess.square_name(self.v.idea.targets[-1])}
        says = self._fresh_line("guards_too" if does else "no_guard", **fill)
        if not does:
            fact = next(f for f in self.facts if f.reveals == min(max(self.level, 2), 3))
            ways = [q for q in aloud(fact) if q != self.asking and not _twice(q, self.asking)] or aloud(fact)
            self.asking = self.room.pick(ways)
            says = f"{says} {self.asking}"
        await self._tell("not_by", "hint", "", by_hand=True, facts=tuple(ladder(self.facts, self.level)[0]), fallback=(says,), now=self.scene_board, cues=[[CLEAR]], stage="hint")

    async def _that_one(self, square: chess.Square, heard: Heard) -> None:
        """"It is about a knight. You have more than one. Which?" "The one near the middle?" """
        piece, self.which = chess.piece_name(self.which), None
        if square not in self.v.idea.targets:
            return await self._hint(heard, first=self._fresh_line("not_that_one", piece=piece))
        if not await self._half(answers.Answer("partly", frozenset({square}))):
            await self._hint(heard, first=self._fresh_line("so_it_is"))

    async def _explain(self, text: str, heard: Heard | None = None) -> None:
        """"What do you mean, no protector?" The word in one plain sentence, and the same question in other words. A guess that comes
        with it gets its answer, too."""
        asked = next((s for s in re.split(r"(?<=[.?!])\s+", text) if _MEANING.search(s)), text)
        plain = next((says for told in (asked, self.asking) for word, says in hints.MEANS if re.search(rf"\b(?:{word})", told, re.I)), "")
        miss = self._guessed(heard) if self.level else ""
        await self._tell("again", "hint", "", by_hand=True, facts=tuple(ladder(self.facts, self.level)[0]), fallback=(" ".join(x for x in (plain, miss, self.rephrase()) if x),), now=self.scene_board, cues=[[]], stage="hint")

    def _after_the_echo(self, text: str) -> str:
        """"What would Tomasz play... honestly, I'd just grab the pawn." Some repeat her question before they answer it."""
        m, asked = re.match(r"\s*([^.?!\u2026\u2013\u2014]+)[.?!\u2026\u2013\u2014]+\s*(\S.*)", text, re.S), " ".join(self.room.store.recent(n=1)).lower()
        first = m.group(1).lower() if m else ""
        if set(_NAMED.findall(first)) - set(_NAMED.findall(asked)):  # "Queen a5, that's check...": there is something new in it
            return text
        said, known = re.findall(r"[a-z]+", first), re.findall(r"[a-z]+", asked)
        return m.group(2) if len(said) >= 3 and sum(w in known for w in said) >= 0.8 * len(said) else text

    def _own_move(self, heard: Heard) -> chess.Move | None:
        return words.definite(heard.mentions, self.v.board, foe=False) or words.arrival(heard.text, self.v.board, self.who.you)

    def _foe_move(self, heard: Heard) -> chess.Move | None:
        mine = {x.span for x in heard.mentions if x.whose == "me" or any(m in self.v.board.legal_moves for m in x.own_moves)}  # "I saw a free pawn and took it"
        if self.stage in ("ask", "probe"):  # "they took on g5, so I took back" tells what came before
            mine |= {x.span for x in heard.mentions if answers.WAS.search(heard.text[slice(*x.span)])}
            return words.definite([x for x in heard.mentions if x.span not in mine], self.after) or words.arrival(heard.text, self.after, self.who.you)
        return words.definite([x for x in heard.mentions if x.whose == "foe" or x.span not in mine], self.after) or words.arrival(heard.text, self.after, self.who.you)

    def _back(self, text: str) -> tuple[answers.Back, str] | None:
        """"I just take back." It is an answer, too, when her last question was what they could take back with."""
        return answers.takes_back(self.v, text, self.stage == "hint" and bool(answers.ASKS_BACK.search(self.asking)), self.stage == "hint" and self.level >= 2)

    def _not_from_here(self, text: str) -> str:
        """"Why not queen to g6?" It could go there from where it stands now, but the other move is taken back first."""
        said = [m for m in words.read_moves(text, self.v.board, self.who) if m.whose != "foe"]
        if len(said) != 1 or said[0].own_moves or not said[0].illegal:
            return ""
        again = self.after.copy(stack=False)
        again.turn = self.who.you
        if any(m.from_square == self.v.move.to_square for x in words.read_moves(text, again, self.who) for m in x.own_moves):
            piece, home = chess.piece_name(self.v.board.piece_type_at(self.v.move.from_square)), chess.square_name(self.v.move.from_square)
            return f"your {piece} starts from {home} again, and from there it cannot get to that square"
        return said[0].illegal

    async def _wish(self, heard: Heard) -> bool:
        """The student wants something other than to answer."""
        if heard.intent == "why_not" and not self._own_move(heard) and (why := self._not_from_here(heard.text)):
            text = self.room.pick(compose.lines("illegal", why=why))
            await self._tell("illegal", "hint", "", by_hand=True, now=self.scene_board, fallback=(text,), cues=[[CLEAR]], stage=self.stage)
            return True
        match heard.intent:
            case "takeback" | "play_on":
                await self.on_act(heard.intent, {})
            case "tell_me":
                await (self._show() if self.level >= 2 or self.stage == "retry" else self._hint(heard))
            case "simpler":
                await self._simpler(heard)
            case "hint" | "no_idea" | "was_it_ok" | "threat":
                if self.stage != "hint" or not await self._shy(heard):
                    await (self._nudge(heard) if self.stage == "retry" else self._hint(heard))
            case "why_not" if not self._own_move(heard) and not self._foe_move(heard) and not any(m.illegal for m in heard.mentions):
                await self._hint(heard)  # "why, what is wrong with it?"
            case "question" if self.stage == "hint" and (answers.guesses(heard.text, own=self.missed) or answers.pushes(heard.text) or answers.PERHAPS.search(heard.text)):
                return False  # "my knight on g4?" is a guess, and a guess is an answer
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
        if heard.intent in ("was_it_ok", "threat", "standing", *(() if heard.mood in ("frustrated", "tired") else ("tell_me",))) and not heard.reasons and not self.words and not self.begged:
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
        if by := answers.noticed(self.v, heard.text):
            return await (self._found(heard, alone=True) if by[0] == "all" else self._take_up(*by))
        theirs = self._foe_move(heard) if not self.missed and self.v.idea.id != "quiet" else None
        if theirs and "expected" in heard.reasons:  # "I was sure he would go there": what if he did?
            return await self._other(theirs, heard)
        if not self.probed and not self.diagnosis.clear and heard.mood not in ("frustrated", "tired") and heard.intent != "tell_me":
            self.probed = True
            known, secret = ladder(self.facts, 0)
            taken = self.v.board.piece_type_at(self.v.move.to_square)
            fill = {"foe": self.who.foe, "piece": chess.piece_name(self.v.board.piece_type_at(self.v.move.from_square)), "taken": chess.piece_name(taken) if taken else "piece"}
            questions = diagnosis.question(self.diagnosis, self.reasons)
            self.about = next((e for e, asks in diagnosis.ABOUT.items() if asks is questions), "")
            text = self.room.pick([q.format(**fill) for q in questions])
            first = self._by_the_way(heard)
            await self._tell("probe", "probe", "", by_hand=True, facts=known, secret=secret, first=first, fallback=(text,), cues=[[], []] if first else [[]], stage="probe")
            return
        if theirs:
            return await self._other(theirs, heard)
        admits = self.probed and "line" not in heard.reasons and diagnosis.ADMITS.get(self.about, set()) & set(heard.reasons)
        await self._hint(heard, first=self._by_the_way(heard) or (self._fresh_line(f"so_{self.about}") if admits else self._fresh_line("answered_it") if heard.reasons and _ASKED_WHAT.search(heard.text) else ""))

    async def _take_up(self, what: str, square: chess.Square) -> None:
        """"I forgot that she was guarding the knight." "I didn't even notice the bishop on c1." Half of the answer, and nobody had asked."""
        self.plain = True
        piece = chess.piece_name(self.after.piece_type_at(square))
        self.level = max(self.level, 2 if what in ("guard", "bare") and set(self.v.idea.targets) <= {square} else 1)  # the next hint may not go back behind what they know
        if what == "guard":
            line = self._fresh_line("noticed_guard", target=piece)
            self.halves.add(chess.square_name(square))
        elif what == "bare":  # right about the piece, and wrong about what used to protect it
            line = self._fresh_line("noticed_bare" if self.v.board.is_attacked_by(self.who.you, square) else "noticed_bare_before", target=piece)
            self.halves.add(chess.square_name(square))
        else:
            line = self._fresh_line("noticed_striker", piece=piece, square=chess.square_name(square))
            self.halves.add("striker")
        self.asking = line
        await self._tell("half", "hint", "", by_hand=True, facts=ladder(self.facts, 0)[0], fallback=(line,), cues=[[CLEAR, {"do": "ring", "squares": [chess.square_name(square)], "tone": "danger"}]], stage="hint")

    # -- hints ------------------------------------------------------------------------------------------------------------

    def held_back(self) -> tuple[tuple[Fact, ...], tuple[Fact, ...]]:
        return ladder(self.facts, 4 if self.stage in ("retry", "then", "why") else self.level)

    def rephrase(self) -> str:
        """The same question once more, in other words."""
        if self.stage == "hint" and not self.level:  # she has asked for another answer of the other side
            return self._fresh_line("other_answer")
        if self.stage == "hint":  # the hint they already have, asked another way; never the next one
            fact = next(f for f in self.facts if f.reveals == self.level)
            ways = aloud(fact) if self.level >= 2 else fact.data["ask"]
            return self.room.pick([q for q in ways if q != self.asking] or ways)
        if self.stage == "simple":
            small = chess.Board(self.simple.fen)
            return self._fresh_line("simple_again", who="you" if small.turn == self.who.you else self.who.foe)
        return self._fresh_line({"ask": "ask_simply", "probe": "ask_simply"}.get(self.stage, f"{self.stage}_again"))

    def _who_takes(self, heard: Heard) -> bool:
        """"Who takes the knight now?" "Um, maybe her bishop?" She has named what is taken, so the piece that does it is the whole answer."""
        blow = answers.scene(self.v)[1]
        hit = None if self.missed or blow is None else self.after.piece_type_at(blow.to_square)
        asked = hit and re.search(rf"\bthe {chess.piece_name(hit)}\b[^.?!]*\?", self.asking)
        return bool(asked) and any(answers.parts(self.v, s).striker for s in answers.guesses(answers.stands(heard.text)))

    def _truth(self) -> list[Fact]:
        """The answer in words, to compare the student's answer with."""
        return [f for f in self.facts if f.reveals == 4 and "move" in f.data][:1] + [f for f in self.facts if f.reveals in (2, 3)]

    async def whats_wrong(self) -> bool:
        """"But what is wrong with my move?" She has been asking for the better one, and that is no answer to it."""
        if not self.missed:
            return False  # the next hint says it
        does = replace(self.v, kind="allowed", idea=find_idea(self.after, self.v.reply), plain="") if self.v.reply.moves else None
        blow = next((f for f in mistake_facts(does, self.who) if f.id == "answer"), None) if does and does.idea.gain >= 1 else None
        text = self._fresh_line("wrong_with_it", blow=blow.text) if blow else self._fresh_line("nothing_wrong")
        await self._tell("whats_wrong", "hint", "", by_hand=True, facts=(blow,) if blow else (), now=self.after, fallback=(text,), stage=self.stage,
                         cues=[[CLEAR, place(self.after, "game"), *(draw((blow,)) if blow else [])]])
        return True

    def _fact(self, name: str) -> Fact | None:
        return next((f for f in self.facts if f.id == name), None)

    def _traced(self) -> str:
        """How the blow became possible. Once in a talk, and never before they know what the blow is."""
        how = None if self.traced else self._fact("cause")
        self.traced = self.traced or how is not None
        return self.room.pick(how.data["ways"]) if how else ""

    def _credit(self) -> str:
        """What was right about their idea, if the board bears it out. "Yes" only when it is what they have just said."""
        right = credit(self.v, self.reasons, self.who, self.words)
        return self.room.pick([t for t in self._lines(right[0], **right[1]) if not (t.startswith("Yes") and (self.probed or "?" in self.latest))]) if right else ""

    def _asks_who(self) -> bool:
        """Is her question which piece does it? The first hint about something loose always asks what can be taken."""
        return bool(_ASKS_WHO.search(self.asking)) and not (self.level < 2 and self.v.idea.id == "loose")

    def _size(self) -> str:
        """How much it costs, in words that do not say what falls."""
        count = self._fact("count")
        if not count or count.data["mate"]:
            return ""
        lost, got = (sum(VALUE[chess.PIECE_NAMES.index(k)] * n for k, n in count.data[side].items()) for side in ("lost", "got"))
        return next((words_ for least, words_ in compose.SIZES if abs(lost - got) >= least), "")

    def _what_now(self) -> str:
        """What the next move has to do, now that they know what was wrong with the first one."""
        if self.missed or self.fed_up or self.v.idea.id == "quiet":
            return self.room.pick([t for t in compose.lines("again") if "?" not in t]) if self.fed_up else self._fresh_line("again")
        how = self._fact("cause")
        kind, fill = (how.data["cause"], how.data["words"]) if how else ("", {})
        if self.v.idea.gain >= MATE_GAIN:
            return self._fresh_line("now_mate")
        if kind in ("into", "into_guard", "left", "opened"):
            return self._fresh_line(f"now_{kind}", **fill)
        if kind in ("before", "made") and fill["victim"] and self.v.idea.id == "loose" and (ways := self._ways_out()):
            return self._fresh_line("now_before", ways=ways)
        if self._cannot_be_stopped():
            return self._fresh_line("now_least")
        return self._fresh_line("now_two" if self.v.idea.id == "fork" and self.v.idea.ply == 0 else "now_any")

    def _cannot_be_stopped(self) -> bool:
        """"Find a move after which he cannot do that any more": only when there is one."""
        board, blow = self.v.board, self.v.reply.moves[0]
        if board.color_at(blow.to_square) != self.who.you or self.v.idea.ply:
            return False
        for m in board.legal_moves:
            after = board.copy(stack=False)
            after.push(m)
            if m.from_square == blow.to_square or blow not in after.legal_moves or exchange(after, blow.to_square, after.turn) <= 0:
                return False
        return True

    def _ways_out(self) -> str:
        """Move it, protect it, take the attacker, get in between: only what some move here really does."""
        board, you, blow = self.v.board, self.who.you, self.v.reply.moves[0]
        home, foe = blow.to_square, blow.from_square
        if board.color_at(home) != you or foe not in board.attackers(not you, home):
            return ""
        piece, striker, does = chess.piece_name(board.piece_type_at(home)), chess.piece_name(board.piece_type_at(foe)), set()
        for m in board.legal_moves:
            after = board.copy(stack=False)
            after.push(m)
            lost = exchange(after, m.to_square, not you) - VALUE[board.piece_type_at(m.to_square) or 0] if board.piece_type_at(m.to_square) else exchange(after, m.to_square, not you)
            if lost > 0:
                continue
            if m.to_square == foe:
                does.add("take")
            elif m.from_square == home:
                does.add("move")
            elif exchange(after, home, not you) <= 0:
                does.add("protect" if foe in after.attackers(not you, home) else "between")
        ways = {"move": f"move your {piece} to a safe square", "protect": "protect it" if "move" in does else f"protect your {piece}", "between": "put something in between", "take": f"take the {striker}"}
        return words.join([ways[k] for k in ways if k in does]).replace(" and ", " or ")

    def _plainly(self, answered: bool = False) -> str:
        """That the move fails is said straight away and only once, with what was right about the idea. Why, and what instead, is
        theirs to find. `answered`: what they said has had its answer already."""
        if self.plain:
            return ""
        self.plain = True
        quiet = self.v.idea.id == "quiet"
        pool = compose.UNUSED if quiet and self.missed else compose.UNEASY if quiet else compose.MISSED if self.missed else compose.FATAL if self.v.idea.gain >= MATE_GAIN else compose.COST
        if pool in (compose.COST, compose.MISSED) and (size := self._size()):
            pool = tuple(t.replace("{size}", size) for t in (compose.MISSED_SIZED if self.missed else compose.COST_SIZED))
        right = "" if answered else self._credit()  # they have been heard, and then comes the trouble
        text = self.room.pick(compose.verdict(pool, "remark" if answered else "credit" if right else "", self.who.foe))
        if right:
            return f"{right} {text}"
        if self.share and self.share >= 30 and self.room.rng.random() < 0.5:
            share = _share(self.share)
            text += " " + self.room.pick([x.format(share=share, Share=_cap(share)) for x in compose.SHARE])
        return text

    def _connects(self, closing: bool = False, named: bool = False, after: str = "") -> str:
        """"This is the same as on Tuesday." Said when they know what "this" is; before that it would be the answer. Once a game,
        and either right after the find or at the end of the talk. At the end it can also be the thinking that is the same: then
        she has their own words from that day. That a piece was lost before is no link: something else has to be the same, too.
        `named`: she has said a moment ago what the thinking was. `after`: what she says right before it."""
        room = self.room
        if self.past or self.game in room.recalled or memory.just_linked(room.store):
            return ""
        if not closing:
            self.at_the_end = room.rng.random() < 0.6
            if self.at_the_end:
                return ""
        said, first = room.store.recent(n=compose.FAR), words.say(self.v.board, self.v.move).split(",")[0] if closing else ""
        if first and first.lower() in after.lower():
            first = "that move"
        if closing and room.rng.random() < 0.3:  # not every talk needs its old game
            return ""
        if closing and self.diagnosis.clear and (alike := memory.alike(room.store, self.diagnosis.error, self.game)):
            self.past, text = alike, compose.echo(alike, room.rng, said, "" if named else first)
        elif self.v.kind == "allowed" and self.v.idea.id != "quiet":
            how = self._fact("cause")
            self.past = memory.same_way(room.store, self.v.idea.id, how.data["cause"] if how else "", self.game)
            if self.past and self.v.idea.id == "loose":
                text = compose.same_way(self.past, room.rng, said, first)
            elif self.past:
                text = compose.connect(self.past, room.rng, said, first)
        if not self.past:
            return ""
        room.recalled.add(self.game)
        memory.link(room.store, self.past)
        return text

    async def _hint(self, heard: Heard | None = None, part: bool = False, first: str = "") -> None:
        """The next step of the ladder. Every word of a hint is written by hand: it has to be clear at once, and it may not say
        a hair more than it should. What the student has just said is answered before it, by whoever found something in it."""
        if self.stage == "simple":
            return await self._point()
        if self.level >= 3:
            return await self._show()
        meant, shown, before = self._as_she_said(heard), self.view().board.fen(), self.asking
        self.level, self.hints = self.level + 1, self.hints + 1
        self.which = self.which if self.level < 2 else None  # from here on she names the piece herself
        if self.level == 2 and self.v.idea.id == "quiet" and not self.v.plain and not self.missed:  # no tactic: from here on it is about a better move of their own
            self.v = replace(self.v, kind="missed")
            self.facts = [*(f for f in self.facts if f.reveals < 2), *(f for f in mistake_facts(self.v, self.who, self.ms) if f.reveals >= 2)]
        known, secret = ladder(self.facts, self.level)
        fact = next(f for f in known if f.reveals == self.level)
        back = [place(self.scene_board, "game")] if self.scene_board.fen() != shown else []
        ghost = h.fact if heard and (h := heard.hearsay) and not h.true and (h.ghost or h.reach) else ""  # "no idea, maybe my knight?", and there is no knight
        if ghost and self.missed and (other := self._another(heard)):  # "The rook? Or the knight, maybe": and it is not the rook
            ghost = f"{self._fresh_line('not_this', piece=other)} {ghost}"
        asks, near = (aloud(fact), before) if self.level >= 2 else (fact.data["ask"], f"{before} {fact.text}")
        question = self.room.pick([q for q in asks if not _twice(q, near)] or asks)
        first = first or ghost or self._calls_it_safe(heard) or self._guessed(heard) or meant or (self._fresh_line("partly") if part else "") or self._asked_right(heard)
        if heard and heard.intent == "tell_me" and (self.level == 2 or _FED_UP.search(heard.text)):  # "just show me": she has heard it, and one more question is all she asks
            first = f"{first} {self._fresh_line('show_soon')}".strip()
        self.asking = question
        if self.level >= 2:
            text = question
        else:
            first, text = f"{first} {self._plainly(bool(first))}".strip(), self.room.first_hint(fact, question)
        rings = draw((fact,)) if self.level >= 2 else []
        await self._tell(f"hint{self.level}", "hint", "", by_hand=True, facts=(fact,), known=known, secret=secret, now=self.scene_board, fallback=(f"{first}\n{text}" if first else text,),
                         cues=[[CLEAR, *back], rings] if first else [[CLEAR, *back, *rings]], stage="hint")

    def _another(self, heard: Heard) -> str:
        """The first piece they guess at for a move of their own, when there is one and it is not the one she means."""
        right = self.v.board.piece_type_at(self.v.best[0].moves[0].from_square)
        kinds = [k for s in answers.guesses(heard.text) for k in _PIECES.findall(s.lower())]
        there = [k for k in kinds if self.v.board.pieces(chess.PIECE_NAMES.index(k), self.who.you)]
        return there[0] if there and chess.piece_name(right) not in kinds else ""

    def _calls_it_safe(self, heard: Heard | None) -> str:
        """"My rook is fine, isn't it?" It is not, and that comes before the next question. Only when she has named the piece."""
        if not heard or self.missed or self.level < 2 or not answers.calls_it_safe(self.v, heard.text):
            return ""
        return self._fresh_line("not_safe")

    def _guessed(self, heard: Heard | None) -> str:
        """"I don't see it. Maybe his knight?" It is no knight, and that much can be said before the next hint."""
        if not heard:
            return ""
        if self.stage in ("ask", "probe") and (heard.reasons or _TELLS.search(heard.text)):  # why they moved is no guess at what comes
            return ""
        said = set() if self.missed else answers.hands(self.v, heard)
        wrong = answers.wrong_hand(self.v, said, self.who) if said else ""
        miss = wrong or self._only_the_check(heard) or self._along(heard) or self._misses(heard, answers.Answer("none"))
        if not miss or miss in self.halves:
            return ""
        self.halves.add(miss)
        if wrong and self.level < 2:  # the square would be a hint of its own
            return self._fresh_line("not_with", piece=chess.piece_name(max(said)))
        return miss

    def _only_the_check(self, heard: Heard) -> str:
        """"My guess is that she just moves the king." The check has a better answer than that."""
        board, blow = answers.scene(self.v)
        if self.missed or blow is None or not board.is_check() or not _ONLY_THE_CHECK.search(heard.text) or board.piece_type_at(blow.from_square) == chess.KING:
            return ""
        moves_king = "king" in heard.text.lower() or "out of" in heard.text.lower()
        if not moves_king and not board.is_capture(blow):  # it may well be something that goes in between
            return ""
        return self._fresh_line("king_can_stay" if moves_king else "no_need_to_block")

    def _along(self, heard: Heard) -> str:
        """"You mean along the diagonal?" """
        board, blow = answers.scene(self.v)
        asked = _WAY.search(heard.text)
        if self.missed or blow is None or not asked or self.level < 2:
            return ""
        far = chess.square_distance(blow.from_square, blow.to_square) > 1 and board.piece_type_at(blow.from_square) in (chess.BISHOP, chess.ROOK, chess.QUEEN)
        line, straight = asked[1].lower(), chess.square_file(blow.from_square) == chess.square_file(blow.to_square)
        is_it = ("file", "column") if straight else ("row", "rank") if chess.square_rank(blow.from_square) == chess.square_rank(blow.to_square) else ("diagonal",)
        near = not far and board.piece_type_at(blow.from_square) in (chess.BISHOP, chess.ROOK, chess.QUEEN) and line in is_it  # a bishop right next to it, and on a diagonal all the same
        return self._fresh_line("that_line_near" if near else "not_a_line" if not far else "that_line" if line in is_it else "other_line", line=line)

    def _by_the_way(self, heard: Heard) -> str:
        """"I lost track of where the pieces were. Rosa's bishop, was it still on f8?" What a look at the board settles is answered
        before she goes on."""
        if bare := had_protector(heard.text, self.v.board, self.who):
            return bare
        if (h := heard.hearsay) and h.whole and not h.true and not self.missed:
            return h.fact
        for s in re.split(r"(?<=[.?!])\s+", heard.text.replace("\u2019", "'")):
            found = lookup.look_up(s, self.after, self.who) if s.endswith("?") and len(s.split()) <= 14 else None
            if found and not given_away(found.text, self.who, self.after, None, *self.held_back()):
                return found.text
        return ""

    def _asked_right(self, heard: Heard | None) -> str:
        """"Which piece am I overrating?" She does not answer that, but it is the right thing to ask, and she says so once."""
        if not heard or "asked" in self.halves or self.missed or not any(_SEARCHES.search(s) for s in re.split(r"(?<=[.?!])\s+", heard.text.strip())):
            return ""
        self.halves.add("asked")
        return self._fresh_line("right_question")

    async def _can_too(self, heard: Heard) -> bool:
        """"Maybe she takes something with her knight?" It is the bishop she has in mind, but the knight can take there as well."""
        if self.level >= 2 or "hand" in self.halves or not (too := answers.also_takes(self.v, heard.text)):
            return False
        self.halves.add("hand")
        self.asking = says = self._fresh_line("half_hand", piece=chess.piece_name(self.after.piece_type_at(too.from_square)))
        await self._tell("half", "hint", "", by_hand=True, facts=tuple(ladder(self.facts, self.level)[0]), fallback=(says,), now=self.scene_board, cues=[[CLEAR]], stage="hint")
        return True

    async def _shy(self, heard: Heard) -> bool:
        """"No idea, sorry. Maybe his rook?" It is the rook, and nobody should have to be bold to hear a yes."""
        if self.level >= 2 and (too := answers.also_takes(self.v, heard.text)) and too not in self.tried:
            await self._other(too, heard)
            return True
        if await self._can_too(heard):
            return True
        for s in answers.guesses(heard.text, own=self.missed):
            got = answers.parts(self.v, s)
            if (got.targets or got.striker) and (len(got.targets) > 1 or not self._not_by(s)):  # two of them, and both are hit: that is no guess at who does it
                if await self._half(answers.Answer("partly", got.targets, got.striker, vague=got.vague)):
                    return True
                if self.level < 3:
                    board, blow = answers.scene(self.v)
                    named = {p.kind for p in words.read_pieces(s, board, self.who.you)}
                    hit = {board.piece_type_at(t) for t in got.targets}
                    first = self._takes_not_loose(s) if got.striker and not got.targets and self._takes_not_loose(s) else "" if named - hit and not got.striker else self._fresh_line("so_it_is")
                    if self.v.idea.id == "fork" and blow and not self.missed and board.is_capture(blow) and got.targets == frozenset({blow.to_square}) and blow.to_square not in self.v.idea.targets:
                        first = self._fresh_line("not_of_the_two", piece=chess.piece_name(board.piece_type_at(blow.to_square)))
                    await self._hint(heard, first=first)
                    return True
        return False

    def _takes_not_loose(self, said: str) -> str:
        """"Maybe the bishop is the loose one?" It is the bishop, and it is the one that takes."""
        board, blow = answers.scene(self.v)
        if self.missed or self.v.idea.id != "loose" or not answers.LOOSE.search(said):
            return ""
        return self._fresh_line("takes_not_loose", piece=chess.piece_name(board.piece_type_at(blow.from_square)))

    def _not_by(self, guess: str) -> str:
        """"What kind of piece could do it?" "A knight, maybe?" A knight is what gets hit, and still the answer is no."""
        board, blow = answers.scene(self.v)
        named = [p.kind for p in words.read_pieces(guess, board, self.who.you)]
        if self.v.idea.id == "defender" and blow and any(board.piece_type_at(t) in named for t in self.v.idea.targets):
            return ""  # it is part of it, and she has said so
        if self.missed or not named or not self._asks_who() or answers.OWN.search(guess) or board.piece_type_at(blow.from_square) in named:
            return ""
        return self._neither() or self._fresh_line("not_with", piece=chess.piece_name(named[0]))

    def _neither(self) -> str:
        """"A knight, maybe? Or is it the bishop?" Two guesses at who does it, and one answer for both."""
        board, blow = answers.scene(self.v)
        kinds = list(dict.fromkeys(p.kind for s in answers.guesses(self.latest) if not answers.OWN.search(s) for p in words.read_pieces(s, board, self.who.you)))
        if self.missed or len(kinds) != 2 or board.piece_type_at(blow.from_square) in kinds or board.piece_type_at(blow.to_square) in kinds:
            return ""
        return self._fresh_line("not_those", piece=chess.piece_name(kinds[0]), other=chess.piece_name(kinds[1]))

    async def _answer(self, heard: Heard) -> None:
        """They say what the opponent can do, or what they walked past."""
        h, slip, known = heard.hearsay, "", self.level >= 2
        if (not h or h.true) and (why := answers.nothing_to_take(self.v, heard)):
            return await self._found(heard, slip=f"{_cap(why)}.")
        if h and h.whole and not h.true and not self.missed and self.level < 3 and not answers.has_it(self.v, heard, self.who, known):  # "my pieces are all defended, aren't they?"
            return await self._hint(heard, first=h.fact)
        if h and not h.true and h.ghost and self.level < 3 and (self.missed and answers.guesses(heard.text) or not self.missed and not h.meant and answers.at_a_loss(heard.text)):  # "the rook? Or the knight, maybe?"
            return await self._hint(heard)
        if h and h.reach and self.level < 3:  # "the pawn takes my knight", and no pawn gets there
            if self.missed:
                return await self._hint(heard, first=h.fact)
            h = None
        if h and not h.true:  # they see something that is not there: that comes first
            meant, slip = self._put_right(h)
            right = replace(heard, text=re.sub(re.escape(h.said.rstrip(".")), lambda _: meant or h.said.rstrip("."), heard.text, flags=re.I), hearsay=None)
            if answers.has_it(self.v, right, self.who, known) or self._right_square(h, heard.text):
                return await self._found(right, slip=slip)
            if h.not_theirs:
                return await self._whose(*h.not_theirs)
            a = answers.parts(self.v, h.meant) if h.meant and not self.missed else None
            if not a or not (a.targets or a.striker):
                return await talk.reply(self, replace(heard, intent="chat"))
            heard, slip = right, h.fact
        if h and h.true and h.mine and not self.missed and self.level < 3 and not answers.has_it(self.v, heard, self.who, known):  # it is so, and it is their own side of the board again
            return await self._hint(heard, first=self._fresh_line("so_it_is"))
        if self._who_takes(heard):
            return await self._found(heard, slip=slip)
        if self.level < 2 and "striker" not in self.halves and not self.missed and answers.not_there_yet(self.v, heard.text) and not answers.has_it(self.v, heard, self.who):  # "the pawn on d5, that one just sits there": it is still on d7
            blow = self.v.reply.moves[0]
            if await self._half(answers.Answer("partly", striker=True), self._fresh_line("still_on", piece=chess.piece_name(self.after.piece_type_at(blow.from_square)), square=chess.square_name(blow.from_square))):
                return
        if self.level >= 2 and (too := answers.also_takes(self.v, heard.text)) and too not in self.tried:
            return await self._other(too, heard)
        if await self._can_too(heard):
            return
        if "striker" in self.halves and not self.missed and len(self.v.idea.targets) == 1 and (reply := self.v.reply.moves[0]).to_square in (got := answers.parts(self.v, heard.text)).targets and self.after.is_capture(reply) and not got.vague:
            return await self._found(heard, slip=slip)  # she knows from them which piece it is, and now they have said what it is after
        back = self._back(heard.text)
        if back and not answers.complete(self.v, back[1], answers.parts(self.v, back[1]), known) and not answers.has_it(
                self.v, replace(heard, text=back[1], mentions=words.moves_in(back[1], (self.after, self.v.board), self.who)), self.who, known):
            return await self._takes_back(*back, heard)
        a = await answers.assess(self.room.llm, self.v, heard, self._truth(), shown=known, names=self.who)
        if a.verdict == "found":
            return await self._found(heard, barred=a.barred, slip=slip)
        if slip:
            return await self._half(a, slip) or await talk.reply(self, replace(heard, intent="chat", hearsay=h))
        if a.barred and not self.missed:
            return await self._barred(a.barred)
        if await (self._half(a) if a.verdict == "partly" else self._shy(heard)):
            return
        if a.wrong and a.wrong not in self.halves:  # the right square, and a piece that cannot get there
            self.halves.add(a.wrong)
            return await self._tell("not_by", "hint", "", by_hand=True, facts=tuple(ladder(self.facts, self.level)[0]), fallback=(f"{a.wrong} {self._fresh_line('who_else')}",), now=self.scene_board, cues=[[CLEAR]], stage="hint")
        miss = self._misses(heard, a)
        if miss and not self.missed and miss not in self.halves and heard.intent not in ("no_idea", "hint", "tell_me") and self.level >= 2:
            self.halves.add(miss)
            return await self._tell("not_by", "hint", "", by_hand=True, facts=tuple(ladder(self.facts, self.level)[0]), fallback=(f"{miss} {self._keep_looking(heard)}",), now=self.scene_board, cues=[[CLEAR]], stage="hint")
        if a.verdict == "partly" and self.level < 3 and not miss:
            named = " ".join(f.text for f in self.facts if 0 < f.reveals <= self.level)  # what she has said herself is no part that they have found
            return await self._hint(heard, part=a.striker or any(chess.square_name(s) not in named for s in a.targets) and "which" not in self.halves)
        if not miss and (theirs := self._foe_move(heard)) and not self.missed and theirs not in self.tried:
            return await self._other(theirs, heard)
        await self._hint(heard, first="" if miss in self.halves else miss)

    def _has_the_hand(self, heard: Heard) -> bool:
        """She has asked which piece does it, and one of their guesses is the right one."""
        board, blow = answers.scene(self.v)
        if self.missed or blow is None or "striker" in self.halves or not self._asks_who() or self._who_takes(heard):
            return False
        if re.search(rf"\bmy (?:own )?{chess.piece_name(board.piece_type_at(blow.from_square))}\b", heard.text, re.I):  # "The rook. It's my own rook."
            return False
        tries = [re.split(r",|\b(?:since|because|cause|but)\b", s)[0] for s in answers.guesses(heard.text)]
        return any(_PIECES.findall(s.lower()) == [chess.piece_name(board.piece_type_at(blow.from_square))] and answers.only_names(s) and not answers.OWN.search(s) for s in tries)

    def _as_she_said(self, heard: Heard | None) -> str:
        """"You're saying he has something that just takes it?" That is what she is saying."""
        if not heard or self.missed or self.level < 2 or not _YOU_MEAN.search(heard.text) or not answers.strikes(heard.text):
            return ""
        (board, blow), got = answers.scene(self.v), answers.parts(self.v, heard.text)
        return self._fresh_line("meant") if board.is_capture(blow) and not (got.stray or got.others or got.safe or got.gone) else ""

    def _misses(self, heard: Heard, a: answers.Answer) -> str:
        """They guess at a piece, and it is another one. That gets a word before anything else, with the reason if the board has a simple one."""
        board, blow = answers.scene(self.v)
        if blow is not None and answers.pushes(heard.text) and board.piece_type_at(blow.from_square) != chess.PAWN:
            return self._fresh_line("no_push" if self.missed else "not_with", piece="pawn")
        for s in answers.guesses(heard.text):
            if nowhere := words.nowhere(s, (self.v.board, self.after), self.who.you):
                return nowhere
            got = answers.parts(self.v, s)
            if got.targets or got.striker:
                return "" if len(got.targets) > 1 else self._not_by(s)
            if self.missed:
                if (gone := [k for k in _PIECES.findall(s.lower()) if not self.v.board.pieces(chess.PIECE_NAMES.index(k), self.who.you)]) and not _HIS.search(s):
                    return f"You have no {gone[0]} any more."
                return self._fresh_line("other_piece") if got.stray or got.others or got.safe else ""
            if self.level >= 2 and (got.others or got.gone) and not answers.OWN.search(s) and (why := answers.wrong_hand(self.v, {*got.others, *got.gone}, self.who)):
                return self._neither() or why  # "Who has it in sight?" "Maybe the bishop?" It is the other side's bishop they mean, also when only they have one
            if got.safe or got.stray:
                return self._loose_too(got.safe) or self._not_it(replace(a, stray=got.stray, safe=got.safe))
        return self._not_it(a) if a.verdict == "other" and "?" not in heard.text[:-1] and not heard.reasons and len(heard.text.split()) <= 24 else ""

    def _keep_looking(self, heard: Heard) -> str:
        """After a wrong guess: the same question in other words when they have looked at their own side, and otherwise, who else?"""
        if self.level >= 2 and any(answers.OWN.search(s) for s in answers.guesses(heard.text)):
            fact = next(f for f in self.facts if f.reveals == min(self.level, 3))
            self.asking = self.room.pick([q for q in aloud(fact) if q != self.asking] or aloud(fact))
            return self.asking
        return self._fresh_line("who_else")

    def _put_right(self, h) -> tuple[str, str]:
        """What they say, with the right name and the right square, and what was wrong with it. When the piece that strikes is
        named on a square where it does not stand, that is a slip, and no reason to look for another one."""
        board, blow = answers.scene(self.v)
        if self.missed or h.mine or blow is None or not h.ghost or h.ghost[1] is None or board.piece_type_at(blow.from_square) != h.ghost[0] or board.piece_type_at(h.ghost[1]) == h.ghost[0]:
            return h.meant.rstrip("."), h.fact
        right, wrong = chess.square_name(blow.from_square), chess.square_name(h.ghost[1])
        return h.said.replace(wrong, right).rstrip("."), f"It is the {chess.piece_name(h.ghost[0])} on {right}. There is none on {wrong}."

    def _right_square(self, h, text: str) -> bool:
        """"The king could take that pawn on f7." There is no pawn, but it is the king, and it is f7."""
        best = self.v.best[0].moves[0]
        return self.missed and h.ghost is not None and h.ghost[1] == best.to_square and chess.piece_name(self.v.board.piece_type_at(best.from_square)) in text.lower()

    def _miscalled(self, heard: Heard) -> str:
        """"Her knight takes my f3 pawn": the right move, and it is a knight that stands on f3. "The bishop on g4 comes to e3": a
        bishop does, and it is the other one."""
        board, blow = answers.scene(self.v)
        if blow is not None and not self.missed and (wrong := answers.other_one(self.v, heard.text)) is not None:
            return f"It is the one on {chess.square_name(blow.from_square)}, though. The one on {chess.square_name(wrong)} does not reach {chess.square_name(blow.to_square)}."
        if blow is None or not any(x.miscalled and blow in x.own_moves for x in heard.mentions) or (there := board.piece_type_at(blow.to_square)) is None:
            return ""
        called = next(x.miscalled for x in heard.mentions if x.miscalled and blow in x.own_moves)
        return f"{'Your' if board.color_at(blow.to_square) == self.who.you else self.who.foe + chr(39) + 's'} {chess.piece_name(there)} is on {chess.square_name(blow.to_square)}, not a {chess.piece_name(called)}."

    async def _whose(self, kind: chess.PieceType, square: chess.Square) -> None:
        """"My pawn on d4 takes it back", and the pawn on d4 is black. Nothing else is worth saying before they have seen that."""
        yours = self.after.color_at(square) == self.who.you
        await self._tell("whose", "hint", "", by_hand=True, now=self.scene_board, cues=[[CLEAR, {"do": "ring", "squares": [chess.square_name(square)], "tone": "idea"}]], stage="hint",
                         fallback=self._lines("is_yours" if yours else "not_yours", piece=chess.piece_name(kind), square=chess.square_name(square)))

    async def _takes_back(self, back: answers.Back, rest: str, heard: Heard | None = None) -> None:
        """"I just take back with the pawn." Is there such a pawn? And if there is, who is ahead when the taking is over?"""
        square, piece = chess.square_name(back.square), chess.piece_name(back.kind or (back.can or (chess.PAWN,))[0])
        if self.level < 2 and square not in self.halves and back.square not in answers.parts(self.v, rest).targets:
            return await self._tell("back", "hint", "", by_hand=True, fallback=self._lines("back_where"), cues=[[CLEAR]], stage="hint")
        if back.nothing:
            kind = "back_could" if back.can else "back_nothing"
        elif back.can and back.kind in (None, *back.can):
            fact = None if back.then else (await self._if_i_take_back(back))[0]
            kind = "back_then" if back.then else "back_next" if fact and fact.data["next"] else "back_yes"
        elif back.held:
            kind, piece = "back_held", chess.piece_name(back.held)
        else:
            kind = ("back_other_then" if back.then else "back_other") if back.can else "back_no" if back.kind else "back_none"
        if kind.endswith("_then"):
            if "then" in self.halves:  # she has asked that already, and they say it themselves: something takes there again
                return await self._hint(heard, first=self._fresh_line("taken_again", piece=chess.piece_name(back.then[1])))
            self.halves.add("then")
        self.asking = text = self._fresh_line(kind, piece=piece, square=square, other=chess.piece_name(back.can[0]) if back.can else "")
        self.level = max(self.level, 2)
        self.halves.add(square)
        await self._tell("back", "hint", "", by_hand=True, facts=(Fact("back", "hint", text, 2, self.after.fen()),), fallback=(text,), now=self.scene_board,
                         cues=[[CLEAR, {"do": "ring", "squares": [square], "tone": "danger"}]], stage="hint")

    async def _if_i_take_back(self, back: answers.Back) -> tuple[Fact | None, list[dict]]:
        """"And then I take back." With what, and what comes then? In words, and played out on the board."""
        taken, blow, before = answers.capture_on(self.v, back.square) or (self.after, self.v.reply.moves[0], [])
        taken, cues, board = taken.copy(stack=False), [], self.after.copy(stack=False)
        for m in before:  # it falls a move later than the first thing that is taken
            cues += [play(board, m), {"do": "wait", "ms": 700}]
            board.push(m)
        cues.append(play(taken, blow))
        taken.push(blow)
        square, piece = chess.square_name(back.square), chess.piece_name(back.kind) if back.kind else ""
        if not back.can:
            return Fact("back", "line", f"Nothing of yours can take back on {square}.", 4, taken.fen(), (back.square,), tone="danger", data={"next": "", "proof": [["no_retake", square]]}), cues
        kind = back.kind if back.kind in back.can else back.can[0]
        move = next(m for m in taken.legal_moves if m.to_square == back.square and taken.piece_type_at(m.from_square) == kind)
        then = taken.copy(stack=False)
        then.push(move)
        if then.is_game_over():
            return None, cues
        line = await follow(self.room.analyst, then, (await self.room.analyst.lines(then, 1))[0])
        fact = taken_back(self.v, move, line, self.who, self.room.pick)
        cues += [{"do": "wait", "ms": 700}, play(taken, move)]
        if fact and fact.data["next"]:
            cues += [{"do": "wait", "ms": 700}, play(then, line.moves[0])]
        if fact and back.kind and kind != back.kind:
            fact = replace(fact, text=f"No {piece} of yours reaches {square}. {fact.text}")
        return fact, cues

    async def _played_back(self, back: answers.Back) -> bool:
        """The position is theirs again, and they come back to the recapture they had counted on."""
        fact, cues = await self._if_i_take_back(back)
        if not fact:
            return False
        await self._tell("back", "tell", "", by_hand=True, facts=(fact,), now=self.after, fallback=(f"{fact.text}\n{self._fresh_line('instead')}",),
                         cues=[[CLEAR, *cues, {"do": "wait", "ms": 900}], [place(self.v.board, "game")]], stage="retry")
        return True

    def _not_it(self, a: answers.Answer) -> str:
        """They name a piece that has nothing to do with it. If it is one of theirs, say why it is safe."""
        if a.safe and not self.missed and (why := safe_because(self.after, a.safe[0], self.who)):
            return why.text
        return self._fresh_line("not_a_pawn" if a.stray == "pawn" else "not_it", piece=a.stray) if a.stray else ""

    def _loose_too(self, squares: tuple[chess.Square, ...]) -> str:
        """"Maybe the pawn on the side? He is alone there." He is, and still she means something else."""
        foe = not self.who.you
        for s in squares:
            if 0 < exchange(self.after, s, foe) < self.v.idea.gain and any(m.to_square == s for m in self.after.legal_moves):
                return self._fresh_line("loose_too", piece=chess.piece_name(self.after.piece_type_at(s)))
        return ""

    async def _barred(self, why: Fact) -> None:
        """The piece they name is pinned, or its king is in check. That is worth knowing, and it is no reason for the next hint."""
        piece = chess.piece_name(self.after.piece_type_at(chess.parse_square(why.data["from"])))
        text = f"{self._fresh_line('barred', piece=piece, because=why.data['because'])} {self._fresh_line('who_else')}"
        await self._tell("barred", "hint", "", by_hand=True, facts=(why,), fallback=(text,), cues=[[CLEAR, *draw((why,))], []], stage="hint")

    async def _half(self, a: answers.Answer, slip: str = "") -> bool:
        """They have a part of the answer. Say that it is right, and ask for the other part."""
        board, blow = answers.scene(self.v)
        holds = self.v.idea.targets[0] if self.v.idea.id == "defender" else None  # there it is one that falls and one that holds it, and no pair
        takes, pair = board.is_capture(blow), len(self.v.idea.targets) >= 2 and holds is None
        new = {chess.square_name(s) for s in a.targets} - self.halves
        guard = holds is not None and chess.square_name(holds) in new
        first = takes and pair and new == {chess.square_name(blow.to_square)} and blow.to_square not in self.v.idea.targets  # it is taken first, and the two that get hit are others
        if first and a.vague:  # "I thought that was what the pawn was for": some pawn, and no answer
            return False
        if new and a.vague and self.level < 2 and not pair and (guard or holds is None) and not a.striker and not slip:
            if "which" in self.halves:  # asked once is enough
                return False
            self.halves.add("which")
            self.which = board.piece_type_at(chess.parse_square(min(new)))
            piece = chess.piece_name(self.which)
            await self._tell("half", "hint", "", by_hand=True, facts=tuple(ladder(self.facts, self.level)[0]), fallback=self._lines("which_of_them", piece=piece), now=self.scene_board, cues=[[CLEAR]], stage="hint")
            return True
        if new and holds is not None and not self.missed and (guard or self.level < 2):
            square, open_ = holds if guard else chess.parse_square(min(new)), a.vague and self.level < 2  # "my knight", and there are two: which one is not said yet
            piece = chess.piece_name(board.piece_type_at(square)) + ("" if open_ else f" on {chess.square_name(square)}")
            yes, more = self._fresh_line("half_guard" if guard else "half_falls", piece=piece), self._fresh_line("how_away" if guard else "what_holds")
            self.halves |= new
            self.level = max(self.level, 1 if open_ else 2)
            cues = [[CLEAR] if open_ else [CLEAR, {"do": "ring", "squares": [chess.square_name(square)], "tone": "danger"}], []]
        elif first:
            self.halves |= new
            yes = self._fresh_line("half_first", piece=f"{chess.piece_name(board.piece_type_at(blow.to_square))} on {chess.square_name(blow.to_square)}")
            more, cues = self._fresh_line("and_after"), [[CLEAR, {"do": "ring", "squares": [chess.square_name(blow.to_square)], "tone": "danger"}], []]
        elif new and (holds is None or self.missed) and (self.level < 2 or pair):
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
            if sure := {k for s in re.split(r"(?<=[.?!\u2026])\s+", self.latest) if _SURE.search(s) for k in answers.parts(self.v, s).others}:  # "the pawn for sure, and maybe that bishop?"
                yes = f"{answers.wrong_hand(self.v, sure, self.who, self.level >= 2)} {yes}".strip()
            if mixed := self._takes_not_loose(self.latest):
                yes, more = mixed, ""
            elif not self.missed and self._aims_elsewhere():
                more = self._fresh_line("after_another")
            cues = [[CLEAR, {"do": "ring", "squares": [chess.square_name(blow.from_square)], "tone": "danger"}], []]
        else:
            return False
        self.asking = more
        await self._tell("half", "hint", "", by_hand=True, facts=tuple(ladder(self.facts, self.level)[0]), fallback=(f"{slip or yes} {more}",), now=self.scene_board, cues=cues, stage="hint")
        return True

    def _aims_elsewhere(self) -> bool:
        """"Maybe you mean the bishop? He has that pawn pushing at it." It is the pawn, and it is after another one."""
        board, hit = answers.scene(self.v)[0], set(self.v.idea.targets)
        for s in re.split(r"(?<=[.?!\u2026])\s+", self.latest):
            guess = bool(_ASKS_YOURS.search(self.asking) and answers.guesses(s))
            for p in words.read_pieces(s, board, self.who.you):
                own = {x for x in p.squares if board.color_at(x) == self.who.you}
                if own and not own & hit and (p.whose == "me" and answers.strikes(s) or guess and p.whose != "foe"):
                    return True
        return False

    async def on_move(self, move: chess.Move, ms: int) -> None:
        self.latest = ""
        if self.stage == "simple":
            return await self._simple_move(move)
        if self.stage == "then":
            return await self._then_move(move)
        if self.stage == "retry" or self.missed:
            return await self._again(move)
        if answers.by_board(self.v, move):
            return await self._found(None)
        await self._other(move, None)

    async def _other(self, move: chess.Move, heard: Heard | None) -> None:
        """They show another move of the opponent. Is it just as strong, does it hurt a little, or not at all?"""
        self.tried.add(move)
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
        fresh, self.plain = not self.plain and heard is not None, True  # nobody has told them yet that their move fails
        kind = "harmless_because" if why else "weaker" if not harmless else "harmless_first" if fresh else "harmless"
        says = compose.lines(kind, that=told, why=why.text if why else "", foe=self.who.foe, he=self.who.he, him=self.who.him, his=self.who.his)
        shown = [CLEAR, play(self.after, move), {"do": "wait", "ms": 900}, place(self.after, "game")]
        await self._tell("not_that", "hint", "", by_hand=True, fallback=says,
                         facts=(Fact("other", "line", f"{told} is possible.", 1, self.after.fen(), data={"move": move.uci(), "win": mine, "harmless": harmless}),),
                         cues=[shown], stage="hint")

    # -- found, or shown --------------------------------------------------------------------------------------------------

    async def _found(self, heard: Heard | None, alone: bool = False, barred: Fact | None = None, slip: str = "") -> None:
        """They have seen it. She says so, and what comes of it. Then the position goes back, or, if it is still unclear how the
        move came about, she asks the best question there is. `slip`: what was not quite right in their words."""
        self.seen = True
        slip = slip or (self._miscalled(heard) if heard else "")
        if self.missed:
            best = self.v.best[0].moves[0]
            yes = self._lines("found_yours_half", piece=chess.piece_name(self.v.board.piece_type_at(best.from_square)), square=chess.square_name(best.to_square)) if slip else self._lines("found_yours")
            return await self._tell("found", "found", "", by_hand=True, facts=tuple(self._truth()), now=self.v.board, fallback=tuple(f"{slip} {t}".strip() for t in yes), cues=[[CLEAR]], stage="retry")
        owned = owned_up(f"{self.words} {heard.text if heard else ''}")  # "I didn't even see that one": nobody has to ask any more
        owned = owned or not alone and self.level >= 2
        if owned and not self.diagnosis.clear:
            diagnosis.split(self.diagnosis, False)
            self._save()
        if heard and not slip and (wrong := answers.misplaced(self.v, heard.text)) is not None:
            slip = self._fresh_line("stands_elsewhere", square=chess.square_name(self.v.reply.moves[0].from_square), wrong=chess.square_name(wrong))
        blow = next(f for f in self.facts if f.reveals == 4 and "move" in f.data)
        shown, back = [play(self.after, self.v.reply.moves[0]), *draw((blow,))], None
        if heard and (claim := answers.takes_back(self.v, heard.text)) and not (claim[0].nothing and not claim[0].can):  # "and then my queen takes back"
            back, plays = await self._if_i_take_back(claim[0])
            shown = plays if back else shown
        fails = (None, []) if back else await self._why_not_back()
        fine = bool(heard) and any(s.endswith("?") and _EVEN.search(s) for s in re.split(r"(?<=[.?!])\s+", heard.text.replace("\u2019", "'")))  # "but then it's even, isn't it?"
        if fine and not back and not fails[0] and (count := self._fact("count")):
            slip = f"{slip} {count.text}".strip()
        unclear = not self.diagnosis.clear and not alone and self.words and not owned
        connected = "" if unclear else self._connects()
        by_the_way = self._fresh_line("barred_too", piece=chess.piece_name(self.after.piece_type_at(chess.parse_square(barred.data["from"]))), because=barred.data["because"]) if barred else ""
        if heard and any(s.endswith("?") and _I_WIN.search(s) for s in re.split(r"(?<=[.?!])\s+", heard.text.replace("\u2019", "'"))):  # "that means I just win a piece?"
            slip = f"{slip} {self._fresh_line('no_gain')}{'' if back or fails[0] or not (count := self._fact('count')) else ' ' + count.text}".strip()
        yes, plays = self._yes(heard, alone, blow, " ".join(x for x in (slip, back.text if back else "") if x), fails)
        summed = any(f and not f.data["next"] and f.id == "back" and "can take back. " in f.text for f in (back, fails[0]))  # she has just added it up
        if self._size() and not summed and (count := self._fact("count")) and count.text not in yes:  # what it comes to, in pieces
            by_the_way = f"{count.text} {by_the_way}".strip()
        await self._tell("found", "found", "", by_hand=True, facts=(blow,), known=tuple(self.facts), recall=self.past if connected else None, heard=heard.text if heard else "",
                         last=" ".join(x for x in (by_the_way, connected, self._fresh_line("split") if unclear else self._what_now()) if x), fallback=(yes,),
                         cues=[[CLEAR, *shown, *plays], [] if unclear else [CLEAR, place(self.v.board, "game")]], stage="split" if unclear else "retry")

    def _nod(self, heard: Heard | None) -> str:
        """Yes, and what they have found by its name: "The rook, yes." Named only when they have named it, or shown it."""
        board, reply = answers.scene(self.v)
        kind, piece = "found_asked" if heard and "?" in heard.text else "found", chess.piece_name(board.piece_type_at(reply.from_square))
        if heard and re.search(rf"\bmy (?:own )?{piece}\b", heard.text, re.I) and (re.search(rf"\bmy (?:own )?{piece} (?:go(?:es|ing)|gets|getting|jump(?:s|ing)|land(?:s|ing)|mov(?:es|ing)) (?:there|to)\b", heard.text, re.I)
                or not re.search(rf"\b(?:his|her|their|the|{re.escape(self.who.foe)}'s) {piece}\b", heard.text.replace("\u2019", "'"), re.I)) and board.piece_type_at(reply.to_square) != board.piece_type_at(reply.from_square):
            return self._fresh_line("found_theirs", piece=piece)
        if heard and not answers.names_it(self.v, heard):  # the move itself is read out next, so nothing here says "that is what she plays"
            return self._fresh_line(kind)
        after, taken = board.copy(), board.piece_type_at(reply.to_square)
        after.push(reply)
        named = "found_mate" if after.is_checkmate() else "found_check" if after.is_check() and not taken else "found_takes" if taken else "found_goes"
        fill = {"piece": chess.piece_name(board.piece_type_at(reply.from_square)), "square": chess.square_name(reply.to_square), "victim": chess.piece_name(taken) if taken else ""}
        falls = self._lines("found_victim", **fill) if named == "found_takes" and heard and fill["victim"] in heard.text.lower() and fill["victim"] != fill["piece"] and not _ASKS_WHO.search(self.asking) else ()
        return self.room.pick([*self._lines(kind), *(self._lines("found_foe") if kind == "found" else ()), *self._lines(named, **fill, Piece=_cap(fill["piece"])), *falls])

    def _yes(self, heard: Heard | None, alone: bool, blow: Fact, slip: str = "", fails: tuple[Fact | None, list[dict]] = (None, [])) -> tuple[str, list[dict]]:
        """The nod. What they have named or shown themselves is not read out to them again; what comes of it is said, or how it
        came about, unless they have said that, too. And what there is to play out for it. `fails`: why they cannot simply take back."""
        board, reply = answers.scene(self.v)
        if slip:  # the move is right, and something they say with it is not
            more, plays = (fails[0].text, fails[1][1:]) if fails[0] else self._what_follows(heard) if self.v.idea.ply == 2 else ("", [])
            return f"{self._fresh_line('found_half' if board.is_capture(reply) else 'found_half_move', piece=chess.piece_name(board.piece_type_at(reply.from_square)))} {slip} {more}".strip(), plays
        guessed = bool(heard) and self.stage == "hint" and "?" in heard.text and bool(answers.guesses(heard.text)) and not answers.by_move(self.v, heard)
        does = {"piece": chess.piece_name(board.piece_type_at(reply.from_square)), "square": chess.square_name(reply.from_square)}
        lost = bool(heard) and self.stage == "hint" and "striker" in self.halves and does["square"] not in heard.text.lower() and not answers.names_it(self.v, heard)  # she has said which piece, and they do not know where it stands
        square = chess.square_name(reply.to_square)
        there = bool(heard) and not lost and not guessed and answers.not_there_yet(self.v, heard.text)
        yes = self._fresh_line("first_thought") if heard and self.stage == "hint" and answers.let_go(self.v, heard.text) else self._fresh_line("it_stands", **does) if lost else self._fresh_line("found_guess", **does) if guessed else self._fresh_line("found_alone") if alone else self._nod(heard)
        first, _, rest = blow.text.partition(". ")
        if heard:
            low, falls = heard.text.lower().replace("\u2019", "'"), set(_PIECES.findall(rest.lower()))
            told = falls and all(p in low for p in falls) and (self.v.idea.id != "pin" or "pin" in low)
            if self.v.idea.id == "fork" and self.v.idea.ply == 0:
                more = self._hits_too(low)
                rest = rest if more is None else more
            elif told or blow.data["proof"][-1][0] == "no_retake" and _FOR_FREE.search(low):
                rest = ""
            if there:
                yes = f"{yes} {self._fresh_line('not_there_yet', square=square)}"
            elif not answers.names_it(self.v, heard):  # they are right, and it is not clear that they see all of it
                rest = f"{first.rstrip('.')}. {rest}".strip()
        elif alone:
            rest = blow.text
        rest = self._news(rest)
        if fails[0]:
            free = self._fresh_line("not_for_free") if heard and _FOR_FREE.search(heard.text.replace("\u2019", "'")) else ""  # "then my knight just hangs there": it does not
            return " ".join(x for x in (yes, rest, free, fails[0].text) if x), fails[1][1:]  # the blow itself is on the board already
        bare = next((rest.removesuffix(t).strip() for t in _NO_RETAKE if rest.endswith(t)), rest)
        simple = not self.v.idea.ply and (not rest or bare != rest)  # something is taken, and that is all; how it came about says more than that it is gone
        if self.room.rng.random() < (0.75 if simple else 0.3 if not self.v.idea.ply and len(rest.split()) < 16 else 0) and (traced := self._traced()):
            return " ".join(x for x in (yes, bare, self._by_name(traced, f"{yes} {bare}")) if x), []
        rest, plays = (rest, []) if rest else self._what_follows(heard)
        return f"{yes} {self._by_name(rest, yes)}".strip(), plays

    def _by_name(self, text: str, before: str) -> str:
        """"Yes, the knight on c3. It also attacks your rook": the queen does. "It" is the piece that strikes, and that has to be plain from what stands before it."""
        board, blow = answers.scene(self.v)
        does, hit = (chess.piece_name(k) if (k := board.piece_type_at(s)) else "" for s in (blow.from_square, blow.to_square))
        if not re.match(r"It (?:also|was|could)\b", text) or does != hit and re.search(rf"\b{does}\b", before, re.I):
            return text
        return f"{self.who.foe + chr(39) + 's' if does == hit else 'The'} {does}{text[2:]}"

    async def _why_not_back(self) -> tuple[Fact | None, list[dict]]:
        """Something takes, and the first thought is to take back. When the best play leaves that out, there is a reason, and
        they should hear it. None when nothing can take back, or when taking back is just what happens."""
        moves = self.v.reply.moves
        if self.missed or self.v.idea.ply or not self.after.is_capture(moves[0]) or len(moves) > 1 and moves[1].to_square == moves[0].to_square:
            return None, []
        taken = self.after.copy(stack=False)
        taken.push(moves[0])
        can = tuple(sorted({taken.piece_type_at(m.from_square) for m in taken.legal_moves if m.to_square == moves[0].to_square}))
        return await self._if_i_take_back(answers.Back(moves[0].to_square, None, can)) if can else (None, [])

    def _hits_too(self, low: str) -> str | None:
        """What a fork hits besides the pieces they have named themselves: "" when that was all, None when they have named none."""
        board, reply = answers.scene(self.v)
        after = board.copy()
        after.push(reply)
        hit, left = [t for t in self.v.idea.targets if after.piece_type_at(t) not in (None, chess.KING)], []
        low = " ".join(s for s in re.split(r"(?<=[.?!,;])\s+", low) if not _ELSEWHERE.search(s))
        for t in hit:
            kind, square = chess.piece_name(after.piece_type_at(t)), chess.square_name(t)
            where = re.findall(rf"\b{kind} (?:on|at) ([a-h][1-8])\b", low)
            if kind in low and (not where or square in where):
                continue
            left.append(t)
            if where and chess.parse_square(where[0]) not in after.attacks(reply.to_square):  # "my knight on g5", and it is the other one
                return f"It is {words.piece_at(after, t, self.who)} that it attacks as well, not the one on {where[0]}."
        if left and len(left) == len(hit):
            return None
        return f"It also attacks {words.join([words.piece_at(after, t, self.who) for t in left])}." if left else ""

    def _news(self, text: str) -> str:
        """That the king is shut in has been one of the hints already."""
        return _SHUT.sub("", text) if any(re.search(r"\bown pieces\b", t) for t in self.room.store.recent(n=8)) else text

    def _what_follows(self, heard: Heard | None) -> tuple[str, list[dict]]:
        """The move they have found is only the beginning, or nothing in it says what it costs."""
        steps = {f.id: f for f in self.facts if f.reveals == 4}
        if self.v.idea.ply == 2 and "line2" in steps:
            (one, mine), (two, theirs) = ((chess.Board(steps[k].data["before"]), chess.Move.from_uci(steps[k].data["move"])) for k in ("line1", "line2"))
            return f"Say you answer with {words.say(one, mine).replace('castles', 'castling')}. Then {self._news(steps['line2'].text)}", [{"do": "wait", "ms": 700}, play(one, mine), {"do": "wait", "ms": 700}, play(two, theirs), *draw((steps["line2"],))]
        return ("", []) if heard and _COSTS.search(heard.text) or "count" not in steps else (steps["count"].text, [])

    async def _was_it_seen(self, heard: Heard) -> None:
        if heard.intent in ("takeback", "play_on", "quiet", "goal", "resign"):
            await self._wish(heard)
            return
        seen = had_seen(heard)
        diagnosis.split(self.diagnosis, seen)
        self._save()
        nod = "" if seen is None else self._fresh_line("had_seen" if seen else "had_not_seen")  # they have been honest with her; that wants an answer
        await self._hand_back("again", " ".join(x for x in (nod, self._connects()) if x))

    async def _show(self, first: str = "") -> None:
        """Play it out, move by move, and then let them try again. In the second try, show the better move."""
        if self.stage == "retry" or self.missed:
            return await self._show_better()
        self.told = True
        steps = [replace(f, text=self._news(f.text)) for f in self.facts if f.reveals == 4 and f.kind in ("answer", "line", "count")]
        fails, plays = await self._why_not_back()
        if fails:  # why they cannot simply take back says more than the sum
            steps = [*(f for f in steps if f.kind == "answer"), fails]
        elif (how := self._fact("cause")) and steps[0].data["proof"][-1][0] in ("no_retake", "mate"):  # what is lost is plain to see
            self.traced = True
            steps = [*(f for f in steps if f.kind != "count"), replace(how, text=self.room.pick(how.data["ways"]))]
        cues, after, board = [], [], self.after
        for f in steps:
            beat = [CLEAR]
            if f is fails:
                beat += plays[1:]
            elif (uci := f.data.get("move")) and (m := chess.Move.from_uci(uci)) in board.legal_moves:
                beat.append(play(board, m))
                board = board.copy()
                board.push(m)
            cues.append([*beat, *draw([f])])
            after.append(board)
        await self._tell("show", "tell", "", by_hand=True, first=first, steps=tuple(steps), facts=tuple(steps), after=tuple(after), cues=[[], *cues] if first else cues)
        await self._hand_back("again", self._connects())

    async def _hand_back(self, how: str, connected: str = "") -> None:
        """The pieces go back to before their move, and it is their turn."""
        line = self._what_now() if how == "again" else self._fresh_line(how)
        await self._tell(how, "found", "", by_hand=True, now=self.v.board, fallback=(f"{connected} {line}".strip(),), recall=self.past if connected else None,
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

    async def _again(self, move: chess.Move, heard: Heard | None = None) -> None:
        if move == self.v.move and not self.missed:
            return await self._insists()
        second = await judge(self.room.analyst, self.v.board, move)
        if second.label in ("best", "good") or (second.label == "inaccuracy" and second.drop < 0.5 * self.v.drop):
            self.new, self.solved, self.open = move, True, self._still_falls(second)
            return await self._right((h.fact if (h := heard.hearsay) and not h.true and h.fact else self._king_cannot(heard)) if heard else "")
        self.tries, self.second = self.tries + 1, second
        if (self.v.board.fen(), move.uci()) in self.room.played_out:
            self.second = None
            return await self._tell("nudge", "hint", "", by_hand=True, now=self.v.board, fallback=(f"{self._fresh_line('seen_it_fail')} {self.room.pick([t for t in self._lines('look_again') if not _NOT_THAT.search(t)])}",),
                                    cues=[[CLEAR, play(self.v.board, move), {"do": "wait", "ms": 500}, place(self.v.board, "game")]], stage="retry")
        await self._nudge(None)

    def _still_falls(self, good: Verdict) -> str:
        """A good move, and something big of theirs can be taken all the same, because they take back. Nobody should find that out alone."""
        after = good.board.copy(stack=False)
        after.push(good.move)
        if len(good.reply.moves) < 2 or after.is_check():
            return ""
        blow, back = good.reply.moves[:2]
        victim, striker = after.piece_type_at(blow.to_square), after.piece_type_at(blow.from_square)
        then = after.copy(stack=False)
        then.push(blow)
        prey = then.piece_type_at(back.to_square)
        if VALUE.get(victim, 0) < 3 or not prey or back.to_square == blow.to_square:  # an even trade on one square is no news
            return ""
        where = lambda s: chess.square_name(s)  # noqa: E731
        return (f"{self.who.foe}'s {chess.piece_name(striker)} can take your {chess.piece_name(victim)} on {where(blow.to_square)} now, and then your {chess.piece_name(then.piece_type_at(back.from_square))} "
                f"takes {self.who.his} {chess.piece_name(prey)} on {where(back.to_square)}.")

    def _king_cannot(self, heard: Heard) -> str:
        """"Queen to h5, check. But then his king just goes to g8, right?" The move is right, and the king does not get that far."""
        why = next((m.illegal for m in heard.mentions if m.whose == "foe" and m.illegal.startswith("the king cannot reach")), "")
        return f"{_cap(why)}, though." if why else ""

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
            no = self.room.pick(compose.filled(compose.AS_WELL if second.kind == "allowed" else compose.NOT_YET, foe=self.who.foe))
            return await self._tell("nudge", "hint", "", by_hand=True, facts=(fact,), known=known, now=after, played=second.move, fallback=(f"{no}\n{self.room.pick(aloud(fact)) if fact.reveals >= 2 else fact.text + ' ' + self.room.pick([q for q in fact.data['ask'] if not _twice(q, fact.text)] or fact.data['ask'])}",),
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

    async def _right(self, slip: str = "") -> None:
        """They have a move that works. What comes now depends on the position and on what has been said before: the opponent plays
        the old idea all the same, or they say how they found it, or she says how the first move came about, or they just play on. `slip`: what was not so in
        their words, though the move is right."""
        solved = await self._why_it_works(self.new)
        weary = self.room.mood in ("frustrated", "tired")
        if self.then and not weary:
            return await self._and_then(solved)
        after = self.v.board.copy()
        after.push(self.new)
        lead, shown = self._lead(solved)
        if not self.told and self.tries == 0 and not self.hints and self.v.idea.gain >= 3 and self.room.rng.random() < 0.4:
            lead += f" {self._fresh_line('alone')}"
        lead = f"{lead} {self.open if solved else ''} {slip}".replace("  ", " ").strip()
        if not self.told and not self.level and not self.words and self.v.kind == "allowed" and self.v.idea.id != "quiet" and (blow := self._fact("answer")):  # the old move went back without a word about it
            lead += f" {self._fresh_line('unsaid', move=words.say(self.v.board, self.v.move).split(',')[0], answer=blow.text)}"
        asked = self.room.store.value("select count(*) from said where act='why' and game is ? and game is not null", self.game)
        if not weary and not asked and (not self.diagnosis.clear or self._named() or self.room.rng.random() < 0.7):
            return await self._tell("why", "close", "", by_hand=True, facts=shown, now=after, fallback=(f"{lead}\n{self._fresh_line('why')}",), cues=[[CLEAR, play(self.v.board, self.new), *draw(shown)], []], stage="why")
        await self._close(lead, shown)

    def _lead(self, solved: Fact | None) -> tuple[str, tuple[Fact, ...]]:
        """The first word about their new move: what has become of the blow, or what the move does, or just that it holds."""
        if solved and solved.data["legal"]:  # it can still be played; that has to be said
            return solved.text, (solved,)
        holds = why_it_holds(self.v, self.new, self.who)
        if self.missed:  # that is what they had walked past. The reason only if they have not given it themselves
            named = set(_PIECES.findall(holds.text.lower())) if holds else set()
            if holds is None or self.latest and all(p in self.latest.lower() for p in named):
                return self._fresh_line("found_move" if self.new == self.v.best[0].moves[0] else "safe"), (holds,) if holds else ()
            return f"{self._fresh_line('found')} {self.room.pick(holds.data['ways'])}", (holds,)
        gone = solved if solved and solved.data["news"] else None
        fact = self.room.rng.choice([f for f in (gone, holds) if f] or [None])
        if fact is None:
            return self._fresh_line("safe"), ()
        return self.room.pick(fact.data["ways"]) if fact is holds else fact.text, (fact,)

    def _named(self) -> int:
        """How often has she told them about this thinking error today? Counts the lines, so that "the second time today" is true.
        9 when it was a short while ago and on another day: once more would be a sermon."""
        about, s = diagnosis.told_before(self.diagnosis.error), self.room.store
        rows = s.rows("select text, at from said where who = 'maren' order by id desc limit 200")
        hits = [i for i, r in enumerate(rows) if about.search(r["text"])]
        today = [i for i in hits if memory.when(rows[i]["at"], s.now()) == "earlier today"]
        return len(today) if today or not hits or hits[0] > 60 else 9

    def _how(self) -> Fact:
        """How the first move came about, with the pieces it was about."""
        b, m, blow, how = self.v.board, self.v.move, self._fact("answer"), self._fact("cause")
        taken = b.piece_type_at(m.to_square)
        fill = {"mover": chess.piece_name(b.piece_type_at(m.from_square)), "start": chess.square_name(m.from_square), "foe": self.who.foe, "he": self.who.he, "him": self.who.him, "his": self.who.his}
        flags = {fill["mover"], *({how.data["cause"]} if how else ()), *({"idea"} if self.diagnosis.heard & diagnosis.IDEAS else ()), *({"standing"} if self.v.standing else ()), *({"real"} if saw_right(self.v) else ())}
        if taken:
            fill["taken"] = chess.piece_name(taken)
            flags.add("took")
        if blow and self.v.kind == "allowed" and self.v.idea.id != "quiet" and self.v.idea.ply == 0:
            hit = self.v.reply.moves[0]
            fill |= {"striker": chess.piece_name(self.after.piece_type_at(hit.from_square)), "by": chess.square_name(hit.from_square), "land": chess.square_name(hit.to_square)}
            flags.add("hit")
            if victim := self.after.piece_type_at(hit.to_square):
                fill["victim"] = chess.piece_name(victim)
                flags.add("victim")
            if lined_up(self.after, hit.to_square, self.after.turn):
                flags.add("behind")
        return diagnosis.fact(self.diagnosis, self.room.pick, fill, flags)

    async def _in_their_words(self, heard: Heard) -> None:
        """How they found it. Their best sentence goes into the notebook without a word about it. What she says is about what they
        looked at: whether that is just what the first move had lacked, or what went wrong the first time, or nothing much."""
        if heard.intent in ("play_on", "no_idea", "tell_me", "feeling", "takeback") or len(heard.text.split()) < 3:
            return await self._close()
        if talk.joking(heard):
            await talk.joke(self, heard)
            return await self._close()
        if heard.intent in ("question", "why_not") and (lookup.INVERTED.search(heard.text) or self._own_move(heard)):  # "whether he can just move the queen away" is what they looked at
            return await talk.reply(self, heard)
        if (h := heard.hearsay) and not h.true and h.ghost and self.past and "then" not in self.halves and _names(self.past.text, *h.ghost):  # the pawn on f6 stood there in the game she has just told them about
            self.halves.add("then")
            return await self._tell("why_here", "close", "", by_hand=True, now=self.view().board, fallback=self._lines("and_here", then=self.past.foe), cues=[[CLEAR]], stage="why")
        if (h := heard.hearsay) and not h.true:  # first what they see and what is not there
            if self.diagnosis.clear and not self._named():
                about, habit = self._parting(how := self._how(), said=True)
                return await self._goodbye("weighed", about, how, habit, first=h.fact, cues=[[CLEAR], [], []])
            await self._tell("weighed", "close", "", by_hand=True, now=self.view().board, fallback=(h.fact,), cues=[[CLEAR]])
            return await self._done()
        s, d = self.room.store, self.diagnosis
        how = self._how()
        told = looks.missing_before(d.error, heard.text, self.v)
        old = self._the_old_one(heard)
        if not self.missed and (old or not told and self._same_again(heard) and not looks.owns_up(heard.text)):
            habit = how.data["habit"]
            s.add("notes", at=s.stamp(), kind="habit", text=habit, source=f"mistake {self.row}")
            await self._tell("close", "close", "", by_hand=True, fallback=self._lines("still_the_first" if old else "still", habit=habit), cues=[[CLEAR]])
            return await self._done()
        if looks.unchecked(heard.text):  # it holds, and they could not know that
            return await self._goodbye("close", self._fresh_line("unchecked"), how, how.data["habit"])
        sentence = compose.essence(heard.text, LOOKED)
        keeps = bool(sentence) and not LAUGH.search(heard.text) and compose.lasting(sentence, LOOKED) and not words.invented(sentence, self._boards(), self.who.you)  # about this move only, or about a piece that is not there: nothing to keep
        if keeps:
            s.add("notes", at=s.stamp(), kind="takeaway", text=sentence, source=f"mistake {self.row}")
        self._save()
        times, about = self._named(), how.data["about"]
        if d.clear and times == 1 and self.room.rng.random() < 0.6:
            text = self._fresh_line("second_time", about=about if about.startswith(self.who.foe) else about[:1].lower() + about[1:])
        elif d.clear and told:
            text = self.room.pick(hints.usable(self._lines(f"look_{d.error}"), {*({"said"} if looks.owns_up(heard.text) else ()), *({"real"} if saw_right(self.v) else ())}))
            if d.error == "moved_the_guard" and (ward := self._other_ward(heard.text)):
                text = self._fresh_line("the_one_that_counted", piece=ward, mover=chess.piece_name(self.v.board.piece_type_at(self.v.move.from_square)))
        elif not d.clear and LOOKED.search(looks.now(heard.text)):
            text = self._fresh_line("looked")
        elif looks.owns_up(heard.text):
            text = self._fresh_line("knows_it")
        elif d.clear and not times:
            text, habit = self._parting(how, said=True)
            return await self._goodbye("kept" if keeps else "close", text, how, habit)
        else:
            text = self._fresh_line("kept" if keeps else "safe")
        await self._goodbye("kept" if keeps else "close", text, how)

    def _other_ward(self, text: str) -> str:
        """"She was holding my pawn on d2." So she was, and what fell was something else: that one, by its name. Else nothing."""
        how = self._fact("cause")
        if not how or how.data["cause"] != "left" or not (ward := re.search(r"protecting your (\w+ on [a-h][1-8])", how.text)):
            return ""
        named, square = {chess.parse_square(s) for s in re.findall(r"\b[a-h][1-8]\b", text.lower())} - {self.v.move.from_square, self.v.move.to_square}, chess.parse_square(ward[1][-2:])
        return ward[1] if any(self.v.board.color_at(s) == self.who.you for s in named) and square not in named and ward[1].split()[0] not in text.lower() else ""

    async def _goodbye(self, act: str, text: str, how: Fact, habit: str = "", first: str = "", cues: list[list[dict]] | None = None) -> None:
        """The last thing she says about this moment: how it came about, the old game where it was the same, if she has kept that
        for the end, and what helps against it (`habit`)."""
        named = how.data["about"][1:].rstrip(".") in text
        connected = self._connects(closing=True, named=named, after=text)
        beats = (f"{text} {connected}", habit) if connected and named else (f"{text} {habit}".strip(), connected)
        await self._tell(act, "close", "", by_hand=True, first=first, facts=(how,), recall=self.past if connected else None, fallback=("\n".join(x for x in beats if x),), cues=cues or [[CLEAR], []])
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

    def _the_old_one(self, heard: Heard) -> bool:
        """"I counted on g6, and I had enough there." That was the first move, and it is another one that stands on the board."""
        named, first, second = set(re.findall(r"\b[a-h][1-8]\b", heard.text.lower())), self.v.move, self.new
        return bool(second) and first.to_square != second.to_square and named == {chess.square_name(first.to_square)} and bool(_FINE.search(heard.text)) and not _TURNS.search(heard.text.replace("\u2019", "'"))

    @staticmethod
    def _same_again(heard: Heard) -> bool:
        """They tell me again what they wanted, and nothing about whether it is safe."""
        return bool(heard.reasons) and set(heard.reasons) <= {"attack", "king", "own_side", "aimless", "vague", "first_look"} and not LOOKED.search(heard.text)

    async def _close(self, lead: str = "", shown: tuple[Fact, ...] = ()) -> None:
        """One thought to keep, then the game goes on. When she has said it a short while ago, the game just goes on."""
        how = self._how()
        self._save()
        s = self.room.store
        s.add("notes", at=s.stamp(), kind="habit", text=how.data["habit"], source=f"mistake {self.row}")
        # Whatever else is said, first they hear that the new move is right.
        fresh = self.solved and self.stage not in ("why", "then")
        first = "" if not fresh else lead or self._fresh_line("safe")
        played = [CLEAR, play(self.v.board, self.new), *draw(shown)] if fresh else [CLEAR]
        if not self._named():
            about, habit = self._parting(how)
            return await self._goodbye("close", about, how, habit, first, [played, [], []])
        if first:
            await self._tell("close", "close", "", by_hand=True, now=self.after, facts=shown, fallback=(first,), cues=[played])
        await self._done()

    def _parting(self, how: Fact, said: bool = False) -> tuple[str, str]:
        """How the first move came about, a habit against it, or both. It is about the student, so every word of it is written by
        hand. `said`: they have just told her how they found the second move, and must not take this for an answer to it."""
        about, habit = how.data["about"], how.data["habit"]
        if not how.data["clear"]:
            return "", habit
        if self.new and (said or self.room.rng.random() < 0.35):  # another move stands on the board by now, and it is not the one she means
            move, castled = words.say(self.v.board, self.v.move).split(",")[0], self.v.board.is_castling(self.v.move)
            lines = self._lines("at_first" if about.startswith("You ") else "about_first", move=move, about=about[:1].lower() + about[1:] if about.split()[0] != self.who.foe else about, About=about)
            about = self.room.pick([t for t in lines if not castled or move not in t] or [about])
        return about, habit

    async def _done(self) -> None:
        self._save()
        await self.room.pop(move=self.new, solved=self.solved)

    async def _why_it_works(self, move: chess.Move) -> Fact | None:
        """What has become of the blow, now that they play this instead?"""
        if self.missed:
            return None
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
        await self._then_hint(move, "look_again_loses" if v.kind == "allowed" and v.idea.gain >= 1 else "look_again_check" if t.board.is_check() else "look_again_better")

    async def _then_hint(self, tried: chess.Move | None = None, wrong: str = "look_again") -> None:
        """One hint is enough here: what kind of thing to look for."""
        t = self.then
        t.tries += 1
        hint = next(f for f in t.facts if f.reveals == 1)
        text = f"{hint.text} {self.room.pick(hint.data['ask'])}"
        if tried:
            text = f"{self._fresh_line(wrong)}\n{text}"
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
        await self._tell("simple", "hint", "", by_hand=True, first=self._guessed(heard), now=small, fallback=compose.lines(kind, who=self.who.foe), cues=[[CLEAR, place(small, "simple")]], stage="simple")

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
        self.room.store.set("mistakes", self.row, family=d.family, error=d.error, sure=int(d.clear), words=self.words, hints=self.hints, solved=int(self.solved))

    async def resume(self, result: dict) -> None:
        """Back from trying something out."""
        await self.room.show()
