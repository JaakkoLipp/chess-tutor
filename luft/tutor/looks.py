"""They have found a better move and say how. Is what they looked at this time just what was missing the first time?

Then her answer is about their words: "So the second reply counted, too, this time." The diagnosis says what was missing,
these patterns say whether their sentence names it, and the lines are in compose.LINES as look_<error>. When nothing here
fits, she says nothing about it.
"""

from __future__ import annotations

import re

import chess

from luft.board.model import Verdict

# One clause tells what they did now, the next one what they did before. Only the first kind counts.
_CLAUSES = re.compile(r"(?<=[.!?;…])\s+|\s*(?:—|–|\s-\s)\s*|,?\s+(?=(?:but|because|since|instead|rather than)\b)|,\s+(?=(?:not|before|earlier)\b)|(?<!this time),?(?: and| so)?\s+(?=i (?:\w+ )?(?:did(?:n'?t| not)|had(?:n'?t| not)|never|just|only|assumed)\b)", re.I)
_BEFORE = re.compile(r"^\W*(?:(?:and|but|so|well)\W+)*before\b,?(?: that\b,?)? i\b|\b(?:(?:the first|last) time|earlier|at first|did(?:n'?t| not)|never|had(?:n'?t| not)|have(?:n'?t| not)|i was(?:n'?t| not| only| just| still| so| too| mostly)|i was (?:\w+ )?\w+ing|"
                     r"i (?:only|just) \w+(?<!check)(?<!checked)|i (?:kind of |sort of )?(?:assumed|blanked)|instead of|rather than|not (?:just|only)|i kept (?:losing|missing|staring)|somehow)\b", re.I)
_NOW = re.compile(r"\b(?:this time|now)\b", re.I)

_THEY = r"(?:he|she|they|it|anything|something|nothing|(?:his|her|their|the|\w+'s) (?:\w+ )?(?:pieces?|queen|rook|bishop|knight|pawns?|king|stuff)|(?!i\b|we\b|you\b|what\b|that\b)\w+)"
_THEIR = r"(?:his|her|their|the (?:other|opponent'?s?)|(?!it's|that's|what's|let's|there's)\w+'s)"
_CAN = r"(?:can|could|would|might|will|may)"
THEIRS = rf"\b(?:what|which|whether|if|where|how) (?:else |of {_THEIR} \w+ |all )?{_THEY}(?: \w+)? {_CAN}\b|\b{_THEY} {_CAN}(?:n'?t)? (?:\w+ ){{0,2}}(?:do|play|take|hit|reach|answer|come|get|attack|go)\b|\b{_THEIR} (?:\w+ ){{0,2}}(?:pieces?|queen|rook|bishop|knight|pawns?|king|threats?|side|moves?|repl(?:y|ies)|answers?|stuff)\b|\banything (?:was |is )?(?:attack|ey|hit|aim|lin)\w*"
SAFE = r"\b(?:safe|protect\w*|defend\w*|guard\w*|cover\w*|hang\w*|loose|hold\w*|attacked|attacking|take it(?: back)?|could take|can take)\b"
MORE = r"\bfurther\b|\bpast\b|\b(?:what|which)(?: \w+){0,2} (?:come|comes|came|happens?|happened|follows?)(?: \w+)? (?:after|next|then)\b|\bcome(?:s)? (?:after|next)\b|\bwhat (?:happens|comes)\b|\bnot stop\b|\bkeep (?:on )?looking\b|\b(?:one|a) move (?:more|further|deeper)\b|\bmore far\b|\bahead\b|\bnext move after\b|\blooked more\b|\bafter (?:that|this|it|he|she|they|i|my|\w+ takes)\b"
OTHER = rf"\b(?:what|anything|something|who|which) (?:\w+ )?else\b|\belse (?:he|she|they|\w+) {_CAN}\b|\bother (?:answers?|repl(?:y|ies)|moves?|options?|things?)\b|\bbesides\b|\binstead of (?:taking|tak|recaptur|that|the|just (?:the|that))\w*|\bnot only\b|\ball (?:the |his |her |their )?(?:checks?|captures?|pieces|moves)\b|\bwhat if\b|\bdoesn'?t (?:go|play|take)\b|\bfaster\b|\bfirst\b"

