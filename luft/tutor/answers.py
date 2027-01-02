"""Did the student find it? Code looks at the moves, pieces and squares they name: who strikes, and what is hit. Only when
that does not settle it, the language model compares their words with the true statement. It compares two sentences; it does
not look at the position."""

from __future__ import annotations

import re
from dataclasses import dataclass, replace

import chess

from luft.board import words
from luft.board.facts import refused
from luft.board.model import MATE_GAIN, VALUE, Fact, Names, Verdict
from luft.board.motifs import exchange
from luft.tutor.listen import RETAKES, Heard
from luft.tutor.llm import LLM

SCHEMA = {"type": "object", "additionalProperties": False, "required": ["their_answer", "match"], "properties": {
    "their_answer": {"type": "string", "description": "what the student says the opponent can do or what is wrong, in five words; empty if they give no answer"},
    "match": {"type": "string", "enum": ["same", "part", "different", "no_answer"]}}}
SYSTEM = """A chess student was asked to find something on the board. You get the TRUE ANSWER and what the student said.
same = the student names the essential thing: the opponent's move, or the piece that gets lost together with how, or the mate.
part = the student is on the right track but only names a part: only the piece in danger, only the attacking piece, or only one of two targets.
different = the student names something else, or says that it cannot happen.
no_answer = the student does not give an answer (asks, complains, does not know).
Judge only whether the two mean the same thing. Casual or misspelled words are fine."""

_DENIES = re.compile(r"\b(?:can ?not|\w+n'?t|not|never|no ?body|nothing|no one|protect\w*|defend\w*|cover\w*|guard\w*|safe)\b", re.I)
_TAG = re.compile(r",?\s*\b\w+n'?t (?:it|he|she|they|i|you)\b(?=\s*(?:$|[.?!,;]))|\bi (?:\w+ ){0,2}(?:don'?t|do not|didn'?t|did not) (?:\w+ )?(?:want|like|mind|care|feel)\b[^.?!]*|\bi(?:'?m| am) not (?:\w+ ){0,2}(?:sure|certain|confident|positive|convinced)\b", re.I)  # "can't it?" denies nothing, and "I don't want to lose another rook" or "I'm not confident" does not either
# It falls: said of now, and not of what stood there before their move ("the pawn was free, so I took it").
_FALLS = re.compile(r"(?<!was )(?<!was just )(?<!looked )(?<!seemed )\b(?:hang(?:s|ing)?|left (?:\w+ ){1,3}hanging|undefended|unprotected|for free|en prise|los(?:e|es|ing)|gone|drops?|falls?|(?:can|could|will|would|gets?|be|being) (?:\w+ ){0,2}?(?:taken|captured|grabbed|won|eaten|snapped))\b", re.I)
_BOTH = re.compile(r"\b(?:fork\w*|both|two (?:pieces|things)|double|at (?:the same time|once))\b", re.I)
_MATE = re.compile(r"\b(?:check)?mat(?:e|es|ed|ing)\b", re.I)
_NAMED = {"pin": r"\bpin\w*", "skewer": r"\bskewer\w*|\bbehind\b|\bx-?ray", "discovered": r"\bdiscover\w*|\bbehind\b|\bopens?\b", "promotion": r"\bpromot\w*|\bqueens?\b", "trapped": r"\btrap\w*|\bnowhere\b|\bstuck\b|\bescape"}

# What a student says who has seen the plain reason (luft/board/plans.py).
_PLAIN = {k: re.compile(v, re.I) for k, v in {
    "castle": r"\bcastl\w*", "trade_when_ahead": r"\b(?:trad|swap|exchang)\w*", "queens_off": r"\b(?:trad|swap|exchang)\w*|\bqueens? off\b|\btake (?:the|her|his|their) queen\b", "traded_behind": r"\b(?:trad|swap|exchang)\w*",
    "at_home": r"\bdevelop\w*|\bbring\w* (?:\w+ ){0,3}out\b|\bstill (?:at home|on (?:its|their))\b|\bget (?:\w+ ){0,3}(?:out|into the game)\b", "centre": r"\bcent(?:er|re)\b|\bmiddle\b", "mate_threat": r"\bmat(?:e|es|ing)\b",
    "king_joins": r"\bking\b.*\b(?:active|middle|cent(?:er|re)|closer|up|help|walk|come)\b", "free_pawn": r"\bpass(?:ed)? pawn\b|\b(?:push|run|advance)\w*\b.*\bpawn\b|\bpawn\b.*\b(?:push|run|walk|promot|advance|queen)\w*"}.items()}


# "Her bishop can just take it", "he takes it with the pawn": they say who does it.
_KIND = r"(?:king|queen|rook|bishop|knight|pawn)"
_THEIR = r"(?:his|her|their|the|that|a|one of (?:his|her|their)|\w+'s)"
_STRIKES = r"(?:tak(?:e|es|ing)|captur(?:e|es|ing)|grab(?:s|bing)?|win(?:s|ning)?(?! (?:the |this |that |my |a |any )?(?:games?|match|point|easily|anyway|soon)\b)|get(?:s|ting)?(?! (?:in|into|to|out|there|back|away|near|close\w*|up|down|off|on|rid|better|worse|some|more)\b)|eat(?:s|ing)?|snap(?:s|ping)?|hit(?:s|ting)?|attack(?:s|ing)?|fork(?:s|ing)?)"
_LOOKS = r"(?:(?:look|star|point|aim|eye)(?:s|e|es|ing)? (?:\w+ )?(?:at|on)|see(?:s|ing)?|reach(?:es|ing)?|cover(?:s|ing)?|guard(?:s|ing)?|watch(?:es|ing)?|protect(?:s|ing)?|gets? to)"
_HAND = re.compile(rf"\b({_THEIR} {_KIND}s?(?:,? (?:or|and) (?:{_THEIR} )?{_KIND}s?)*)(?:'s|'ll|'d)?(?: (?:on|from|at|along|over) (?:the )?\w+)?(?: (?:\w+ ){{0,3}}?)(?:(?:jump|hop|com|go|slid|sneak|swing|get|mov|step|drop)\w* (?:\w+ ){{0,4}}?(?:and|to) (?:\w+ )?)?(?:{_STRIKES}|{_LOOKS})\b|\b{_STRIKES}\b[^.?!;,]*? with ({_THEIR} {_KIND})\b"
                   rf"|\b(?:trad|swap|exchang)(?:e|es|ed|ing|s|ping)? ({_THEIR} {_KIND}) for (?:it|that|him|her|(?:my|the|your) \w+)\b", re.I)  # "maybe he just trades the bishop for it"
_KEEPS = re.compile(r"\b(?:cover|guard|watch|protect)\w*$", re.I)

_HAND_THEN = re.compile(rf"(?:^|[.?!;\u2026\u2013\u2014,]\s*)(?:(?:oh|um+|uh+|ugh|hm+|ah|well|so|and|ok(?:ay)?|yeah|yes|no|wait|right)\b[\s,.]*)*({_THEIR} (?!king){_KIND})(?:'s)?\b[^.?!;]{{0,45}}?(?:,|\s[\u2013\u2014-])\s*(?:and |so )?(?:it|he|she|that)(?:'s|'ll| is| can| could| will)? (?:just |right |already |simply |still |now )*(?:{_STRIKES}|{_LOOKS}|lined up)\b", re.I)  # "his bishop's on the diagonal, it's looking at my rook"

# "It's the bishop, isn't it. It just takes my rook": what does it was named a sentence before.
_IT_IS = re.compile(rf"\b(?:it'?s|it is|is it|is that|that'?s|that is|must be|might be|could be|maybe|perhaps|probably) (?:just |probably |maybe )?({_THEIR} (?!king){_KIND})\b(?: (?:on|from|at) [a-h][1-8])?\W{{1,4}}(?:(?:oh|ah|yeah|yes|and|so|then|because|cause|right|ok|okay|no)\b\W+)*"
                    rf"(?:it|he|she|that|which)(?:'s|'ll|'d| is| can| could| will| would)? (?:just |right |already |simply |still |now |also |then )*(?:{_STRIKES}|{_LOOKS})\b", re.I)

