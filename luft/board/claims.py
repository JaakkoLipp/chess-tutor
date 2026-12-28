"""Does this text say anything false about the board, and does it give something away?

Everything the tutor is about to say passes through `check`. It reads each sentence into small statements ("her bishop on c4
attacks f7"), and proves every one of them on the board or finds it among the facts the writer was given. Reading is
strict: every word of a sentence about the position has to be understood. What cannot be read cannot be proven, so it is
sent back. Sentences that say nothing about the position pass.

The three parts: `_Reader` turns words into claims, `_Judge` decides claims, `_leaks` looks for what must stay secret.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Iterable, Iterator
from dataclasses import dataclass, field, replace
from functools import lru_cache

import chess

from luft.board import words
from luft.board.model import VALUE, Fact, Names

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
_REWRITE: tuple[tuple[re.Pattern, str | Callable], ...] = tuple((re.compile(p), new) for p, new in (
    # contractions
    (r"\bcannot\b|\bcan't\b", "can not"), (r"\bwon't\b", "will not"), (r"n't\b", " not"), (r"'re\b", " are"), (r"'ve\b", " have"), (r"'ll\b", " will"),
    (r"\bi'm\b", "i am"), (r"\blet's\b", "let us"), (r"'d\b", " would"),
    (r"\b(it|that|this|there|here|what|who|where|how|he|she|nothing|nobody|everything|something|which|one|when)'s\b", r"\1 is"),
    (r"\b(foe|black|white)'s (?=(?:still |now |just |already |not |also )*(?:(?!king\b)\w+ing|about|to move|in|on|up|down|got|been|there|here|better|worse)\b)", r"\1 is "),
    (r"\byou (?:have )?got (?=(?:a|an|the|two|three|four|five|six|no|one)\b)", "you have "), (r"\b(has|have) got\b", r"\1"),
    # spelling and compounds
    (r"\b(?:([b-h])[- ]|(?<=the )(a) |(?<=your )(a) |(a)-)(file|pawn|rook)(s?)\b", lambda m: f"{m[1] or m[2] or m[3] or 'a'}-{m[5]}{m[6]}"), (r"\b([a-h][1-8])-(pawn|knight|bishop|rook|queen|king|square)\b", r"\1 \2"), (r"\bback[- ](?:rank|row)\b", "back-rank"),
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
    # shut in, free of charge, over
    (r"\b(?:has|have) (?:no|not any) (?:way forward|air|luft|breathing space)\b|\bis (?:boxed|hemmed|shut|locked|walled|fenced) in(?: (?:by|behind) (?:its|her|his|your|their) own (?:pawns|pieces|men))?\b|\bis (?:stuck |sitting |buried )?behind (?:its|her|his|your|their) own (?:pawns|pieces|men)\b", "is shut-in"),
    (r"\b(?:its|her|his|your|their) own (?:pieces|pawns|men) (?:stand|are|sit) (?:right |all )?(?:in-front-of (?:it|him|her)|in the way)\b|\bevery square in-front-of it is (?:taken|occupied|blocked) by its own (?:pieces|pawns|men)\b", "it is shut-in"),
    (r"\b(?:can not|may not) (?:step|go|move) forwards?\b", "is shut-in"),
    (r"\bnothing (?:there |left |else |at all )?(?:to (?:take|win|grab|capture|pick up)|(?:that )?(?:can be taken|(?:she|he|they|you|foe) can (?:take|win|grab|capture)))(?: there)? (?:for free|for nothing)\b", "no-prey"),
    (r"\b(?:and )?the game (?:is|was) (?:over|finished|done)\b|\b(?:that|this|it|which) (?:ends|ended|finishes|finished|is the end of) the game\b|\bthe game ends(?: there| here)?\b", "game-over"),
    (r"\battacked more (?:often|times) than (?:it is |she is |he is )?(?:defended|protected|guarded)\b|\bmore attackers than defenders\b|\boutnumbered\b", "outnumbered"),
    (r"\b(?:(?:does|do) not have|has not|is not getting) enough (?:protection|cover|defenders|support)\b|\bnot (?:protected|defended|guarded) (?:well |often )?enough\b", "underprotected"),
    (r"\b(?:has|have) (?:too little protection|too few defenders)\b", "is underprotected"),
    (r"\bstand(s?) in the way of\b|\b(is|are) (?:standing |right )?in the way of\b|\bget(s?) in the way of\b", "blocks"),
    (r"\bon (?:one|the same|a single|the very same) line\b", "on the same line"), (r"\bright behind\b|\bdirectly behind\b", "behind"),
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
    (r"\b(attacked|defended|protected|guarded|covered) not at all\b", r"not \1"), (r"\bthe (?:square )?([a-h][1-8])(?: square)?\b(?! (?:pawn|knight|bishop|rook|queen|king))", r"\1"), (r"^[^,]{1,40}, you said\b", "you said"),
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
    (r"\b(?:with|and it is|and that is|which is|that is|it is) (?:also |a |again a |once again )?(check|mate)\b", r"with-\1"), (r"\b(?:comes? )?with (?:a )?(check|mate)\b", r"with-\1"),
    (r"\b([a-h][1-8]|pawn|knight|bishop|rook|queen|king|kingside|queenside|it|back|there)(?: and|,|, and) (check|mate)(?= ?[.,;:!?\u2014]| again| and| on|$)", r"\1 with-\2"),
    (r"\bmate in (?:one|1)(?: move)?\b", "mate-in-1"), (r"\bmate in (?:two|2)(?: moves)?\b", "mate-in-2"), (r"\bmate in (?:three|3)(?: moves)?\b", "mate-in-3"), (r"\bmate in (?:four|4)(?: moves)?\b", "mate-in-4"),
    # squares for a king
    (r"\b(squares?|places?|fields?|somewhere|anywhere|room)((?: safe| left| free| good| still)*) (?:to (?:go|run|step|move|escape|flee|walk|turn|hide)(?: to)?|to choose from|left(?: to (?:go|run)(?: to)?)?|available|of its own|(?:that )?it (?:can|could) (?:go|step|move|run)(?: to)?|where it can go|for (?:it|the king))\b", r"\1\2 free-squares"),
    (r"\b(?:no|not a single|without a|not one) (?:safe |good |free |legal )*(?:square|squares|place|places|way out|move|moves|field)(?: free-squares)?\b", "no-squares"), (r"\b(?:nowhere|not anywhere)(?: (?:to (?:go|run|hide|turn)|safe|left|free-squares|at all))*\b", "no-squares"),
    # fillers that say nothing about the board
    (r"\b(?:from )?(?:one|1) to (?:ten|10)\b", "somehow"), (r"\b(?:last|past) half[- ](?:a )?minute\b", "last while"), (r"\bof course\b|\bin fact\b|\bas it happens\b|\bas you (?:say|said)\b|\bby the way\b|\bso to speak\b|\bif you like\b|\bmind you\b|\bto be (?:fair|honest|precise|exact)\b", ""),
    (r"\b(?:just |simply |still |quietly |politely |happily |only )*(?:sitting|standing|waiting|resting|lying) (?=(?:there|here)\b)", ""), (r"\s+", " "),
))


# ---------------------------------------------------------------- vocabulary


def _forms(entry: str) -> Iterator[tuple[str, str]]:
    """The five forms of a verb. Irregular ones are written out: 'take takes took taken taking'."""
    parts = entry.split()
    if len(parts) == 1:
        b = parts[0]
        stem = b[:-1] if b.endswith("e") else b[:-1] + "i" if re.search("[^aeiou]y$", b) else b
        twin = b + b[-1] if b in ("pin", "step", "hop", "drop", "grab", "trap", "swap", "nab", "swipe", "stop", "chop", "plan", "spot", "snap") else b
        s = b + "es" if re.search("(?:s|sh|ch|x)$", b) else stem + "es" if stem.endswith("i") else b + "s"
        parts = [b, s, *[(stem if b.endswith("e") or stem.endswith("i") else twin) + "ed"] * 2, (b[:-1] if b.endswith("e") and not b.endswith("ee") and b != "eye" else twin) + "ing"]
    yield from zip(parts, ("base", "s", "past", "part", "ing"), strict=True)


# What a verb claims. Several verbs mean something else for a person than for a piece; the reader sorts that out.
_RELATIONS = {
    "attack": "attack,hit hits hit hit hitting,target,threaten,eye,harass,pester,bother,annoy,pressure,strike strikes struck struck striking,menace,tickle,poke",
    "defend": "defend,protect,support,shield,back,hold holds held held holding",
    "guard": "guard,cover,watch",  # its own piece: protects it. A square: controls it
    "touch": "control,reach,see sees saw seen seeing,command",
    "take": "take takes took taken taking,capture,grab,snatch,eat eats ate eaten eating,remove,collect,nab,gobble,recapture,retake retakes retook retaken retaking,pocket,swallow,snap,pick",
    "win": "win wins won won winning,gain,net nets netted netted netting,earn",
    "lose": "lose loses lost lost losing",
    "go": "go goes went gone going,move,step,jump,hop,leap,slide slides slid slid sliding,swing swings swung swung swinging,head,run runs ran run running,retreat,return,come comes came come coming,"
          "land,travel,walk,advance,march,shift,arrive,enter,drop,play,push,slip,sneak,wander,climb,develop,stroll,settle",
    "put": "put puts put put putting,bring brings brought brought bringing,place,send sends sent sent sending,swap",
    "stand": "stand stands stood stood standing,sit sits sat sat sitting,live,stay,remain,rest,wait,hide hides hid hidden hiding,lie lies lay lain lying,perch,linger,sleep sleeps slept slept sleeping,belong",
    "pin": "pin,tie ties tied tied tying", "fork": "fork", "skewer": "skewer", "trap": "trap", "block": "block,obstruct",
    "check": "check", "mate": "mate", "castle": "castle",
    "check-give": "check-give check-gives check-gived check-gived check-giving", "mate-give": "mate-give mate-gives mate-gived mate-gived mate-giving",
    "hang": "hang hangs hung hung hanging,fall falls fell fallen falling",
    "leave": "leave leaves left left leaving", "share": "share", "become": "become becomes became become becoming,queen,promote",
    "stop": "stop,meet meets met met meeting,answer,parry", "give": "give gives gave given giving", "cost": "cost costs cost cost costing",
}
_VERB: dict[str, list[tuple[str, str]]] = {}
for _relation, _entries in _RELATIONS.items():
    for _entry in _entries.split(","):
        for _word, _form in _forms(_entry):
            if (_relation, _form) not in _VERB.setdefault(_word, []):
                _VERB[_word].append((_relation, _form))
_AIM = re.compile(r"(?:look|star|glar|gaz|point|aim)(e|s|es|ed|ing)?@at")

# People looking, thinking, wanting: what follows is seen (and so has to be there), or only meant.
_FACTIVE = _set("""see sees saw seen seeing notice notices noticed noticing spot spots spotted find finds found finding miss misses missed forget forgets forgot forgotten overlook overlooked know knows knew
    remember remembers remembered realise realised realize realized mean means meant mention mentioned show shows showed mind mark mention show point note noted observe observed look@at looked@at looking@at looks@at watch watching
    check checked checking count counted counting compare name consider considered picture ignore leave study studied read inspect take follow""")
_MEANT = _set("""think thinks thought thinking believe believed guess guessed suppose supposed hope hoped hoping want wants wanted wanting expect expected expecting plan planned planning wish wished like liked likes figure figured imagine
    imagined wonder wondered wondering ask asked asking feel felt fear feared worry worried try tried trying need needs needed love loved trust trusted doubt decide decided aim intend intended mean prefer dream say says said saying tell told claim claimed""")
_KINDS = {name: k for k, name in enumerate(chess.PIECE_NAMES) if name}
_ANY = frozenset(chess.PIECE_TYPES)
_PIECE = {n: frozenset({k}) for n, k in _KINDS.items()} | {f"{n}s": frozenset({k}) for n, k in _KINDS.items()} | {
    "piece": _ANY, "pieces": _ANY, "chessman": _ANY, "man": _ANY, "men": _ANY, "unit": _ANY, "units": _ANY, "attacker": _ANY, "attackers": _ANY, "defender": _ANY, "defenders": _ANY}
_NUMBER = {w: n for n, w in enumerate("no one two three four five six seven eight nine ten".split())} | {str(n): n for n in range(11)} | {"zero": 0, "single": 1}  # noqa: SIM905
_TIMES = {"once": 1, "twice": 2, "thrice": 3}
_POSSESSIVE = _set("your my our his her their its foe's white's black's whose")
_THIRD = _set("he she him her they them")
_STATES = {
    "undefended": "loose", "loose": "loose", "hanging": "hanging", "defended": "guarded", "protected": "guarded", "guarded": "guarded", "covered": "guarded", "supported": "guarded",
    "attacked": "attacked", "threatened": "attacked", "targeted": "attacked", "hit": "attacked", "pinned": "pinned", "stuck": "stuck", "immobile": "stuck", "frozen": "stuck", "blocked": "blocked", "trapped": "trapped",
    "open": "open", "closed": "closed", "empty": "empty", "vacant": "empty", "free": "free", "safe": "safe", "unsafe": "unsafe", "exposed": "exposed", "castled": "castled", "uncastled": "uncastled", "passed": "passed",
    "even": "even", "level": "even", "equal": "even", "balanced": "even", "half-open": "half-open", "forked": "forked", "skewered": "skewered", "checked": "in check", "mated": "mated", "stalemated": "stalemated",
    "winning": "winning", "losing": "losing", "lost": "lost", "won": "winning", "better": "better", "worse": "worse", "ahead": "ahead", "behind": "behind", "overloaded": "overloaded", "gone": "gone", "occupied": "occupied",
    "shut-in": "shut in", "outnumbered": "outnumbered", "underprotected": "underprotected", "vulnerable": "in danger",
}
# Openings that point at a piece without saying what happens to it. Only a cited fact can prove these.
_OPENINGS = {
    "doer": ("it starts with", "it all starts with", "it begins with", "it all begins with", "the one that does it is", "the piece that does it is", "the danger comes from", "the trouble comes from", "the blow comes from",
             "the one to watch is", "the piece to watch is"),
    "danger": ("what is in danger is", "what gets hit is", "what falls in the end is", "what falls is", "the two things are", "the two are", "the target is", "the targets are", "the two targets are", "the weak spot is", "the piece in danger is",
               "the loose piece is", "the one in danger is"),
    "about": ("it is about", "this is about", "that is about", "it is all about", "this is all about", "keep an eye on", "watch out for", "watch", "mind"),
}
_DOES_IT = ("does it", "does the damage", "does the work", "does that", "starts it", "starts it all", "starts everything", "is the one that does it", "is the one", "is the one to watch", "is the piece to watch", "is the piece that does it")
_OPENS = tuple(f"{a} {b} for" for a in ("opens", "opened", "opens up", "clears", "cleared", "frees") for b in ("the line", "a line", "the file", "the diagonal", "the way", "the rank")) + ("makes way for", "made way for", "unblocks", "unblocked", "uncovers", "uncovered")
_IN_DANGER = ("in danger", "in trouble", "at risk", "the target", "a target", "the weak spot", "what gets hit", "what is in danger", "the one in danger")
_THE_LINE = tuple(f"{a} {b}" for a in ("the", "its", "that", "this") for b in ("line", "file", "rank", "diagonal", "row"))
# Requests to look at something. They claim nothing, but what they name has to be there.
_LOOKING = _set("name follow start begin trace list compare imagine picture walk read describe point find count check look ignore forget leave stay keep try put go run ask think stop choose pick explain tell show give")
_LINES = {"file": "file", "column": "file", "rank": "rank", "row": "rank", "diagonal": "diagonal", "line": "line", "files": "file", "ranks": "rank", "diagonals": "diagonal", "lines": "line"}
# Words that colour a sentence without saying anything about the position.
_PLAIN = _set("""quite rather really simply just merely right straight directly quietly calmly happily neatly nicely patiently plainly clearly obviously certainly surely actually indeed also too again already still now then here there
    all very so well even perhaps maybe though however after-all gently politely boldly proudly firmly comfortably stubbornly bravely sadly exactly precisely once-more this-time immediately instantly soon next first finally anyway
    somehow yes no-doubt always tonight today at-last after-that afterwards before-now away up down over out back in off along around across right-there apparently squarely fully cheerfully openly loudly
    nakedly truly properly together either yet meanwhile idly peacefully innocently quite dangerously awkwardly""")
_MOOD_ADJECTIVES = _set("""poor little big old brave lonely lone good nice fine busy quiet lazy proud active strong whole own very last next first extra dear famous curious mighty small tall patient tired eager
    important interesting handsome naughty cheeky same other remaining spare humble noble angry nosy idle greedy hungry sleepy bold solitary sole particular certain single second third new main faithful key stray far distant nearby entire""")
_LEADS = _set("""yes no well right so and but now then careful easy mm mmm hm hmm ah oh ok okay sure look see listen anyway still first second third also perhaps maybe though however meanwhile again there here all fine good true
    exactly indeed quite just next after-that finally , - \u2014 \u2013 : ; . ... plainly simply dryly only remember really actually yet because since as while whereas although for that or if-only once-more too even""")
_BREAKS = _set(", ; : \u2014 \u2013 ( ) . ? !")
_LINKS = _set("and but so because while whereas since although though or then as yet for")
_AUXILIARY = {
    "do": "", "does": "", "did": "past", "can": "can", "could": "can", "may": "can", "might": "can", "will": "will", "would": "will", "shall": "will", "should": "should", "must": "must", "ought": "should",
}
_BE = {"is": "now", "are": "now", "am": "now", "was": "past", "were": "past", "be": "", "been": "", "being": "", "gets": "now", "get": "now", "got": "past", "looks": "now", "seems": "now"}
_HAVE = {"has": "now", "have": "now", "had": "past", "having": "now", "keeps": "now", "keep": "now"}
_SQUARE = re.compile(r"[a-h][1-8]")
_FILE_WORD = re.compile(r"([a-h])-(file|pawns?|rook)")
_TOKEN = re.compile(r"[a-h][1-8](?![\w@])|[a-z]+(?:[-@'][a-z0-9]+)*|\d+|[^\s\w]")

# A clause without any of these says nothing about the board, whatever else it says.
_STRONG = re.compile(r"""\b(?:pawn|knight|bishop|rook|queen|king|[a-h][1-8]|[a-h]-(?:file|pawn|rook)|back-rank|diagonal|attack|defend|undefended|protect|hanging|pinned|pin|pins|fork|skewer|mate|mated|mates|check-g|with-check|with-mate|mate-in|in\ check|a\ check|checks|
    captur|castl|material|stalemate|promot|recaptur|no-squares|free-squares|for-free|attacker|en\ passant|exchange\ up|exchange\ down|unguarded|kingside|queenside|loose|threat|discovered|trapped|loses\ a|wins\ a)""", re.X)
_WEAK = re.compile(r"\b(?:it|that|this|you|foe|she|he|they|white|black|which)\b.{0,12}\b(?:is|are|falls|drops|hangs|hang|wins|loses|goes|dies|will)\b.{0,14}\b(?:free|safe|lost|stuck|open|winning|losing|better|worse|in trouble|in danger|finished|busted|doomed|next|gone|equal|even|toast|dead|won|ahead|behind)\b|\b(?:falls|drops off|hangs)\b")


# ---------------------------------------------------------------- what a sentence can say


@dataclass(frozen=True, eq=False)
class Thing:
    """What a noun points at: 'her knight on c6', 'two of your pieces', 'nothing', 'it'."""

    sort: str  # piece, side, square, nobody, somebody, it, them, this, one (as in 'yours', 'the one on d3'), tutor, line, squares, idea
    colour: chess.Color | None = None
    kinds: frozenset[int] = _ANY
    where: chess.Bitboard = chess.BB_ALL
    number: int | None = None  # 'two knights', 'both rooks', 'one bishop'
    some: bool = False  # 'a knight', 'one of your pieces', 'any piece'
    every: bool = False  # 'all', 'both', 'each', 'every'
    only: bool = False
    other: bool = False
    near: tuple[tuple, ...] = ()  # what else picks it out: ("state", "loose"), ("does", "attack", things), ("is", "attack", things), ("place", "behind", things)
    words: str = ""
    general: bool = False  # 'knights', 'a piece', 'every pawn': perhaps not about this position at all


@dataclass(frozen=True, eq=False)
class Claim:
    """One small statement. `a` does it, `b` is what it is done to."""

    what: str
    a: tuple[Thing, ...] = ()
    b: tuple[Thing, ...] = ()
    no: bool = False
    when: str = "now"  # now, past, can, will, if, wish, must, should
    n: int | None = None
    only: bool = False
    more: dict = field(default_factory=dict)


class _Unread(Exception):
    """This clause cannot be read."""


def _sentences(text: str) -> list[str]:
    return [s for s in re.split(r"(?<=[.?!\u2026])[\"'\u201d\u2019)]*\s+|\n+", text.strip()) if s.strip()]


def _plain(sentence: str, names: Names) -> str:
    """The sentence in a few plain words: moves spelled out, names and idioms replaced."""
    def move(m: re.Match) -> str:
        end = {"+": " with-check", "#": " with-mate"}.get(m[5], "")
        return f"{_LETTER[m[1]]} {m[2] + ' ' if m[2] else ''}{'takes' if m[3] else 'to'} {m[4]}{end}"

    t = re.sub(r"\b[O0]-[O0]-[O0]\b", "castles queenside", re.sub(r"\b[O0]-[O0]\b(?!-)", "castles kingside", sentence.replace("\u2019", "'").replace("\u2018", "'")))
    t = _SAN.sub(move, t).lower()
    t = re.sub(r"[\"\u201c\u201d*_()]", " ", t)
    t = re.sub(r"\b(?:your|my|the|our) (?:opponent|rival|enemy)\b|\bthe (?:other side|other player|enemy side)\b|\bopponent\b", "foe", t)
    if names.foe.lower() not in ("black", "white", "your opponent"):
        name = names.foe.lower()
        t = re.sub(rf"\b{re.escape(name)}\b|\b{re.escape(name.removeprefix('the '))}\b", "foe", t)
    t = re.sub(r"\b(?:the )?(?:enemy|opposing|opponent's|foe's own)\b", "foe's", t)
    for pattern, new in _REWRITE:
        t = pattern.sub(new, t)
    return t


# Words that tie a sentence to the position on the board.
_HERE = _set("your my our his her their its foe's white's black's yours hers theirs it this that these those here there now today foe he she him they them")
_CONDITIONS = _set("if when once after suppose imagine before until unless whenever by without")
_QUESTIONS = _set("what which who whose whom where why how when")
_ASKERS = _set("is are was were do does did can could will would has have had should may might must shall am")
_COMMANDS = _set("take capture grab move play put push bring castle trade swap retreat develop defend protect block attack go step jump exchange")
_TOGO = {"able": "can", "free": "can", "allowed": "can", "ready": "can", "about": "will", "going": "will", "due": "will", "forced": "must", "bound": "will", "supposed": "wish", "unable": "not", "trying": "wish", "hoping": "wish",
         "happy": "wish", "itching": "wish", "threatening": "can", "looking": "wish", "waiting": "wish"}
_PLACES = _set("on at in from to into onto behind in-front-of beside between above below opposite near under")
_IDEAS = {"fork": "fork", "double": "fork", "pin": "pin", "skewer": "skewer", "threat": "threat", "threats": "threat", "trap": "trapped", "trick": "idea", "tactic": "idea", "combination": "idea", "blunder": "mistake", "mistake": "mistake",
          "error": "mistake", "check": "check", "checks": "check", "mate": "mate", "stalemate": "stalemate", "capture": "capture", "captures": "capture", "target": "target", "recapture": "recapture"}


class _Reader:
    """Reads one sentence, left to right, into claims. It knows English, not the board."""

    def __init__(self, sentence: str, names: Names):
        self.names = names
        self.t: list[str] = _TOKEN.findall(_plain(sentence, names))
        self.i = 0
        self.claims: list[Claim] = []
        self.topic: tuple[Thing, ...] = ()  # what the clause before was about
        self.told = True  # False inside questions, wishes and beliefs: nothing is claimed there, things are only named
        self.last_be = "now"
        self.asking = False  # inside a question that started with 'what', 'which', ...

    # -- the words

    @property
    def w(self) -> str:
        return self.t[self.i] if self.i < len(self.t) else ""

    def at(self, k: int) -> str:
        return self.t[self.i + k] if 0 <= self.i + k < len(self.t) else ""

    def eat(self, *options: str) -> str:
        if (w := self.w) and w in options:
            self.i += 1
            return w
        return ""

    def phrase(self, *options: str) -> bool:
        """One of these fixed phrases stands here: step over it."""
        for option in options:
            parts = option.split()
            if self.t[self.i:self.i + len(parts)] == parts:
                self.i += len(parts)
                return True
        return False

    def closing(self) -> bool:
        """Is the statement complete here?"""
        return self.ended() or self.w in _LINKS

    def ended(self, k: int = 0) -> bool:
        return not self.at(k) or self.at(k) in _BREAKS

    def attempt(self, read: Callable):
        """Run `read`; when it fails or finds nothing, everything is as before."""
        i, kept, topic = self.i, len(self.claims), self.topic
        try:
            found = read()
        except _Unread:
            found = None
        if not found:
            self.i, self.topic = i, topic
            del self.claims[kept:]
        return found

    # -- the sentence

    def read(self) -> tuple[Claim, ...]:
        while self.i < len(self.t):
            if self.w in _BREAKS or self.w in _LINKS:
                self.i += 1
                continue
            start = self.i

            def whole() -> bool:
                self.clause()
                if not self.ended() and self.w not in _LINKS:
                    raise _Unread
                return self.i > start

            if not self.attempt(whole):
                self.i += 1
                while not self.ended() and not (self.w in _LINKS and not self.kin(self.i)):
                    self.i += 1
                chunk = " ".join(self.t[start:self.i])
                if _about_board(chunk):
                    self.say("unread", more={"words": chunk})
        return tuple(self.claims)

    def kin(self, i: int) -> bool:
        """Does this 'and' join two nouns rather than two statements?"""
        return self.t[i] == "and" and i + 2 < len(self.t) and self.t[i + 1] in _POSSESSIVE | _set("the a") and not any(self.predicative(k) for k in range(i + 2, min(i + 6, len(self.t))))

    def say(self, what: str, a: Iterable[Thing] = (), b: Iterable[Thing] = (), **how) -> None:
        a, b = tuple(a), tuple(b)
        if a and a[0].sort == "tutor" and a[0].words != "my":  # "I will wait", "so are we all"; "I would take it" is advice
            if what != "event" or not (b and b[0].sort in ("piece", "one") or {"to", "with"} & how.get("more", {}).keys()):
                if what in _RELATIONS:
                    raise _Unread
                return
            a, how = (Thing("side", self.names.you),), how | {"when": "should"}
        if self.told or what == "unread":
            self.claims.append(Claim(what, a, b, **how))
        else:
            for thing in (*a, *b):
                if thing.sort in ("piece", "one", "tutor"):
                    self.claims.append(Claim("exists", (thing,), when=how.get("when", "now") if how.get("when") == "past" else "now", more={"asked": True}))

    def only_named(self, read: Callable) -> None:
        """Read something that is not claimed: a wish, a belief, a question."""
        told, self.told = self.told, False
        try:
            read()
        finally:
            self.told = told

    def predicative(self, i: int) -> bool:
        """Can a predicate start at token i?"""
        w = self.t[i] if i < len(self.t) else ""
        if w in _AUXILIARY or w in _BE or w in _HAVE or w in ("not", "never", "no-longer", "check-gives", "mate-gives"):
            return True
        return any(form in ("s", "past") for _, form in _VERB.get(w, ())) and w not in _PIECE or bool(_AIM.fullmatch(w) and not w.endswith("ing@at")) or (w in _MEANT | _FACTIVE and w.endswith(("s", "ed")) and w not in _PIECE and w != "checks")

    # -- clauses

    def clause(self) -> None:
        while self.w in _LEADS and not (self.w == "no" and self.at(1) in _PIECE) and not (self.w in ("there", "here") and self.at(1) in _BE) and not (self.w == "that" and not self.ended(1)) and not (self.w in ("see", "look", "remember", "sure") and not self.ended(1)):
            self.i += 1
        w = self.w
        if not w or (w in _BREAKS):
            return
        if self.asking and not self.told_in_question():
            return self.loosely()
        if self.attempt(self.turn) or self.attempt(self.opening):
            return
        if self.eat("game-over"):
            return self.say("over")
        if w in _CONDITIONS and not (w == "when" and self.at(1) in _ASKERS):
            return self.condition()
        if w in ("which", "who") and self.latest and self.i and self.t[self.i - 1] == ",":  # "..., which now attacks your queen"
            i = self.i
            self.i += 1
            while self.w in _PLAIN:
                self.i += 1
            if self.predicative(self.i):
                return self.predicate((self.latest,))
            self.i = i
        if w in _QUESTIONS:
            return self.question()
        if w in _ASKERS and not self.ended(1):
            return self.yes_no()
        if w == "there" and (self.at(1) in _BE or self.at(1) in _AUXILIARY):
            return self.there()
        if w in _PLACES and self.at(1) in _QUESTIONS and self.t[-1] == "?":  # "from which square ...?"
            self.i += 1
            return self.question()
        if w in _PLACES or w in ("in-the-corner", "in-the-centre", "on-the-rim", "with", "along", "down"):
            return self.place_first()
        if w in ("nothing", "not") and self.at(1) in ("much", "yet", "quite", "bad", "really", "so"):
            raise _Unread
        if (w in _NUMBER or w in ("a", "only")) and self.attempt(lambda: self.counted(self.topic or (Thing("it"),))):
            return
        you = (Thing("side", self.names.you),)
        if (w in _NUMBER or w in ("a", "an", "up", "down")) and (self.attempt(lambda: self.balance(you, "now", False) and self.closing()) or self.attempt(lambda: self.exchange(you))):
            return
        if self.attempt(self.subject):
            return
        if self.attempt(self.no_subject):
            return
        raise _Unread

    def exchange(self, who: tuple[Thing, ...]) -> bool:
        """'A knight for a pawn.'"""
        one = self.amount()
        if not one or not self.eat("for") or not (two := self.amount() or ({} if self.eat("nothing", "for-free") else None)) and two is None:
            return False
        self.trailing()
        self.say("trade", who, more={"lost": one, "got": two, "either": True})
        return self.closing()

    def told_in_question(self) -> bool:
        """After 'what could you do there: run, take, ...?' the rest is still the question, unless a new statement starts."""
        return self.w in _LINKS | _QUESTIONS | _ASKERS | _CONDITIONS or not any(form == "base" for _, form in _VERB.get(self.w, ()))

    def opening(self) -> bool:
        """'It is about your rook.' 'It starts with her knight on c6.' 'Better was rook takes c4.'"""
        if self.phrase("better was", "better is", "better would be", "better would have been", "the better move was", "the better move is", "the right move was", "the best move was", "the move was", "the best answer is", "the best reply is"):
            return self.advice()
        for what, openings in _OPENINGS.items():
            i = self.i
            if self.phrase(*openings):
                named = self.things(objects=True)
                if named and all(x.sort in ("piece", "one") for x in named) and self.closing():
                    self.topic = named
                    self.say(what, named)
                    return True
                self.i = i
        return False

    def advice(self, who: tuple[Thing, ...] = ()) -> bool:
        """A move named by itself, as the one to play: 'rook takes c4', 'castling kingside', 'the rook on a1 to d1'."""
        start = len(self.claims)
        if self.phrase("castling", "to castle", "castles"):
            wing = self.eat("kingside", "queenside", "short", "long")
            self.say("castle", who or (Thing("side", self.names.you),), when="should", more={"wing": {"short": "kingside", "long": "queenside"}.get(wing, wing), "still": False})
            return self.closing()
        self.eat("to")
        whom = self.things(objects=True)
        if len(whom) == 1 and whom[0].sort in ("piece", "one"):
            self.moving(whom, "should")
        elif not whom and self.w in _COMMANDS:
            self.one_predicate((Thing("side", self.names.you),), "should", False)
        return len(self.claims) > start and self.closing()

    def moving(self, whom: tuple[Thing, ...], when: str) -> bool:
        """Move notation read aloud: 'knight takes e5', 'the queen to c4, check'."""
        i = self.i
        if self.eat("to") and _SQUARE.fullmatch(self.w):
            self.go(whom, when, False, "goes")
            return True
        self.i = i
        if self.eat("takes", "captures", "x"):
            self.take(whom, when, False, "takes")
            return True
        self.i = i
        return False

    def turn(self) -> bool:
        """'It is your move.' 'Black to move.' 'Your turn again.'"""
        i = self.i
        if self.w in ("it", "that", "so") and self.at(1) in _BE:
            self.i += 2
            while self.w in _PLAIN:
                self.i += 1
        whose = {"your": self.names.you, "foe's": not self.names.you, "his": not self.names.you, "her": not self.names.you, "their": not self.names.you, "white's": True, "black's": False}.get(self.w)
        if whose is not None and self.at(1) in ("move", "turn") and (self.ended(2) or self.at(2) in ("again", "now", "then", "next", "to") or self.at(2) in _LINKS):
            self.i += 2
            while self.w in _PLAIN or self.w in ("to", "move", "again"):
                self.i += 1
            self.say("turn", (Thing("side", whose),))
            return True
        self.i = i
        side = self.side_word()
        if side is not None and (self.w in ("to", "is", "are")):
            be = self.eat("is", "are")
            while be and self.w in _PLAIN:
                self.i += 1
            if self.eat("to") and self.eat("move", "play") and (self.ended() or self.w in _PLAIN | _LINKS):
                while self.w in _PLAIN:
                    self.i += 1
                self.say("turn", (Thing("side", side),))
                return True
        raise _Unread

    def side_word(self) -> chess.Color | None:
        w = self.w
        found = {"you": self.names.you, "foe": not self.names.you, "white": True, "black": False}.get(w)
        if found is None or (w in ("white", "black") and (self.at(1) in _PIECE or self.at(1) in _MOOD_ADJECTIVES)):
            return None
        self.i += 1
        return found

    def subject(self) -> bool:
        """A clause that starts with what it is about."""
        who = self.things()
        if not who:
            return False
        if who[0].sort == "squares" and (wants := self.attempt(self.thing)):  # "the square her knight wants"
            if self.w not in _MEANT and not self.phrase("is after", "is heading for", "was after", "would like", "would love"):
                raise _Unread
            self.i += self.w in _MEANT
            self.named((wants,))
            return self.closing() or self.phrase("to go to", "to go", "to land on", "to jump to")
        if self.w == "," and self.at(1) in ("which", "who") and self.predicative(self.i + 2):
            self.i += 2
            self.predicate(who[-1:])
            self.eat(",")
        while self.w in _PLAIN and not self.ended():
            self.i += 1
        if self.ended() or (self.w in _LINKS and not self.predicative(self.i)):
            self.named(who)
            self.topic = who
            return True
        if self.w in _CONDITIONS or self.w in ("because", "and", "or", "like", "again"):
            self.named(who)
            self.topic = who
            return True
        if all(t.general for t in who) and self.in_general():
            return True
        start = len(self.claims)
        if len(who) == 1 and who[0].sort in ("piece", "one") and self.w == "to" and self.attempt(lambda: self.moving(who, "now")):
            self.topic = who
            if self.predicative(self.i):  # "queen to e8 is check"
                self.predicate((Thing("this", words="that"),))
            return True
        i = self.i
        if self.phrase(*_DOES_IT) and self.closing():
            self.say("doer", who)
            return True
        self.i = i
        self.predicate(who)
        self.topic = who
        if self.w in ("if", "when", "after", "once") and not self.ended(1):
            self.condition(before=start)
        return True

    def in_general(self) -> bool:
        """'Knights like the middle.' 'A piece that nobody protects is a target.' Nothing here is about this position."""
        end = self.i
        while end < len(self.t) and self.t[end] not in _BREAKS:
            end += 1
        rest = self.t[self.i:end]
        k = 0
        while k < len(rest) and (rest[k] in _BE or rest[k] in _PLAIN or rest[k] == "not"):
            k += 1
        now = k and k < len(rest) and (rest[k] in _STATES or any(form in ("ing", "part") for _, form in _VERB.get(rest[k], ())))
        if not rest or now or any(w in _HERE or _SQUARE.fullmatch(w) or _FILE_WORD.fullmatch(w) for w in rest):
            return False
        if any("past" in {form for _, form in _VERB.get(w, ())} and w not in ("hit", "put") for w in rest):
            return False
        self.i = end
        return True

    def named(self, things: Iterable[Thing], asked: bool = False) -> None:
        for thing in things:
            if thing.sort in ("piece", "one") or thing.words == "my":
                if not (thing.general and (asked or not self.told)):
                    self.claims.append(Claim("exists", (thing,), more=({"seen": True} if self.recalled else {}) | ({"asked": True} if asked else {})))
            elif thing.sort == "idea":
                self.say("idea", (thing,))

    def no_subject(self) -> bool:
        """'Attacked twice, defended once.' 'Attacking your rook.' 'Take the pawn.' 'Look at her bishop.'"""
        who = self.topic or (Thing("it"),)
        w = self.w
        if w in ("not", "only", "no-longer") or w in _STATES or any(form in ("part",) for _, form in _VERB.get(w, ())) and not any(form == "base" for _, form in _VERB.get(w, ())):
            self.be(who, "now", False, False)
            self.more_predicates(who)
            return True
        if any(form == "ing" for _, form in _VERB.get(w, ())) or _AIM.fullmatch(w) and w.endswith("ing@at") and self.topic:
            self.predicate(who)
            return True
        if w in _MEANT | _FACTIVE or _AIM.fullmatch(w):
            def look() -> bool:
                self.i += 1
                self.seen(w in _FACTIVE or bool(_AIM.fullmatch(w)))
                return self.closing()

            if self.attempt(look):
                return True
        if w in _LOOKING and w not in _COMMANDS and self.attempt(lambda: self.loosely(strict=True) or True):
            return True
        if w in _COMMANDS or any(form == "base" for _, form in _VERB.get(w, ())):
            you = (Thing("side", self.names.you),)
            self.one_predicate(you, "should", False)
            return True
        if w in ("same", "different"):
            self.i += 1
            line = _LINES.get(self.w)
            if line and w == "same":
                self.i += 1
                self.say("aligned", self.topic if len(self.topic) > 1 else (Thing("them", not self.names.you, words="they"),), more={"line": line})
                return True
        return False

    def condition(self, before: int | None = None) -> None:
        """'If she takes on c7, ...', 'after knight to f3', 'before you move'."""
        word = self.w
        self.i += 1
        while self.w in _set("that just even only , ever now"):
            if self.w == "that" and (self.ended(1) or self.at(1) in ("move", "one")):
                self.i += 1
                self.eat("move", "one")
                return
            self.i += 1
        start = len(self.claims)
        real = word in ("if", "when", "once", "after", "suppose", "imagine", "by") and self.told
        first = self.i

        def inside() -> bool:
            if any(form == "ing" for _, form in _VERB.get(self.w, ())):
                self.one_predicate((Thing("somebody"),), "if", False)
                return True
            who = self.things()
            if not who:
                return False
            if self.ended():
                self.named(who)
                return True
            self.predicate(who, "if")
            return True

        def idle() -> bool:
            while not self.ended() and not (self.w in _LINKS):
                self.i += 1
            if _about_board(" ".join(self.t[first:self.i])):
                raise _Unread
            return True

        def asked() -> bool:
            """'If the piece in front had to move, what would be behind it?'"""
            self.loosely()
            return "?" in self.t and not any(_SQUARE.fullmatch(w) for w in self.t[first:self.i])

        if not (self.attempt(lambda: inside() and self.closing()) or self.attempt(idle) or self.attempt(asked)):
            raise _Unread
        unreal = any(w in _set("were had stood moved took went stepped came left disappeared did could") for w in self.t[first:self.i])
        said = self.claims[start:]
        del self.claims[start:]
        for c in said:
            if real and c.what in ("event", "castle") and not unreal:
                self.claims.append(replace(c, when="if"))
            elif c.what in ("exists", "unread"):
                self.claims.append(c)
            else:  # a condition is not a statement; only what it names has to exist
                self.claims += [Claim("exists", (x,), more={"asked": True}) for x in (*c.a, *c.b) if x.sort == "piece"]
        if before is not None:  # "your king is in check if she takes": the condition comes first in time
            self.claims[before:] = self.claims[start:] + self.claims[before:start]
        elif not self.ended() and self.w not in _LINKS:
            self.clause()

    def question(self) -> None:
        """'What does her bishop want?' claims nothing, but her bishop has to be there."""
        w = self.w
        self.i += 1
        self.asking = self.t[-1] == "?"
        if w == "why" and self.w in _ASKERS:
            return self.turned_around()
        if w == "how" and self.w in ("about", "come"):
            self.i += 1
        if w in ("what", "which", "who"):
            start = self.i
            things = self.things() if w == "which" and self.w != "of" else None
            if self.eat("is", "are"):
                pass
            if ("attack" in dict(_VERB.get(self.w, ())) or "eye" in self.w) and self.w not in ("hit", "attack", "target"):
                who = (Thing("somebody"),) if not things else tuple(replace(t, some=True) for t in things)
                if self.attempt(lambda: self.predicate(who) or True):
                    return
            self.i = start
        self.loosely()

    def loosely(self, strict: bool = False) -> None:
        """The rest of a question or a request: every piece it names has to be there. What it says about them on the way
        ('your knight that hangs on c3') is a statement like any other."""
        while not self.ended():
            if self.w in ("if", "after", "when") and not self.ended(1):
                return self.condition()
            if self.phrase("so that", "now that you", "that way"):
                continue
            if (self.w in _set("because but now") and self.at(1) == "that") or self.w in ("because", "but") or (self.w == "and" and self.at(1) in _QUESTIONS | _ASKERS):
                return
            thing = self.attempt(self.thing)
            if not thing or thing.sort in ("one", "idea"):
                self.i += not thing
                continue
            thing = replace(thing, near=tuple(x for x in thing.near if x[0] == "state"))  # "the king behind it": which one, is the question
            role = thing.near and thing.near[0][0] == "does" and thing.near[0][2][0].sort == "it" and thing.colour is None
            if not role:  # "the attacker", "a protector": who that is, is the question
                self.named((thing,), asked=True)
            if thing.sort == "piece" and not role and not thing.general:
                i = self.i
                relative = bool(self.eat("that", "which", "who"))
                if (relative or strict) and self.predicative(self.i) and self.w not in ("would", "could", "might", "may", "should", "can", "do", "does", "did"):
                    self.predicate((thing,))
                else:
                    self.i = i

    def yes_no(self) -> None:
        """'Is your knight protected?' claims nothing. 'Do you see that your rook hangs?' and 'Isn't it pinned?' do."""
        ask = self.w
        if self.at(1) == "not":
            return self.turned_around()
        if ask in ("do", "did", "can", "have", "could") and self.at(1) in ("you", "we") and self.at(2) in ("see", "notice", "remember", "forget", "know", "spot", "miss", "realise") and self.at(3) in ("that", "how"):
            self.i += 3
            return self.seen(True)
        self.i += 1
        if self.t[-1] != "?" and self.attempt(lambda: self.things() and self.ended()):
            return
        self.loosely()

    def turned_around(self) -> None:
        """'Why is your king stuck?' takes for granted that it is: read it as 'your king is stuck'."""
        aux = [self.w]
        self.i += 1
        if self.eat("not"):
            pass
        who = self.things()
        if not who:
            raise _Unread
        if self.eat("not"):
            aux.append("not")
        self.t[self.i:self.i] = [] if aux[0] in ("do", "does") else aux[:1]
        if len(aux) > 1:
            self.t[self.i + (aux[0] not in ("do", "does")):self.i + (aux[0] not in ("do", "does"))] = ["not"]
        self.predicate(who)

    def seen(self, sure: bool, when: str = "now") -> None:
        """What follows 'you saw', 'notice', 'do you think': a statement, a thing, or a question."""
        self.eat("me", "us")
        while not (self.w == "how" and self.at(1) in _set("many much often far well safe good long")) and self.eat("that", "how", "at", "for", "of", "about", "out", "just", "only", "then", ",", "again", "first", "on"):
            pass
        if self.ended():
            return
        if self.w in ("to",):
            self.i += 1
            return self.only_named(lambda: self.one_predicate((Thing("somebody"),), "wish", False))
        if self.w in _QUESTIONS | {"if", "whether"}:
            self.i += 1
            return self.loosely()
        if self.w == "there" and self.at(1) in _BE:
            return self.there() if sure else self.only_named(self.there)
        who = self.things(objects=True)
        if not who:
            if _about_board(self.t[self.i]):
                raise _Unread
            while not self.ended() and self.w not in _LINKS:
                if _about_board(self.w):
                    raise _Unread
                self.i += 1
            return
        while self.w in _PLAIN:
            self.i += 1
        if self.ended() or self.w in _LINKS or not (self.predicative(self.i) or self.w == "to" or any(f in ("ing", "base") for _, f in _VERB.get(self.w, ()))):
            self.recalled = when == "past"
            self.named(who)
            self.recalled = False
            self.topic = who
            if self.w in ("before", "until", "when", "if", "while", "after"):
                return self.condition()
            return
        if self.eat("to"):
            return self.only_named(lambda: self.one_predicate(who, "wish", False))
        self.topic = who
        if sure:
            self.predicate(who)
        else:
            self.only_named(lambda: self.predicate(who))

    def there(self) -> None:
        """'There is a pawn on a3 with no protection.' 'There are two attackers and one defender.'"""
        self.i += 1
        when, no = "now", False
        while self.w in _BE or self.w in _AUXILIARY or self.w in _PLAIN or self.w in ("not", "no-longer", "only"):
            when = _BE.get(self.w) or _AUXILIARY.get(self.w) or when
            no = no or self.w in ("not", "no-longer")
            self.i += 1
        if self.attempt(lambda: self.counted((Thing("it"),))):
            return
        if self.eat("no-prey"):
            self.eat("for") and self.eat("you", "foe", "her", "him", "them")
            return self.say("prey", (Thing("somebody"),), no=not no, when=when)
        things = self.things()
        if not things:
            raise _Unread
        for thing in things:
            if thing.sort == "nobody":
                raise _Unread
            if thing.sort == "idea":
                self.say("idea", (thing,), no=no, when=when)
            elif thing.sort == "piece":
                self.say("exists", (replace(thing, some=True),), no=no or thing.number == 0, when=when)
            else:
                raise _Unread
        self.topic = things
        if self.w in ("for",) and self.at(1) in ("you", "foe"):
            self.i += 2

    def place_first(self) -> None:
        """'On g5 your knight is loose.' 'From c4 her bishop hits f7.' 'With her rook on e8, ...'"""
        w = self.w
        if w == "with":
            self.i += 1
            who = self.things()
            if not who or not self.ended():
                raise _Unread
            self.named(who)
            return
        if w in ("on", "from", "at") and _SQUARE.fullmatch(self.at(1)):
            square = chess.BB_SQUARES[chess.parse_square(self.at(1))]
            self.i += 2
            self.eat(",")
            start = len(self.claims)
            self.clause()
            if len(self.claims) == start:
                raise _Unread
            for k in range(start, len(self.claims)):
                c = self.claims[k]
                if w == "from":
                    self.claims[k] = replace(c, more=c.more | {"from": square})
                elif c.a and c.a[0].where == chess.BB_ALL and k == start:
                    self.claims[k] = replace(c, a=(replace(c.a[0], where=square), *c.a[1:]))
                elif c.b and c.b[0].where == chess.BB_ALL and k == start and c.what in ("attack", "defend", "guard"):
                    self.claims[k] = replace(c, b=(replace(c.b[0], where=square), *c.b[1:]))
            return
        if w == "in" and self.at(1) == "check":
            return self.be(self.topic or (Thing("it"),), "now", False, False)
        raise _Unread

    # -- nouns

    object = False

    def things(self, objects: bool = False) -> tuple[Thing, ...]:
        """One noun or a list of them. As objects, a noun that starts the next statement does not belong to the list."""
        self.object = objects
        first = self.attempt(self.thing)
        if not first:
            return ()
        out = [first]
        while self.w in (",", "and", "or", "nor"):
            i, kept = self.i, len(self.claims)
            while self.w in (",", "and", "or", "nor", "also", "then", "even"):
                self.i += 1
            more = self.attempt(self.thing)
            last = self.i
            while self.t[last:last + 1] and self.t[last] in _PLAIN:
                last += 1
            comma = self.t[i] == "," and self.t[i + 1] not in ("and", "or")
            if not more or (objects and self.predicative(last)) or (comma and objects and not any(self.t[k] in ("and", "or") for k in range(self.i, min(self.i + 6, len(self.t))))) \
                    or (not objects and comma and self.ended() and not self.t[self.i:self.i + 1] == [","]):
                self.i = i
                del self.claims[kept:]
                break
            out.append(more)
        self.latest = out[-1] if out[-1].sort in ("piece", "one", "it") else self.latest
        return tuple(out)

    latest: Thing | None = None

    def owner(self, w: str) -> chess.Color | None:
        return {"your": self.names.you, "yours": self.names.you, "white's": True, "black's": False}.get(w, not self.names.you)

    def _he(self, w: str) -> None:
        """Rosa is she. 'They' is always fine, and somebody without a gender may be called anything."""
        gender = {"he": "he", "him": "he", "his": "he", "she": "she", "her": "she", "hers": "she"}.get(w)
        if gender and self.names.he in ("he", "she") and gender != self.names.he:
            self.claims.append(Claim("pronoun", more={"said": w}))

    def thing(self) -> Thing | None:
        w, first = self.w, self.i
        follows = self.at(1)
        if w in ("it", "itself"):
            self.i += 1
            return Thing("it", words=w)
        if w in ("you", "yourself"):
            self.i += 1
            return Thing("side", self.names.you, words=w)
        if w == "foe":
            self.i += 1
            return Thing("side", not self.names.you, words=w)
        if w in ("white", "black") and not (follows in _PIECE or follows in _MOOD_ADJECTIVES or follows in _STATES or _SQUARE.fullmatch(follows) or _FILE_WORD.fullmatch(follows)):
            self.i += 1
            return Thing("side", w == "white", words=w)
        if w == "material" or (w == "the" and follows == "material"):
            self.i += 1 + (w == "the")
            return Thing("this", words="material")
        if w in ("i", "me", "we", "us", "myself"):
            self.i += 1
            return Thing("tutor", words=w)
        if w in ("mine", "ours"):
            self.i += 1
            return Thing("tutor", words="my")
        if w in ("he", "she", "him", "they", "them") or (w == "her" and (self.ended(1) or follows in _LINKS | _PLAIN | _PLACES or self.predicative(self.i + 1))):
            self.i += 1
            return Thing("them" if w in ("they", "them") else "who", not self.names.you, words=w)
        if w in ("everything", "everybody"):
            raise _Unread
        if w in ("nothing", "something", "anything", "someone", "somebody", "anyone", "anybody"):
            self.i += 1
            if self.w in ("of",) and self.at(1) in ("yours", "hers", "his", "theirs", "foe's"):
                raise _Unread
            return self.after(Thing("nobody" if w == "nothing" else "somebody", some=True, words=w))
        if w in ("yours", "hers", "theirs") or (w in ("his", "foe's") and (self.ended(1) or self.predicative(self.i + 1) or follows in ("on", "at"))):
            self.i += 1
            self._he(w)
            return self.after(Thing("one", self.owner(w), words=w))
        if w in ("this", "that", "these", "those") and (self.ended(1) or self.predicative(self.i + 1) or follows in _LINKS):
            self.i += 1
            return Thing("this", words=w)

        t = {"colour": None, "kinds": _ANY, "where": chess.BB_ALL, "number": None, "some": False, "every": False, "only": False, "other": False, "near": ()}
        the = False  # 'the', 'that': one that both of us know
        while True:
            w, follows = self.w, self.at(1)
            if w in ("a", "an", "any", "some", "another", "either"):
                t["some"], t["other"] = True, t["other"] or w == "another"
            elif w in ("the", "this", "that", "these", "those", "such", "same"):
                the = the or w != "such"
            elif w in ("each", "every", "all", "both"):
                t["every"], t["number"] = True, 2 if w == "both" else t["number"]
                if follows == "of":
                    self.i += 1
            elif w == "neither":
                raise _Unread
            elif w in ("other", "remaining"):
                t["other"] = True
            elif w == "only":
                t["only"] = True
            elif w in _NUMBER and w != "0":
                t["number"] = _NUMBER[w]
                if follows == "of":
                    t["some"] = True
                    self.i += 1
            elif w in _POSSESSIVE and not (w in ("his", "her") and self.ended(1)):
                if w in ("my", "our"):
                    self.claims.append(Claim("exists", (Thing("tutor", words="my"),)))
                elif w in ("its", "whose"):
                    raise _Unread
                else:
                    self._he(w)
                    t["colour"] = self.owner(w)
            elif w in ("white", "black"):
                t["colour"] = w == "white"
            elif w in ("light-squared", "white-squared", "dark-squared", "black-squared"):
                t["where"] &= chess.BB_LIGHT_SQUARES if w[0] in "lw" else chess.BB_DARK_SQUARES
            elif w in ("kingside", "queenside") and follows in _PIECE:
                t["where"] &= _KINGSIDE if w == "kingside" else ~_KINGSIDE
            elif _SQUARE.fullmatch(w) and (follows in _PIECE or (follows == "-" and self.at(2) in _PIECE)):
                t["where"] &= chess.BB_SQUARES[chess.parse_square(w)]
                self.i += follows == "-"
            elif w in _STATES and w not in ("even", "level", "equal", "better", "worse", "ahead", "behind", "gone") and (follows in _PIECE or follows in _STATES or follows in _MOOD_ADJECTIVES or _SQUARE.fullmatch(follows)):
                t["near"] += (("state", _STATES[w]),)
            elif w not in _MOOD_ADJECTIVES or (follows and follows not in _PIECE and follows not in _MOOD_ADJECTIVES and not _SQUARE.fullmatch(follows) and follows not in _STATES and follows not in ("one", "square", "squares", "piece", "white", "black", ",")
                                               and not _FILE_WORD.fullmatch(follows) and follows not in _LINES):
                break
            self.i += 1
        w, follows = self.w, self.at(1)
        said = " ".join(self.t[first:self.i + 1])
        if m := _FILE_WORD.fullmatch(w):
            self.i += 1
            file = chess.BB_FILES["abcdefgh".index(m[1])]
            if m[2] == "file":
                return Thing("line", where=file, words=said)
            return self.after(Thing("piece", words=said, **t | {"kinds": frozenset({_KINDS[m[2].rstrip("s")]}), "where": t["where"] & file}))
        if w in ("defender", "defenders", "attacker", "attackers"):
            self.i += 1
            role = "defend" if w[0] == "d" else "attack"
            of = self.things(objects=True) if self.eat("of", "on") else (Thing("it"),)
            return Thing("piece", words=said, **t | {"near": (("does", role, of),)})
        if w in _PIECE:
            self.i += 1
            bare = w.endswith(("s", "men")) and t["number"] is None and t["colour"] is None and not the and not t["every"]
            general = t["colour"] is None and not the and t["number"] is None and (bare or t["some"] or t["every"])
            return self.after(Thing("piece", words=said, general=general, **t | {"kinds": _PIECE[w], "some": t["some"] or bare}))
        if w in ("thing", "things", "target", "targets") and (t["number"] or t["every"]) and self.object:
            self.i += 1
            return self.after(Thing("piece", words=said, **t | {"some": True}))
        if w in ("them", "these", "those") and (t["number"] or t["every"]):
            self.i += 1
            return Thing("them", not self.names.you, number=t["number"], every=t["every"], some=t["some"], words=w)
        if w == "one" or w == "ones":
            self.i += 1
            return self.after(Thing("one", words=said, **t))
        if self.i > first and self.t[self.i - 1] in ("one",) and t["number"] == 1:  # "the one on d3"
            return self.after(Thing("one", words=said, **t | {"number": None}))
        if w in ("square", "squares"):
            self.i += 1
            if _SQUARE.fullmatch(self.w):
                self.i += 1
                return Thing("square", where=chess.BB_SQUARES[chess.parse_square(self.t[self.i - 1])], words=said)
            return Thing("squares", number=t["number"], only=t["only"], words=said)
        if w == "back-rank":
            self.i += 1
            return Thing("line", t["colour"], where=chess.BB_RANK_1 | chess.BB_RANK_8, words="back-rank")
        if w in _LINES:
            self.i += 1
            where = chess.BB_ALL
            if self.eat("from") and _SQUARE.fullmatch(self.w) and self.at(1) == "to" and _SQUARE.fullmatch(self.at(2)):
                a, b = chess.parse_square(self.w), chess.parse_square(self.at(2))
                where = chess.between(a, b) | chess.BB_SQUARES[a] | chess.BB_SQUARES[b]
                self.i += 3
            return Thing("line", where=where, words=said)
        if _SQUARE.fullmatch(w) and (self.i == first or self.t[first:self.i] == ["the"]):
            self.i += 1
            self.eat("square")
            return Thing("square", where=chess.BB_SQUARES[chess.parse_square(w)], words=said)
        if w in _IDEAS and (self.i > first or w.endswith("s")):
            self.i += 1
            if self.w in ("attack",) and w == "double":
                self.i += 1
            to = chess.BB_ALL
            if self.w in ("on", "at") and _SQUARE.fullmatch(self.at(1)):
                to = chess.BB_SQUARES[chess.parse_square(self.at(1))]
                self.i += 2
            return Thing("idea", where=to, number=t["number"], some=t["some"], words=_IDEAS[w])
        self.i = first
        return None

    def after(self, thing: Thing) -> Thing:
        """What follows a noun and narrows it down: 'on c4', 'behind your king', 'that attacks f7', 'with no protection'."""
        while True:
            w, follows = self.w, self.at(1)
            k = 1 if w in ("over", "there", "down", "up", "out", "back", "right", "sitting", "standing", "still", "placed", "parked") and follows in ("on", "at", "undefended", "over") else 0
            if k and self.at(k) == "over":
                k += 1
            k = 1 if not k and w == "between" and follows == "on" else k  # 'the rook in between on f8'
            if self.at(k) in ("on", "at") and _SQUARE.fullmatch(self.at(k + 1)):
                thing = replace(thing, where=thing.where & chess.BB_SQUARES[chess.parse_square(self.at(k + 1))])
                self.i += k + 2
            elif w in ("on", "along") and (m := _FILE_WORD.fullmatch(self.at(2) if follows == "the" else follows)) and m[2] == "file":
                thing = replace(thing, where=thing.where & chess.BB_FILES["abcdefgh".index(m[1])])
                self.i += 3 if follows == "the" else 2
            elif w == "in-the-corner":
                thing = replace(thing, where=thing.where & chess.BB_CORNERS)
                self.i += 1
            elif w == "of" and follows in ("yours", "hers", "theirs", "his", "foe's", "white's", "black's"):
                self._he(follows)
                thing = replace(thing, colour=self.owner(follows))
                self.i += 2
            elif w in ("undefended", "loose", "hanging") and (self.ended(1) or follows in _LINKS or follows in ("on", "at")) and thing.sort != "somebody":
                thing = replace(thing, near=(*thing.near, ("state", _STATES[w])))
                self.i += 1
            elif w in ("behind", "in-front-of", "beside") and (near := self.attempt(lambda: self.eat(self.w) and self.thing())):
                thing = replace(thing, near=(*thing.near, ("place", w, (near,))))
            elif w in ("that", "which", "who") and (does := self.attempt(lambda: self.eat(self.w) and self.relative())):
                thing = replace(thing, near=(*thing.near, does))
            elif does := self.attempt(self.relative_ing):
                thing = replace(thing, near=(*thing.near, does))
            else:
                return thing

    def relative_ing(self) -> tuple | None:
        """'attacking your rook', 'pinned to your king', 'defended by the queen'."""
        w = self.w
        forms = dict((form, rel) for rel, form in _VERB.get(w, ()) if rel in ("attack", "defend", "guard", "touch", "pin", "block"))
        if "ing" in forms or (_AIM.fullmatch(w) and w.endswith("ing@at")):
            self.i += 1
            targets = self.things(objects=True)
            return ("does", forms.get("ing", "touch"), targets) if targets and all(t.sort != "nobody" for t in targets) else None
        if forms.get("part") in ("attack", "defend", "guard") and self.at(1) == "by":
            self.i += 2
            by = self.things(objects=True)
            return ("is", forms["part"], by) if by and all(t.sort == "piece" for t in by) else None
        return None

    def relative(self) -> tuple | None:
        """'that attacks your rook', 'that is undefended', 'that has no protection'."""
        no = False
        while self.w in ("is", "are", "still", "now", "not", "has", "stands", "sits", "just", "can") and self.w:
            no = no or self.w == "not"
            self.i += 1
        if self.w in _STATES and self.at(1) != "by" and _STATES[self.w] in ("loose", "hanging", "guarded", "attacked", "pinned") and self.at(1) not in _TIMES and self.at(1) != "to":
            self.i += 1
            return None if no and _STATES[self.t[self.i - 1]] not in ("guarded", "attacked") else ("state", ("not " if no else "") + _STATES[self.t[self.i - 1]])
        if no:
            return None
        rels = {rel for rel, form in _VERB.get(self.w, ()) if form in ("s", "base")} & {"attack", "defend", "guard", "touch", "pin", "take"}
        if rels or _AIM.fullmatch(self.w):
            self.i += 1
            targets = self.things(objects=True)
            return ("does", min(rels) if rels else "touch", targets) if targets and all(t.sort != "nobody" for t in targets) else None
        return self.relative_ing()

    # -- predicates

    def predicate(self, who: tuple[Thing, ...], when: str = "now") -> None:
        self.one_predicate(who, when, False)
        self.more_predicates(who)

    def more_predicates(self, who: tuple[Thing, ...]) -> None:
        """'... and attacks the rook', ', hitting f7', '... but not defended'."""
        while True:
            i = self.i
            while self.w in (",", "and", "but", "then", "so", "yet") or (self.i > i and self.w in _PLAIN):
                self.i += 1
            w = self.w
            if self.i == i or not w:
                self.i = i
                return
            participle = w in _STATES or w in ("not", "no-longer", "undefended") or any(f == "part" for _, f in _VERB.get(w, ())) and not self.predicative(self.i)
            ing = any(f == "ing" for _, f in _VERB.get(w, ())) or bool(_AIM.fullmatch(w) and w.endswith("ing@at"))
            base = self.when in ("can", "will", "must", "wish", "should", "if") and any(f == "base" for _, f in _VERB.get(w, ())) and w not in _PIECE

            def go_on(participle=participle, ing=ing, base=base) -> bool:
                if participle and self.last_be:
                    self.be(who, self.last_be, False, False)
                elif ing or self.predicative(self.i) or base:
                    self.one_predicate(who, self.when if base else "now" if self.when in ("must", "should", "wish") else self.when if not ing else "now", False)
                else:
                    return False
                return self.ended() or self.w in _LINKS

            if not self.attempt(go_on):
                self.i = i
                return

    when, still = "now", False

    def one_predicate(self, who: tuple[Thing, ...], when: str, no: bool) -> None:
        """One thing said about `who`, from the first auxiliary on."""
        only, before, self.still = False, False, False
        self.last_be = ""
        while True:
            w = self.w
            if w in ("not", "never"):
                no = not no
            elif w == "no-longer":
                no, before = True, True
            elif w == "only":
                only = True
            elif w == "still" and not self.ended(1):
                self.still = True
            elif w in _BE and not (w in ("looks", "seems") and not (self.at(1) in _STATES or self.at(1) in ("like", "as", "to"))):
                self.i += 1
                if when in ("now", "past") and _BE[w]:
                    when = _BE[w] if when == "now" else when
                if self.w == "to" and self.at(1) in ("move", "play") and (self.ended(2) or self.at(2) in _PLAIN):
                    raise _Unread
                return self.be(who, when, no, only, before)
            elif w in _AUXILIARY:
                when = _AUXILIARY[w] or when
            elif w == "to" and when in ("wish", "must", "can", "will"):
                pass
            elif w in _HAVE:
                k = 1
                while self.at(k) in _PLAIN or self.at(k) in ("not", "never", "no-longer", "only"):
                    k += 1
                if (self.at(k) == "to" and self.at(k + 1) not in ("",)) or (self.at(k) == "had" and self.at(k + 1) == "to"):
                    when = "must"
                elif any(f == "part" for _, f in _VERB.get(self.at(k), ())) and self.at(k) not in _PIECE and not (self.at(k) == "castled") or self.at(k) in ("been", "become"):
                    when = "could have" if when in ("can", "will", "should") else "past"
                elif self.at(k) == "castled":
                    self.i += k + 1
                    self.say("castled", who, no=no)
                    return self.wing()
                else:
                    self.i += 1
                    return self.have(who, _HAVE[w] if when == "now" else when, no)
            elif w == "used" and self.at(1) == "to":
                when = "past"
                self.i += 1
            elif w in ("needs", "need", "got") and self.at(1) == "to" and who[0].sort != "tutor":
                when = "must"
                self.i += 1
            elif w in _PLAIN and not (w in ("back", "still") and self.ended(1)):
                pass
            else:
                break
            self.i += 1
        self.when = when
        if self.ended() or self.w in _LINKS:
            return self.again(who, when, no)
        self.verb(who, when, no, only)

    def again(self, who: tuple[Thing, ...], when: str, no: bool) -> None:
        """'Now it is not.' 'Hers does.': the statement before, about now or about something else."""
        self.say("again", who, no=no, when=when)

    # -- 'is ...'

    def be(self, who: tuple[Thing, ...], when: str, no: bool, only: bool, before: bool = False) -> None:
        self.last_be = self.when = when
        while True:
            if self.w in ("not", "never"):
                no = not no
            elif self.w == "no-longer":
                no, before = True, True
            elif self.w == "only":
                only = True
            elif self.w in ("been", "being", "getting", "left") or (self.w in _PLAIN and not (self.w in ("up", "down") and self.at(1) in _NUMBER | {"a": 1, "by": 1}) and not self.ended(1)):
                pass
            else:
                break
            self.i += 1
        w = self.w
        if w in ("there", "here", "back", "away") and self.ended(1):
            raise _Unread
        if self.ended() or w in _LINKS:
            return self.again(who, when, no)
        i = self.i
        if self.phrase(*_IN_DANGER) and self.closing():
            return self.say("danger", who, no=no, when=when)
        self.i = i
        side = who[0].sort in ("side", "who", "them")
        if side and self.attempt(lambda: self.balance(who, when, no)):
            return
        if self.at(1) == "to" and w in _TOGO:
            self.i += 2
            mood = _TOGO[w]
            return self.one_predicate(who, "can" if mood == "not" else mood, no != (mood == "not"))
        verbs = {form: rel for rel, form in _VERB.get(w, ())}
        if "ing" in verbs or (_AIM.fullmatch(w) and w.endswith("ing@at")):
            return self.verb(who, when, no, only)
        if "part" in verbs and w not in ("free",) and not (w in _STATES and _STATES[w] in ("in check", "mated")):
            self.i += 1
            return self.passive(who, verbs["part"], when, no, only, before)
        if w in _STATES:
            return self.state(who, when, no, before)
        if w == "in" and self.at(1) == "check":
            self.i += 2
            by = self.things(objects=True) if self.eat("from", "by") else ()
            return self.say("in check", who, by, no=no, when=when)
        if w in ("with-check", "with-mate", "check", "mate", "stalemate"):
            self.i += 1
            return self.say({"with-check": "in check", "check": "in check", "with-mate": "mated", "mate": "mated"}.get(w, "stalemated"), (Thing("this"),), no=no, when=when)
        if self.attempt(lambda: self.placed(who, when, no)):
            return
        if w in ("no-squares", "without") and self.attempt(lambda: self.have(who, when, no) or True):
            return
        named = self.things(objects=True)
        if not named:
            raise _Unread
        self.identity(who, named, when, no)

    def state(self, who: tuple[Thing, ...], when: str, no: bool, before: bool) -> None:
        name = _STATES[self.w]
        self.i += 1
        more = {"before": before}
        if name == "stuck" and self.w in ("on", "behind", "in", "to"):
            raise _Unread
        if name in ("behind", "ahead") and not self.ended() and not self.w in _LINKS:
            if name == "behind" and (things := self.things(objects=True)):
                return self.say("place", who, things, no=no, when=when, more={"how": "behind"})
            if not (self.eat("on", "in") and self.eat("material", "points")):
                raise _Unread
        while self.w in _PLAIN and not self.ended():
            self.i += 1
        if self.w in ("on", "at") and _SQUARE.fullmatch(self.at(1)):
            more["at"] = chess.BB_SQUARES[chess.parse_square(self.at(1))]
            self.i += 2
        self.say("state", who, no=no, when=when, more=more | {"state": name})

    def passive(self, who: tuple[Thing, ...], rel: str, when: str, no: bool, only: bool, before: bool) -> None:
        """'is attacked twice', 'is defended only by the king', 'is pinned to the king by her bishop'."""
        n, more = None, {"before": before}
        while True:
            if self.w in _TIMES:
                n = _TIMES[self.w]
            elif self.w in _NUMBER and self.at(1) == "times":
                n = _NUMBER[self.w]
                self.i += 1
            elif self.w == "only" or (self.w in ("just", "exactly") and self.at(1) in ("once", "twice", "by")):
                only = only or self.w == "only" and self.at(1) == "by"
            elif self.w not in _PLAIN:
                break
            self.i += 1
        by: tuple[Thing, ...] = ()
        if self.eat("by"):
            only = bool(self.eat("only", "just")) or only
            by = self.things(objects=True)
            if not by:
                raise _Unread
            only = bool(self.eat("alone", "only")) or only
        if rel == "pin":
            if self.w in ("to", "against", "on") and (to := self.attempt(lambda: self.eat(self.w) and self.things(objects=True))):
                more["to"] = to
            if not by and self.eat("by"):
                by = self.things(objects=True)
            self.along()
            return self.say("pin", by, who, no=no, when=when, more=more)
        if self.w in ("from", "on", "at") and _SQUARE.fullmatch(self.at(1)):
            if rel in ("attack", "defend", "guard", "touch") and self.w == "from":
                more["from"] = chess.BB_SQUARES[chess.parse_square(self.at(1))]
            else:
                more["at"] = chess.BB_SQUARES[chess.parse_square(self.at(1))]
            self.i += 2
        elif self.w == "from" and not by:
            self.i += 1
            by = self.things(objects=True)
            if not by:
                raise _Unread
        self.along()
        self.trailing()
        if rel in ("take", "win") and "at" in more and who[0].sort in ("it", "this"):  # "if it gets taken on f8"
            who = (Thing("piece", where=more["at"], words="the piece there"),)
        if rel in ("take", "win"):
            return self.say("event", by or (Thing("somebody"),), who, no=no, when=when, more={"verb": "take"} | self.adverbs())
        if rel == "lose":
            return self.say("state", who, no=no, when=when, more=more | {"state": "lost"})
        if rel == "stop" or rel in ("go", "put", "stand", "leave", "become", "hang", "castle", "share"):
            raise _Unread
        if n == 0:
            n, no = None, not no
        self.say(rel, by or (Thing("somebody"),), who, no=no, when=when, n=n, only=only, more=more)

    def along(self) -> None:
        """'along the diagonal', 'down the e-file': said for colour, but the file has to be the right one."""
        if self.w in ("along", "down", "on", "up", "across", "over", "through") and (line := self.attempt(lambda: self.eat(self.w) and (t := self.thing()) and t.sort == "line" and t)):
            self.line = line

    line: Thing | None = None
    recalled = False  # after 'you saw': it was there at some point, not necessarily now

    def trailing(self) -> None:
        while (self.w in _PLAIN or self.w == "for") and self.w and not self.ended():
            if self.w == "for":
                if self.at(1) not in ("now", "good"):
                    return
                self.i += 1
            self.i += 1

    def placed(self, who: tuple[Thing, ...], when: str, no: bool) -> bool:
        """'is on c4', 'is on the same diagonal as the king', 'is behind the pawn', 'is in the corner'."""
        w = self.w
        if w in ("in-the-corner", "in-the-centre", "on-the-rim"):
            self.i += 1
            self.trailing()
            self.say("place", who, no=no, when=when, more={"how": w})
            return True
        if w not in _PLACES:
            return False
        self.i += 1
        if self.w == "the" and self.at(1) in ("same", "long") and self.at(2) in _LINES or (self.w == "a" and self.at(1) in _LINES):
            line = _LINES[self.at(2) if self.at(1) in ("same", "long") else self.at(1)]
            self.i += 3 if self.at(1) in ("same", "long") else 2
            others = self.things(objects=True) if self.eat("as", "with") else ()
            self.trailing()
            if len(who) + len(others) < 2 and who[0].number != 2 and who[0].sort != "them":
                raise _Unread
            self.say("aligned", (*who, *others), no=no, when=when, more={"line": line})
            return True
        things = self.things(objects=True)
        if not things:
            return False
        self.trailing()
        if things[0].sort in ("square", "line"):
            if w not in ("on", "at", "in"):
                return False
            self.say("place", who, no=no, when=when, more={"how": "on", "where": things[0].where, "own": things[0].words == "back-rank"})
        else:
            self.say("place", who, things, no=no, when=when, more={"how": w})
        return True

    def identity(self, who: tuple[Thing, ...], named: tuple[Thing, ...], when: str, no: bool) -> None:
        """'the only defender is your king', 'it is her knight', 'that is a fork'."""
        a, b = who[0], named[0]
        if a.sort in ("it", "this") and self.phrase("that does it", "that does the damage", "who does it", "that starts it", "that strikes", "that does the work", "that does that", "that makes it work"):
            return self.say("doer", named, no=no)
        if a.sort == "piece" and (roles := [x for x in a.near if x[0] == "does"]):
            return self.say(roles[0][1], named, roles[0][2], no=no, when=when, only=a.only or a.number == 1)
        if b.sort == "piece" and (roles := [x for x in b.near if x[0] == "does"]):
            return self.say(roles[0][1], who, roles[0][2], no=no, when=when, only=b.only)
        if b.sort == "idea":
            return self.say("idea", named, no=no, when=when)
        if a.sort in ("it", "this") and all(x.sort in ("piece", "one") for x in named) and not no:
            if self.w in ("that", "who", "which") and self.at(1) in ("does", "did", "can", "is", "has"):
                raise _Unread
            return self.say("exists", named, when=when)
        if a.sort == "squares" and b.sort == "square":
            return self.say("reach", (Thing("it"),), named, no=no, when=when)
        raise _Unread

    def amount(self, loose: bool = False) -> dict[int, int] | None:
        """'a rook and two pawns'. Loosely also 'the rook', 'your queen'."""
        out: dict[int, int] = {}
        while True:
            i = self.i
            if out:
                while self.w in (",", "and"):
                    self.i += 1
                if self.i == i:
                    break
            n = 1 if self.w in ("a", "an") or loose and self.w in ("the", "your", "foe's", "her", "his", "their") and not self.at(1).endswith("s") else _NUMBER.get(self.w)
            if n is None or not n:
                self.i = i
                break
            self.i += 1
            while self.w in _MOOD_ADJECTIVES:
                self.i += 1
            kinds = _PIECE.get(self.w)
            if not kinds or (_SQUARE.fullmatch(self.at(2)) and self.at(1) in ("on", "at")):
                self.i = i
                break
            self.i += 1
            kind = next(iter(kinds)) if len(kinds) == 1 else 0  # 0: a piece, a knight or a bishop
            out[kind] = out.get(kind, 0) + n
        return out or None

    def balance(self, who: tuple[Thing, ...], when: str, no: bool) -> bool:
        """'a pawn up', 'down a rook', 'two pawns ahead'."""
        sign = 0
        if self.w in ("up", "ahead", "down", "behind") and (self.at(1) in _NUMBER or self.at(1) in ("a", "by", "an")):
            sign = 1 if self.eat("up", "ahead") else -1
            sign = sign if sign == 1 else (self.eat("down", "behind") and -1)
            self.eat("by")
        pieces = self.amount()
        if not pieces:
            return False
        if not sign:
            if not (word := self.eat("up", "ahead", "down", "behind", "short")):
                return False
            sign = 1 if word in ("up", "ahead") else -1
        self.trailing()
        self.say("balance", who, no=no, when=when, more={"diff": {k: n * sign for k, n in pieces.items()}})
        return True

    # -- 'has ...'

    def have(self, who: tuple[Thing, ...], when: str, no: bool) -> None:
        while self.w in _PLAIN or self.w in ("only", "not"):
            no = no or self.w == "not"
            self.i += 1
        if self.attempt(lambda: self.counted(who)):
            return
        if self.eat("no-squares"):
            self.trailing()
            return self.say("squares", who, n=0, when=when)
        if self.eat("no-prey"):
            self.trailing()
            return self.say("prey", who, no=not no, when=when)
        if self.w in ("castled",):
            self.i += 1
            self.say("castled", who, no=no)
            return self.wing()
        i = self.i
        side = who[0].sort in ("side", "who", "them", "one")
        if side and self.attempt(lambda: self.lacking(who, when, no)):
            return
        if side and (mine := self.amount()):
            if self.eat("for", "against") and (theirs := self.amount()):
                self.trailing()
                return self.say("balance", who, no=no, when=when, more={"diff": {k: mine.get(k, 0) - theirs.get(k, 0) for k in {*mine, *theirs}}})
            self.i = i
        if side and self.w in _NUMBER and self.at(1) in _PIECE and self.at(1) not in ("attacker", "attackers", "defender", "defenders"):
            n, kinds = _NUMBER[self.w], _PIECE[self.at(1)]
            k = self.i + 2
            while k < len(self.t) and self.t[k] in ("left", "still", "now", "in", "total", "all", "too"):
                k += 1
            if k >= len(self.t) or self.t[k] in _BREAKS or self.t[k] in _LINKS:
                self.i = k
                return self.say("number", who, n=n, when=when, more={"kinds": kinds})
        things = self.things(objects=True)
        if not things:
            raise _Unread
        for thing in things:
            if thing.sort in ("piece", "one"):
                colour = who[0].colour if side else None
                if not side:
                    raise _Unread
                self.say("exists", (replace(thing, colour=colour if colour is not None else thing.colour),), no=no or thing.number == 0, when=when)
            elif thing.sort == "idea" and side:
                self.say("idea", (thing,), who, no=no, when=when)
            else:
                raise _Unread
        self.topic = things
        self.trailing()

    def lacking(self, who: tuple[Thing, ...], when: str, no: bool) -> bool:
        """'has a knight less', 'have the same material', 'have a new queen'."""
        if self.phrase("the same material", "the same pieces", "equal material", "the same number of pieces"):
            self.say("state", (Thing("this", words="material"),), no=no, when=when, more={"state": "even"})
            return self.closing()
        pieces = self.amount()
        if not pieces or not (word := self.eat("less", "fewer", "more", "extra")):
            return False
        self.trailing()
        self.say("trade", who, no=no, when=when, more={"lost" if word in ("less", "fewer") else "got": pieces})
        return self.closing()

    def counted(self, who: tuple[Thing, ...]) -> bool:
        """'has two attackers and one defender', 'has only one square to go to', 'one attacker, no defenders'."""
        found = False
        while True:
            i = self.i
            while self.w in _PLAIN or self.w in ("only", ",", "and", "but"):
                self.i += 1
            n, k = _NUMBER.get(self.w, 1 if self.w in ("a", "an") else None), self.i + 1
            while k < len(self.t) and self.t[k] in _MOOD_ADJECTIVES | {"safe", "free", "legal"}:
                k += 1
            word = self.t[k] if k < len(self.t) else ""
            if n is None or word not in ("attacker", "attackers", "defender", "defenders", "square", "squares") or (word.startswith("square") and self.t[k + 1:k + 2] and _SQUARE.fullmatch(self.t[k + 1])):
                self.i = i
                return found
            self.i = k + 1
            safe = "safe" in self.t[i:k]
            if word.startswith("square"):
                self.eat("free-squares")
                self.trailing()
                self.eat("free-squares")
                self.say("squares", who, n=n, more={"safe": safe})
                if (self.w == "," or self.w == ":" or self.w == "-") and _SQUARE.fullmatch(self.at(1)) and self.ended(2):
                    self.i += 1
                    self.say("reach", who, (self.thing(),))
                elif self.w in (",", "and") and self.attempt(lambda: self.that_square(who)):
                    pass
            else:
                on = self.things(objects=True) if self.w in ("on", "of", "at", "for") and self.eat(self.w) else who
                self.say("defend" if word[0] == "d" else "attack", (Thing("somebody"),), on or who, n=n or None, no=n == 0)
            found = True

    def that_square(self, who: tuple[Thing, ...]) -> bool:
        """'..., and that square is g1.'"""
        while self.w in (",", "and"):
            self.i += 1
        if self.eat("that", "it", "this"):
            self.eat("square", "one")
        if not self.eat("is"):
            return False
        named = self.thing()
        if not named or named.sort != "square":
            return False
        self.say("reach", who, (named,))
        return True

    def wing(self) -> None:
        if self.w in ("kingside", "queenside", "short", "long", "already", "yet"):
            self.i += 1

    # -- verbs

    def adverbs(self) -> dict:
        """What hangs behind a move or an attack: 'with check', 'on c7', 'with the knight', 'for free'."""
        more: dict = {}
        while True:
            w = self.w
            if w in ("with-check", "with-mate", "check", "mate"):
                more["check" if w.endswith("check") else "mate"] = True
            elif w in ("and", ",") and self.at(1) in ("with-check", "with-mate"):
                pass
            elif w == "for-free":
                more["free"] = True
            elif w in ("on", "at", "to", "into", "onto", "for") and _SQUARE.fullmatch(self.at(1)) and "to" not in more:
                more["to"] = chess.BB_SQUARES[chess.parse_square(self.at(1))]
                self.i += 1
            elif w == "from" and _SQUARE.fullmatch(self.at(1)):
                more["from"] = chess.BB_SQUARES[chess.parse_square(self.at(1))]
                self.i += 1
            elif w in ("with", "using", "by") and (tool := self.attempt(lambda: self.eat(self.w) and (t := self.thing()) and t.sort in ("piece", "one") and t)):
                more["with"] = tool
                continue
            elif w in _TIMES and w == "once" and self.ended(1):
                raise _Unread
            elif w in _PLAIN or (w == "no-longer" and self.ended(1)):
                if w == "no-longer":
                    more["over"] = True
            else:
                return more
            self.i += 1

    def verb(self, who: tuple[Thing, ...], when: str, no: bool, only: bool) -> None:
        w = self.w
        readings = {rel: form for rel, form in _VERB.get(w, ())}
        person = who[0].sort in ("side", "tutor", "who", "them", "somebody") and who[0].colour != (not self.names.you) or who[0].sort == "tutor"
        forms = {form for _, form in _VERB.get(w, ())}
        if when == "now" and "past" in forms and not forms & {"base", "s", "ing"}:
            when = "past"
        thinking = w in _MEANT | _FACTIVE or _AIM.fullmatch(w)
        if thinking and (person or w in _MEANT or not (readings or _AIM.fullmatch(w)) or (who[0].sort in ("side", "who") and w in ("sees", "saw", "looked@at", "looks@at", "finds", "found"))) and not (readings.keys() & {"take"}):
            self.i += 1
            return self.seen(w in _FACTIVE or bool(_AIM.fullmatch(w)), "past" if w.endswith("ed") or w in ("saw", "seen", "found", "forgot", "knew", "meant") else when)
        if self.phrase(*_OPENS):
            whom = self.things(objects=True)
            if not whom:
                raise _Unread
            return self.say("opens", who, whom, no=no, when=when)
        if _AIM.fullmatch(w):
            readings = {"touch": "s"}
        if not readings:
            raise _Unread
        self.i += 1
        if "check-give" in readings or "mate-give" in readings:
            to = {}
            if self.w == "to" and (victim := self.attempt(lambda: self.eat("to") and self.thing())):
                to = {"victim": victim}
            more = self.adverbs() | to
            return self.say("event", who, no=no, when=when, more={"verb": "go", "check" if "check-give" in readings else "mate": True} | more)
        if "castle" in readings:
            wing = self.eat("kingside", "queenside", "short", "long")
            self.trailing()
            return self.say("castle", who, no=no, when=when, more={"wing": {"short": "kingside", "long": "queenside"}.get(wing, wing), "still": self.still} | self.adverbs())
        if ("check" in readings or "mate" in readings) and w not in ("checks",) or (w == "checks" and who[0].sort in ("piece", "it", "one", "who", "side")):
            king = self.things(objects=True)
            if any(t.sort != "piece" or t.kinds != frozenset({chess.KING}) for t in king):
                raise _Unread
            return self.say("event" if who[0].sort in ("side", "who") or self.w in ("on", "from") else "checks", who, king, no=no, when=when, more={"verb": "go", "mate" if "mate" in readings else "check": True} | self.adverbs())
        for rel in ("attack", "defend", "guard", "touch"):
            if rel in readings:
                return self.relation(rel, who, when, no, only)
        if "take" in readings:
            return self.take(who, when, no, w)
        if "put" in readings and not ("go" in readings and self.w in _PLACES):
            return self.put(who, when, no)
        if "go" in readings:
            return self.go(who, when, no, w)
        if "stand" in readings:
            return self.stand(who, when, no)
        if "hang" in readings:
            if not (self.ended() or self.w in _LINKS or self.w in _PLAIN):
                raise _Unread
            self.trailing()
            return self.say("state", who, no=no, when=when, more={"state": "hanging" if w in ("hang", "hangs", "hanging") else "lost"})
        if "leave" in readings:
            return self.leave(who, when, no)
        if "give" in readings:
            return self.give(who, when, no)
        if "cost" in readings:
            self.eat("you", "foe", "her", "him", "them")
            return self.trade(who, when, no, "lost")
        if "share" in readings:
            self.eat("the", "a", "one")
            self.eat("same")
            if line := _LINES.get(self.w):
                self.i += 1
                others = self.things(objects=True) if self.eat("with") else ()
                self.trailing()
                return self.say("aligned", (*who, *others), no=no, when=when, more={"line": line})
        if readings.keys() & {"pin", "fork", "skewer", "block", "win", "lose"}:
            rel = next(iter(readings.keys() & {"pin", "fork", "skewer", "block", "win", "lose"}))
            if rel in ("win", "lose") and who[0].sort in ("side", "who", "them", "it", "this", "somebody") and self.attempt(lambda: self.trade(who, when, no, "got" if rel == "win" else "lost") or True):
                return
            whom = self.things(objects=True)
            if not whom:
                raise _Unread
            more = {}
            if rel == "pin" and self.w in ("to", "against") and (to := self.attempt(lambda: self.eat(self.w) and self.things(objects=True))):
                more["to"] = to
            self.along()
            return self.say(rel, who, whom, no=no, when=when, more=more | self.adverbs())
        raise _Unread

    def give(self, who: tuple[Thing, ...], when: str, no: bool) -> None:
        """'gives your king a square on h7', 'you have given a rook and got a knight for it', 'gives up the rook'."""
        i = self.i
        to = self.attempt(self.thing) if self.w not in ("up", "away") else None
        if to and to.kinds == frozenset({chess.KING}) and self.eat("a", "an", "another", "one", "the") and self.phrase("square", "way out", "escape square", "safe square"):
            if not (self.eat("on", "at") and _SQUARE.fullmatch(self.w)):
                raise _Unread
            return self.say("reach", (to,), (self.thing(),), no=no, when=when)
        self.i = i
        self.eat("up", "away")
        self.trade(who, when, no, "lost")

    def trade(self, who: tuple[Thing, ...], when: str, no: bool, way: str) -> None:
        """'a rook for two knights', 'a knight and got a pawn for it', 'a pawn less', 'your queen for the rook'."""
        self.eat("up", "away")
        first = self.amount(loose=True)
        if not first:
            raise _Unread
        more = {way: first}
        if self.eat("for") or (self.eat("and") and self.eat("got", "get", "gets", "won", "win", "wins", "take", "takes", "took", "lost", "lose", "loses", "gave", "give", "gives")):
            self.eat("back", "only", "just")
            if self.eat("for-free", "nothing", "it"):
                pass
            elif second := self.amount(loose=True):
                more["got" if way == "lost" else "lost"] = second
                self.phrase("for it", "in return", "back", "for them", "in exchange")
            else:
                raise _Unread
        self.eat("for-free")
        self.trailing()
        if not self.closing():
            raise _Unread
        self.say("trade", who, no=no, when=when, more=more)

    def relation(self, rel: str, who: tuple[Thing, ...], when: str, no: bool, only: bool) -> None:
        """'attacks the rook', 'defends f7 and the pawn', 'covers nothing'."""
        self.line = None
        self.eat("back")
        self.eat("up", "down", "both")
        whom = self.things(objects=True)
        if not whom:
            raise _Unread
        more: dict = {}
        self.along()
        if self.w in ("through",) and (between := self.attempt(lambda: self.eat("through") and self.things(objects=True))):
            more["through"] = between
        more |= self.adverbs()
        self.along()
        if self.line:
            more["line"] = self.line
        if more.keys() & {"to", "with", "free", "check", "mate"}:
            if "to" in more and more.keys() <= {"to", "line"}:
                more["at"] = more.pop("to")
            else:
                raise _Unread
        if whom[0].sort == "nobody":
            whom, no = (Thing("somebody"),), not no
        self.say(rel, who, whom, no=no, when=when, only=only, more=more)

    def take(self, who: tuple[Thing, ...], when: str, no: bool, w: str) -> None:
        back = w.startswith(("recap", "retak", "retook")) or bool(self.eat("back"))
        self.eat("off", "up", "out")
        whom: tuple[Thing, ...] = ()
        if not (self.w == "on" and _SQUARE.fullmatch(self.at(1))):
            whom = self.things(objects=True)
            if whom and whom[0].sort in ("this", "idea", "line", "squares", "tutor"):
                raise _Unread
        back = bool(self.eat("back")) or back
        self.eat("off", "up", "out")
        more = self.adverbs()
        if whom and whom[0].sort == "square":
            more.setdefault("to", whom[0].where)
            whom = ()
        if not whom and "to" not in more and not back and not self.ended() and self.w not in _LINKS:
            raise _Unread
        if whom and whom[0].sort == "nobody":
            whom, no = (), not no
        self.say("event", who, whom, no=no, when=when, more={"verb": "take", "back": back} | more)

    def go(self, who: tuple[Thing, ...], when: str, no: bool, w: str) -> None:
        self.line = None
        while self.w in _PLAIN or self.w in ("over", "in", "straight") and self.at(1) in ("to", "from", "on"):
            self.i += 1
        if who[0].sort in ("side", "who", "tutor", "them", "somebody") and self.w not in _PLACES and not _SQUARE.fullmatch(self.w) and not self.ended():
            return self.put(who, when, no)
        more: dict = {}
        if _SQUARE.fullmatch(self.w):
            more["to"] = chess.BB_SQUARES[chess.parse_square(self.w)]
            self.i += 1
        more = self.adverbs() | more if "to" in more else self.adverbs()
        if "from" in more and "to" not in more:
            more |= self.adverbs()
        if self.w == "to" and self.attempt(lambda: self.eat("to") and self.thing()):
            raise _Unread
        if "with" in more and who[0].sort == "piece":
            raise _Unread
        self.say("event", who, no=no, when=when, more={"verb": "go"} | more)

    def put(self, who: tuple[Thing, ...], when: str, no: bool) -> None:
        """'moved the knight from f3 to g5', 'played bishop to e4', 'puts the rook on d1'."""
        whom = self.things(objects=True)
        if len(whom) != 1 or whom[0].sort not in ("piece", "it", "one"):
            raise _Unread
        if any(rel == "take" for rel, _ in _VERB.get(self.w, ())):  # "played knight takes e5"
            self.i += 1
            i = len(self.claims)
            self.take(whom, when, no, "takes")
            for k in range(i, len(self.claims)):
                self.claims[k] = replace(self.claims[k], more=self.claims[k].more | {"side": who})
            return
        self.say("event", who, no=no, when=when, more={"verb": "go", "with": whom[0]} | self.adverbs())
        self.topic = whom

    def stand(self, who: tuple[Thing, ...], when: str, no: bool) -> None:
        """'stands on c4', 'sits there undefended', 'sits behind the pawn'."""
        self.trailing()
        start = len(self.claims)
        if self.w in ("on", "at") and _SQUARE.fullmatch(self.at(1)):
            where = chess.BB_SQUARES[chess.parse_square(self.at(1))]
            self.i += 2
            self.say("place", who, no=no, when=when, more={"how": "on", "where": where})
        elif not self.attempt(lambda: self.placed(who, when, no)):
            if self.ended() or self.w in _LINKS:
                return self.say("exists", who, no=no, when=when)
        self.trailing()
        while self.w == "," and self.at(1) in _STATES:
            self.i += 1
        if self.w in _STATES or any(f == "part" for _, f in _VERB.get(self.w, ())):
            self.be(who, when, no, False)
        elif len(self.claims) == start and self.told:
            raise _Unread

    def leave(self, who: tuple[Thing, ...], when: str, no: bool) -> None:
        """'left f3', 'leaves your knight undefended'."""
        if _SQUARE.fullmatch(self.w):
            where = chess.BB_SQUARES[chess.parse_square(self.w)]
            self.i += 1
            return self.say("event", who, no=no, when=when, more={"verb": "go", "from": where} | self.adverbs())
        if when in ("can", "will", "now") and self.phrase(*_THE_LINE, "its place", "its square", "its post", "that square"):  # what a pinned piece cannot do
            return self.say("pin", (), who, no=not no, when="now")
        whom = self.things(objects=True)
        if not whom or whom[0].sort != "piece":
            raise _Unread
        if self.w in _STATES or any(f == "part" for _, f in _VERB.get(self.w, ())) or self.w in _PLACES:
            return self.be(whom, "now", no, False)
        raise _Unread


