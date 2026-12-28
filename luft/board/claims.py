"""Does this text say anything false about the board, and does it give something away?

Everything the tutor is about to say passes through `check`. It reads each sentence into small statements ("her bishop on c4
attacks f7"), and proves every one of them on the board or finds it among the facts the writer was given. Reading is
strict: every word of a sentence about the position has to be understood. What cannot be read cannot be proven, so it is
sent back. Sentences that say nothing about the position pass.

The three parts: `_Reader` turns words into claims, `_Judge` decides claims, `_leaks` looks for what must stay secret.
"""

from __future__ import annotations

from dataclasses import dataclass

import chess

from luft.board.model import Fact, Names

# ---------------------------------------------------------------- the contract


@dataclass(frozen=True)
class Problem:
    kind: str  # false (contradicts the board), unsupported (nothing proves it), leak (gives a secret away)
    sentence: str
    why: str  # one short sentence that can be handed back to the writer


@dataclass(frozen=True)
class Context:
    """What the text may be about. Only `names` is needed; without boards every statement needs a cited fact."""

    names: Names
    now: chess.Board | None = None  # what the student sees
    before: chess.Board | None = None  # the position before the move that led to `now`
    line: tuple[chess.Board, ...] = ()  # the positions along the line that is being shown
    cited: tuple[Fact, ...] = ()  # what the writer was told
    secret: tuple[Fact, ...] = ()  # what must not be given away yet


def check(text: str, ctx: Context) -> list[Problem]:
    """Everything that is wrong with this text. An empty list means it may be said."""
    judge = _Judge(ctx)
    problems = []
    for sentence in _sentences(text):
        problems += [Problem(kind, sentence, why) for kind, why in judge.sentence(sentence)]
    return problems + _leaks(text, ctx)


# ---------------------------------------------------------------- one plain way to say each thing
#
# People say "it has nobody to look after it" and mean "it is undefended". The rewrites below bring such phrases to a few
# plain words before the reader sees them, so that the grammar can stay small. Order matters.


def _set(text: str) -> frozenset[str]:
    return frozenset(text.split())