# The same as a sentence about the other side: "it can just take her", "something of his grabs the knight". Nothing they tell
# about their own hand ("I just took it"), and nothing that happened before.
_NAME = r"(?-i:(?!(?:I|My|We|You|What|Which|Who|Whether|When|Where|Why|How|Maybe|Then|So|And|But|Just|Oh|Not|If|Yes|Yeah|No|Nothing|Nobody|Like|Because|After|Before)\b)[A-Z][a-z]+)"
_THEY = rf"(?:he|she|they|it|that|this|which|who|some ?(?:one|body|thing)|any ?(?:one|body|thing)|one|{_THEIR} (?:\w+ )?{_KIND}|(?<!my ){_KIND}|{_NAME})(?:'s|'d|'ll|'re)?"
_ONLY = r"(?:(?:can|could|will|would|might|may|just|simply|also|then|even|actually|now|still|already|really|probably|is|are|to|gonna|going|has|have|able|straight|right|there|over|down|out|way|back|the|on|from|of|at|along|long|diagonal|file|theirs?|his|hers?|only|sitting|standing|staring|looking|thing|that|it|[a-h][1-8])\W+){0,7}?"
_HITS = re.compile(rf"\b{_THEY},?\s+{_ONLY}(?:{_STRIKES}|{_LOOKS}|ey(?:es|ing|eing)|lined up)\b", re.I)
# "Nobody protects it" says that it falls, and denies nothing. "I checked what could take it" tells what they did, and not what they found.
_ALONE = re.compile(r"\b(?:no ?body|no one|nothing|none)(?:'s| is| was| of mine| behind| there)? ?(?:\w+ ){0,2}?(?:back|cover|protect|guard|defend|hold|help|support)\w*|\bnot (?:protect|guard|defend|cover)ed\b|\bnothing (?:behind|there)\b", re.I)
# "I'm not sure who is attacking my queen", "I don't see what else it hits": that is her question, and no answer to it.
_OPEN = re.compile(r"\b(?:not (?:\w+ ){0,2}(?:sure|certain|clear)|(?:\w+n'?t|not) (?:\w+ ){0,2}(?:know|see|tell|find|remember)|no idea|no clue|idk|dunno|wondering)(?: \w+){0,2}? (?:what|which|whether|if|who|how|where)\b", re.I)
_REPORT = re.compile(r"\b(?:check(?:ed)?|look(?:ed)? at|look(?:ed)? to see|ask(?:ed)?|wonder(?:ed)?|made sure|counted|went through)(?: \w+){0,2}? (?:what|which|whether|if|who|how|where|everything|every)\b[^.?!\u2014]*", re.I)
WAS = re.compile(r"\b(?:took|grabbed|captured|traded|swapped|recaptured|snatched|moved|went|played|put|pushed)\b", re.I)
_SAYS = re.compile(rf"\b{_KIND}s?\b|\bhorse\b|[a-h][1-8]|\bcastl|\bpromot", re.I)

_BELONGS = re.compile(r"(?:his|her|their|one of|(?!that's|it's|what's)\w+'s)\b", re.I)


@dataclass(frozen=True)
class Back:
    """They say that they would take back."""

    square: chess.Square
    kind: chess.PieceType | None  # what they would do it with
    can: tuple[chess.PieceType, ...]  # and what of theirs really can
    nothing: bool = False  # they say that nothing can
    then: tuple[chess.PieceType, chess.PieceType] | None = None  # what takes there again, and what it takes: the exchange is not over
    held: chess.PieceType | None = None  # it could take back as things stand, and will be gone when it comes to that


@dataclass(frozen=True)
class Parts:
    """The parts of the answer that are in their words."""

    targets: frozenset[chess.Square] = frozenset()  # what is hit
    striker: bool = False  # the piece that strikes
    others: tuple[chess.PieceType, ...] = ()  # other pieces of the side that strikes
    stray: str = ""  # a piece they name that has nothing to do with it, in words
    safe: tuple[chess.Square, ...] = ()  # their own pieces that they name and that nothing happens to
    gone: tuple[chess.PieceType, ...] = ()  # pieces they name without saying whose, and the side that strikes has none of them
    vague: bool = False  # "a pawn": the kind is right, there are several, and they do not say which


@dataclass(frozen=True)
class Answer:
    """What the student said, measured against the truth."""

    verdict: str  # "found", "partly", "other" or "none"
    targets: frozenset[chess.Square] = frozenset()  # the pieces in danger they have named
    striker: bool = False  # they have named the piece that does it
    barred: Fact | None = None  # why a piece they name as well may not do it
    stray: str = ""  # a piece they name that has nothing to do with it, in words
    safe: tuple[chess.Square, ...] = ()  # their own pieces that they name and that nothing happens to
    wrong: str = ""  # they say who does it, and that piece cannot: why not, as a sentence
    vague: bool = False  # what is hit is a piece like the one they name, and they do not say which one


def scene(v: Verdict) -> tuple[chess.Board, chess.Move | None]:
    """The position the question is about, and the move that is looked for."""
    if v.kind == "missed":
        return v.board, v.best[0].moves[0]
    after = v.board.copy()
    after.push(v.move)
    return after, v.reply.moves[0] if v.reply.moves else None


def by_move(v: Verdict, heard: Heard) -> bool:
    """They name the move, or another way to take on the same square."""
    board, blow = scene(v)
    if blow is None:
        return False
    named, takes = [m] if (m := words.arrival(heard.text, board, v.board.turn)) else [], False
    for x in heard.mentions:
        said = heard.text[slice(*x.span)]
        if not _SAYS.search(said) or WAS.search(said) or re.fullmatch(r"\W*[a-h][1-8]\W*", said) and len(heard.text.split()) > 4:
            continue  # "which capture?", "they took on f6, so I just took back", "g6 looked soft": no move that could come now
        can = [m for m in dict.fromkeys(x.own_moves + x.foe_moves) if m in board.legal_moves]
        if len(can) <= 3:  # "The pawn" can mean a dozen moves. Only words that leave two or three of them name one.
            named, takes = named + can, takes or bool(re.search(_STRIKES, said, re.I))
    return blow in named or takes and bool(named) and all(m.to_square == blow.to_square for m in named)


def _not_the_old_check(v: Verdict, text: str) -> str:
    """"It was a check from the queen on a5." They tell her about the check they had to answer, and not about what comes next."""
    if not v.board.is_check():
        return text
    landing, given = v.reply.moves[0].to_square if v.reply.moves else None, set(v.board.checkers())
    return " ".join(s for s in _sentences(text) if "check" not in s.lower() or landing in (there := set(words.read_squares(s))) or not (there & given or _PAST.search(s)))


_BY = re.compile(rf"\b(?:in front of|next to|beside|behind|near|around|by|close to) (?:my|his|her|their|the|\w+'s) ({_KIND})\b", re.I)
_PAST = re.compile(r"\b(?:was|were|gave|had)\b", re.I)
_HE_MOVES = re.compile(rf"\b(?:he|she|they|{_NAME})(?:'ll|'d)?\b(?:(?!\b(?:i|my|me|we|our)\b)[^.?!;])*\b(?:push|bring|play|move|develop|put|send|activate)(?:es|s|ing)? (?:(?:an?|another|the|some|one of the)\b\W*(?:\w+ )?)?$", re.I)


# "Maybe she grabs the pawn in the middle?" What the other side takes is never its own.
_TAKES_THE = re.compile(rf"\b(?:he|she|they|{_NAME})(?:'ll|'d|'s|'re)?\b(?:(?!\b(?:i|my|me|we|our|with)\b)[^.?!;,])*\b(?:tak(?:e|es|ing)|captur(?:e|es|ing)|grab(?:s|bing)?|win(?:s|ning)?|eat(?:s|ing)?|snap(?:s|ping)?(?: up| off)?|snatch(?:es|ing)?|pick(?:s|ing)? (?:off|up)|go(?:es|ing)? (?:after|for)|attack(?:s|ing)?|hit(?:s|ting)?) (?:(?:an?|another|the|that|this|some|one of the)\b\W*(?:\w+ )?)?$", re.I)
_TO_A_PLACE = re.compile(r"^\W*(?:to|over|out|away|into|across|around|off)\b", re.I)  # "she takes the queen to b6"
# "My knight just took the pawn, so that's fine": they have looked at it, and see no danger there.
_SETTLED = re.compile(r"\b(?:so|and) (?:that|it|he|she)(?:'s| is| should be) (?:\w+ )?(?:fine|ok(?:ay)?|safe|good|all ?right)\b", re.I)
# "I looked at the rook and the pawn, and I still don't see what takes it."
_LOOKED_AT = re.compile(r"\bi(?:'ve| have)? (?:already |also |just |even )?(?:looked at|checked|considered|thought (?:about|of)|went through|ruled out|tried) ((?:(?!\b(?:is it|maybe|perhaps|but|and (?:i|it|neither|none|nothing))\b)[^.?!;\u2026\u2013\u2014])*)", re.I)
_FINDS_NONE = re.compile(r"\b(?:(?:do|did|ca|could)(?:n'?t| not)|cannot|can not) (?:\w+ ){0,2}?(?:see|find|spot|tell|get)\b|\b(?:neither|none|nothing)\b|\bno idea\b", re.I)


_JUST_MOVED = re.compile(rf"\b(?:the|that) (?:one|piece|{_KIND}) (?:that )?i(?:'ve| have)? just (?:moved|played|put|brought|pushed|advanced|shoved|developed)\b|"
                         rf"\bmy (?:\w+ )?(?:one|piece|{_KIND}) (?:that|which|who)(?:'s| has| is| had)? just (?:went|gone|taken|took|grabbed|captured|moved|jumped|hopped|came|come|landed|ate|eaten|snatched|walked|stepped|run|ran)\b|"
                         r"\b(?:the|that) (?:one|piece) (?:that|which|who)(?:'s| has)? just (?:took|taken|grabbed|captured|ate|eaten|snatched|went|moved|jumped)\b(?! my\b)", re.I)