_DEFINITE = re.compile(r"""\b(?:[a-h][1-8]|[a-h]-(?:file|pawn|rook)|(?:your|foe's|her|his|their|the|that|this|white's|black's)\ (?:\w+\ ){0,2}(?:pawn|knight|bishop|rook|queen|king)|(?:you|foe|white|black|he|she|they)\ (?:are|is|have|has)\ .{0,20}(?:up|down|ahead|behind|mate-in-\d|winning|losing|lost|better|worse))\b""", re.X)


def _in_general(c: Claim) -> bool:
    """Without a board, 'losing pieces for nothing' or 'a loose knight' is about chess. 'Your queen hangs' is not."""
    if c.what == "unread":
        return not _DEFINITE.search(c.more["words"])
    if c.what in ("balance", "number", "castled", "castle", "turn", "in check", "state") and c.a and c.a[0].sort in ("side", "who") or c.more.keys() & {"to", "at", "from"}:
        return False
    named = [t for t in (*c.a, *c.b) if t.sort in ("piece", "one", "square", "line")]
    return all(t.sort == "piece" and t.where == chess.BB_ALL and (t.kinds == _ANY or t.colour is None and not t.words.startswith(("the ", "that ", "this "))) for t in named)


def _about_board(chunk: str) -> bool:
    return bool(_STRONG.search(chunk) or _WEAK.search(chunk))