LOOKS: dict[str, str] = {
    "saw_only_own_attack": rf"{THEIRS}|{SAFE}",
    "ignored_last_move": r"\blast (?:\w+ )?move\b|\bjust (?:moved|played|went)\b|\bwhat (?:that|it|his|her|their)\b.* (?:did|does|changed|opens?|opened|attacks|attacking|hits?|hitting)\b|\bchanged\b",
    "moved_the_guard": rf"\b(?:leav\w+|left) (?:\w+ )?behind\b|\bstill (?:\w+ )?(?:guard|protect|do|hold|cover|defend)\w*|\bwhat (?:my|the) .* (?:was|is) (?:\w+ )?(?:guard|protect|do|hold|cover|defend)\w*|\b(?:old|leaving) (?:square|from)\b|\bleaving\b|{SAFE}",
    "missed_far_piece": r"\bfar\b|\bwhole (?:board|back row)\b|\ball (?:over|around|the way)\b|\bother (?:side|end)\b|\bback (?:row|rank)\b|\bway (?:over|back)\b|\bacross\b|\baround the board\b|\blong (?:line|diagonal)s?\b|\bcorners?\b",
    "answered_wrong_threat": rf"{THEIRS}",
    "stopped_early": rf"{MORE}|\ball (?:her|his|their) pieces\b|{OTHER}",
    "assumed_reply": rf"{OTHER}|{THEIRS}",
    "miscounted_exchange": r"\bcount\w*|\bhow many\b|\bwho (?:was|is) (?:\w+ )?(?:protect|attack|guard|defend)\w*|\bwhich of (?:his|her|their|my)\b",
    "lost_track_of_board": r"\bwhere\b|\bsquare by square\b|\bactually (?:there|was|is|sitting|checked|counted)\b|\b(?:what|which) (?:was|is|were) (?:actually |really )?(?:there|sitting|on)\b|\bon the board\b|\bstill (?:on|sitting|there)\b",
    "missed_in_between": rf"{OTHER}",
    "one_move_threat": rf"{MORE}|\b(?:answers?|answered|steps? away|moves? away|escape)\b",
    "attacked_alone": rf"{THEIRS}|{SAFE}|\bjoin\w*|\bhelp\w*|\bback(?:s|ed|ing)? me\b|\bback me up\b|\bsupport\w*|\bmy (?:other )?pieces\b|\bwho (?:else|was covering|was coming|is coming|comes)\b|\bwith (?:it|her|him)\b",
    "traded_without_reason": r"\bafter (?:the|that) (?:trade|swap|exchange)\b|\bleft my pieces\b|\bbetter after\b|\bleft (?:on the board|over)\b|\bgood square\b|\bwhat (?:the|that) (?:trade|swap) \w+|\bstill had\b",
    "no_aim": rf"{THEIRS}|{SAFE}|\bmy (?:king|worst|laziest)\b",
    "weakened_own_king": r"\bmy (?:own )?king\b",
    "automatic_recapture": rf"{THEIRS}|{OTHER}",
    "grabbed_material": rf"\bwhy\b|{THEIRS}|{SAFE}",
    "first_idea_only": rf"{THEIRS}|{SAFE}|\b(?:another|other|second|two|different) (?:move|idea|one|option)s?\b|\bcompar\w*",
    "relaxed_when_winning": rf"{THEIRS}|{SAFE}",
    "rushed_after_setback": rf"{THEIRS}|{SAFE}",
}
_LOOKS = {error: re.compile(pattern, re.I) for error, pattern in LOOKS.items()}

_INSTEAD = re.compile(r"\b(?:instead of|rather than|besides|without) (?:\w+ )?(?:taking|recapturing|to take|tak\w+ back)", re.I)
_OWNS = re.compile(r"\b(?:did(?:n'?t| not)|never|had(?:n'?t| not)|was(?:n'?t| not)|(?:was|were) (?:only|just|still|so|too|busy)|i (?:only|just)(?! (?:look|check|ask|count|trac|made sure))|just (?:saw|assumed|wanted|grabbed|took|blanked)|assumed|forgot|missed|before,? i(?! (?:\w+ )?(?:move|play|let|put|go|took|touch|decid|did|commit|pick)))\b", re.I)


def now(text: str) -> str:
    """The clauses that say what they did this time."""
    return " . ".join(c for c in _CLAUSES.split(text.replace("’", "'")) if c and (_NOW.search(c) or not _BEFORE.search(c)))


def missing_before(error: str, text: str, v: Verdict) -> bool:
    """Do they name just that look which the diagnosis says was missing the first time?"""
    told = now(text)
    if _LOOKS[error].search(told) or error == "missed_in_between" and _INSTEAD.search(text):
        return True
    if re.search(r"\bignor\w+|\bdid(?:n't| not)\b|\bnever\b|\bmissed\b", told, re.I) and not _NOW.search(text):  # that is what they did the first time
        return False
    squares = {chess.parse_square(s) for s in re.findall(r"\b[a-h][1-8]\b", told.lower())}
    if error == "ignored_last_move":  # they name the piece that had just moved
        return bool(v.board.move_stack) and v.board.peek().to_square in squares
    if error == "missed_far_piece":  # or the one that struck from far away
        return bool(v.reply.moves) and v.reply.moves[0].from_square in squares
    return False


# "It looked ok, so I stopped there." "Didn't look at much before." The second move holds, and they could not know that.
_NOTHING_CHECKED = re.compile(
    r"\b(?:did(?:n'?t| not)|never|without) (?:(?:really|even|actually|exactly|honestly) )*(?:look(?:ed|ing)?|check(?:ed|ing)?|think(?:ing)?|thought|go|went|going)\b[^.?!]{0,30}?\b(?:much|further|anything|hard|a lot|properly|too far|it through)\b"
    r"|\b(?:and|then|i|just) stopped (?:there|looking|thinking)\b|\b(?:just|only) (?:a )?(?:feeling|guess(?:ed|ing)?|hunch|instinct|luck)\b|\bgut\b|^\W*(?:honestly,? )?not (?:very )?much\b"
    r"|\b(?:it|that|this(?: one)?) (?:just |kind of |sort of )?(?:looked|seemed|felt) (?:ok(?:ay)?|fine|good|right|alright|natural|decent|safe|safer|better|nice)\b", re.I)
_CHECKED = re.compile(
    r"\bthis time\b|\bnow\b|\bi (?:(?:just|also|actually|really|first|then) )*(?:look(?:ed)? (?:at|for|if|where|whether|ahead|behind|around|again)|check(?:ed)?\b(?! anything)|count(?:ed)?|asked|compared|made sure|went (?:further|through|square)|played it out)\b", re.I)


def unchecked(text: str) -> bool:
    """They say how they came to the move that holds, and it was no look at the board."""
    text = text.replace("\u2019", "'")
    return bool(_NOTHING_CHECKED.search(text)) and not _CHECKED.search(text)


def owns_up(text: str) -> bool:
    """They say what they did wrong the first time, all by themselves."""
    return bool(_OWNS.search(text.replace("’", "'")))