_OFF = re.compile(r"^(?:'s| is| was)?(?: (?:already|now|just|long))* (?:gone|off the board|out of the way|dead)\b", re.I)  # "his pawn's gone"
_ONCE, _LEAVES = re.compile(r"\b(?:after|once|when|now that|with|since)\W+$", re.I), re.compile(r"^(?:'s| is)?(?: (?:just|then|already))? (?:goes|gone|disappears|leaves|is off|off the board)\b", re.I)


_HANDLES = re.compile(r"\b(?:deal(?:s|ing)? with|do (?:something |anything )?about|ignor(?:e|es|ing)|respond(?:s|ing)? to|react(?:s|ing)? to|handl(?:e|es|ing)|worr(?:y|ies|ied) about) (?:(?:the|my|that|this|his|her|their|\w+'s) )?(?:\w+ )?$", re.I)
# "He plays the pawn move I'm expecting": the one they have been hoping for all along, and no answer to "what else?"
HOPED = re.compile(r"\bi(?:'m| am| was|'ve been|'d| had| have)? (?:still |already |just )?(?:expect(?:ed|ing)?|wait(?:ed|ing) for|count(?:ed|ing) on|hop(?:ed|ing) for|plann?(?:ed|ing) (?:on|for))\b", re.I)


def misplaced(v: Verdict, text: str) -> chess.Square | None:
    """"The bishop on d7 takes my knight": it is the bishop, and it stands on c8. The square they gave it."""
    board, blow = scene(v)
    if v.kind == "missed" or blow is None:
        return None
    kind = board.piece_type_at(blow.from_square)
    for m in re.finditer(rf"\b(my )?(?:own )?{chess.piece_name(kind)} (?:(?:way |all the way |over |far )*(?:from |over |down |up )*)?(?:on|at|from) ([a-h][1-8])\b", text, re.I):
        square = chess.parse_square(m[2].lower())
        if not m[1] and square not in (blow.from_square, blow.to_square) and board.piece_type_at(square) != kind:
            return square
    return None


def _dismissed(text: str) -> list[tuple[int, int]]:
    """The stretches of the text that name pieces they have looked at, and say nothing about what those do."""
    return [m.span(1) for m in _LOOKED_AT.finditer(text.replace("\u2019", "'")) if not re.search(rf"\b{_STRIKES}\b", m[1], re.I)]


def at_a_loss(text: str) -> bool:
    """"I still don't see what takes it." """
    return bool(_FINDS_NONE.search(text.replace("\u2019", "'")))


def passed_over(v: Verdict, text: str) -> chess.PieceType | None:
    """"I looked at the rook and the pawn, and I still don't see what takes it." It is the pawn."""
    board, blow = scene(v)
    if v.kind == "missed" or blow is None or not at_a_loss(text):
        return None
    for a, b in _dismissed(text):
        if any(blow.from_square in p.squares and p.whose != "me" for p in words.read_pieces(text[a:b], board, v.board.turn)):
            return board.piece_type_at(blow.from_square)
    return None


def _off(p: words.Spoken, text: str) -> bool:
    """"His pawn's gone." "After the pawn goes, what has he got?" That one is not what strikes."""
    before, after = text[: p.span[0]], text[p.span[1]:]
    return p.whose == "foe" and bool(_OFF.search(after)) or p.whose != "me" and bool(_ONCE.search(before) and _LEAVES.search(after))


_GUARDS = re.compile(r"\b(king|queen|rook|bishop|knight|horse|pawn)\b[^.?!]{0,30}\b(?:guard|protect|defend|cover|hold)", re.I)


def names_guard(v: Verdict, text: str) -> chess.Square | None:
    """"Is it maybe the knight that is guarding something?" It is, and that is the heart of the matter."""
    board, blow = scene(v)
    if v.idea.id != "defender" or v.kind == "missed" or blow is None or blow.to_square not in v.idea.targets or not board.is_capture(blow):
        return None
    kinds = {chess.PIECE_NAMES.index(m.group(1).lower().replace("horse", "knight")) for m in _GUARDS.finditer(text)}
    return blow.to_square if board.piece_type_at(blow.to_square) in kinds else None


LOOSE = re.compile(r"\b(?:loose|hanging|undefended|unprotected|unguarded)\b|\b(?:without|no) (?:a )?(?:protect|defen|guard)\w*", re.I)


def parts(v: Verdict, text: str) -> Parts:
    board, blow = scene(v)
    if blow is None:
        return Parts()
    text = _not_the_old_check(v, text)
    hit = set(v.idea.targets) | ({blow.to_square} if board.is_capture(blow) else set())
    squares, spoken = set(words.read_squares(text)), words.read_pieces(text, board, v.board.turn)
    targets, striker, others, stray, safe, gone = squares & hit, blow.from_square in squares or misplaced(v, text) is not None, [], "", [], []
    involved = {board.piece_type_at(s) for s in (*hit, blow.from_square)}
    mine, vague = {p.kind for p in spoken if p.whose == "me"}, False
    only_where = {chess.PIECE_NAMES.index(m.group(1).lower()) for m in _BY.finditer(text) if m.group(1).lower() not in _BY.sub("", text).lower()}  # "the pawn in front of my king"
    theirs = {p.span for p in spoken if not p.whose and not re.match(r"(?:my|our)\b", text[slice(*p.span)], re.I) and _HE_MOVES.search(text[: p.span[0]])}
    if _JUST_MOVED.search(text) and v.kind != "missed" and v.move.to_square in v.idea.targets:
        targets.add(v.move.to_square)
    looked_at, plain = _dismissed(text), text.replace("\u2019", "'")
    settled = [m.span() for m in re.finditer(r"[^.?!\u2026]+", plain) if (_SETTLED.search(m[0]) or _FINE.search(m[0])) and not re.search(rf"\b{_STRIKES}\b", m[0], re.I)] if v.kind != "missed" else []
    for p in spoken:
        if _off(p, text) or _HANDLES.search(text[: p.span[0]]):  # "he has to deal with the pawn somehow": that names neither who strikes nor what is hit
            continue
        if any(a <= p.span[0] < b for a, b in looked_at):
            continue
        if any(a <= p.span[0] < b for a, b in settled) and p.whose != "foe" and any(board.color_at(s) == v.board.turn for s in p.squares):
            continue
        if not p.whose and v.kind != "missed" and _TAKES_THE.search(plain[: p.span[0]]) and not _TO_A_PLACE.search(plain[p.span[1]:]):
            p = replace(p, whose="me", squares=tuple(s for s in p.squares if board.color_at(s) == v.board.turn))
        if p.span in theirs:  # "maybe he brings a knight in": then it is one of theirs
            p = replace(p, whose="foe", squares=tuple(s for s in p.squares if board.color_at(s) != v.board.turn))
        if not p.whose and p.kind in mine:  # "The rook. It's my own rook.": the second word settles the first
            p = replace(p, squares=tuple(s for s in p.squares if board.color_at(s) == v.board.turn))
        aim = hit & set(p.squares)
        if aim and not (aim <= targets and blow.from_square in p.squares):
            vague |= not aim <= targets and any(s not in hit and board.color_at(s) == board.color_at(next(iter(aim))) for s in p.squares)
            targets |= aim
        elif blow.from_square in p.squares:
            striker = True
        elif not aim:
            if any(board.color_at(s) == board.turn for s in p.squares):
                others.append(p.kind)
            elif p.whose != "me" and not board.pieces(p.kind, board.turn):
                gone.append(p.kind)
            if p.kind in only_where:
                continue
            if p.kind not in involved:
                stray = chess.piece_name(p.kind)
            elif len(p.squares) == 1:
                stray = f"{chess.piece_name(p.kind)} on {chess.square_name(p.squares[0])}"
            own = [s for s in p.squares if board.color_at(s) == v.board.turn]
            safe += own if len(own) == 1 else []
    return Parts(frozenset(targets), striker, tuple(others), stray, tuple(safe), tuple(gone), vague)


_UNSEEN = re.compile(r"\b(?:did(?:n'?t| not) (?:even |really |actually )?(?:notice|see|spot|think (?:of|about)|look at|reali[sz]e|register|consider)|never (?:even |really )?(?:noticed|saw|looked at|thought (?:of|about)|registered|considered)|"
                     r"missed|forg[eo]t(?:ten)?|overlooked|escaped me|lost sight of|slipped (?:past|by|my)|was(?:n'?t| not) (?:really |even )?(?:looking at|thinking (?:of|about)|aware of)|blanked on|"
                     r"(?:skipp?(?:ed|s)?|skimmed|glanced|looked|glossed) (?:right |straight |clean |just )*(?:over|past|through)(?! (?:the|my) (?:whole |entire )?(?:board|position|moves?)\b)|"
                     r"(?:did(?:n'?t| not)|never) (?:even |really )?(?:clock|catch|cross(?:ed)? my mind|occur(?:red)? to me|enter(?:ed)? my (?:mind|head))|(?:not|n'?t|off) (?:even )?(?:on )?my radar|had no idea|(?:was|am|been) blind to|ignored)\b", re.I)