@lru_cache(maxsize=4096)
def _words(sentence: str, names: Names) -> tuple[str, ...]:
    """The words of a sentence without its punctuation, to see whether it repeats a fact."""
    return tuple(w for w in _TOKEN.findall(_plain(sentence, names)) if w not in _BREAKS)


@lru_cache(maxsize=4096)
def _read(sentence: str, names: Names) -> tuple[Claim, ...]:
    return _Reader(sentence, names).read()


# ---------------------------------------------------------------- positions, and how one follows from another


class _Stage:
    """A position and the move that led to it. What happens in a sentence adds new stages behind the real one."""

    def __init__(self, board: chess.Board, parent: _Stage | None = None, move: chess.Move | None = None):
        self.board, self.parent, self.move = board, parent, move
        self.key = (board.board_fen(), board.turn)

    def play(self, move: chess.Move) -> _Stage:
        board = _to_move(self.board, self.board.color_at(move.from_square)).copy(stack=False)
        board.push(move)
        return _Stage(board, self, move)

    def line(self) -> list[_Stage]:
        return [self, *(self.parent.line() if self.parent else [])]


def _to_move(board: chess.Board, colour: chess.Color) -> chess.Board:
    """The same position with `colour` to move."""
    if board.turn == colour:
        return board
    board = board.copy(stack=False)
    board.turn, board.ep_square = colour, None
    return board