_LETTER = {"K": "king", "Q": "queen", "R": "rook", "B": "bishop", "N": "knight"}
_SAN = re.compile(r"(?<![\w-])([KQRBN])([a-h]?[1-8]?)(x?)([a-h][1-8])([+#]?)(?!\w)")
_COVER = r"(?:protection|defen[cs]e|defenders?|protectors?|guards?|cover|support|backup|back-up|bodyguards?|friends?|help|helpers?|company)"
_KIND = r"(?:pawn|knight|bishop|rook|queen|king|piece)"
_REWRITE: tuple[tuple[re.Pattern, str], ...] = tuple((re.compile(p), new) for p, new in (
    # contractions
    (r"\bcannot\b|\bcan't\b", "can not"), (r"\bwon't\b", "will not"), (r"n't\b", " not"), (r"'re\b", " are"), (r"'ve\b", " have"), (r"'ll\b", " will"),
    (r"\bi'm\b", "i am"), (r"\blet's\b", "let us"), (r"'d\b", " would"),
    (r"\b(it|that|this|there|here|what|who|where|how|he|she|nothing|nobody|everything|something|which|one|when)'s\b", r"\1 is"),
    (r"\b(foe|black|white)'s (?=(?:still |now |just |already |not |also )*(?:(?!king\b)\w+ing|about|to move|in|on|up|down|got|been|there|here|better|worse)\b)", r"\1 is "),
    (r"\byou (?:have )?got (?=(?:a|an|the|two|three|four|five|six|no|one)\b)", "you have "), (r"\b(has|have) got\b", r"\1"),
    # spelling and compounds
    (r"\b([a-h])[- ](file|pawn|rook)(s?)\b", r"\1-\2\3"), (r"\b([a-h][1-8])-(pawn|knight|bishop|rook|queen|king|square)\b", r"\1 \2"), (r"\bback[- ](?:rank|row)\b", "back-rank"),
    (r"\b(light|dark|white|black)[- ]square[ds]?\b", r"\1-squared"), (r"\bking[- ]side\b", "kingside"), (r"\bqueen[- ]side\b", "queenside"), (r"\bcenter\b", "centre"), (r"\bcheck ?mate(d|s)?\b", r"mate\1"),
    (r"\bdefense\b", "defence"), (r"\bun-?(?:protected|guarded|supported|covered|attended|watched)\b|\bdefen[cs]eless\b", "undefended"), (r"\banymore\b|\bany longer\b", "any more"), (r"\bno more\b(?! than)", "not any more"),
    # nobody, nothing
    (r"\b(?:nobody|no one|no-one|not (?:one|a single) (?:piece|thing|man)|none of (?:them|these|those)|nothing else|nothing at all|no other piece|no piece|none of (?:your|her|his|their|foe's|black's|white's) (?:other )?(?:pieces|men))\b", "nothing"),
    # time
    (r"\b(?:right now|at the moment|at this moment|for the moment|for now|as things stand|at present|just now|as it stands|as we speak|currently|today|by now)\b", "now"),
    (r"\bnot any more\b|\bnot now\b(?=[.,!]|$)", "no-longer"), (r"\bno longer\b", "no-longer"), (r"\b(?:a (?:move|moment|minute|second) ago|a move earlier|one move ago)\b", "before-now"),
    (r"\bat the same time\b|\bsimultaneously\b|\bin one go\b|\ball at once\b|\bboth at once\b|\bat once\b|\bin a single move\b|\bat a stroke\b", "together"),
    (r"\bas well as\b|\balong with\b|\btogether with\b|\band also\b|\bplus\b|\bnot to mention\b", "and"), (r"\bas well\b|\bto boot\b", "too"),
    # places
    (r"\bin front of\b|\bahead of\b(?= (?:your|her|his|their|the|foe's|it)\b)", "in-front-of"), (r"\b(?:right |just )?(?:next to|beside|alongside)\b", "beside"), (r"\bin between\b", "between"),
    (r"\binstead of\b|\brather than\b", "instead-of"), (r"\bout of the way\b", "away"), (r"\b(?:in|on) the (?:centre|middle)(?: of the board)?\b", "in-the-centre"), (r"\bin the corner\b", "in-the-corner"),
    (r"\bon the (?:edge|rim|side)(?: of the board)?\b", "on-the-rim"), (r"\bon the board\b|\bon this board\b", ""),
    # protection
    (r"\b(?:is|are|was|were) (?:left |standing |sitting |all |quite |completely )*(?:alone|on (?:its|her|his) own|by (?:itself|herself|himself)|home alone)\b", "is undefended"),
    (r"\b(?:with|and|has|have) (?:nothing|not a soul) (?:there |around |nearby |left )?(?:defending|protecting|guarding|covering|supporting|behind|to (?:defend|protect|guard|cover|support)|holding|looking after|watching over) (?:it|her|him|them)(?: up)?\b", "undefended"),
    (r"\b(?:without|with no|with zero|with not) (?:a |any |a single |one )?(?:other )?(?:piece of )?" + _COVER + r"(?: at all| of any kind| in sight| nearby| around| behind it| whatsoever)?\b", "undefended"),
    (r"\b(has|have|gets?|enjoys?) (?:absolutely |still )?(?:no|zero|not a|not a single|not any) (?:single )?(?:piece of )?" + _COVER + r"(?: at all| of any kind| in sight| nearby| around| whatsoever)?\b(?! (?:on|at|but|except|other))", "is undefended"),
    (r"\b(?:had) (?:no|zero|not a single) " + _COVER + r"\b", "was undefended"), (r"\b(?:do|does) not have (?:a|any|a single|one) (?:single )?" + _COVER + r"(?: at all)?\b", "is undefended"),
    (r"\b(?:has|have|enjoys?) (?:some |good |enough |proper )?(?:protection|cover|support|backup)\b(?! from)", "is defended"),
    (r"\b(defended|protected|guarded|covered|supported) (?:exactly )?(?:no times|zero times|not once|by nothing)\b", "undefended"), (r"\battacked (?:no times|zero times|not once)\b", "not attacked"),
    (r"\bunattacked\b", "not attacked"), (r"\b(?:protected|defended) by (?:one|a single) (?:piece|defender)\b", "defended once"), (r"\battacked by (?:one|a single) piece\b", "attacked once"),
    (r"\b(defended|protected|guarded|covered|supported) by (two|three|four|five) (?:of (?:your|her|his|their|foe's) )?(?:pieces|defenders|things)\b", r"defended \2 times"),
    (r"\battacked by (two|three|four|five) (?:of (?:your|her|his|their|foe's) )?(?:pieces|attackers|things)\b", r"attacked \1 times"), (r"\btwo times\b", "twice"), (r"\bone time\b", "once"),
    # attack
    (r"\b(?:under|in) (?:direct |heavy )?(?:attack|fire|the line of fire|the firing line|pressure)\b|\bin (?:the|its|her|his) (?:sights|crosshairs)\b", "attacked"),
    (r"\b(?:has|have|keeps?|got) (?:its|her|his|their|your|an|one|both|a) (?:sharp |watchful |close |careful )?eyes? (?:firmly |squarely |already )?on\b", "eyes"), (r"\bwith (?:its|her|his|their|an|one) eyes? on\b", "eyeing"),
    (r"\b(look|star|glar|gaz|point|aim)(s|es|ed|ing|e)? (?:(?:straight|right|directly|down|hard|across|over|back|up|squarely|quietly|longingly|sideways|the (?:board|file|diagonal)) )*(?:at|towards|toward|on)\b", r"\1\2@at"),
    (r"\b(?:put|keep)(s|ting|ing)? (?:the |some |more |real )?pressure on\b", r"attack\1"), (r"\bbear(s|ing)? down on\b|\blean(s|ing)? on\b|\bpress(?:es|ing)? on\b|\btak(?:es|e|ing) aim at\b|\bgo(?:es|ing) after\b", "eyes"),
    (r"\btakes? a (?:look|shot|swing) at\b", "eyes"),
    # for free
    (r"\b(?:for free|for nothing|free of charge|at no cost|without giving anything back)\b", "for-free"), (r"\b(?:there |just |simply )?(?:for the taking|up for grabs|there to be taken|free to take|en prise|free for the taking)\b", "hanging"),
    # checks
    (r"\b(?:giv|deliver|play|announc)(e|es|ing|s|ed)? (?:a |another )?(check|mate)\b", r"\2-give\1"), (r"\bgave (?:a )?(check|mate)\b", r"\1-gived"), (r"\bsay(s|ing)? (check|mate)\b", r"\2-give\1"),
    (r"\b(?:with|and it is|and that is|which is|that is|it is) (?:also |a |again a |once again )?(check|mate)\b", r"with-\1"), (r"\b(?:with (?:a )?|comes? with |and |, )(check|mate)(?= ?[.,;:!?\u2014]| again| and| on|$)", r" with-\1"),
    (r"\bmate in (?:one|1)(?: move)?\b", "mate-in-1"), (r"\bmate in (?:two|2)(?: moves)?\b", "mate-in-2"), (r"\bmate in (?:three|3)(?: moves)?\b", "mate-in-3"), (r"\bmate in (?:four|4)(?: moves)?\b", "mate-in-4"),
    # squares for a king
    (r"\b(?:to (?:go|run|step|move|escape|flee|walk|turn|hide)(?: to)?|to choose from|left(?: to (?:go|run)(?: to)?)?|available|of its own|it can (?:go|step|move|run) to|where it can go|for (?:it|the king))\b(?=[ .,;:!?\u2014]*(?:$|[.,;:!?\u2014]|and\b|so\b|but\b|now\b|which\b|that\b))", "free-squares"),
    (r"\b(?:no|not a single|without a|not one) (?:safe |good |free |legal )*(?:square|squares|place|places|way out|move|moves|field)(?: free-squares)?\b", "no-squares"), (r"\b(?:nowhere|not anywhere)(?: (?:to (?:go|run|hide|turn)|safe|left|free-squares|at all))*\b", "no-squares"),
    # fillers that say nothing about the board
    (r"\b(?:from )?(?:one|1) to (?:ten|10)\b", "somehow"), (r"\b(?:last|past) half[- ](?:a )?minute\b", "last while"), (r"\bof course\b|\bin fact\b|\bas it happens\b|\bas you (?:say|said)\b|\bby the way\b|\bso to speak\b|\bif you like\b|\bmind you\b|\bto be (?:fair|honest|precise|exact)\b", ""),
    (r"\b(?:just |simply |still |quietly |politely |happily |only )*(?:sitting|standing|waiting|resting|lying) (?=(?:there|here)\b)", ""), (r"\s+", " "),
))