# "Some bishop on c1 probably has opinions about that", "I'm a bit worried about her knight": they feel where it comes from.
# "I was staring at his bishop" is something else: there they are the ones who want something.
_THEIR_ONE = rf"(?:(?:his|her|their|that(?! the\b)|some|\w+'s) (?:\w+ )?{_KIND}(?: on [a-h][1-8])?|(?:the |a )?{_KIND} on [a-h][1-8])"
_HUNCH = re.compile(rf"\b{_THEIR_ONE}(?:'s| is| was)? (?:\w+ ){{0,3}}?(?:opinions?|(?:some|any)thing to say|a (?:word|say) (?:in|about|to)|watching|eyeing|lurking|staring at (?:me|my)|pointing (?:at|my way)|aiming|dangerous|trouble|a problem|"
                    rf"(?:might|may|could|can) (?:\w+ )?(?:be a problem|do something|come|reach|hit|strike|get (?:me|there|to)))\b|\b(?:worried about|nervous about|afraid of|scared of|not (?:so |too |really |quite )?sure about|unsure about|wary of) {_THEIR_ONE}", re.I)
_GUARDED = re.compile(r"\b(?:guard|protect|defend|cover|hold|keep|look(?:ing)? after|watch|shield)\w*\b", re.I)


_STRIKES_AT = re.compile(r"\b(?:attack|hit|threaten|tak|captur|win|eat|grab|go(?:es|ing)? (?:for|after))(?:s|es|ing|ed|en)?\b", re.I)
_CLAUSES = re.compile(r"(?<=[.?!\u2026])\s+|\s*[\u2013\u2014;]\s*|,\s+|\s+(?:and|but|so|because|cause|cos|then|when|while)\s+", re.I)
_IT = re.compile(rf"{_UNSEEN.pattern}\W+(?:it|him|her|that|that one|this one)\b|\b(?:it|that|that one|which) (?:\w+ ){{0,2}}(?:escaped|slipped)\b", re.I)


# "My bishop on d5 was protected by the queen, and now it is not." Nobody has to ask them what was lost.
_NO_LONGER = re.compile(r"\b(?:was|were|had been|used to be)\b[^.?!]{0,24}\b(?:protect|guard|defend|cover|held)\w*[^.?!]*\b(?:(?:and|but) (?:now|then)|any ?more|no longer)\b"
                        r"|(?:\b(?:no longer|not)|n't)\b[^.?!]{0,16}\b(?:protect|guard|defend|cover|held)\w*[^.?!]{0,12}\b(?:any ?more|now)\b|\b(?:no longer|lost its) (?:protect|guard|defend|cover)\w*", re.I)


def noticed(v: Verdict, text: str) -> tuple[str, chess.Square] | None:
    """Nobody has asked them about the answer yet, and they say themselves that they had not seen the piece that strikes, or that
    it worries them ("striker"), that the piece they moved had been guarding the one that falls ("guard"), or that nothing protects
    that one, whatever they think used to ("bare"). And its square. "all": the piece and what it hits, in one breath."""
    board, blow = scene(v)
    if v.kind == "missed" or blow is None:
        return None
    if blow.to_square != v.move.to_square and board.piece_at(blow.to_square) and not board.is_attacked_by(v.board.turn, blow.to_square):
        for s in _sentences(text.replace("\u2019", "'")):
            if _NO_LONGER.search(s) and blow.to_square in parts(v, s).targets:
                return "guard" if blow.to_square in v.board.attacks(v.move.from_square) else "bare", blow.to_square
    said = [c for c in _CLAUSES.split(text.replace("\u2019", "'")) if c and c.strip()]
    for i, unseen in enumerate(said):
        if not _UNSEEN.search(unseen):
            continue
        # "That bishop on c1, way over there, I didn't see it": the piece can be named a little earlier.
        far, guards = 3 if _IT.search(unseen) and not re.search(rf"\b{_KIND}\b", unseen, re.I) else 1, False
        for clause in reversed(said[max(0, i - far + 1): i + 1]):
            got, guards = parts(v, clause), guards or bool(_GUARDED.search(clause))
            if guards:  # what a piece of their own had been doing
                if blow.to_square in got.targets and blow.to_square != v.move.to_square and blow.to_square in v.board.attacks(v.move.from_square):
                    return "guard", blow.to_square
            elif got.striker:
                whole = next((s for s in _sentences(text.replace("\u2019", "'")) if clause in s), clause)  # "... his pawn went to f6 and attacks my rook"
                named = _STRIKES_AT.search(whole) and set(parts(v, whole).targets)
                return "all" if named and named >= set(v.idea.targets) else "striker", blow.from_square
    for clause in said:
        if _HUNCH.search(clause) and parts(v, clause).striker:
            return "striker", blow.from_square
    return None


def _sentences(text: str) -> list[str]:
    return [s for s in re.split(r"(?<=[.?!\u2026])\s+|\s+[\u2013\u2014]\s*", text) if s.strip()]


# "Um, maybe his knight?", "is it the bishop?", "Maybe she just takes my queen?"
_WELL = r"^\W*(?:(?:my (?:\w+ )?(?:guess|instinct|feeling|hunch|bet) (?:is|says|would be)|i(?:'d| would) (?:say|guess)|if [^,.?!]{3,48}, |um+|uh+|oh|hm+|er+|so|well|okay|ok|sorry|honestly|i (?:don'?t|do not) (?:know|see(?: it)?)|idk|dunno|no idea|(?:i'?m )?not sure|or|and|then|i guess|i mean)\b[\s,.:\u2026-]*)*"
_HEDGE = r"(?:(?:maybe|perhaps|possibly|probably|(?:do )?you mean|are you (?:talking|thinking) (?:about|of)|is it|is that|could it be|would it be|it'?s|it is|it must be|might be|about|(?:some|any)thing (?:to do )?(?:with|about))\b\s*)*"
_PLACE = (rf"(?: (?:right |just |over |out |back |up |down )*(?:(?:on|at|to) [a-h][1-8]|(?:in front of|next to|beside|behind|near|around|by) (?:it|my|his|her|their|the)(?: {_KIND})?|(?:on|at|in|to) (?:the|that|this|my|his|her) (?:\w+ )?(?:side|edge|rim|end|wing|left|right|corner|middle|cent(?:er|re)|back|front)|in front|there))?")
_BARE = re.compile(rf"{_WELL}{_HEDGE}(?:with |from )?(?:the|that|this|my|his|her|their|an?|some|one of (?:my|his|her|their|the)|(?!that's|it's|what's|let's)\w+'s) (?:other )?{_KIND}s?(?:(?:,| and| or| plus) (?:with |from )?(?:the|that|my|his|her|their|an?) {_KIND}s?)?(?: (?:fork|check|move)|(?: that| which)? i(?:'ve| have)? just (?:moved|played|put there|brought (?:out|in|over)))?{_PLACE}(?:(?:'s| is|,? that'?s|,? that is) (?:just |kind of |sort of |a bit |a little |maybe )*(?:probably )?(?:the one|the (?:problem|issue|trouble|culprit|answer|target)|the (?:busiest|busy|weakest|weak|loosest|loose)(?: one| piece)?|in trouble|hanging|loose|weak|busy|overworked|in danger|alone|undefended|unprotected|sitting there|out there)\b[^.?!]{{0,50}})?"
                   rf"(?:,? (?:then|maybe|perhaps|right|again|i guess|i think|or something)\b[^.?!]{{0,16}})?(?:,? or (?:am i|do i|are you|is (?:it|that|there)|what|something|somewhere|not)\b[^.?!]*)?(?:,? (?:since|because|cause|but|as(?! well\b)|they|it|he|she) [^.?!]*)?\W*$", re.I)
# "Maybe he just pushes a pawn at me?", "maybe push the pawn first"
_PUSH = re.compile(r"\b(?:maybe|perhaps|could (?:he|she|they)|does (?:he|she)|is it|probably|i guess|i(?:'d| would) guess|my guess)\b[^.?!]{0,24}?\b(?:push(?:es|ing)? (?:(?:a|the|his|her|their|my|that|some) (?:\w+ )?pawns?|something)|(?:tak(?:e|es|ing)|chas(?:e|es|ing)|hit(?:s|ting)?|kick(?:s|ing)?|attack(?:s|ing)?)\b[^.?!]{0,24}? with (?:a|the|his|her|their) pawn|pawns? (?:(?:could|can|might|would) )?(?:push|move))\b", re.I)
# "Maybe her knight could jump in somehow?", "maybe he goes after my bishop"
_HOPS = re.compile(rf"\b(?:maybe|perhaps|could|might|probably)\b (?:(?:one of )?(?:his|her|their|\w+'s) {_KIND}s? (?:can |could |might |will )?(?:just |maybe |simply )?(?:jumps?|hops?|swings?|comes?|goes|go|do(?:es)?|gets?|moves?|sneaks?|slides?|steps?|pushes|walks?|runs?|slips?|creeps?|takes?|grabs?)|(?:he|she|they) (?:can |could |might |will )?(?:just |maybe )?(?:go(?:es)? (?:after|for)|chas(?:es?|ing)|tak(?:es?|ing)|grabs?|wins?) (?:my|the|that) {_KIND})\b[^.?!]{{0,30}}\W*$|"
                   rf"\b(?:is it|could it be|would it be) (?:the|an?|his|her|their|\w+'s) {_KIND}s? (?:that |which |who )?(?:is |just )?(?:com(?:es?|ing)|jump\w*|hop\w*|swing\w*|sneak\w*|go(?:es|ing)|mov(?:es|ing)|tak(?:es|ing))\b[^.?!]{{0,30}}\W*$", re.I)