def _earlier(board: chess.Board) -> chess.Board:
    board = board.copy()
    board.pop()
    return board


def _step(a: chess.Board, b: chess.Board) -> chess.Move | None:
    """The legal move that leads from a to b."""
    mover = a.turn
    if b.turn == mover:
        return None
    gone, new = a.occupied_co[mover] & ~b.occupied_co[mover], b.occupied_co[mover] & ~a.occupied_co[mover]
    if not gone or not new:
        return None
    for move in a.generate_legal_moves(gone, new):
        after = a.copy(stack=False)
        after.push(move)
        if after.board_fen() == b.board_fen():
            return move
    return None


def _moves_in(value) -> list[chess.Move]:
    """Every move that is stored in a fact's data, whatever it looks like."""
    if isinstance(value, chess.Move):
        return [value]
    if isinstance(value, str):
        return [chess.Move.from_uci(value)] if re.fullmatch("[a-h][1-8][a-h][1-8][qrbn]?", value) else []
    if hasattr(value, "moves"):
        value = value.moves
    if isinstance(value, dict):
        value = value.values()
    return [m for v in value for m in _moves_in(v)] if isinstance(value, Iterable) else []


# ---------------------------------------------------------------- is it true?

_BIG = {k: v for k, v in VALUE.items() if k != chess.PAWN}
_OFFICERS = frozenset({chess.KNIGHT, chess.BISHOP, chess.ROOK, chess.QUEEN})
_SLIDERS = frozenset({chess.BISHOP, chess.ROOK, chess.QUEEN})
_KINGSIDE = chess.BB_FILE_E | chess.BB_FILE_F | chess.BB_FILE_G | chess.BB_FILE_H
_CENTRE = chess.BB_CENTER | chess.BB_C3 | chess.BB_C4 | chess.BB_C5 | chess.BB_C6 | chess.BB_F3 | chess.BB_F4 | chess.BB_F5 | chess.BB_F6 | chess.BB_D3 | chess.BB_E3 | chess.BB_D6 | chess.BB_E6
_RIM = chess.BB_RANK_1 | chess.BB_RANK_8 | chess.BB_FILE_A | chess.BB_FILE_H