_PREY = re.compile(rf"{_WELL}(?:maybe |perhaps |probably |(?:can|could|does|will|is) )?(?:he|she|they|\w+)(?:'s| is| can| could| might| will| would|'ll|'d)? ?(?:just |simply |maybe |only )?(?:tak(?:e|es|ing)|attack(?:s|ing)?|want(?:s|ing)?|hit(?:s|ting)?|win(?:s|ning)?|get(?:s|ting)?|grab(?:s|bing)?) (?:my|one of my) {_KIND}s?\b[^.?!]{{0,24}}\W*$", re.I)
_I_HOP = re.compile(rf"\b(?:maybe|perhaps|could|might|probably|something with|a move with)\b (?:my|one of my|the) {_KIND}s?\b[^.?!]{{0,40}}\W*$", re.I)  # "maybe my rook could get in there": when it is about a move of their own
_MINE_DOES = re.compile(rf"\bmy (?:\w+ )?{_KIND}(?:'s| is| was) (?:the one )?(?:just |already |that is |that's |who is |who's )*(?:doing|taking|attacking)\b", re.I)  # "my knight's the one doing the taking"


# "Maybe she just takes something with her knight?"
_WITH = re.compile(rf"\b(?:maybe|perhaps|could|might|probably|i guess)\b[^.?!]{{0,24}}\b(?:tak(?:e|es|ing)|captur(?:e|es|ing)|grab(?:s|bing)?|win(?:s|ning)?|do(?:es|ing)?|hit(?:s|ting)?) (?:it|that|something|one|this) with (?:his|her|their|the|a|that|\w+'s) {_KIND}\b[^.?!]{{0,16}}\W*$", re.I)
# "I guess the knight's kind of on its own over there?"
_LONELY = re.compile(rf"\b(?:the|that|my) {_KIND}(?: on [a-h][1-8])?(?:'s| is| looks| seems) (?:\w+ ){{0,3}}?(?:on (?:its|his|her) own|(?:all )?alone|loose|hanging|unprotected|undefended|unguarded|weak|lonely)\b", re.I)
# "Is it my knight that's in trouble now?", "Maybe you mean my bishop is weak?"
_TROUBLE = r"(?:hanging|loose|weak|in (?:trouble|danger)|undefended|unprotected|attacked|under attack|exposed|vulnerable|overloaded|(?:the|a) (?:problem|target|weak(?: spot| one)?|one)|not (?:safe|protected|defended|covered))"
_TROUBLED = re.compile(rf"\bmy (?:own |other |poor )?({_KIND})(?: (?:on|at) [a-h][1-8])?(?:,? that| which)?(?:'s| is| might be| could be| looks?| seems?)? (?:\w+ ){{0,2}}?{_TROUBLE}\b", re.I)
_WONDERS = re.compile(r"\?\W*$|\b(?:maybe|perhaps|probably|you mean|i guess|my guess|i(?:'d| would) say|could it be|is it)\b", re.I)


def guesses(text: str, own: bool = False) -> list[str]:
    """The sentences that are nothing but a guess at a piece. `own`: she is asking for a move of theirs."""
    said = _sentences(re.sub(r"(?<=\w), (?=(?:maybe|perhaps|is it|(?:some|any)thing with)\b)", ". ", text.replace("\u2019", "'")))
    return [s for s in said if (any(p.search(s) for p in (_BARE, _PREY, _PUSH, _HOPS, _WITH, *([_I_HOP] if own else []))) or (_TROUBLED.search(s) or _LONELY.search(s)) and _WONDERS.search(s)) and not _MINE_DOES.search(s)]


def only_names(guess: str) -> bool:
    """"Maybe the rook?" They name a piece, and not what happens to it."""
    return bool(_BARE.search(guess))


_FINE = re.compile(rf"\bmy (?:own )?({_KIND})(?: (?:on|at) ([a-h][1-8]))?(?:'s| is| looks?| seems?| should be) (?:\w+ ){{0,2}}?(?:fine|safe|ok(?:ay)?|all ?right|good there|in no danger)\b", re.I)


def calls_it_safe(v: Verdict, text: str) -> bool:
    """"My rook is fine, isn't it?" And it is the very piece that falls."""
    board, _ = scene(v)
    hit = {board.piece_type_at(s): chess.square_name(s) for s in v.idea.targets}
    return v.kind != "missed" and any(not re.search(r"\b(?:not|n't|no)\b[^.?!]{0,12}$", text[: m.start()]) and (kind := chess.PIECE_NAMES.index(m[1].lower())) in hit and m[2] in (None, hit[kind])
                                      for m in _FINE.finditer(text.replace("\u2019", "'")))


# "The queen takes the piece that is protecting my knight", "he takes the defender": the piece is named by its job.
_KEEPER = re.compile(rf"\b(?:the|that|my|its) (?:(?:only |other )?(?:piece|one|thing|guy|man|{_KIND}) (?:that|which|who)(?:'s| is| was)? (?:\w+ )?(?:protect\w*|guard\w*|defend\w*|cover\w*|hold\w*|support\w*|look\w* after|watch\w*)|(?:only )?(?:defender|protector|guard|guardian|bodyguard)\b)"
                     rf"(?: (?:of |over )?(?:it|my (?:\w+ )?({_KIND})(?: on ([a-h][1-8]))?|the (?:\w+ )?({_KIND})))?", re.I)


def takes_the_guard(v: Verdict, text: str) -> bool:
    """They say that a protector gets taken, and the move that is looked for takes one."""
    board, blow = scene(v)
    if v.kind == "missed" or blow is None or not board.is_capture(blow):
        return False
    for s in _sentences(text.replace("\u2019", "'")):
        if not (m := _KEEPER.search(s)) or not re.search(rf"\b(?:{_STRIKES}|remov\w+|get\w* rid of)\b[^.?!]*$", s[: m.start()], re.I) or _denies(_KEEPER.sub("", s)) or _I_DID.search(s[: m.start()]):
            continue
        kind = next((chess.PIECE_NAMES.index(g.lower()) for g in (m[1], m[3]) if g), None)
        held = [chess.parse_square(m[2])] if m[2] else [x for x in chess.SquareSet(board.occupied_co[v.board.turn]) if (board.piece_type_at(x) == kind if kind else x in v.idea.targets)]
        if any(x != blow.to_square and blow.to_square in board.attackers(v.board.turn, x) for x in held):
            return True
    return False


def not_there_yet(v: Verdict, text: str) -> bool:
    """"The pawn on d5!" There is none on d5, and that is where it goes."""
    board, blow = scene(v)
    if blow is None or board.piece_at(blow.to_square):
        return False
    return bool(re.search(rf"\b{chess.piece_name(board.piece_type_at(blow.from_square))} (?:on|at) {chess.square_name(blow.to_square)}\b", text, re.I))


def own_guard(v: Verdict, text: str) -> tuple[chess.PieceType, bool] | None:
    """"Which of your pieces is looking after it?" "The bishop, maybe?" Their own bishop, that is. Which kind, and does one of them do it?
    None when it is the very one she means; that has an answer of its own."""
    board, falls = scene(v)[0], v.idea.targets[-1]
    for s in guesses(text):
        for p in words.read_pieces(s, board, v.board.turn):
            own = [x for x in board.pieces(p.kind, v.board.turn) if x != falls] if p.whose != "foe" else []
            if own:
                looks = [x for x in own if falls in board.attacks(x)]
                return None if v.idea.targets[0] in looks else (p.kind, bool(looks))
    return None


def nothing_guards(v: Verdict, text: str) -> bool | None:
    """"What protects your queen?" "Protects it? Nothing, really." Is that so? None when they do not say it."""
    board, falls = scene(v)[0], v.idea.targets[-1]
    if not any(_NOTHING.search(s) or _ALONE.search(s) for s in _sentences(text.replace("\u2019", "'"))):
        return None
    return not board.attackers(v.board.turn, falls)


_PLACES: tuple[tuple[str, object], ...] = (
    (r"\b(?:middle|cent(?:er|re)|central)\b", lambda s, up: max(abs(2 * chess.square_file(s) - 7), abs(2 * chess.square_rank(s) - 7))),
    (r"\b(?:out there|far|farthest|furthest|forward|advanced|up (?:there|the board)|in (?:his|her|their) (?:half|camp)|near (?:his|her|their|the other) (?:\w+ )?(?:king|side))\b", lambda s, up: -up(s)),
    (r"\b(?:back|at home|first (?:row|rank)|undeveloped|not moved|never moved)\b", lambda s, up: up(s)),
    (r"\b(?:kingside|king'?s side|king side)\b", lambda s, up: -chess.square_file(s)),
    (r"\b(?:queenside|queen'?s side|queen side)\b", lambda s, up: chess.square_file(s)),
    (r"\b(?:edge|rim|side)\b", lambda s, up: min(chess.square_file(s), 7 - chess.square_file(s))),
)


def which_one(v: Verdict, text: str, kind: chess.PieceType) -> chess.Square | None:
    """"A knight, yes. You have more than one. Which?" "The one near the middle?" None when that fits several of them, or none."""
    own, text = list(scene(v)[0].pieces(kind, v.board.turn)), text.replace("\u2019", "'").lower()
    if named := [s for s in own if s in words.read_squares(text)]:
        return named[0] if len(named) == 1 else None
    up = (lambda s: chess.square_rank(s)) if v.board.turn else (lambda s: 7 - chess.square_rank(s))
    for pattern, key in _PLACES:
        if own and re.search(pattern, text):
            best = min(key(s, up) for s in own)
            fits = [s for s in own if key(s, up) == best]
            return fits[0] if len(fits) == 1 else None
    return None


# "Isn't the pawn in the way, anyway?"
_IN_THE_WAY = re.compile(r"\bpawns?\b[^.?!]{0,24}\b(?:in (?:the|its|my) way|block\w*)\b|\bblocked by [^.?!]{0,12}\bpawns?\b", re.I)


def free_file(v: Verdict, text: str, asked: str = "") -> str:
    """They believe that a pawn stands in the way on a file, and there is none on it. The letter of the file, or nothing. `asked`: her question."""
    if not (_IN_THE_WAY.search(text) or "stands between" in asked and re.search(r"\bpawns?\b", text, re.I)):
        return ""
    board, letter = scene(v)[0], next((m[1].lower() for t in (text, asked) if (m := re.search(r"\b([a-h])[- ]?file\b", t, re.I))), "")
    return letter if letter and not (board.pawns & chess.BB_FILES["abcdefgh".index(letter)]) else ""


def also_takes(v: Verdict, text: str) -> chess.Move | None:
    """"What does it have to be afraid of?" "Her knight, maybe?" She means the bishop, and the knight can take there as well."""
    board, blow = scene(v)
    if v.kind == "missed" or blow is None or not board.is_capture(blow) or blow.to_square not in v.idea.targets:
        return None
    for s in guesses(text):
        got = parts(v, s)
        if got.striker:
            return None
        if got.targets or OWN.search(s):  # they say the question once more: "one of hers is looking at my knight?"
            continue
        for m in board.legal_moves:
            if m.to_square == blow.to_square and board.piece_type_at(m.from_square) in got.others:
                return m
    return None


def nothing_to_take(v: Verdict, heard: Heard) -> str:
    """"My pawn on e5 can just take on e6." It belongs on e6, and nothing stands there. What is wrong with their words, or nothing."""
    board, best = scene(v)
    if v.kind != "missed" or best is None or board.is_capture(best):
        return ""
    return next((x.illegal for x in heard.mentions if x.illegal.startswith("there is nothing on") and x.whose != "foe" and best.to_square in x.squares
                 and (best.from_square in x.squares or chess.piece_name(board.piece_type_at(best.from_square)) in heard.text[slice(*x.span)].lower())), "")


def let_go(v: Verdict, text: str) -> bool:
    """"Her knight? No, that does not feel right." They had the piece that does it, and took it back."""
    said = _sentences(text.replace("\u2019", "'"))
    left = _after_all(said)
    return left is not None and parts(v, " ".join(said)).striker and not parts(v, " ".join(left)).striker


OWN = re.compile(r"\bmy\b|\b(?:hanging|loose|in trouble|in danger|undefended|unprotected)\b", re.I)  # a guess at what is hit, and not at who does it


def strikes(text: str) -> bool:
    """Do they say that something gets taken?"""
    return bool(re.search(rf"\b{_STRIKES}\b", text, re.I))


PERHAPS = re.compile(r"(?:^|[.?!,]\s+)(?:so |or |is it |then )?(?:maybe|perhaps|i guess|probably)\b(?![^.?!]*\b(?:what|why|how|when|which)\b)", re.I)


def pushes(text: str) -> bool:
    """They guess that somebody pushes a pawn."""
    return bool(_PUSH.search(text.replace("\u2019", "'")))


def _before_i(m: re.Match) -> str:
    """"Her bishop takes on f6, and I take back": the first half is an answer of its own."""
    own = [x.start() for x in re.finditer(r"\b(?:i|we)\b", m.group(0), re.I)]
    return m.group(0)[: own[-1] if own else 0]


def hands(v: Verdict, heard: Heard) -> set[chess.PieceType]:
    """The pieces that do the taking, in their words. "The knight takes" can be one of their own; then it does not count."""
    you = v.board.turn
    mine = {v.board.piece_type_at(m.from_square) for x in heard.mentions if re.search(_KIND, heard.text[slice(*x.span)], re.I) for m in x.own_moves if v.board.color_at(m.from_square) == you}
    text = RETAKES.sub(_before_i, heard.text.replace("\u2019", "'"))  # what they would take back with is their own
    said = [m.group(1) or m.group(2) or m.group(3) for m in _HAND.finditer(text) if (m.group(1) or not _I_DID.search(text[: m.start()])) and not _own_guard(v, m)] + [m.group(1) for m in _HAND_THEN.finditer(text)] + [m.group(1) for m in _IT_IS.finditer(_TAG.sub("", text))]
    kinds = [(chess.PIECE_NAMES.index(k.lower().rstrip("s")), bool(_BELONGS.match(words))) for words in said for k in re.findall(rf"\b{_KIND}s?\b", words, re.I)]
    return {kind for kind, theirs in kinds if theirs or kind not in mine}


def _own_guard(v: Verdict, m: re.Match) -> bool:
    """"Oh, the knight covers it?" They have a knight, and that is the one she has just spoken of."""
    who = m.group(1) or ""
    return bool(_KEEPS.search(m.group(0))) and not _BELONGS.match(who) and any(v.board.pieces(chess.PIECE_NAMES.index(k.lower()), v.board.turn) for k in re.findall(_KIND, who, re.I))


_I_DID = re.compile(rf"\b(?:i|we)(?:'d|'ll|'m|'ve)?\b(?:(?!\b(?:he|she|they|it|{_THEIR} \w+|{_NAME})\b)[^.?!;])*$", re.I)  # "I wanted to get at her king with the queen"


def wrong_hand(v: Verdict, said: set[chess.PieceType], names: Names, known: bool = True) -> str:
    """"Her bishop just takes it", and it is the rook. The bishop does not even look there. A sentence, or nothing if it fits.
    `known`: they know which of their pieces it is about; as long as they do not, the square would be a hint."""
    board, blow = scene(v)
    if v.kind == "missed" or blow is None or not said or board.piece_type_at(blow.from_square) in said:
        return ""
    for kind in sorted(said, reverse=True):
        theirs = board.pieces(kind, board.turn)
        if any(blow.to_square in board.attacks(s) for s in theirs) or any(m.to_square == blow.to_square and m.from_square in theirs for m in board.legal_moves):
            return ""  # it does look there: then `_barred` knows more, or it is another way to do it
    kind = max(said)
    piece, square, n = chess.piece_name(kind), chess.square_name(blow.to_square), len(board.pieces(kind, board.turn))
    if n == 0 and board.is_capture(blow):
        return f"{names.foe} has no {piece} any more."
    if not known or not board.is_capture(blow) or blow.to_square not in v.idea.targets:
        return f"It is not {'the' if n < 2 else 'a'} {piece}."
    return f"{names.foe}'s {piece} does not reach {square}." if n == 1 else f"None of {names.foe}'s {piece}s can take on {square}."


ASKS_BACK = re.compile(r"\brecapture\b|\btakes? back with\b|\bwhat takes back\b|\bwith what\b[^.?!]*\btakes? back\b", re.I)  # her question was what they could take back with
_NOTHING = re.compile(r"^\W*(?:(?:oh|um+|uh+|hm+|well|honestly|i think|i guess|so|ok|okay)\b[\s,.]*)*(?:nothing\b(?!(?:'s| is)? (?:really )?(?:jump\w*|com(?:es|ing) to|i can see|(?:stand|stick|spring|leap)\w* (?:out|to)|obvious))|none\b|no ?body\b|no one\b|no piece\b|no\W*$|not (?:a|one) (?:piece|thing)\b)|\b(?:i (?:can'?t|cannot|couldn'?t)(?= (?:take|recapture|get|do|win)\b|\W*$)|i have nothing\b|nothing (?:can|of mine|left)\b)", re.I)
_NOT_MINE = re.compile(rf"\b(?:he|she|they)(?:'s| has|'ve| have)(?: got)? (?:something|somebody|some piece)\b[^.?!,]*|{_TROUBLED.pattern}", re.I)  # "he's got something that just takes it", "is it my knight that's in trouble?"
_SOME = r"(?:something|somebody|some piece|any ?thing|(?:my|the|an) ?other (?:piece|one))"
_SOMETHING = re.compile(rf"\b(?:with|by|got|have|'ve|there'?s|there is) {_SOME}\b|\b{_SOME} (?:can|could|will|would|does|takes?|of mine|there|else|to take)\b|^\W*(?:(?:well|oh|um+|uh+|hm+|i think|i guess|maybe|probably|yes|yeah|just)\b[\s,.]*)*{_SOME}\W*$", re.I)  # and not "is it something sneaky on the diagonal?"