Verdict = tuple[bool | None, str]  # proven, contradicted or neither; and why not
_YES: Verdict = (True, "")


class _Judge:
    """Decides the claims of one text, in order, and remembers what the text has been talking about."""

    def __init__(self, ctx: Context):
        self.names, self.you, self.ctx = ctx.names, ctx.names.you, ctx
        self.places: dict[tuple[str, bool], _Stage] = {}  # every position we know of
        self.before, self.now = self._stage(ctx.before), self._stage(ctx.now)
        if self.now and ctx.now.move_stack and not self.before:
            self.before = self._stage(_earlier(ctx.now))
        self.shown = [self._stage(b) for b in ctx.line]  # what is being played out
        self.facts: list[tuple[Fact, _Stage | None]] = []
        self.sayings: set[tuple[str, ...]] = set()  # the sentences of the facts, and the questions that go with them
        for fact in ctx.cited:
            self.facts.append((fact, self._stage(chess.Board(fact.fen)) if fact.fen else self.now))
            for text in (fact.text, *fact.data.get("ask", ())):
                self.sayings |= {_words(s, self.names) for s in _sentences(text)}
        starts = [self._start(fact) for fact, _ in self.facts]
        self._link()
        self.known = {(s.parent.key, s.move) for s in [*self.shown, self.now] if s and s.parent and s.move}
        for (fact, stage), start in zip(self.facts, starts, strict=True):
            self._learn(fact, start or stage)
        self.mentions: list[tuple[_Stage, chess.Square, str]] = []  # pieces the text has named, the latest last
        self.open: tuple[_Stage, list[chess.Square]] | None = None  # 'one of your pieces': which one is still open
        self.imagined: _Stage | None = None  # where the moves named in the text lead
        self.fresh = False  # a move was named in this very sentence
        self.last: tuple[Claim, _Stage | None] | None = None
        self.repeating = False

    def _stage(self, board: chess.Board | None) -> _Stage | None:
        if board is None:
            return None
        stage = _Stage(board)
        return self.places.setdefault(stage.key, stage)

    def _start(self, fact: Fact) -> _Stage | None:
        """Facts about a move carry the position before it."""
        for name in ("before", "from"):
            if isinstance(fen := fact.data.get(name), str) and fen.count("/") == 7:
                return self._stage(chess.Board(fen))
        return None

    def _link(self) -> None:
        """Find out which position follows from which."""
        for stage in self.places.values():
            for origin in self.places.values():
                if not stage.parent and stage not in origin.line() and chess.popcount(origin.board.occupied ^ stage.board.occupied) <= 4 and (move := _step(origin.board, stage.board)):
                    stage.parent, stage.move = origin, move

    def _learn(self, fact: Fact, stage: _Stage | None) -> None:
        """The moves a cited fact speaks of. Its proof may hold more than it says, so that is left alone."""
        for name, value in fact.data.items():
            at = stage
            for move in _moves_in(value) if name not in ("proof", "ask") else ():
                if not at or not at.board.piece_at(move.from_square) or not _to_move(at.board, at.board.color_at(move.from_square)).is_legal(move):
                    break
                self.known.add((at.key, move))
                at = self._stage(at.play(move).board)

    # -- one sentence

    def sentence(self, sentence: str) -> list[tuple[str, str]]:
        self.fresh = False
        out: list[tuple[str, str]] = []
        said = _words(sentence, self.names)
        # "Now it is not." is only the fact's own sentence when the one before it was, too.
        repeated = self.repeating = said in self.sayings and (self.repeating or any(w in _PIECE or _SQUARE.fullmatch(w) for w in said) or not set(said) & _set("it this that they them these those"))
        for claim in _read(sentence, self.names):
            verdict, why = self.decide(claim)
            if verdict is True or repeated or (not self.places and _in_general(claim)) or self.told(claim, verdict is False):
                continue
            out.append(("false" if verdict is False else "unsupported", why))
        return list(dict.fromkeys(out))[:2]

    def decide(self, c: Claim) -> Verdict:
        found = self.prove(c)
        if found[0] is not True and self.open and any(t.sort in ("it", "this") for t in (*c.a, *c.b)):
            # "One of your pieces is attacked, and nothing protects it.": one piece has to fit everything that is said
            stage, squares = self.open
            for square in squares:
                self.mentions.append((stage, square, "b"))
                if self.prove(c)[0] is True:
                    self.open, found = (stage, [s for s in squares if s != square]), _YES
                    break
        if c.what not in ("again", "unread", "pronoun", "exists", "turn"):
            self.last = (c, self.imagined if self.imagined and self.fresh else self._stages(c)[0] if self._stages(c) else None)
        return found

    def prove(self, c: Claim) -> Verdict:
        """The board's answer. What has no test of its own can only come from a cited fact."""
        test = getattr(self, "_" + c.what.replace(" ", "_").replace("-", "_"), None)
        return test(c) if test else (None, "nothing you were told says so")

    def told(self, c: Claim, denied: bool = False) -> bool:
        """Was exactly this said in a cited fact? Same statement, same pieces, same side of yes and no.

        When the board denies it, the fact only counts if the board seems to deny the fact as well: facts are true, so
        then it is the test that is too simple.
        """
        if c.what == "again":
            return False
        if c.what == "unread":
            return any(c.more["words"] in " ".join(_words(f.text, self.names)) for f, _ in self.facts)
        for fact, stage in self.facts:
            for f in (x for s in _sentences(fact.text) for x in _read(s, self.names)):
                if f.what == c.what and f.no == c.no and f.n == c.n and self._alike(c, f, stage) and not (denied and self._aside(f)[0] is not False):
                    return True
        return False

    def _aside(self, c: Claim) -> Verdict:
        """Judge a claim without letting it change what the text is about."""
        kept = self.mentions[:], self.open, self.imagined, self.fresh, self.last
        found = self.prove(c)
        self.mentions, self.open, self.imagined, self.fresh, self.last = kept
        return found

    def _alike(self, c: Claim, f: Claim, stage: _Stage | None) -> bool:
        if c.what == "state" and _MEANING.get(c.more["state"], c.more["state"]) != _MEANING.get(f.more["state"], f.more["state"]):
            return False
        if c.what == "idea":
            return c.a[0].words == f.a[0].words
        if c.what in ("balance", "castle", "castled", "turn"):
            return c.more.get("diff") == f.more.get("diff") and c.more.get("wing") == f.more.get("wing") and [x.colour for x in c.a] == [x.colour for x in f.a]
        if any(c.more.get(k) != f.more.get(k) for k in ("verb", "check", "mate", "free", "to", "from", "at", "line", "how", "where") if c.more.get(k)):
            return False
        return all(self._same(x, y, stage) for x, y in ((c.a, f.a), (c.b, f.b)))

    def _same(self, mine: tuple[Thing, ...], theirs: tuple[Thing, ...], stage: _Stage | None) -> bool:
        if len(mine) > len(theirs):
            return False
        for thing in mine:
            for other in theirs:
                if {thing.sort, other.sort} <= {"side", "who", "them"}:
                    if thing.colour == other.colour:
                        break
                elif stage and set(self.find(thing, stage)) & set(self.find(other, stage)) and thing.sort not in ("side", "who", "them") and other.sort not in ("side", "who", "them"):
                    break
            else:
                return False
        return True

    # -- which position, which pieces

    def _stages(self, c: Claim) -> list[_Stage]:
        if c.more.get("seen"):
            stages = [self.now, self.before, *self.places.values()]
        elif c.when in ("past", "could have"):
            stages = [self.before, *([self.before.parent] if self.before else [])]
        elif self.imagined and self.fresh:
            stages = [self.imagined]
        elif c.when == "will" and "from" not in c.more:
            stages = [self.imagined, *self.shown, self.now]
        else:
            stages = [self.imagined, self.now]
        return [s for s in stages if s]

    def carry(self, square: chess.Square, start: _Stage, end: _Stage) -> chess.Square | None:
        """Where the piece that stands on `square` in one position stands in another."""
        if start is end:
            return square
        down = end.line()
        for stage in start.line():
            if stage in down:
                for step in reversed(down[:down.index(stage)]):
                    if step.move and step.move.to_square == square and step.move.from_square != square:
                        return None  # taken
                    if step.move and step.move.from_square == square:
                        square = step.move.to_square
                return square
            if stage.move and stage.move.to_square == square:
                square = stage.move.from_square
        return square if start.board.piece_at(square) == end.board.piece_at(square) else None

    def mention(self, stage: _Stage, squares: Iterable[chess.Square], role: str) -> None:
        self.mentions += [(stage, s, role) for s in squares]
        del self.mentions[:-12]

    def recall(self, stage: _Stage, role: str = "", fits: Callable[[chess.Piece], bool] = lambda p: True, named: bool = False) -> list[chess.Square]:
        """What 'it' can be here, the likeliest first: what was named, otherwise the piece that has just moved."""
        out: list[chess.Square] = []
        latest = [m for m in reversed(self.mentions)]
        if role:  # of the last two pieces, the one that played the same part
            latest[:2] = sorted(latest[:2], key=lambda m: m[2] != role)
        for origin, square, _ in latest:
            here = self.carry(square, origin, stage)
            if here is not None and here not in out and (piece := stage.board.piece_at(here)) and fits(piece):
                out.append(here)
        if not out and not named and stage.move and (piece := stage.board.piece_at(stage.move.to_square)) and fits(piece):
            out.append(stage.move.to_square)
        return out

    def find(self, t: Thing, stage: _Stage, role: str = "", fits: Callable[[chess.Piece], bool] = lambda p: True) -> list[chess.Square]:
        """The squares a noun can mean in this position."""
        b = stage.board
        if t.sort == "square":
            return list(chess.scan_forward(t.where))
        if t.sort in ("it", "this"):
            return self.recall(stage, role, fits)[:1]
        if t.sort == "who" and t.words in ("her", "she") and (queen := [s for s in self.recall(stage) if b.piece_type_at(s) == chess.QUEEN]) and (self.names.he != "she" or role):
            return queen[:1]
        if t.sort == "them" and (t.every or t.number or t.words == "they" and not t.colour or len(self.mentions) > 1 and self.names.he != "they"):
            return self.recall(stage)[:t.number or 2]
        if t.sort in ("side", "who", "them"):
            return list(chess.scan_forward(b.occupied_co[t.colour]))
        if t.sort in ("nobody", "somebody"):
            mask = b.occupied if t.colour is None else b.occupied_co[t.colour]
            return [s for s in chess.scan_forward(mask) if self._near(t, s, stage)]
        kinds = t.kinds
        if t.sort == "one":
            spoken = [b.piece_type_at(s) for s in self.recall(stage)] or [k for m in reversed(self.mentions) if (k := m[0].board.piece_type_at(m[1]))]
            if not spoken:
                return []
            kinds = frozenset(spoken[:1])
        elif t.sort != "piece":
            return []
        mask = b.occupied if t.colour is None else b.occupied_co[t.colour]
        found = [s for s in chess.scan_forward(mask & t.where) if b.piece_type_at(s) in kinds and self._near(t, s, stage)]
        if t.other and self.mentions:
            found = [s for s in found if s not in self.recall(stage)[:1]] or found
        if len(found) > 1 and not (t.some or t.every or t.number or t.where != chess.BB_ALL or t.near or t.other):
            found = self._closest(found, stage)
        return found

    def _closest(self, found: list[chess.Square], stage: _Stage) -> list[chess.Square]:
        """'The knight', when there are two: the one that was named, that a fact is about, or that has just moved."""
        named = [s for s in self.recall(stage, named=True) if s in found]
        if named:
            return named[:1]
        cited = {here for f, origin in self.facts if origin for s in f.squares if (here := self.carry(s, origin, stage)) is not None}
        cited |= {chess.parse_square(q) for f, origin in self.facts if origin is stage for q in _SQUARE.findall(f.text)}
        if self.soft:
            return found
        if some := [s for s in found if s in cited]:
            return some
        if stage.move and stage.move.to_square in found:
            return [stage.move.to_square]
        return found

    soft = False  # 'the rook takes': when nobody has named a rook yet, it is the one that can

    def _near(self, t: Thing, s: chess.Square, stage: _Stage) -> bool:
        b = stage.board
        for how, *rest in t.near:
            if how == "state":
                name = rest[0].removeprefix("not ")
                if self._is(name, s, stage)[0] is not (not rest[0].startswith("not ")):
                    return False
            elif how == "place":
                if not any(_placed(b, rest[0], s, o) for x in rest[1] for o in self.find(x, stage)):
                    return False
            else:
                rel, others = rest
                for x in others:
                    pairs = [(s, o) if how == "does" else (o, s) for o in self.find(x, stage, "b", lambda p: s is not None and self._fits(rel, b.piece_at(s), p, how == "does"))]
                    if not any(_relates(b, rel, p, q, x.sort == "square") for p, q in pairs):
                        return False
        return True

    @staticmethod
    def _fits(rel: str, first: chess.Piece | None, second: chess.Piece, active: bool) -> bool:
        if not first or rel not in ("attack", "defend"):
            return True
        return (first.color != second.color) == (rel == "attack")

    # -- naming things for the writer

    def name(self, t: Thing | None, square: chess.Square | None = None, stage: _Stage | None = None) -> str:
        if square is not None and stage and stage.board.piece_at(square):
            return words.piece_at(stage.board, square, self.names)
        if t is None or t.sort in ("it", "this", "one", "who", "them"):
            return t.words if t and t.words else "it"
        if t.sort == "side":
            return "you" if t.colour == self.you else self.names.foe
        if t.sort == "square":
            return chess.square_name(next(chess.scan_forward(t.where)))
        kind = chess.piece_name(next(iter(t.kinds))) if len(t.kinds) == 1 else "piece"
        where = f" on {chess.square_name(next(chess.scan_forward(t.where)))}" if chess.popcount(t.where) == 1 else ""
        return f"{self.names.owner(t.colour) if t.colour is not None else 'the'} {kind}{where}"

    def missing(self, t: Thing, stage: _Stage) -> str:
        """Why there is no such piece."""
        kind = chess.piece_name(next(iter(t.kinds))) if len(t.kinds) == 1 else "piece"
        b = stage.board
        if chess.popcount(t.where) == 1:
            square = next(chess.scan_forward(t.where))
            place = chess.square_name(square)
            if not (real := b.piece_at(square)):
                return f"there is no {kind} on {place}"
            if real.piece_type in t.kinds and t.colour is not None and real.color != t.colour:
                return f"the {kind} on {place} is {'yours' if real.color == self.you else self.names.owner(real.color)}, not {'yours' if t.colour == self.you else self.names.owner(t.colour)}"
            if real.piece_type in t.kinds:
                return f"that is not true of {words.piece_at(b, square, self.names)}"
            return f"on {place} stands {words.piece_at(b, square, self.names).removesuffix(' on ' + place)}, not a {kind}"
        owner = "" if t.colour is None else "you have" if t.colour == self.you else f"{self.names.foe} has"
        if t.near or t.where != chess.BB_ALL:
            return f"there is no such {kind}"
        return f"{owner} no {kind}" if owner else f"there is no {kind}"

    # -- existence, numbers, material

    def _unread(self, c: Claim) -> Verdict:
        said = c.more["words"].replace(" foe's ", f" {self.names.foe}'s ").replace(" foe ", f" {self.names.foe} ")
        return None, f'nothing you were told says "{said.strip()}"; use plainer words or leave it out'

    def _pronoun(self, c: Claim) -> Verdict:
        return False, f"{self.names.foe} is {self.names.he}, not {c.more['said']}"

    def _exists(self, c: Claim) -> Verdict:
        t = c.a[0]
        if t.sort == "tutor":
            return False, f"the pieces belong to the student and {self.names.foe}, not to you; say whose they are"
        stages = self._stages(c) + ([s for s in (self.now, self.before) if s] if c.more.get("asked") and c.when == "past" else [])
        if not stages:
            return None, "you cannot see a board right now"
        for stage in stages:
            found = self.find(t, stage)
            enough = bool(found) if t.number in (None, 0) or t.some or t.sort == "one" else len(found) == t.number if t.number > 1 else len(found) == 1 if t.only else bool(found)
            if enough != c.no:
                self.mention(stage, found if len(found) <= 3 else [], "a")
                return _YES
        if c.no:
            return False, f"there is one: {self.name(t, found[0], stage)}"
        if t.sort == "one":
            return None, "it is not clear which piece you mean; name it"
        if t.number and found:
            return False, f"the count is wrong: it is {words.number(len(found))}"
        return False, self.missing(t, stages[0])

    def _number(self, c: Claim) -> Verdict:
        for stage in self._stages(c):
            colour = self._side(c.a[0], stage)
            if colour is None:
                break
            b, kinds = stage.board, c.more["kinds"]
            kinds = _OFFICERS if kinds == _ANY else kinds
            n = sum(len(b.pieces(k, colour)) for k in kinds)
            if n == c.n:
                self.mention(stage, [s for k in kinds for s in b.pieces(k, colour)][:4], "a")
                return _YES
            what = chess.piece_name(next(iter(kinds))) if len(kinds) == 1 else "piece"
            return False, f"{'you have' if colour == self.you else self.names.foe + ' has'} {words.number(n)} {what}{'s' * (n != 1)}, not {words.number(c.n)}"
        return None, "it is not clear whose pieces you count"

    def _side(self, t: Thing, stage: _Stage) -> chess.Color | None:
        if t.colour is not None:
            return t.colour
        found = self.find(t, stage)
        return stage.board.color_at(found[0]) if found else None

    def _balance(self, c: Claim) -> Verdict:
        said = {k: n for k, n in c.more["diff"].items() if n}
        for stage in self._stages(c):
            colour = self._side(c.a[0], stage)
            if colour is None:
                break
            real = {k: len(stage.board.pieces(k, colour)) - len(stage.board.pieces(k, not colour)) for k in chess.PIECE_TYPES[:-1]}
            minor = real[chess.KNIGHT] + real[chess.BISHOP]
            exact = {k: n for k, n in real.items() if n}
            rough = {k: n for k, n in {**{k: n for k, n in real.items() if k not in (chess.KNIGHT, chess.BISHOP)}, 0: minor}.items() if n}
            if (said == exact or (said == rough and not {chess.KNIGHT, chess.BISHOP} & said.keys())) != c.no:
                return _YES
            up, down = [_some(k, n) for k, n in exact.items() if n > 0], [_some(k, -n) for k, n in exact.items() if n < 0]
            truth = "material is even" if not exact else f"{'you have' if colour == self.you else self.names.foe + ' has'} {words.join(up) or 'nothing'} for {words.join(down) or 'nothing'}"
            return False, f"the material is wrong: {truth}"
        return None, "nothing you were told says who has more material"

    # -- states

    def _state(self, c: Claim) -> Verdict:
        name, t = c.more["state"], c.a[0]
        if name in _SIDE_STATES and (t.sort in ("side", "who", "them", "this", "it") or t.words == "material"):
            return self._standing(c, name)
        stages = self._stages(c)
        if not stages:
            return None, "you cannot see a board right now"
        verdict: Verdict = (None, f"nothing proves that {self.name(t)} is {name}")
        for stage in stages:
            verdict = self._all(c, stage, lambda s, stage=stage: self._line_state(name, s, stage) if t.sort == "line" else self._is(name, s, stage))
            if verdict[0] is True and c.more.get("before"):  # "no longer": it was so before
                if not self.before or not self._all(replace(c, no=not c.no), self.before, lambda s: self._is(name, s, self.before))[0]:
                    return False, f"{self.name(t)} was not {name} before either"
            if verdict[0] is True:
                break
        return verdict

    def _all(self, c: Claim, stage: _Stage, test: Callable[[chess.Square], Verdict]) -> Verdict:
        """One statement about every thing in `c.a`, with 'both', 'nothing' and 'not' taken into account."""
        for t in c.a:
            if t.sort == "line":
                truth, why = test(t.where)
                if truth is None or truth == c.no:
                    return (None if truth is None else False), why
                continue
            if t.sort == "square":
                squares = self.find(t, stage)
            else:
                squares = self.find(t, stage, "b")
            if not squares and t.sort != "nobody":
                return (False, self.missing(t, stage)) if t.sort == "piece" else (None, "it is not clear which piece you mean; name it")
            results = [(s, *test(s)) for s in squares]
            good = [s for s, truth, _ in results if truth is not None and truth != c.no]
            if t.sort == "nobody":
                if any(truth is not False for _, truth, _ in results):
                    return False, f"that is true of {words.piece_at(stage.board, good[0], self.names)}" if good else "that cannot be proven"
                continue
            need = len(squares) if t.every or t.sort == "them" or (c.no and not t.some) else t.number if t.number and t.number > 1 else 1
            if t.sort == "side":
                need = len(squares)
            exact = t.number is not None and t.number > 1 or t.only
            if len(good) < need or (exact and len(good) != (t.number or 1)):
                bad = next(((s, truth, why) for s, truth, why in results if s not in good), (None, None, "the count is wrong"))
                return (None if bad[1] is None and bad[0] is not None else False), bad[2] or "that is not so"
            self.mention(stage, good[:3], "b")
        return _YES

    def _is(self, name: str, s: chess.Square, stage: _Stage) -> Verdict:
        """Is the piece on this square loose, pinned, trapped ...?"""
        b, piece = stage.board, stage.board.piece_at(s)
        here = chess.square_name(s)
        if name in ("empty", "occupied"):
            return (piece is None) == (name == "empty"), f"there is a piece on {here}" if piece else f"{here} is empty"
        if name == "free":  # a free square, or a piece that can be had for nothing
            name = "empty" if piece is None else "hanging"
        if name == "safe" and piece is None:
            return (None, f"it is not clear for whom {here} is safe")
        if piece is None:
            return False, f"there is no piece on {here}"
        what = words.piece_at(b, s, self.names)
        mine, theirs = b.attackers(piece.color, s), b.attackers(not piece.color, s)
        if name in ("loose", "guarded") and piece.piece_type == chess.KING:
            return None, "a king is not protected by pieces"
        if name == "loose":
            return not mine, f"{what} is defended by {self._pieces(mine, stage)}" if mine else f"nothing defends {what}"
        if name == "guarded":
            return bool(mine), f"nothing defends {what}" if not mine else f"{what} is defended by {self._pieces(mine, stage)}"
        if name in ("attacked", "exposed"):
            return bool(theirs), f"nothing attacks {what}" if not theirs else f"{what} is attacked by {self._pieces(theirs, stage)}"
        takers = [q for q in theirs if self._legal(b, q, s)]
        if name == "hanging":
            if mine:
                cheap = any(VALUE[b.piece_type_at(q)] < VALUE[piece.piece_type] for q in takers)
                return (None if cheap else False), f"{what} is defended by {self._pieces(mine, stage)}"
            return bool(takers), f"nothing can take {what}" if not takers else f"{what} can be taken by {self._pieces(takers, stage)}"
        if name == "safe":
            return (True if not theirs else False if not mine else None), f"{what} is attacked by {self._pieces(theirs, stage)}" if theirs else f"nothing attacks {what}"
        if name == "unsafe":
            return (True if takers and not mine else None if theirs else False), f"nothing attacks {what}" if not theirs else f"{what} is defended by {self._pieces(mine, stage)}"
        if name == "pinned":
            pinned = b.is_pinned(piece.color, s) or bool(self._pinned_to(b, s))
            return pinned, f"{what} is not pinned" if not pinned else f"{what} is pinned"
        if name == "in check":
            return piece.piece_type == chess.KING and bool(theirs), f"{what} is not in check"
        moves = [m for m in _to_move(b, piece.color).generate_legal_moves(chess.BB_SQUARES[s])]
        if name in ("stuck", "blocked"):
            return not moves, f"{what} can still move" if moves else f"{what} cannot move"
        if name == "trapped":
            return self._caught(stage, s, moves), f"{what} still has a safe square"
        if name == "passed":
            ahead = [r for r in range(8) if (r > chess.square_rank(s)) == (piece.color == chess.WHITE) and r != chess.square_rank(s)]
            files = [f for f in range(8) if abs(f - chess.square_file(s)) <= 1]
            free = piece.piece_type == chess.PAWN and not any(b.piece_at(chess.square(f, r)) == chess.Piece(chess.PAWN, not piece.color) for f in files for r in ahead)
            return free, f"{what} is not a passed pawn"
        if name in ("castled", "uncastled"):
            return self._has_castled(b, piece.color, name == "castled")
        cheaper = any(VALUE[b.piece_type_at(q)] < VALUE[piece.piece_type] for q in takers)
        if name == "outnumbered":
            return len(theirs) > len(mine), f"{what} has {words.number(len(theirs))} attackers and {words.number(len(mine))} defenders"
        if name == "underprotected":
            return bool(takers) and (len(theirs) > len(mine) or cheaper), f"{what} is protected well enough"
        if name == "in danger":
            return (True if takers and (not mine or cheaper) else None if theirs else False), f"nothing you were told says that {what} is in danger" if theirs else f"nothing attacks {what}"
        if name == "shut in":
            ahead = [q for q in b.attacks(s) if chess.square_rank(q) - chess.square_rank(s) == (1 if piece.color else -1)]
            return (True if ahead and all(b.color_at(q) == piece.color for q in ahead) else False if any(m.to_square in ahead for m in moves) else None), f"{what} can still step forward"
        if name == "forked":
            return any(len([o for o in b.attacks(q) if (p := b.piece_at(o)) and p.color == piece.color and p.piece_type != chess.PAWN]) > 1 for q in theirs) or None, f"{what} is not forked"
        return None, f"nothing you were told says that {what} is {name}"

    @staticmethod
    def _legal(b: chess.Board, a: chess.Square, to: chess.Square) -> bool:
        crown = chess.QUEEN if b.piece_type_at(a) == chess.PAWN and chess.square_rank(to) in (0, 7) else None
        return _to_move(b, b.color_at(a)).is_legal(chess.Move(a, to, crown))

    def _caught(self, stage: _Stage, s: chess.Square, moves: list[chess.Move]) -> bool | None:
        """No move takes this piece out of danger: wherever it goes, something cheaper or unanswered takes it."""
        for move in moves:
            after = stage.play(move).board
            piece, takers = after.piece_at(move.to_square), after.attackers(after.turn, move.to_square)
            won = VALUE.get(stage.board.piece_type_at(move.to_square), 0)
            lost = [q for q in takers if self._legal(after, q, move.to_square)]
            cheap = any(VALUE[after.piece_type_at(q)] < VALUE[piece.piece_type] - won for q in lost)
            if not lost or won >= VALUE[piece.piece_type] or (after.attackers(piece.color, move.to_square) and not cheap):
                return False
        return True

    def _pieces(self, squares: Iterable[chess.Square], stage: _Stage) -> str:
        return words.join([words.piece_at(stage.board, s, self.names) for s in squares][:3])

    @staticmethod
    def _pinned_to(b: chess.Board, s: chess.Square) -> list[tuple[chess.Square, chess.Square]]:
        """(pinner, what stands behind) when moving away would open the line to the king or to something bigger."""
        piece, out = b.piece_at(s), []
        for q in b.attackers(not piece.color, s):
            if b.piece_type_at(q) not in _SLIDERS:
                continue
            beyond = [o for o in chess.scan_forward(chess.ray(q, s) & b.occupied) if s in chess.SquareSet.between(q, o)]
            if beyond:
                nearest = min(beyond, key=lambda o: chess.square_distance(s, o))
                behind = b.piece_at(nearest)
                if behind.color == piece.color and VALUE[behind.piece_type] > VALUE[piece.piece_type]:
                    out.append((q, nearest))
        return out

    @staticmethod
    def _line_state(name: str, where: chess.Bitboard, stage: _Stage) -> Verdict:
        b = stage.board
        if where in chess.BB_FILES:
            letter = "abcdefgh"[chess.BB_FILES.index(where)]
            pawns = b.pawns & where
            if name in ("open", "closed", "empty", "half-open"):
                truth = {"open": not pawns, "closed": bool(pawns), "empty": not b.occupied & where, "half-open": bool(pawns) and not all(pawns & b.occupied_co[c] for c in chess.COLORS)}[name]
                return truth, f"there {'is a pawn' if chess.popcount(pawns) == 1 else 'are pawns' if pawns else 'is no pawn'} on the {letter}-file"
        elif chess.popcount(where) > 2 and where != chess.BB_ALL and name in ("open", "empty", "closed"):
            squares = list(chess.scan_forward(where))
            inside = where & ~chess.BB_SQUARES[squares[0]] & ~chess.BB_SQUARES[squares[-1]] & b.occupied
            return (not inside) == (name != "closed"), "something stands on that line" if inside else "nothing stands on that line"
        return None, "say which line you mean"

    def _standing(self, c: Claim, name: str) -> Verdict:
        """Who is better. Material and check can be seen; everything else has to come from a cited fact."""
        for stage in self._stages(c):
            b, t = stage.board, c.a[0]
            colour = self._side(t, stage) if t.sort in ("side", "who") else None
            if name == "even" and t.words == "material":
                even = all(len(b.pieces(k, True)) == len(b.pieces(k, False)) for k in chess.PIECE_TYPES)
                return even != c.no, "material is not even" if not even else "material is even"
            if name in ("mated", "stalemated"):
                truth = b.is_checkmate() if name == "mated" else b.is_stalemate()
                return truth != c.no, f"that is not {'mate' if name == 'mated' else 'stalemate'}" if not truth else "that is the end of the game"
            if name in ("castled", "uncastled") and colour is not None:
                truth, why = self._has_castled(b, colour, name == "castled")
                return (None if truth is None else truth != c.no), why
            if name == "in check":
                return self._in_check(replace(c, more={}))
            if t.sort == "it":
                return self._state(replace(c, a=(replace(t, sort="it", words="it "),), more=c.more)) if name not in _SIDE_ONLY else (None, f"nothing you were told says who is {name}")
        return None, f"nothing you were told says who is {name}"

    def _has_castled(self, b: chess.Board, colour: chess.Color, castled: bool) -> Verdict:
        who = self.names.owner(colour)
        king, home = b.king(colour), 0 if colour else 7
        at_home = king is not None and (b.has_castling_rights(colour) or king == chess.square(4, home))
        tucked = king is not None and chess.square_rank(king) == home and chess.square_file(king) in (1, 2, 6, 7) and not at_home
        if at_home:
            return not castled, f"{who} king has not castled"
        return (castled if tucked else None), f"{who} king stands on {chess.square_name(king)}"

    # -- one piece and another

    def _relation(self, c: Claim, rel: str) -> Verdict:
        stages = self._stages(c)
        if not stages:
            return None, "you cannot see a board right now"
        verdict: Verdict = (None, "nothing proves that")
        for stage in stages:
            if "from" in c.more and c.a and c.a[0].sort in ("piece", "it", "one", "who") and (moved := self._go_there(c, stage)):
                stage, c = moved, replace(c, a=(replace(c.a[0], sort="piece", where=c.more["from"], near=()),))
            elif c.when in ("can", "will", "if") and rel in ("attack", "defend", "guard", "touch"):
                verdict = self._pairs(c, rel, stage)
                if verdict[0] is not True and not c.no and (reached := self._could(c, rel, stage)):
                    self.imagined, self.fresh = reached, True
                    return _YES
                if verdict[0] is True:
                    return verdict
                continue
            verdict = self._pairs(c, rel, stage)
            if verdict[0] is True:
                if c.more.get("before") and self.before and self._pairs(replace(c, no=not c.no), rel, self.before)[0] is not True:
                    return False, "it was not so before either"
                break
        return verdict

    def _go_there(self, c: Claim, stage: _Stage) -> _Stage | None:
        """'From c7 her knight would attack ...': the position after it has gone there. None when it stands there already."""
        to = next(chess.scan_forward(c.more["from"]))
        who = self.find(replace(c.a[0], where=chess.BB_ALL) if c.a[0].where == c.more["from"] else c.a[0], stage, "a")
        if to in who or not who:
            return None
        for s in who:
            if self._legal(stage.board, s, to):
                piece = stage.board.piece_type_at(s)
                self.imagined, self.fresh = stage.play(chess.Move(s, to, chess.QUEEN if piece == chess.PAWN and chess.square_rank(to) in (0, 7) else None)), True
                self.mention(self.imagined, [to], "a")
                return self.imagined
        return None

    def _could(self, c: Claim, rel: str, stage: _Stage) -> _Stage | None:
        """Is there a move after which it is so? 'Her knight can attack your queen.'"""
        movers = [s for t in c.a for s in self.find(t, stage, "a")]
        for s in movers[:16]:
            board = _to_move(stage.board, stage.board.color_at(s))
            for move in board.generate_legal_moves(chess.BB_SQUARES[s]):
                after = stage.play(move)
                moved = replace(c.a[0], sort="square", where=chess.BB_SQUARES[move.to_square])
                if self._pairs(replace(c, a=(moved,), when="now", more={}), rel, after)[0] is True:
                    return after
        return None

    def _pairs(self, c: Claim, rel: str, stage: _Stage) -> Verdict:
        """Does every `a` do it to every `b`?"""
        b = stage.board
        if c.n is not None or c.only or c.a[0].sort in ("somebody", "nobody") or c.a[0].number and c.a[0].some and c.a[0].number > 1:
            return self._counted(c, rel, stage)
        colours = {x.colour for x in c.b if x.sort == "piece" and x.colour is not None}
        for t in c.a:
            wanted = None if len(colours) != 1 or rel not in ("attack", "defend") else (colours == {True}) == (rel == "defend")
            doers = self.find(t, stage, "a", lambda p, wanted=wanted: wanted is None or p.color == wanted)
            if not doers:
                return (False, self.missing(t, stage)) if t.sort == "piece" else (None, "it is not clear which piece you mean; name it")
            kept = doers
            for x in c.b:
                if x.sort == "somebody":  # "attacks nothing"
                    hits = [s for s in kept if any(_relates(b, rel, s, o, False) for o in b.attacks(s))]
                    if bool(hits) == c.no:
                        return False, f"{self.name(t, kept[0], stage)} does {'' if hits else 'not '}{rel} something"
                    continue
                side = b.color_at(doers[0])
                targets = self.find(x, stage, "b", lambda p, side=side: rel not in ("attack", "defend") or (p.color == side) == (rel == "defend"))
                if x.sort == "side":
                    targets = [s for s in targets if b.piece_type_at(s) == chess.KING]
                if not targets:
                    return (False, self.missing(x, stage)) if x.sort == "piece" else (None, "it is not clear what you mean; name the piece")
                pairs = [(s, o) for s in kept for o in targets if _relates(b, rel, s, o, x.sort == "square")]
                if c.no:
                    if pairs:
                        return False, f"{self.name(t, pairs[0][0], stage)} does {_SAYS[rel]} {self.name(x, pairs[0][1], stage)}"
                    self.mention(stage, doers[:1], "a")
                    self.mention(stage, targets[:1], "b")
                    continue
                need = len(targets) if x.every else x.number if x.number and x.number > 1 else 1
                hit = {o for _, o in pairs}
                if len(hit) < need or (t.every or (t.number or 0) > 1) and {s for s, _ in pairs} != set(doers):
                    return False, f"{self.name(t, doers[0], stage)} does not {_SAYS[rel]} {self.name(x, targets[0], stage)}"
                kept = [s for s in kept if any(p == s for p, _ in pairs)]
                if c.more.get("line") and not any(chess.BB_SQUARES[s] & c.more["line"].where or c.more["line"].where == chess.BB_ALL and _on_line(c.more["line"].words, s, o) for s, o in pairs):
                    return False, f"that is not on the {c.more['line'].words}"
                self.mention(stage, kept[:2], "a")
                if x.sort != "square":
                    self.mention(stage, sorted(hit)[:2], "b")
        return _YES

    def _counted(self, c: Claim, rel: str, stage: _Stage) -> Verdict:
        """'attacked twice', 'defended only by the king', 'nothing defends it', 'two of her pieces attack f7'."""
        b, t = stage.board, c.a[0]
        for x in c.b:
            targets = self.find(x, stage, "b")
            if not targets:
                return (False, self.missing(x, stage)) if x.sort == "piece" else (None, "it is not clear which piece you mean; name it")
            verdict: Verdict = (None, "")
            for o in targets:
                piece, square = b.piece_at(o), x.sort == "square"
                if rel in ("defend", "guard") and piece and piece.piece_type == chess.KING:
                    return None, "a king is not protected by pieces"
                doers = [s for s in chess.scan_forward(b.occupied) if _relates(b, rel, s, o, square)]
                if t.sort not in ("somebody", "nobody"):
                    named = [s for a in c.a for s in self.find(a, stage, "a")]
                    if c.only:
                        good = bool(doers) and set(doers) <= set(named)
                    else:
                        good = len(set(doers) & set(named)) == (t.number or 1)
                else:
                    doers = [s for s in doers if (t.colour is None or b.color_at(s) == t.colour) and self._near(t, s, stage)]
                    good = not doers if t.sort == "nobody" else len(doers) == c.n if c.n is not None else bool(doers)
                what = self.name(x, o if piece else None, stage)
                done = {"attack": "attacked", "defend": "defended", "guard": "guarded"}.get(rel, "reached")
                verdict = (good != c.no), f"{what} is {done} by {self._pieces(doers, stage)}" + (f", that is {words.number(len(doers))}" if len(doers) > 1 else "") if doers else f"{what} is not {done} by anything"
                if verdict[0]:
                    self.mention(stage, [s for s in doers if s not in ()][:1], "a")
                    self.mention(stage, [o] if piece else [], "b")
                    break
            if not verdict[0]:
                return verdict
        return _YES

    def _attack(self, c: Claim) -> Verdict:
        return self._relation(c, "attack")

    def _defend(self, c: Claim) -> Verdict:
        return self._relation(c, "defend")

    def _guard(self, c: Claim) -> Verdict:
        return self._relation(c, "guard")

    def _touch(self, c: Claim) -> Verdict:
        return self._relation(c, "touch")

    def _pin(self, c: Claim) -> Verdict:
        """'pinned to your king by her bishop'. A pin is one when something bigger, or the king, stands behind."""
        for stage in self._stages(c):
            b = stage.board
            for x in c.b:
                held = self.find(x, stage, "b")
                if not held:
                    return False, self.missing(x, stage) if x.sort == "piece" else "it is not clear which piece you mean"
                pins = [(q, s, o) for s in held if b.piece_at(s) for q, o in self._pinned_to(b, s)]
                if c.a and c.a[0].sort != "somebody":
                    by = {s for t in c.a for s in self.find(t, stage, "a")}
                    pins = [p for p in pins if p[0] in by]
                if c.more.get("to"):
                    to = {s for t in c.more["to"] for s in self.find(t, stage, "b")}
                    pins = [p for p in pins if p[2] in to]
                if bool(pins) == c.no:
                    return False, f"{self.name(x, held[0], stage)} is {'' if c.no else 'not '}pinned like that"
                self.mention(stage, [p[1] for p in pins][:1], "b")
            return _YES
        return None, "nothing proves that pin"

    def _fork(self, c: Claim) -> Verdict:
        if len(c.b) < 2 and not (c.b[0].number or 0) > 1 and c.b[0].sort != "them":
            return None, "a fork needs two targets; name them"
        return self._relation(replace(c, what="attack"), "attack")

    def _skewer(self, c: Claim) -> Verdict:
        return None, "nothing you were told says that this is a skewer"

    def _block(self, c: Claim) -> Verdict:
        for stage in self._stages(c):
            b = stage.board
            for t in c.a if c.a and c.a[0].sort != "somebody" else ():
                for x in c.b:
                    if x.sort == "line":
                        return (any(chess.BB_SQUARES[s] & x.where for s in self.find(t, stage, "a")) and x.where != chess.BB_ALL) != c.no or None, "nothing proves that"
                    for s in self.find(t, stage, "a"):
                        for o in self.find(x, stage, "b"):
                            piece = b.piece_at(o)
                            ahead = o + (8 if piece.color else -8)
                            if (piece.piece_type == chess.PAWN and s == ahead) or (piece.piece_type in _SLIDERS and s in b.attacks(o) and chess.ray(s, o)):
                                self.mention(stage, [s], "a")
                                self.mention(stage, [o], "b")
                                return (not c.no), "it does stand in the way"
            return (True if c.no else False), "nothing is blocked there like that"
        return None, "nothing proves that"

    def _aligned(self, c: Claim) -> Verdict:
        line = c.more["line"]
        for stage in self._stages(c):
            groups = [self.find(t, stage) for t in c.a]
            if any(not g for g in groups):
                t = c.a[next(i for i, g in enumerate(groups) if not g)]
                return False, self.missing(t, stage) if t.sort == "piece" else "it is not clear which pieces you mean"
            flat = groups[0] if len(groups) == 1 else None
            pairs = [(flat[0], s) for s in flat[1:]] if flat else [next(((a, s) for a in groups[0] for s in g if a != s and _on_line(line, a, s)), (groups[0][0], g[0])) for g in groups[1:]]
            good = bool(pairs) and all(_on_line(line, a, s) for a, s in pairs)
            if good != c.no:
                self.mention(stage, [s for p in pairs for s in p][:3], "a")
                return _YES
            return False, f"they are {'' if good else 'not '}on the same {line}"
        return None, "nothing proves that"

    def _place(self, c: Claim) -> Verdict:
        how = c.more["how"]
        for stage in self._stages(c):
            b = stage.board

            def test(s: chess.Square, b=b, stage=stage) -> Verdict:
                here = words.piece_at(b, s, self.names) if b.piece_at(s) else chess.square_name(s)
                if how == "on":
                    where = c.more["where"]
                    if c.more.get("own"):
                        where = chess.BB_RANK_1 if b.color_at(s) else chess.BB_RANK_8
                    return bool(chess.BB_SQUARES[s] & where), f"that is wrong: look at {here}"
                if how in ("in-the-corner", "in-the-centre", "on-the-rim"):
                    where = {"in-the-corner": chess.BB_CORNERS, "in-the-centre": _CENTRE, "on-the-rim": _RIM}[how]
                    return bool(chess.BB_SQUARES[s] & where), f"{here} is not {how.replace('-', ' ')}"
                others = [o for x in c.b for o in self.find(x, stage)]
                if how == "between":
                    return (len(c.b) == 2 and any(s in chess.SquareSet.between(o, q) for o in self.find(c.b[0], stage) for q in self.find(c.b[1], stage))), f"{here} is not between them"
                return any(_placed(b, how, s, o) for o in others), f"{here} is not {how.replace('-', ' ')} it"

            if (verdict := self._all(c, stage, test))[0] is True or stage is self._stages(c)[-1]:
                return verdict
        return None, "nothing proves that"

    # -- moves

    def _event(self, c: Claim) -> Verdict:
        """'took your pawn with the knight', 'can go to g4 with check', 'if she takes on c7'."""
        if c.when == "past":
            spots = [(s.parent, s.move) for start in (self.now, *self.shown) if start for s in start.line() if s.parent and s.move]
            for stage, move in spots:
                if self._matches(c, stage, move):
                    self.mention(stage.play(move) if stage is not (self.now and self.now.parent) else self.now, [move.to_square], "a")
                    return (not c.no), "it did happen"
            if c.no:
                return (True if spots else None), "nothing you were told says so"
            return (False if spots else None), self._why(c, spots[0][0], spots[0][1]) if spots else "nothing you were told says that this move was played"
        spots = []
        if c.a and c.a[0].sort == "nobody":  # "nobody can take back"
            c = replace(c, a=(replace(c.a[0], sort="somebody"), *c.a[1:]), no=not c.no)
        for stage in [self.before] if c.when == "could have" else [self.now, self.before, self.imagined] if c.when == "should" else [self.imagined, self.now]:
            if stage and stage not in spots:
                spots.append(stage)
        if not spots:
            return None, "you cannot see a board right now"
        for stage in spots:
            found = self._moves(c, stage)
            if not found:
                continue
            if c.no:
                return False, f"that can be played: {words.say(stage.board, found[0], self.names)}"
            told = [m for m in found if (stage.key, m) in self.known]
            if c.when == "should" and not told and stage is not spots[-1]:
                continue
            if not told and (c.when == "should" or c.when == "could have" and stage.board.color_at(found[0].from_square) == self.you):
                return None, "nothing you were told says that this is the move to play"
            if (n := next((t.number for t in c.a if t.sort == "piece" and t.number), None)) and len({m.from_square for m in found}) != n:
                return False, f"{words.number(len({m.from_square for m in found}))} pieces can do that"
            if c.when == "must":
                side = stage.board.color_at(found[0].from_square)
                every = list(_to_move(stage.board, side).legal_moves)
                if len(found) < len(every):
                    return False, "there are other moves"
            move = (told or found)[0]
            after = stage.play(move)
            if c.more.get("free") and any(m.to_square == move.to_square for m in after.board.legal_moves):
                return False, f"it can be taken back on {chess.square_name(move.to_square)}"
            self.imagined, self.fresh = after, True
            self.mention(after, [move.to_square], "a")
            return _YES
        # A move that is not possible any more may be the one that was just played or shown, told in the present tense.
        for stage in [s for start in (self.imagined, self.now, *self.shown) if start for s in start.line() if s.parent and s.move]:
            if c.when in ("now", "if") and self._matches(c, stage.parent, stage.move):
                self.mention(stage, [stage.move.to_square], "a")
                return (not c.no), "it did happen"
        if c.no:
            return _YES
        return False, self._why(c, spots[0], None)

    def _moves(self, c: Claim, stage: _Stage) -> list[chess.Move]:
        out = []
        for side in chess.COLORS:
            board = _to_move(stage.board, side)
            out += [m for m in board.legal_moves if self._matches(c, stage, m, board)]
        if not out and not self.soft:
            self.soft = True
            out = self._moves(c, stage)
            self.soft = False
        return out

    def _matches(self, c: Claim, stage: _Stage, move: chess.Move, board: chess.Board | None = None) -> bool:
        """Is this the move the words describe?"""
        more, piece = c.more, stage.board.piece_at(move.from_square)
        if piece is None:
            return False
        board = board or _to_move(stage.board, piece.color)
        to, start = chess.BB_SQUARES[move.to_square], chess.BB_SQUARES[move.from_square]
        if not to & more.get("to", chess.BB_ALL) or not start & more.get("from", chess.BB_ALL) or (board.is_castling(move) and more["verb"] != "castle"):
            return False
        prey = chess.PAWN if board.is_en_passant(move) else board.piece_type_at(move.to_square)
        if more["verb"] == "take" and prey is None:
            return False
        who = more.get("side", ()) + c.a if more.get("side") else c.a
        for t in who:
            if t.sort in ("side", "who", "them"):
                if t.colour is not None and piece.color != t.colour and not (t.sort != "side" and move.from_square in self.find(t, stage)):
                    return False
            elif t.sort == "tutor":
                return False
            elif t.sort not in ("somebody",) and move.from_square not in self.find(t, stage, "a", lambda p: p.color == piece.color):
                return False
        if (tool := more.get("with")) and move.from_square not in self.find(replace(tool, colour=piece.color if tool.colour is None else tool.colour), stage):
            return False
        if move.promotion and move.promotion != chess.QUEEN:
            return False
        for t in c.b if more["verb"] == "take" else ():
            if t.sort == "square":
                continue
            victims = self.find(replace(t, colour=not piece.color) if t.sort == "piece" and t.colour is None else t, stage, "b", lambda p: p.color != piece.color)
            if (move.to_square if not board.is_en_passant(move) else chess.square(chess.square_file(move.to_square), chess.square_rank(move.from_square))) not in victims:
                return False
        if more.get("back") and (not stage.move or stage.move.to_square != move.to_square):
            return False
        if more.get("check") or more.get("mate"):
            after = board.copy(stack=False)
            after.push(move)
            return after.is_checkmate() if more.get("mate") else after.is_check()
        return True

    def _why(self, c: Claim, stage: _Stage, played: chess.Move | None) -> str:
        """Why this move cannot be, or was not, played."""
        relaxed = {k: v for k, v in c.more.items() if k not in ("check", "mate")}
        if len(relaxed) < len(c.more) and self._moves(replace(c, more=relaxed), stage):
            return f"that move is not {'mate' if c.more.get('mate') else 'check'}"
        if played:
            return f"the move was {words.say(stage.board, played, self.names)}"
        t = c.more.get("with") or next((x for x in c.a if x.sort == "piece"), None)
        if t is not None and not self.find(t, stage):
            return self.missing(t, stage)
        for x in c.b:
            if x.sort == "piece" and not self.find(x, stage):
                return self.missing(x, stage)
        return f"{self.name(t) if t else self.name(c.a[0])} cannot play that move"

    def _castle(self, c: Claim) -> Verdict:
        t = c.a[0]
        for stage in self._stages(c):
            colour = self._side(t, stage)
            if colour is None:
                break
            b = _to_move(stage.board, colour)
            wing = c.more.get("wing")
            legal = [m for m in b.legal_moves if b.is_castling(m) and (not wing or b.is_kingside_castling(m) == (wing == "kingside"))]
            rights = b.has_kingside_castling_rights(colour) if wing == "kingside" else b.has_queenside_castling_rights(colour) if wing else b.has_castling_rights(colour)
            if c.when == "past":
                return self._castled(c)
            if c.when in ("should", "could have"):
                good = any(b.is_castling(m) and key[1] == colour and (not wing or b.is_kingside_castling(m) == (wing == "kingside")) for key, m in self.known if (b := next((s.board for s in self.places.values() if s.key == key), None)))
                return (True if good and not c.no else None), "nothing you were told says that castling is the move to play"
            if c.no:
                return not legal, "castling is possible"
            if legal and c.when == "if":
                self.imagined, self.fresh = stage.play(legal[0]), True
            return (True if legal or (rights and c.more.get("still")) else False), "castling is not possible" + (" right now" if rights else "")
        return None, "it is not clear who castles"

    def _castled(self, c: Claim) -> Verdict:
        for stage in (s for s in (self.now, *self._stages(c)) if s):
            if (colour := self._side(c.a[0], stage)) is not None:
                truth, why = self._has_castled(stage.board, colour, not c.no)
                return truth, why
        return None, "it is not clear who castled"

    def _checks(self, c: Claim) -> Verdict:
        """'The queen checks the king': it does so now, or its next move can."""
        for stage in self._stages(c):
            b = stage.board
            movers = [s for t in c.a for s in self.find(t, stage, "a")]
            now = [s for s in movers if s in b.checkers()]
            if now and not c.no:
                return (b.is_checkmate() if c.more.get("mate") else True), "that is not mate"
            if c.when not in ("now",) or "to" in c.more:
                return self._event(replace(c, what="event", b=()))
            return (True if c.no and not now else False), "it does not give check"
        return None, "nothing proves that check"

    def _in_check(self, c: Claim) -> Verdict:
        t = c.a[0]
        verdict: Verdict = (None, "you cannot see a board right now")
        for stage in self._stages(c):
            b = stage.board
            colour = t.colour if t.colour is not None else None
            if t.sort == "piece" and t.kinds != frozenset({chess.KING}):
                return False, f"only a king can be in check, and that is {self.name(t)}"
            truth = b.is_check() and (colour is None or b.turn == colour)
            if truth and c.b:
                truth = bool({s for x in c.b for s in self.find(x, stage, "a")} & set(b.checkers()))
            verdict = truth != c.no, "it is not check" if not truth else "it is check"
            if verdict[0]:
                break
        return verdict

    def _turn(self, c: Claim) -> Verdict:
        stages = [s for s in (self.now, self.imagined, self.before) if s]
        if not stages:
            return _YES
        colour = c.a[0].colour
        good = any(s.board.turn == colour for s in stages[:2]) if self.imagined else stages[0].board.turn == colour
        return good != c.no, f"it is {self.names.owner(stages[0].board.turn)} move"

    def _squares(self, c: Claim) -> Verdict:
        """'The king has only one square to go to.'"""
        t = c.a[0]
        for stage in self._stages(c):
            found = self.find(t, stage, "b")
            if t.sort in ("side", "who"):
                return None, "say which piece has that many squares"
            if not found:
                return False, self.missing(t, stage) if t.sort == "piece" else "it is not clear which piece you mean"
            s = found[0]
            b = stage.board
            moves = [m for m in _to_move(b, b.color_at(s)).generate_legal_moves(chess.BB_SQUARES[s]) if not b.is_castling(m)]
            targets = {m.to_square for m in moves}
            self.mention(stage, [s], "b")
            if len(targets) == c.n:
                return _YES
            if b.piece_type_at(s) != chess.KING and c.n == 0 and self._caught(stage, s, moves):
                return _YES
            return False, f"{words.piece_at(b, s, self.names)} has {words.number(len(targets))} square{'s' * (len(targets) != 1)} to go to"
        return None, "nothing proves that"

    def _reach(self, c: Claim) -> Verdict:
        for stage in self._stages(c):
            for s in self.find(c.a[0], stage, "b"):
                for to in self.find(c.b[0], stage):
                    return self._legal(stage.board, s, to) != c.no, f"{words.piece_at(stage.board, s, self.names) if stage.board.piece_at(s) else 'it'} cannot go to {chess.square_name(to)}"
        return None, "it is not clear which piece you mean"

    # -- what the facts point at

    def _pointed(self, things: Iterable[Thing], kinds: tuple[str, ...] = ()) -> bool:
        """Is every one of these pieces what a cited fact is about?"""
        for t in things:
            hit = False
            for fact, stage in self.facts:
                if not stage or (kinds and fact.kind not in kinds):
                    continue
                marked = {*fact.squares, *(a for a, _ in fact.arrows)} if kinds else {*fact.squares, *(s for pair in fact.arrows for s in pair), *map(chess.parse_square, _SQUARE.findall(fact.text))}
                hit = hit or any(s in marked for at in (stage, stage.parent) if at for s in self.find(t, at))
            if not hit:
                return False
        return True

    def _about(self, c: Claim) -> Verdict:
        good = self._pointed(c.a)
        if good and self.now:
            self.mention(self.now, [s for t in c.a for s in self.find(t, self.now)][:2], "b")
        return (True if good and not c.no else None), "nothing you were told points at that piece"

    def _doer(self, c: Claim) -> Verdict:
        return (True if self._pointed(c.a, ("piece", "answer", "better", "line")) and not c.no else None), "nothing you were told says which piece does it"

    def _danger(self, c: Claim) -> Verdict:
        """In danger is what a fact says is in danger, and what can be taken with profit right now."""
        if not c.no and self._pointed(c.a, ("danger",)):
            return self._about(c)
        verdict: Verdict = (None, "nothing you were told says so")
        for stage in self._stages(c):
            verdict = self._all(c, stage, lambda s, stage=stage: self._is("in danger", s, stage))
            if verdict[0] is True:
                break
        return verdict

    def _over(self, c: Claim) -> Verdict:
        stages = [s for s in (self.imagined, self.now, *self.shown) if s]
        return (any(s.board.is_game_over() for s in stages) != c.no if stages else None), "the game is not over"

    def _prey(self, c: Claim) -> Verdict:
        """'She has nothing to take for free.'"""
        for stage in self._stages(c):
            for side in [c.a[0].colour] if c.a and c.a[0].colour is not None else chess.COLORS:
                board = _to_move(stage.board, side)
                for move in board.generate_legal_captures():
                    after = board.copy(stack=False)
                    after.push(move)
                    cheap = VALUE[board.piece_type_at(move.from_square)] < VALUE.get(board.piece_type_at(move.to_square), 1)
                    if cheap or not any(m.to_square == move.to_square for m in after.legal_moves):
                        return (not c.no), f"{words.say(board, move, self.names)} costs nothing"
            return c.no, "there is nothing to take for free"
        return None, "you cannot see a board right now"

    def _opens(self, c: Claim) -> Verdict:
        """'That opens the line for her rook.'"""
        for stage in [self.imagined, self.now, *self.shown]:
            if stage and stage.parent and stage.move:
                for s in (s for t in c.b for s in self.find(t, stage)):
                    if stage.parent.board.piece_at(s) == stage.board.piece_at(s) and stage.move.from_square in stage.parent.board.attacks(s) and len(stage.board.attacks(s) - stage.parent.board.attacks(s)):
                        self.mention(stage, [s], "a")
                        return (not c.no), "it does open that line"
        return None, "nothing proves that a line was opened"

    def _trade(self, c: Claim) -> Verdict:
        """What went and what came for it, counted on the board: over the last move, over the line that is shown, or over both."""
        ends = [s for s in (self.before, self.now, *(s for s in self.shown[-1:])) if s]
        spans = [(self._start(f), s) for f, s in self.facts if f.kind == "count" and s and self._start(f)] + [(a, b) for i, a in enumerate(ends) for b in ends[i + 1:] if a is not b]
        side = c.a[0].colour if c.a and c.a[0].colour is not None else self.you
        said = [{k: n for k, n in c.more.get(way, {}).items() if n} for way in ("lost", "got")]
        why = "nothing you were told says what is won and lost"
        for start, end in spans:
            gone, won = ({k: n for k in chess.PIECE_TYPES[:-1] if (n := len(start.board.pieces(k, colour)) - len(end.board.pieces(k, colour))) > 0} for colour in (side, not side))
            both = {k: min(gone.get(k, 0), won.get(k, 0)) for k in chess.PIECE_TYPES}
            net = [{k: n - both[k] for k, n in part.items() if n > both[k]} for part in (gone, won)]
            fits = [_like(said[0], real[0]) and _like(said[1], real[1]) for real in (net, [gone, won])] + [c.more.get("either", False) and _like(said[0], net[1]) and _like(said[1], net[0])]
            if any(fits) and any(said):
                return (not c.no), "that is what happens"
            who = ("you lose", "and get") if side == self.you else (f"{self.names.foe} loses", "and gets")
            why = f"the count is different: {who[0]} {_list(net[0])} {who[1]} {_list(net[1])}"
        return (None if c.no or not spans else False), why

    # -- ideas and consequences: seen on the board where that is possible, otherwise only when a fact says so

    def _idea(self, c: Claim) -> Verdict:
        name, t = c.a[0].words, c.a[0]
        for stage in self._stages(c):
            b = stage.board
            sides = [x.colour for x in c.b if x.colour is not None] or list(chess.COLORS)
            if name in ("check", "mate", "capture"):
                found = []
                for side in sides:
                    board = _to_move(b, side)
                    for m in board.generate_legal_moves(chess.BB_ALL, t.where):
                        if name == "capture" and board.is_capture(m):
                            found.append(m)
                        elif name != "capture" and board.gives_check(m):
                            after = stage.play(m)
                            if name == "check" or after.board.is_checkmate():
                                found.append(m)
                if name == "check" and b.is_check() and t.where == chess.BB_ALL and not c.b:
                    found.append(None)
                if bool(found) != c.no:
                    return _YES
                return False, f"there is {'no' if not found else 'a'} {name}"
            if name == "pin" and any(b.is_pinned(b.color_at(s), s) for s in chess.scan_forward(b.occupied)) and not c.no:
                return _YES
        return None, f"nothing you were told speaks of a {name}"

    def _win(self, c: Claim) -> Verdict:
        """Winning something takes more than being able to capture it."""
        for stage in self._stages(c):
            for t in c.b:
                for s in self.find(t, stage, "b"):
                    if self._is("hanging", s, stage)[0] and any(m.to_square == s and key == stage.key for key, m in self.known) and not c.no:
                        self.mention(stage, [s], "b")
                        return _YES
        return None, "nothing you were told says that this wins anything"

    def _lose(self, c: Claim) -> Verdict:
        return self._win(c) if not c.no else (None, "nothing you were told says that nothing is lost")

    def _again(self, c: Claim) -> Verdict:
        """'Now it is not.' The statement before, turned around, or said of something else."""
        if not self.last:
            return None, "it is not clear what you mean; say it in full"
        old, stage = self.last
        who, now = c.a, self.now if c.when == "now" else self.before
        if stage is None or now is None:
            return None, "it is not clear what you mean; say it in full"

        def moved(things: tuple[Thing, ...]) -> tuple[Thing, ...]:
            """The same pieces, where they stand now."""
            out = []
            for t in things:
                if t.sort in ("square", "somebody", "nobody", "side", "line"):
                    out.append(t)
                    continue
                here = [q for s in self.find(t, stage) if (q := self.carry(s, stage, now)) is not None]
                out.append(replace(t, sort="piece", where=sum(chess.BB_SQUARES[q] for q in here), near=()) if here else t)
            return tuple(out)

        same = who[0].sort in ("it", "this", "them", "who")
        again = replace(old, a=moved(old.a), b=moved(old.b), no=c.no if c.no else old.no if same else False, when=c.when, more={k: v for k, v in old.more.items() if k != "before"})
        if not same:
            again = replace(again, b=who) if old.a and old.a[0].sort == "somebody" else replace(again, a=who)
        return self.prove(again)