def capture_on(v: Verdict, square: chess.Square) -> tuple[chess.Board, chess.Move, list[chess.Move]] | None:
    """The capture on this square in the line that hurts, the position before it, and the moves that lead there."""
    board, before = scene(v)[0].copy(stack=False), []
    for i, m in enumerate(v.reply.moves):
        if m not in board.legal_moves:
            return None
        if i % 2 == 0 and m.to_square == square and board.is_capture(m):
            return board, m, before
        board.push(m)
        before.append(m)
    return None


def _as_things_stand(v: Verdict, square: chess.Square) -> set[chess.PieceType]:
    """What could take back if something were taken on this square straight away."""
    board, out = scene(v)[0], set()
    for m in board.legal_moves:
        if m.to_square == square and board.is_capture(m):
            taken = board.copy(stack=False)
            taken.push(m)
            out |= {taken.piece_type_at(x.from_square) for x in taken.legal_moves if x.to_square == square}
    return out


def takes_back(v: Verdict, text: str, asked: bool = False, shown: bool = False) -> tuple[Back, str] | None:
    """"If he takes, I take back with the pawn": is there such a pawn? And the rest of what they say. `asked`: it was her
    question, and then "the bishop on g4" is an answer to it, and not the piece that strikes. `shown`: they know which of their
    pieces it is about. When that one falls a move later than the first thing that is taken, taking back is about that."""
    board, blow = scene(v)
    later = capture_on(v, v.idea.targets[0]) if shown and v.kind != "missed" and v.idea.id == "loose" and v.idea.ply and blow and blow.to_square not in words.read_squares(text) else None
    if later:
        board, blow = later[0], later[1]
    m = RETAKES.search(text := text.replace("\u2019", "'"))
    if v.kind == "missed" or blow is None or not board.is_capture(blow) or not (m or asked):
        return None
    after = board.copy(stack=False)
    after.push(blow)
    kind, nothing, rest = next((chess.PIECE_NAMES.index(g.lower()) for g in m.groups() if g), None) if m else None, False, text
    if m:
        rest = text[: m.start()] + _before_i(m) + text[m.end():]
    if asked and kind is None:
        text = _NOT_MINE.sub("", re.sub(rf"\b{chess.square_name(blow.to_square)} (?:is|was|has) (?:just )?my (?:own )?\w+", "", text, flags=re.I))  # "b6 is my pawn" says what is taken, and not what takes back
        kind, nothing = _their_own(v, board, blow, text), bool(_NOTHING.search(text))
        if kind is None and not (m or nothing or _SOMETHING.search(text)):
            return None
    by = sorted((x for x in after.legal_moves if x.to_square == blow.to_square), key=lambda x: (after.piece_type_at(x.from_square) != kind, VALUE[after.piece_type_at(x.from_square)] or 99))
    can, now = tuple(dict.fromkeys(after.piece_type_at(x.from_square) for x in by)), _as_things_stand(v, blow.to_square) if later else set()
    held = None if kind in can else kind if kind in now else max(now) if kind is None and now and not can else None
    return Back(blow.to_square, kind, can, nothing and kind is None, _and_again(after, by[0]) if by else None, held), rest


def _their_own(v: Verdict, board: chess.Board, blow: chess.Move, text: str) -> chess.PieceType | None:
    """The first piece they name that can only be one of their own, or that they call their own."""
    if m := re.search(rf"\bwith (?:an?|the|my|one of my) (?:own |other |[a-h][- ]?)?({_KIND})s?\b", text, re.I):
        return chess.PIECE_NAMES.index(m.group(1).lower())
    for p in words.read_pieces(text, board, v.board.turn):
        own = [s for s in p.squares if board.color_at(s) == v.board.turn and s != blow.to_square]
        if p.whose == "me" and (own or not p.squares) or not p.whose and own and len(own) == len(p.squares):
            return p.kind
    return None


def _and_again(board: chess.Board, back: chess.Move) -> tuple[chess.PieceType, chess.PieceType] | None:
    """They take back, and something is still aimed at the square and wins what stands there now."""
    piece, there = board.piece_type_at(back.from_square), board.copy(stack=False)
    there.push(back)
    if exchange(there, back.to_square, there.turn) <= 0:
        return None
    again = min((there.piece_type_at(x.from_square) for x in there.legal_moves if x.to_square == back.to_square), key=lambda k: VALUE[k] or 99, default=None)
    return (again, piece) if again else None


def _twin(v: Verdict, text: str) -> bool:
    """A rook takes a rook. "Who looks at your rook?" \u2014 "The rook": that is the other one, and the answer."""
    board, blow = scene(v)
    if board.piece_type_at(blow.from_square) != board.piece_type_at(blow.to_square):
        return False
    return any(blow.from_square in p.squares and p.whose != "me" for s in guesses(text) for p in words.read_pieces(s, board, v.board.turn))


def complete(v: Verdict, text: str, got: Parts, shown: bool = False) -> bool:
    """Is that the whole answer? `shown`: she has already told them which piece it is about."""
    board, blow = scene(v)
    if blow is None:
        return False
    if v.plain:
        return v.plain in _PLAIN and bool(_PLAIN[v.plain].search(text))
    if v.idea.gain >= MATE_GAIN:
        return bool(_MATE.search(text)) and (got.striker or blow.to_square in words.read_squares(text) or v.idea.id == "backrank" and "back" in text.lower())
    if set(v.idea.targets) <= {blow.to_square} and board.is_capture(blow):  # something is simply taken
        if shown:
            return got.striker or _twin(v, text)
        if got.striker:
            return bool(got.targets) and bool(_HITS.search(text))
        falls = chess.piece_name(board.piece_type_at(blow.to_square) or chess.PAWN)
        # "The queen take" is about their queen, and no word about who takes her.
        return bool(got.targets) and not got.others and falls in text.lower() and bool(_FALLS.search(text) or any(falls not in m.group(0).lower() for m in _HITS.finditer(text)))
    if v.idea.id == "fork":
        return got.striker and (len(got.targets) >= 2 or bool(_BOTH.search(text)))
    return got.striker and bool(got.targets) and bool(re.search(_NAMED.get(v.idea.id, r"(?!)"), text, re.I))


def names_it(v: Verdict, heard: Heard) -> bool:
    """They have said the move itself, or who does it and what is hit. Then nobody has to read it out to them again."""
    got, (board, blow) = parts(v, heard.text), scene(v)
    if blow is None or any(m.illegal for m in heard.mentions):
        return False
    does = chess.piece_name(board.piece_type_at(blow.from_square))
    if by_move(v, heard):  # "something of his takes the queen": that is the move, and they do not know yet what does it
        return got.striker or does == "pawn" or does in heard.text.lower() or bool(re.search(r"\b[NBRQK][a-h1-8]?x?[a-h][1-8]\b", heard.text))
    return bool(got.targets) and (got.striker or board.piece_type_at(blow.from_square) in hands(v, heard))


_AFTER_ALL_NOT = re.compile(r"^\W*(?:(?:wait|oh|hm+),? )?(?:no\b|(?:but |except )?(?:that|it|he|she|they) (?:can'?t|cannot|doesn'?t|isn'?t|is not|does not))", re.I)


_TAG_NO = re.compile(r"\W*no\W*\?\W*", re.I)  # "The knight takes it. No?"


def _after_all(said: list[str]) -> list[str] | None:
    """"He is protected by the queen? No... the bishop takes it." They take something back, and only what comes after it still
    stands. None when they take nothing back."""
    turns = [i for i, s in enumerate(said) if i and _AFTER_ALL_NOT.search(s) and not _TAG_NO.fullmatch(s)]
    if not turns:
        return None
    rest = re.sub(r"^\W*(?:(?:wait|oh|hm+),? )?no\b[\s,.\u2026-]*", "", said[turns[-1]], flags=re.I)
    return [s for s in (rest, *said[turns[-1] + 1:]) if s.strip()]


def stands(text: str) -> str:
    """What they still say at the end, when they take something back in the middle."""
    left = _after_all(_sentences(text.replace("\u2019", "'")))
    return text if left is None else " ".join(left)


def _denies(text: str) -> bool:
    """They say that it cannot happen, or that they do not know."""
    return bool(_OPEN.search(text) or _DENIES.search(_ALONE.sub("", _TAG.sub("", text))))