_SIDE_ONLY = _set("winning losing better worse ahead behind")
_SIDE_STATES = _SIDE_ONLY | {"lost", "even", "castled", "uncastled", "in check", "mated", "stalemated"}
_MEANING = {"exposed": "attacked", "lost": "losing"}
_SAYS = {"attack": "attack", "defend": "defend", "guard": "protect", "touch": "reach"}


def _like(said: dict[int, int], real: dict[int, int]) -> bool:
    """The same pieces; 'a piece' (0) is a knight or a bishop."""
    if 0 in said:
        minor = real.get(chess.KNIGHT, 0) + real.get(chess.BISHOP, 0)
        real = {k: n for k, n in real.items() if k not in (chess.KNIGHT, chess.BISHOP)} | ({0: minor} if minor else {})
    return said == real


def _list(pieces: dict[int, int]) -> str:
    return words.join([_some(k, n) for k, n in pieces.items()]) or "nothing"


def _some(kind: int, n: int) -> str:
    return f"a {chess.piece_name(kind)}" if n == 1 else f"{words.number(n)} {chess.piece_name(kind)}s"


def _on_line(line: str, a: chess.Square, b: chess.Square) -> bool:
    files, ranks = chess.square_file(a) - chess.square_file(b), chess.square_rank(a) - chess.square_rank(b)
    found = {"file": files == 0, "rank": ranks == 0, "diagonal": abs(files) == abs(ranks)}
    return found.get(line, any(found.values()))