def has_it(v: Verdict, heard: Heard, names: Names, shown: bool = False) -> bool:
    """Is the whole answer in their words, whatever else they ask or say with it? "The bishop can just take it, was that ok?"
    One sentence with all of it is enough: "His bishop takes d5. I didn't count that one." """
    whole = _not_the_old_check(v, _REPORT.sub("", heard.text.replace("\u2019", "'")))
    if (left := _after_all(_sentences(whole))) is not None:
        whole = " ".join(left)
        heard = replace(heard, text=whole, mentions=words.moves_in(whole, (scene(v)[0], v.board), names))
    if v.kind == "missed" or not _denies(whole) and wrong_hand(v, hands(v, heard), names):
        return False
    if any(_wrong_guess(v, s, names) for s in guesses(whole)):
        return False
    if takes_the_guard(v, whole) or shown and not_there_yet(v, whole):
        return True
    said = _sentences(whole)
    if len(whole.split()) > 4:  # "e4... I am looking, but nothing jumps out"
        said = [s for s in said if not re.fullmatch(r"\W*[a-h][1-8]\W*", s)]
    for text in dict.fromkeys((whole, *said)):
        if _denies(text) or HOPED.search(text):
            continue
        one = replace(heard, text=text, mentions=words.moves_in(text, (scene(v)[0], v.board), names))
        if not wrong_hand(v, hands(v, one), names) and (by_move(v, one) or _slip_of_side(v, one) or complete(v, text, parts(v, text), shown)):
            return True
    return False


def _wrong_guess(v: Verdict, guess: str, names: Names) -> bool:
    """"Something takes my queen. Is it the knight?" A guess at who does it, and that piece cannot."""
    got = parts(v, guess)
    return bool(got.others) and not (got.striker or got.targets or OWN.search(guess)) and bool(wrong_hand(v, set(got.others), names))


def _slip_of_side(v: Verdict, heard: Heard) -> bool:
    """"My bishop could take on f6", where a knight of their own stands: they have the move, and mix up whose it is."""
    board, blow = scene(v)
    if blow is None or not board.is_capture(blow):
        return False
    piece = chess.piece_name(board.piece_type_at(blow.from_square))
    return any(x.illegal and x.whose == "me" and blow.to_square in x.squares and piece in heard.text[slice(*x.span)].lower() and not RETAKES.search(heard.text) for x in heard.mentions)


def _barred(v: Verdict, kinds: tuple[chess.PieceType, ...], names: Names | None) -> Fact | None:
    """A piece they name looks at the right square, but may not leave its place."""
    board, blow = scene(v)
    if blow is None or names is None:
        return None
    for square in board.attackers(board.turn, blow.to_square):
        if board.piece_type_at(square) in kinds and square != blow.from_square and (why := refused(board, square, blow.to_square, names)):
            return why
    return None


async def assess(llm: LLM, v: Verdict, heard: Heard, truth: list[Fact], *, strict: bool = False, shown: bool = False, names: Names | None = None) -> Answer:
    """`strict`: nobody has asked them yet, so only a clear answer counts. `shown`: she has told them which piece it is about."""
    got, denies = parts(v, heard.text), _denies(heard.text.replace("\u2019", "'"))
    barred = None if denies else _barred(v, got.others, names)
    said = set() if denies or names is None else hands(v, heard)
    wrong = wrong_hand(v, said, names, shown or bool(got.targets)) if said else ""
    if said:
        board, blow = scene(v)
        got = replace(got, striker=not wrong and (got.striker or blow is not None and board.piece_type_at(blow.from_square) in said))
    done = lambda verdict: Answer(verdict, got.targets, got.striker, barred, got.stray, got.safe, wrong, got.vague)  # noqa: E731
    if names and has_it(v, heard, names, shown) or not names and not denies and not wrong and (by_move(v, heard) or complete(v, heard.text, got, shown)):
        return done("found")
    if wrong:
        return done("partly" if got.targets else "other")
    if HOPED.search(heard.text.replace("\u2019", "'")):
        return done("none")
    if heard.intent in ("no_idea", "hint", "tell_me", "simpler", "feeling") and not heard.problem:
        return done("none")
    touched = bool(got.targets or got.striker) and not denies
    answer = await llm.json(SYSTEM, "TRUE ANSWER: " + " ".join(f.text for f in truth[:3]) + f"\nTHE STUDENT SAID: {heard.text}", SCHEMA, max_tokens=80)
    if answer is None:
        return done("partly" if touched else "none")
    result = {"same": "found", "part": "partly", "different": "partly" if touched else "other", "no_answer": "none"}[answer["match"]]
    if result == "found" and not (v.plain or got.striker or got.targets or by_move(v, heard) or _MATE.search(heard.text) or _BOTH.search(heard.text) or re.search(_NAMED.get(v.idea.id, r"(?!)"), heard.text, re.I)):
        result = "none"  # "maybe he just pushes something?" The model takes that for the answer, and nothing of the answer is in it
    if result == "found" and strict and not (got.striker and (got.targets or _MATE.search(heard.text) or _BOTH.search(heard.text))):
        result = "partly"
    return done(result)


_AIMED = re.compile(r"\b(?:shots?|aim\w*|line|diagonal|file|point\w*|star\w+|look\w*|ey(?:e\w*|ing)|reach\w*|see[ns]?|hit\w*|attack\w*|tak(?:e|es|en|ing)|captur\w*|grab\w*|win\w*|get\w*|open\w*|free)\b", re.I)


def finisher(v: Verdict, text: str) -> tuple[chess.PieceType, chess.Square] | None:
    """Sometimes the capture that hurts comes second: first something is lured away. They name the piece that takes in the end,
    and not the one that begins. That is a good part of the answer."""
    board, blow = scene(v)
    moves = v.reply.moves
    if v.kind == "missed" or blow is None or len(moves) < 3 or not (v.idea.ply == 2 or v.idea.id == "defender") or moves[2].to_square not in v.idea.targets:
        return None
    last = moves[2].from_square
    kind = board.piece_type_at(last)
    if kind is None or kind == board.piece_type_at(blow.from_square) or board.color_at(last) != board.turn:
        return None
    guessed = guesses(text)
    for s in _sentences(text.replace("\u2019", "'")):
        if (s in guessed or _AIMED.search(s)) and not _denies(s) and any(p.kind == kind and p.whose != "me" and last in p.squares and not _off(p, s) for p in words.read_pieces(s, board, v.board.turn)):
            return kind, last
    return None


_DOES = rf"(?:{_STRIKES}|comes?|goes|go|gets?|moves?|jumps?|reach(?:es)?|slides?|attacks?|hits?|forks?)"


def other_one(v: Verdict, text: str) -> chess.Square | None:
    """"The bishop on g4 comes to e3": a bishop does, and it is not that one. The square of the one they name, if it cannot do it."""
    board, blow = scene(v)
    text = text.replace("\u2019", "'").lower()
    if blow is None or chess.square_name(blow.from_square) in words_in(text):
        return None
    kind = chess.piece_name(board.piece_type_at(blow.from_square))
    pattern = (rf"\b(?:{kind} (?:on|from|at) (?:the )?([a-h][1-8])|([a-h][1-8])[- ]{kind})\b,? "
               rf"(?:(?:it|he|she|they|that|which|just|simply|then|now|also|can|could|will|would|is|to|and)\s+)*{_DOES}\b")
    for m in re.finditer(pattern, text):
        square = chess.parse_square(m[1] or m[2])
        if square != blow.from_square and board.piece_at(square) == board.piece_at(blow.from_square) and not any(x.from_square == square and x.to_square == blow.to_square for x in board.legal_moves):
            return square
    return None


def words_in(text: str) -> set[str]:
    return set(re.findall(r"[a-z0-9]+", text.lower()))


_FALLS_SHORT = re.compile(r"\b(?:\w+n't|not|never)\b[^.?!]{0,16}?\b(?:reach|get (?:there|to|at)|go there|see it|hit it|touch|take (?:it|that|anything)|do (?:that|it|this))\b", re.I)


def gives_up_on(v: Verdict, text: str) -> chess.PieceType | None:
    """They look at the very piece that strikes, and say that it does not get there."""
    board, blow = scene(v)
    if v.kind == "missed" or blow is None:
        return None
    kind, before = board.piece_type_at(blow.from_square), set()
    for s in _sentences(text.replace("\u2019", "'")):
        named = {p.kind for p in words.read_pieces(s, board, v.board.turn) if p.whose != "me" and blow.from_square in p.squares}
        named, before = named or (before if _AFTER_ALL_NOT.search(s) else set()), named  # "The bishop takes it. No wait, it can't do that."
        if _FALLS_SHORT.search(s) and named == {kind} and not re.search(rf"\bmy (?:own )?{chess.piece_name(kind)}\b", s, re.I):
            return kind
    return None


def by_board(v: Verdict, move: chess.Move) -> bool:
    """The student showed the reply on the board."""
    return bool(v.reply.moves) and move.to_square == v.reply.moves[0].to_square and move.from_square == v.reply.moves[0].from_square