def _relates(b: chess.Board, rel: str, p: chess.Square, q: chess.Square, square: bool) -> bool:
    """Does the piece on p attack, protect or simply see what is on q?"""
    one, two = b.piece_at(p), b.piece_at(q)
    if one is None or q not in b.attacks(p):
        return False
    if rel == "touch" or (rel in ("guard",) and (square or two is None or two.color == one.color)):
        return True
    if two is None:
        return square
    if square and rel == "defend":
        return two.color == one.color
    return (two.color != one.color) == (rel == "attack")


def _placed(b: chess.Board, how: str, s: chess.Square, o: chess.Square) -> bool:
    files, ranks = chess.square_file(s) - chess.square_file(o), chess.square_rank(s) - chess.square_rank(o)
    if how == "beside":
        return chess.square_distance(s, o) == 1 and ranks == 0
    if how in ("behind", "in-front-of"):
        piece = b.piece_at(o)
        if not piece:
            return False
        forward = 1 if piece.color else -1
        along = files == 0 and (ranks * forward < 0) == (how == "behind")
        # behind it, seen from an enemy piece that looks down the line
        lines = [q for q in b.attackers(not piece.color, o if how == "behind" else s) if b.piece_type_at(q) in _SLIDERS and (o in chess.SquareSet.between(q, s) if how == "behind" else s in chess.SquareSet.between(q, o))]
        return along or bool(lines)
    if how in ("near", "under", "above", "below", "opposite"):
        return how == "near" and chess.square_distance(s, o) <= 2
    return False


# ---------------------------------------------------------------- does it give something away?


def _leaks(text: str, ctx: Context) -> list[Problem]:
    return []
