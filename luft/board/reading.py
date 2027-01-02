"""Reads what somebody says about a chess position into small statements: "her bishop on c4 attacks f7".

Nothing here knows the board. `read` turns a sentence into claims, and reading is strict: every word of a clause about
the position has to be understood, otherwise the clause comes back as "unread". Clauses that say nothing about the
position give no claims at all. Whether a claim is true is decided in claims.py.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Iterable, Iterator
from dataclasses import dataclass, field, replace
from functools import lru_cache

import chess

from luft.board.model import Names

# ---------------------------------------------------------------- one plain way to say each thing
#
# People say "it has nobody to look after it" and mean "it is undefended". The rewrites below bring such phrases to a few
# plain words before the reader sees them, so that the grammar can stay small. Order matters.


def word_set(text: str) -> frozenset[str]:
    return frozenset(text.split())


_LETTER = {"K": "king", "Q": "queen", "R": "rook", "B": "bishop", "N": "knight"}
_SAN = re.compile(r"(?<![\w-])([KQRBN])([a-h]?[1-8]?)(x?)([a-h][1-8])([+#]?)(?!\w)")
_COVER = r"(?:protection|defen[cs]e|defenders?|protectors?|guards?|cover|support|backup|back-up|bodyguards?|friends?|help|helpers?|company)"
_ENDING = {"es": "es", "s": "es", "ing": "ing", "ed": "ed"}  # give, gives, giving, gived
_MEN = r"(?:pieces?|men|pawns?|knights?|bishops?|rooks?)"
_OWNER = {"yours": "your", "hers": "her", "his": "his", "theirs": "their", "you": "your", "she": "her", "he": "his", "they": "their", "foe": "foe's"}


def _each(whose: str, what: str, said: str) -> str:
    """'All your knights', 'every knight of yours', 'everything you have': each of your knights, each of your pieces."""
    if not whose:
        return said  # "every piece": that may be about chess
    what = what if what.endswith("s") or what == "men" else what + "s"
    return f"each of {_OWNER.get(whose, whose)} {what}"


_REWRITE: tuple[tuple[re.Pattern, str | Callable], ...] = tuple((re.compile(p), new) for p, new in (
    (r"\b(he|she|it|who)'s got\b", r"\1 has"), (r"\b(\w+)'d (?=(?!need|feed|heed|speed|proceed)(?:\w+ed|taken|gone|seen|been|won|lost|left|given|brought)\b)", r"\1 had "),
    (r"\b(wants?|wanted) ((?:that|her|his|your|the|their|foe's) (?:\w+ )?(?:pawn|knight|bishop|rook|queen|king)) on (?=[a-h][1-8]\b)", r"\1 \2 to "),
    (r"\bi (?:can |now )?count (\w+ \w+)(?: on the board| left| still)* for (?:him|her|them|foe)\b", r"foe has \1"), (r"\bi (?:can |now )?count (\w+ \w+)(?: on the board| left| still)* for you\b", r"you have \1"),
    (r"(?:^|(?<=[.,;:] ))((?:a|one|two|three|four|five|six|seven|eight) (?:pawn|knight|bishop|rook|queen|piece)s?) for (you|foe|black|white)\b", r"\2 have \1"),
    (r"\b(foe|he|she|black|white) gets (?=your (?:\w+ )?(?:pawn|knight|bishop|rook|queen)\b)", r"\1 takes "), (r"\byou get (?=(?:foe's|her|his) (?:\w+ )?(?:pawn|knight|bishop|rook|queen)\b)", "you take "),
    (r"\b(foe|he|she) gets (a|the|his|her) (knight|bishop|rook|queen) (?:to|on) (?=[a-h][1-8]\b)", r"\1 plays \2 \3 to "), (r"\b(?:attacked|defended|protected|guarded|covered) by (?:what|whom)\b", "by what"),
    (r"\b((?:pawn|knight|bishop|rook|queen|king)(?: on [a-h][1-8])?) is (?:still |just )*(?:sitting |standing )?there\b(?=[.,;!]| and\b| but\b|$)", r"\1 stands there"),
    (r"(?<!have )(?<!has )\b(no|one|two|three|four|five|six|seven|eight) (pawns?|knights?|bishops?|rooks?|queens?|pieces) on your side\b(?! of)", r"you have \1 \2"),
    (r"(?<!have )(?<!has )\b(no|one|two|three|four|five|six|seven|eight) (pawns?|knights?|bishops?|rooks?|queens?|pieces) on (?:her|his|their|foe's) side\b(?! of)", r"foe has \1 \2"),
    (r"\btakes aim[ @]at\b", "looks at"), (r"\blet(?:'s| us) (?=(?:look|count|see|find|check|compare|start|go back|name|follow)\b)", ""), (r"\bwatches over\b", "covers"), (r"\bwatching over\b", "covering"),
    (r"\b(nothing|nobody) is (cover|protect|defend|guard|attack)ing\b(?=[^.,;!?]* any ?more)", r"\1 \2s"),
    (r"\b(no|one|two|three|four|five|six|seven|eight) squares? for (your|foe's|her|his) (king|queen|rook|bishop|knight|pawn)\b", r"\2 \3 has \1 squares"),
    (r"\bnothing of yours\b", "none of your pieces"), (r", no protection on (?:it|her|him)\b", " is undefended"),
    (r"\bi count your material as\b", "you have"), (r"\bi count (?:his|her|their|foe's) material as\b", "foe has"), (r"\bis off (?=[a-h][1-8]\b)", "is no-longer on "), (r"\blooks after\b", "defends"), (r"\blooking after\b", "defending"), (r"\bplay it\b(?! (?:to|on|at|from)\b)", "do that"), (r"\b(?:sits?|stands?|is|are) with none either\b", "has none either"),
    # contractions
    (r"\bcannot\b|\bcan't\b", "can not"), (r"\bwon't\b", "will not"), (r"n't\b", " not"), (r"'re\b", " are"), (r"'ve\b", " have"), (r"'ll\b", " will"),
    (r"\bi'm\b", "i am"), (r"\blet's\b", "let us"), (r"'d\b", " would"),
    (r"\b(it|that|this|there|here|what|who|where|how|he|she|nothing|nobody|everything|something|which|one|when)'s\b", r"\1 is"),
    (r"\b(foe|black|white|pawn|knight|bishop|rook|queen|king|piece)'s got\b", r"\1 has"),
    (r"\b(pawn|knight|bishop|rook|queen|king|piece)'s (?=(?:still |now |just |already |not |also )*(?:on|in|at|not|gone|stuck|pinned|loose|hanging|attacked|defended|undefended|protected|safe|free|trapped|there|here|been)\b)", r"\1 is "),
    (r"\b(foe|black|white)'s (?=(?:still |now |just |already |not |also )*(?:(?!king\b)\w+ing|about|to move|in|on|up|down|got|been|there|here|better|worse)\b)", r"\1 is "),
    (r"\byou (?:have )?got (?=(?:a|an|the|two|three|four|five|six|no|one)\b)", "you have "), (r"\b(has|have) got\b", r"\1"),
    # spelling and compounds
    (r"\b(?:([b-h])[- ]|(?<=the )(a) |(?<=your )(a) |(a)-)(file|pawn|rook)(s?)\b", lambda m: f"{m[1] or m[2] or m[3] or 'a'}-{m[5]}{m[6]}"), (r"\b([a-h][1-8])-(pawn|knight|bishop|rook|queen|king|square)\b", r"\1 \2"), (r"\bback[- ](?:rank|row)\b", "back-rank"),
    (r"\b(light|dark|white|black)[- ]square[ds]?\b", r"\1-squared"), (r"\bking[- ]side\b", "kingside"), (r"\bqueen[- ]side\b", "queenside"), (r"\bcenter\b", "centre"), (r"\bcheck ?mate(d|s)?\b", r"mate\1"),
    (r"\bdefense\b", "defence"), (r"\bun-?(?:protected|guarded|supported|covered|attended|watched)\b|\bdefen[cs]eless\b", "undefended"), (r"\banymore\b|\bany longer\b", "any more"), (r"\bno more\b(?! than)", "not any more"),
    # all of them, none of them
    (rf"\b(?:every (?:single )?|all (?:of )?(?=(?:your|her|his|their|foe's|white's|black's|the)\b))(?:(your|her|his|their|foe's|white's|black's|the) )?(?P<what>(?:\w+ )?{_MEN})\b(?: of (?P<whose>yours|hers|his|theirs))?", lambda m: _each(m[1] or m["whose"], m["what"], m[0])),
    (rf"\b(?:neither|none|not (?:one|a single one)) of (your|her|his|their|foe's|white's|black's|the) (?:two |other )?(?P<what>(?:\w+ )?{_MEN}) (?P<is>is|are|was|were)\b", r"each of \1 \g<what> \g<is> not"),
    (rf"\b(?:nothing|no (?P<what>{_MEN})) of (?P<whose>yours|hers|his|theirs) (?P<is>is|are|was|were)\b", lambda m: f"{_each(m['whose'], m['what'] or 'piece', '')} {m['is']} not"),
    (r"\beverything (?:of (?P<whose>yours|hers|his|theirs)|(?P<who>you|she|he|they|foe) (?:have|has)(?: got)?) (?P<is>is|are|was|were)\b", lambda m: f"{_each(m['whose'] or m['who'], 'piece', '')} {m['is']}"),
    (rf"\b((?:your|her|his|their|foe's|white's|black's|the) (?:\w+ )?{_MEN}) (is|are|was|were) (?:all|both)\b", r"each of \1 \2"),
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
    (r"\b(?:stands?|sits?|stood|sat) (?:there |all |quite |completely )*(?:alone|on (?:its|her|his) own|by (?:itself|herself|himself))\b", "is undefended"),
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
    (r"\b(?:giv|deliver|play|announc)(e|es|ing|s|ed)? (?:a |another )?(check|mate)\b", lambda m: f"{m[2]}-giv{_ENDING.get(m[1], 'e')}"), (r"\bgave (?:a )?(check|mate)\b", r"\1-gived"), (r"\bsay(s|ing)? (check|mate)\b", lambda m: f"{m[2]}-giv{_ENDING.get(m[1], 'e')}"),
    (r"\b(?:with|and it is|and that is|which is|that is|it is) (?:also |a |again a |once again )?(check|mate)\b(?= ?(?:$|[.,;:!?\u2014]|(?:and|but|so|again|now|too|on|from|by|with)\b))", r"with-\1"), (r"\b(?:comes? )?with (?:a )?(check|mate)\b", r"with-\1"),
    (r"\b([a-h][1-8]|pawn|knight|bishop|rook|queen|king|kingside|queenside|it|back|there)(?: and|,|, and) (check|mate)(?= ?[.,;:!?\u2014]| again| and| on|$)", r"\1 with-\2"),
    (r"\bmate in (?:one|1)(?: move)?\b", "mate-in-1"), (r"\bmate in (?:two|2)(?: moves)?\b", "mate-in-2"), (r"\bmate in (?:three|3)(?: moves)?\b", "mate-in-3"), (r"\bmate in (?:four|4)(?: moves)?\b", "mate-in-4"),
    # squares for a king
    (r"\b(squares?|places?|fields?|somewhere|anywhere|room)((?: safe| left| free| good| still)*) (?:to (?:go|run|step|move|escape|flee|walk|turn|hide)(?: to)?|to choose from|left(?: to (?:go|run)(?: to)?)?|available|of its own|(?:that )?it (?:can|could) (?:go|step|move|run)(?: to)?|where it can go|for (?:it|the king))\b", r"\1\2 free-squares"),
    (r"\b(?:no|not a single|without a|not one) (?:safe |good |free |legal )*(?:square|squares|place|places|way out|move|moves|field)(?: free-squares)?\b", "no-squares"), (r"\b(?:nowhere|not anywhere)(?: (?:to (?:go|run|hide|turn)|safe|left|free-squares|at all))*\b", "no-squares"),
    # fillers that say nothing about the board
    (r"\b(?:now )?that it could not (?:do )?(?:before|until now|a move ago|before-now)\b", ""), (r"\b(?:is |are )?(?:all )?behind us\b", "is done"), (r"\b(?:just |exactly )?as (?:it|they|he|she) (?:is|are|was|were)\b", ""),
    (r"\bfrom (?:there|here)\b", "there"), (r"\bone (?:\w+) at a time\b", "slowly"), (r"\breach(?:es|ing|ed)? for\b", "want"), (r"\b(?:sort|kind|type) of (?=(?:piece|pawn|knight|bishop|rook|queen|king)\b)", ""),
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
_FACTIVE = word_set("""see sees saw seen seeing notice notices noticed noticing spot spots spotted find finds found finding miss misses missed forget forgets forgot forgotten overlook overlooked know knows knew
    remember remembers remembered realise realised realize realized mean means meant mention mentioned show shows showed mind mark mention show point note noted observe observed look@at looked@at looking@at looks@at watch watching
    check checked checking count counted counting compare name consider considered picture ignore leave study studied read inspect take follow""")
_MEANT = word_set("""think thinks thought thinking believe believed guess guessed suppose supposed hope hoped hoping want wants wanted wanting expect expected expecting plan planned planning wish wished like liked likes figure figured imagine
    imagined wonder wondered wondering ask asked asking feel felt fear feared worry worried try tried trying need needs needed love loved trust trusted doubt decide decided aim intend intended mean prefer dream say says said saying tell told claim claimed call calls called calling""")
KINDS = {name: k for k, name in enumerate(chess.PIECE_NAMES) if name}
ANY = frozenset(chess.PIECE_TYPES)
PIECE = {n: frozenset({k}) for n, k in KINDS.items()} | {f"{n}s": frozenset({k}) for n, k in KINDS.items()} | {
    "piece": ANY, "pieces": ANY, "chessman": ANY, "man": ANY, "men": ANY, "unit": ANY, "units": ANY, "attacker": ANY, "attackers": ANY, "defender": ANY, "defenders": ANY}
_NUMBER = {w: n for n, w in enumerate("no one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen twenty".split())} | {str(n): n for n in range(33)} | {"zero": 0, "single": 1}  # noqa: SIM905
_TIMES = {"once": 1, "twice": 2, "thrice": 3}
_POSSESSIVE = word_set("your my our his her their its foe's white's black's whose")
_THIRD = word_set("he she him her they them")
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
_LOOKING = word_set("name follow start begin trace list compare imagine picture walk read describe point find count check look ignore forget leave stay keep try put go run ask think stop choose pick explain tell show give")
_KINGSIDE = chess.BB_FILE_E | chess.BB_FILE_F | chess.BB_FILE_G | chess.BB_FILE_H
_LINES = {"file": "file", "column": "file", "rank": "rank", "row": "rank", "diagonal": "diagonal", "line": "line", "files": "file", "ranks": "rank", "diagonals": "diagonal", "lines": "line"}
# Words that colour a sentence without saying anything about the position.
_PLAIN = word_set("""quite rather really simply just merely right straight directly quietly calmly happily neatly nicely patiently plainly clearly obviously certainly surely actually indeed also too again already still now then here there
    all very so well even perhaps maybe though however after-all gently politely boldly proudly firmly comfortably stubbornly bravely sadly exactly precisely once-more this-time immediately instantly soon next first finally anyway
    somehow yes no-doubt always tonight today at-last after-that afterwards before-now away up down over out back in off along around across right-there anywhere apparently squarely fully cheerfully openly loudly
    nakedly truly properly together either yet meanwhile idly peacefully innocently quite dangerously awkwardly outright itself""")
_MOOD_ADJECTIVES = word_set("""poor little big old brave lonely lone good nice fine busy quiet lazy proud active strong whole own very last next first extra dear famous curious mighty small tall patient tired eager
    important interesting handsome naughty cheeky same other remaining spare humble noble angry nosy idle greedy hungry sleepy bold solitary sole particular certain single second third new main faithful key stray far distant nearby entire""")
_LEADS = word_set("""yes no well right so and but now then careful easy mm mmm hm hmm ah oh ok okay sure look see listen anyway still first second third also perhaps maybe though however meanwhile again there here all fine good true
    exactly indeed quite just next after-that finally , - \u2014 \u2013 : ; . ... plainly simply dryly only remember really actually yet because since as while whereas although for that or if-only once-more too even""")
_BREAKS = word_set(", ; : \u2014 \u2013 ( ) . ? !")
_LINKS = word_set("and but so because while whereas since although though or then as yet for")
_AUXILIARY = {
    "do": "", "does": "", "did": "past", "can": "can", "could": "can", "may": "can", "might": "can", "will": "will", "would": "will", "shall": "will", "should": "should", "must": "must", "ought": "should",
}
_BE = {"is": "now", "are": "now", "am": "now", "was": "past", "were": "past", "be": "", "been": "", "being": "", "gets": "now", "get": "now", "got": "past", "looks": "now", "seems": "now"}
_HAVE = {"has": "now", "have": "now", "had": "past", "having": "now", "keeps": "now", "keep": "now"}
SQUARE = re.compile(r"[a-h][1-8]")
_FILE_WORD = re.compile(r"([a-h])-(file|pawns?|rook)")
_TOKEN = re.compile(r"[a-h][1-8](?![\w@])|[a-z]+(?:[-@'][a-z0-9]+)*|\d+|[^\s\w]")

# A clause without any of these says nothing about the board, whatever else it says.
CHESS_WORDS = re.compile(r"""\b(?:pawn|knight|bishop|rook|queen|king|[a-h][1-8]|[a-h]-(?:file|pawn|rook)|back-rank|diagonal|attack|defend|undefended|protect|hanging|pinned|pin|pins|fork|skewer|mate|mated|mates|check-g|with-check|with-mate|mate-in|in\ check|a\ check|checks|
    captur|castl|material|stalemate|enough\ to\ (?:win|finish|mate)|(?:more|fewer|as\ many|less)\ (?:\w+\ )?(?:pieces|men)|(?:minor|heavy|major)\ pieces?|(?:one|two|three|four)\ squares?|(?:my|our)\ (?:\w+\ )?(?:pieces?|men|position)|(?:both|all|are)\ (?:mine|ours)|nothing\ (?:\w+\ )?(?:to|can|could|will)\ (?:take|attack|reach|defend|hit|guard)|promot|recaptur|no-squares|free-squares|for-free|attacker|en\ passant|exchange\ up|exchange\ down|unguarded|kingside|queenside|loose|threat|discovered|trapped|(?:loses|wins)\ an?\ (?!game|match|bet))""", re.X)
_WEAK = re.compile(r"^(?:\w+ ){0,2}?(?:it|that|this|you|foe|she|he|they|white|black|which)\b.{0,12}\b(?:is|are|be|falls|drops|hangs|hang|wins|loses|goes|dies)\b.{0,14}\b(?:free|safe|lost|stuck|open|winning|losing|better|worse|in trouble|in danger|finished|busted|doomed|next|gone|equal|even|toast|dead|won|ahead|behind)\b|\b(?:falls|drops off|hangs)\b")


_N = r"(?:one|two|three|four|five|six|seven|eight|nine|ten|\w+teen|eleven|twelve|twenty|\d+)"
_MAN = r"(?:pawn|knight|bishop|rook|queen|piece|exchange)"
# Counts, comparisons and places: "four against four", "a rook worse off", "call it level", "one step from the last rank".
_COUNTS = re.compile(rf"""\b(?:{_N}\ (?:\w+\ )?(?:against|versus|vs)\ (?:\w+\ )?{_N}|{_N}\ (?:\w+\ )?(?:apiece|each|a\ side|per\ side)|{_N}\ (?:\w+\ )?(?:pieces|men)\ (?:on|left|are|each)
    |(?:a|an|{_N})\ (?:\w+\ )?{_MAN}s?\ (?:up|down|ahead|behind|worse|better|less|short|more)|have\ (?:{_N}|both|all|my)\ (?:\w+\ )?{_MAN}s?
    |{_MAN}s?\ of\ (?:mine|ours)|{_N}\ of\ them\ (?:on|left|is|are|will)|pieces\ (?:\w+\ ){{0,4}}(?:is|are)\ {_N}
    |(?:nearly|almost|roughly|about|call\ it|board\ is|game\ is|position\ is|things\ are|it\ is|all)\ (?:level|equal|balanced|even$)
    |(?:starting|home|good|bad|better|best|strong|weak|right|wrong)\ squares?|steps?\ (?:away\ )?from|(?:white|black|foe)'s\ (?:is|are))\b""", re.X)
# Gains, and what is said of a line: "win a piece", "her seventh rank is bare", "looks down the open file".
_GAINS = re.compile(rf"\b(?:squares? that (?:is|are|was|were)\b|fortress|both (?:of them )?(?:are )?(?:passed|isolated|doubled|weak|strong|safe|stuck|free|gone)\b|(?:win|lose|drop) (?:a|an|the|{_N}) (?:\w+ )?{_MAN}|(?:ranks?|files?) (?:is|are|was|has|stays?|belongs?)\b|(?:is|are|on|from|along|down|up) (?:\w+ ){{1,3}}(?:rank|file)s?\b)")
# Something about 'it': about a piece, if one was named. What people say of anything is small talk.
_ABOUT_IT = re.compile(r"^(?:(?:now|well|still|then|yes|no|otherwise|usually|mostly|often|sometimes|maybe|perhaps) )?(?:(?:it|they|(?:that|this) (?:one|thing|piece)) (?!this|us|his|its|as|always|yes)(?:is|are|was|were|has|have|had|do|did|will|would|can|could|should|must|may|might|just|never|\w+s|\w+ed)\b|(?:nothing|nobody)\b.*\b(?:it|them)\b)")
_SMALL_TALK = re.compile(r"""^(?:\w+\ )?(?:it|they)\ (?:(?:will|can|may|might|does|do|did|would|always|often|usually|sometimes|still|just|only|never|really|is|was|not)\ )*(?:happens?|matters?|helps?|depends?|sounds?|feels?|comes?\ (?:up|back|later|soon|again)
    |takes?\ (?:(?:me|you|us)\ )?(?:a\ (?:moment|minute|while|second|lifetime)|some|time|practice|years|longer)|worth\ (?:a\ (?:look|moment|minute|thought|second)|your\ time|asking|checking|knowing|remembering|seeing|noticing|looking)|(?:easy|hard|easily)\ (?:to\ )?(?:miss|see|forget|overlook|spot|missed|overlooked)
    |natural|normal|common|human|tempting|there$|(?:that|this|so)|up\ to\ you|a\ (?:\w+\ )?(?:question|thought|habit|start|lesson|detail)|your\ (?:choice|decision|call|idea)|the\ same\ (?:idea|pattern|question|thing|story))\b""", re.X)
_PRAISE = re.compile(r"\b(?:good|bad|fine|great|strong|weak|better|best|worst|useless|useful|dangerous|active|passive)\b")


# ---------------------------------------------------------------- what a sentence can say


@dataclass(frozen=True, eq=False)
class Thing:
    """What a noun points at: 'her knight on c6', 'two of your pieces', 'nothing', 'it'."""

    sort: str  # piece, side, square, nobody, somebody, it, them, this, one (as in 'yours', 'the one on d3'), tutor, line, squares, idea
    colour: chess.Color | None = None
    kinds: frozenset[int] = ANY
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


def sentences(text: str) -> list[str]:
    return [s for s in re.split(r"(?<=[.?!\u2026])[\"'\u201d\u2019)]*\s+|\n+", text.strip()) if s.strip()]


def plain(sentence: str, names: Names) -> str:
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
_HERE = word_set("your my our his her their foe's white's black's yours hers theirs it this that these those here there now today foe he she him they them")
_CONDITIONS = word_set("if when once after suppose imagine before until unless whenever by without")
_QUESTIONS = word_set("what which who whose whom where why how when")
_ASKERS = word_set("is are was were do does did can could will would has have had should may might must shall am")
_COMMANDS = word_set("take capture grab move play put push bring castle trade swap retreat develop defend protect block attack go step jump exchange")
_TOGO = {"able": "can", "free": "can", "allowed": "can", "ready": "can", "about": "will", "going": "will", "due": "will", "forced": "must", "bound": "will", "supposed": "wish", "unable": "not", "trying": "wish", "hoping": "wish",
         "happy": "wish", "itching": "wish", "threatening": "can", "looking": "wish", "waiting": "wish"}
_PLACES = word_set("on at in from to into onto behind in-front-of beside between above below opposite near under")
_IDEAS = {"fork": "fork", "double": "fork", "pin": "pin", "skewer": "skewer", "threat": "threat", "threats": "threat", "trap": "trapped", "trick": "idea", "tactic": "idea", "combination": "idea", "blunder": "mistake", "mistake": "mistake",
          "error": "mistake", "check": "check", "checks": "check", "mate": "mate", "stalemate": "stalemate", "capture": "capture", "captures": "capture", "target": "target", "recapture": "recapture"}


class _Reader:
    """Reads one sentence, left to right, into claims. It knows English, not the board."""

    def __init__(self, sentence: str, names: Names):
        self.names = names
        self.t: list[str] = _TOKEN.findall(plain(sentence, names))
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

            def whole(start: int = start) -> bool:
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
                elif _ABOUT_IT.search(chunk) and not _SMALL_TALK.search(chunk):
                    self.say("remark", more={"words": chunk})
        return tuple(self.claims)

    def kin(self, i: int) -> bool:
        """Does this 'and' join two nouns rather than two statements?"""
        return self.t[i] == "and" and i + 2 < len(self.t) and self.t[i + 1] in _POSSESSIVE | word_set("the a") and not any(self.predicative(k) for k in range(i + 2, min(i + 6, len(self.t))))

    def say(self, what: str, a: Iterable[Thing] = (), b: Iterable[Thing] = (), **how) -> None:
        a, b = tuple(a), tuple(b)
        if a and a[0].sort == "tutor" and a[0].words != "my":  # "I will wait", "so are we all"; "I would take it" is advice
            if what == "event" and how.get("when") == "past" and {"to", "with", "from"} & how.get("more", {}).keys():
                raise _Unread
            if what != "event" or not (b and b[0].sort in ("piece", "one") or {"to", "with"} & how.get("more", {}).keys()):
                if what in _RELATIONS or what in ("number", "balance", "trade", "squares"):
                    raise _Unread
                return
            a, how = (Thing("side", self.names.you),), how | {"when": "should"}
        if self.told or what in ("unread", "remark"):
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
        return any(form in ("s", "past") for _, form in _VERB.get(w, ())) and w not in PIECE or bool(_AIM.fullmatch(w) and not w.endswith("ing@at")) or (w in _MEANT | _FACTIVE and w.endswith(("s", "ed")) and w not in PIECE and w != "checks")

    # -- clauses

    def clause(self) -> None:
        if self.w in ("neither", "nor", "so") and self.at(1) in _ASKERS and self.attempt(self.likewise):
            return
        while self.w in _LEADS and not (self.w == "no" and self.at(1) in PIECE) and not (self.w in ("there", "here") and self.at(1) in _BE) and not (self.w == "that" and not self.ended(1)) and not (self.w in ("see", "look", "remember", "sure") and not self.ended(1)):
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
        if w in ("check", "mate") and self.ended(1):
            self.i += 1
            return self.say("in check" if w == "check" else "mated", (Thing("this", words="that"),))
        if w == "not" and self.attempt(lambda: self.eat("not") and self.things() and self.closing()):  # "It is on c4, not e2."
            return
        if self.phrase("in chess", "in general", "as a rule"):
            self.eat(",")
            return self.aside(_DEFINITE) and None
        if self.phrase("the question is", "the question was", "the real question is", "my question is"):
            return self.loosely(strict=True)
        if self.phrase("never mind", "forget about", "enough of", "enough about", "so much for", "back to"):
            return self.loosely(strict=True)
        if w in _CONDITIONS and not (w == "when" and self.at(1) in _ASKERS):
            return self.condition()
        if w in ("which", "who") and self.latest and self.i and self.t[self.i - 1] == "," and not (w == "who" and self.t[-1] == "?"):  # "..., which now attacks your queen"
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

    def likewise(self) -> bool:
        """'Neither does her rook.' 'So is yours.': the statement before holds for this one, too."""
        self.i += 2
        who = self.things()
        if not who or not self.closing():
            return False
        self.say("again", who, more={"same": True})
        return True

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
        if self.w in _LINKS | _QUESTIONS | _ASKERS | _CONDITIONS:
            return True
        return self.w not in _PLACES and self.w not in ("about", "with") and not any(form in ("base", "s", "ing") for _, form in _VERB.get(self.w, ()))

    def opening(self) -> bool:
        """'It is about your rook.' 'It starts with her knight on c6.' 'Better was rook takes c4.'"""
        if self.phrase("better was", "better is", "better would be", "better would have been", "the better move was", "the better move is", "the right move was", "the best move was", "the move was", "the best answer is", "the best reply is"):
            return self.advice()
        if self.at(1) == "last" and self.at(2) == "move" and self.at(3) in ("was", "is"):  # "her last move was the king to h2"
            self.i += 4
            whom = self.things(objects=True)
            if len(whom) == 1 and not self.moving(whom, "past"):
                self.go(whom, "past", False, "went")
            return bool(whom) and self.closing()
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
        self.eat("going", "moving", "jumping", "stepping", "coming")
        if len(whom) == 1 and whom[0].sort in ("piece", "one"):
            self.moving(whom, "should")
        elif not whom and self.w in _COMMANDS:
            self.one_predicate((Thing("side", self.names.you),), "should", False)
        return len(self.claims) > start and self.closing()

    def moving(self, whom: tuple[Thing, ...], when: str) -> bool:
        """Move notation read aloud: 'knight takes e5', 'the queen to c4, check'."""
        i = self.i
        self.eat("going", "moving", "coming")
        if self.eat("to") and SQUARE.fullmatch(self.w):
            self.go(whom, when, False, "goes")
            return True
        self.i = i
        if self.eat("takes", "captures", "x", "taking", "capturing"):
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
        if found is None or (w in ("white", "black") and (self.at(1) in PIECE or self.at(1) in _MOOD_ADJECTIVES)):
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
        if who[0].sort == "tutor" and self.w in _HAVE and self.at(1) in _NUMBER and (self.ended(2) or self.at(2) in ("too", "also", "left", "now", "more", "each")):
            return bool(self.say("exists", (Thing("tutor", words="my"),))) or self.aside()
        if len(who) == 1 and who[0].sort == "move" or who[0].sort == "tutor" and who[0].words != "my" and not self.attempt(lambda: self.predicate(who) or self.closing()):
            return self.aside()
        if self.ended() or (self.w in _LINKS and not self.predicative(self.i)):
            if who[0].sort != "tutor":  # "Attackers, defenders, and what each one is worth." names nobody
                self.named(t for t in who if not (t.general and t.number is None and t.where == chess.BB_ALL and not any(x[0] == "state" for x in t.near)))
            self.topic = who
            return True
        if all(t.general and t.where == chess.BB_ALL for t in who) and self.in_general():
            return True
        if self.w in _CONDITIONS or self.w in ("because", "and", "or", "like", "again"):
            self.named(who)
            self.topic = who
            return True
        start = len(self.claims)
        if len(who) == 1 and who[0].sort in ("piece", "one") and self.w in ("to", "taking", "capturing", "going", "moving", "coming") and self.attempt(lambda: self.moving(who, "now")):
            self.topic = who
            # "queen to e8 is check" says something about the move, "queen to f3 is the idea you had" does not
            if self.predicative(self.i) and not self.attempt(lambda: self.predicate((Thing("this", words="that"),)) or self.closing()):
                i = self.i
                self.aside(_VERDICT)
                if self.claims and not {"possible", "legal", "allowed", "available", "option"} & set(self.t[i:self.i]):
                    self.claims[-1] = replace(self.claims[-1], more=self.claims[-1].more | {"named": True})
            return True
        i = self.i
        if self.phrase(*_DOES_IT) and self.closing():
            self.say("doer", who)
            return True
        self.i = i
        if who[0].sort in ("side", "who") and (how := next((name for name, ways in _RESULTS.items() if self.phrase(*ways)), None)) and self.closing():
            self.say("result", who, more={"how": how})  # of the game, and not something on the board
            return True
        self.i = i
        if len(who) > 1:
            self.eat("both", "each")
        self.predicate(who)
        self.topic = who
        if self.w in ("if", "when", "after", "once", "before", "until", "while") and not self.ended(1):
            self.condition(before=start)
        return True

    def aside(self, never: re.Pattern = _COUNTS) -> bool:
        """'I have known queens like that.' 'That rook move surprised me.' Talk, as long as it points at nothing on the board."""
        start = self.i
        while not self.ended() and not (self.w in _LINKS and not self.kin(self.i)):
            self.i += 1
        said = self.t[start:self.i]
        if _DEFINITE.search(" ".join(said)) or {"square", "squares", "corner"} & set(said) or never.search(" ".join(said)):
            raise _Unread
        return True

    def in_general(self) -> bool:
        """'Knights like the middle.' 'A piece that nobody protects is a target.' Nothing here is about this position."""
        end = self.i
        while end < len(self.t) and self.t[end] not in _BREAKS:
            end += 1
        rest = self.t[self.i:end]
        relative = rest[:1] in (["that"], ["which"], ["who"])  # "a piece that is attacked twice is ..."
        rest = rest[1:] if relative else rest
        k = 0
        while k < len(rest) and (rest[k] in _BE or rest[k] in _PLAIN or rest[k] == "not"):
            k += 1
        now = k and k < len(rest) and (rest[k] in _STATES or any(form in ("ing", "part") for _, form in _VERB.get(rest[k], ())))
        if not rest or (now and not relative) or any(w in _HERE or SQUARE.fullmatch(w) or _FILE_WORD.fullmatch(w) for w in rest):
            return False
        past = {w for w in rest for _, form in _VERB.get(w, ()) if form == "past"} - {"hit", "put"}
        if relative:  # "a piece that is attacked twice"
            past = {w for w in past if not any(form == "part" for _, form in _VERB[w])} | {"was", "were", "had"} & set(rest)
        if past:
            return False
        self.i = end
        return True

    def named(self, things: Iterable[Thing], asked: bool = False) -> None:
        for thing in things:
            if asked and thing.number:  # "which two pieces ...?"
                thing = replace(thing, number=None, some=True)
            if thing.sort == "square":
                self.claims.append(Claim("noted", (thing,)))
            elif thing.kinds == ANY and thing.number in (2, 3) and thing.colour is None and thing.where == chess.BB_ALL and not thing.near and thing.sort == "piece" and not {"board", "left"} & set(self.t):
                continue  # "Two pieces at once."
            elif thing.sort in ("piece", "one") or thing.words == "my":
                if not (thing.general and (asked or not self.told)):
                    self.claims.append(Claim("exists", (thing,), no=thing.number == 0, more=({"seen": True} if self.recalled else {}) | ({"asked": True} if asked else {})))
            elif thing.sort == "idea" and thing.words != "mistake" and not (thing.number is None and self.t[self.i - 1] in ("checks", "captures", "threats")):  # not "count the checks"
                self.say("idea", (thing,))

    def no_subject(self) -> bool:
        """'Attacked twice, defended once.' 'Attacking your rook.' 'Take the pawn.' 'Look at her bishop.'"""
        who = self.topic or (Thing("it"),)
        w = self.w
        if w in ("not", "only", "no-longer") or w in _STATES or any(form in ("part",) for _, form in _VERB.get(w, ())) and not any(form == "base" for _, form in _VERB.get(w, ())):
            self.be(who, "now", False, False)
            self.more_predicates(who)
            return True
        if not self.topic and any(rel in ("go", "put", "take", "castle") and form == "ing" for rel, form in _VERB.get(w, ())):  # "moving the king from e3 to d4"
            self.one_predicate((Thing("somebody"),), "if", False)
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
        while self.w in word_set("that just even only , ever now"):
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
            if all(t.general and t.where == chess.BB_ALL for t in who) and self.in_general():
                return True
            if len(who) == 1 and who[0].sort in ("piece", "one") and self.attempt(lambda: self.moving(who, "if")):  # "after queen to g4"
                return True
            self.predicate(who, "if")
            return True

        def idle() -> bool:
            while not self.ended() and self.w not in _LINKS:
                self.i += 1
            if _about_board(" ".join(self.t[first:self.i])):
                raise _Unread
            return True

        def asked() -> bool:
            """'If the piece in front had to move, what would be behind it?'"""
            self.loosely()
            return "?" in self.t and not any(SQUARE.fullmatch(w) for w in self.t[first:self.i])

        def inside_and_on() -> bool:
            """'After queen to g4 her bishop is loose.'"""
            return inside() and self.w in _POSSESSIVE | _THIRD | {"the", "it", "you", "foe"} and any(w in PIECE or SQUARE.fullmatch(w) for w in self.t[first:self.i])

        if not (self.attempt(lambda: inside() and self.closing()) or self.attempt(inside_and_on) or self.attempt(idle) or self.attempt(asked)):
            raise _Unread
        unreal = any(w in word_set("were had stood moved took went stepped came left disappeared did could") for w in self.t[first:self.i])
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
            if (self.w in word_set("because but now") and self.at(1) == "that") or self.w in ("because", "but") or (self.w == "and" and self.at(1) in _QUESTIONS | _ASKERS):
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
        while not (self.w == "how" and self.at(1) in word_set("many much often far well safe good long")) and self.eat("that", "how", "at", "for", "of", "about", "out", "just", "only", "then", ",", "again", "first", "on"):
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
        both = self.attempt(lambda: (t := self.things()) and len(t) > 1 and self.predicative(self.i) and t)  # "I see your rook and your queen are ..."
        who = both or self.things(objects=True)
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
            if sure:
                self.named(who)
            else:
                self.only_named(lambda: self.named(who))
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
        if w in ("on", "from", "at") and SQUARE.fullmatch(self.at(1)):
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
            comma = self.t[i] == "," and self.t[i + 1:i + 2] not in (["and"], ["or"])
            if not more or (objects and self.predicative(last)) or (comma and objects and not any(self.t[k] in ("and", "or") for k in range(self.i, min(self.i + 6, len(self.t))))) \
                    or (not objects and comma and self.ended() and self.t[self.i:self.i + 1] != [","]):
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
        if w in ("white", "black") and not (follows in PIECE or follows in _MOOD_ADJECTIVES or follows in _STATES or SQUARE.fullmatch(follows) or _FILE_WORD.fullmatch(follows)):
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

        if w == "both" and (self.ended(1) or self.predicative(self.i + 1)):
            self.i += 1
            return Thing("them", not self.names.you, number=2, every=True, words="both")

        t = {"colour": None, "kinds": ANY, "where": chess.BB_ALL, "number": None, "some": False, "every": False, "only": False, "other": False, "near": ()}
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
            elif w in ("kingside", "queenside") and follows in PIECE:
                t["where"] &= _KINGSIDE if w == "kingside" else ~_KINGSIDE
            elif SQUARE.fullmatch(w) and (follows in PIECE or (follows == "-" and self.at(2) in PIECE)):
                t["where"] &= chess.BB_SQUARES[chess.parse_square(w)]
                self.i += follows == "-"
            elif w in _STATES and w not in ("even", "level", "equal", "better", "worse", "ahead", "behind", "gone") and (follows in PIECE or follows in _STATES or follows in _MOOD_ADJECTIVES or SQUARE.fullmatch(follows)):
                t["near"] += (("state", _STATES[w]),)
            elif w not in _MOOD_ADJECTIVES or (follows and follows not in PIECE and follows not in _MOOD_ADJECTIVES and not SQUARE.fullmatch(follows) and follows not in _STATES and follows not in ("one", "square", "squares", "piece", "white", "black", ",")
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
            return self.after(Thing("piece", words=said, **t | {"kinds": frozenset({KINDS[m[2].rstrip("s")]}), "where": t["where"] & file}))
        if w in ("defender", "defenders", "attacker", "attackers"):
            self.i += 1
            role = "defend" if w[0] == "d" else "attack"
            of = self.things(objects=True) if self.eat("of", "on") else (Thing("it"),)
            return Thing("piece", words=said, **t | {"near": (("does", role, of),)})
        if w in KINDS and follows in word_set("move jump sacrifice trade exchange ending endgame"):  # "that rook move"
            self.i += 2
            if follows in ("move", "jump", "sacrifice"):
                self.claims.append(Claim("kind", (Thing("piece", t["colour"], PIECE[w], words=said),)))
            return Thing("move", words=said)
        if w in PIECE:
            self.i += 1
            bare = w.endswith(("s", "men")) and t["number"] is None and t["colour"] is None and not the and not t["every"]
            general = t["colour"] is None and not the and t["number"] is None and (bare or t["some"] or t["every"])
            return self.after(Thing("piece", words=said, general=general, **t | {"kinds": PIECE[w], "some": t["some"] or bare}))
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
            if SQUARE.fullmatch(self.w):
                self.i += 1
                return Thing("square", where=chess.BB_SQUARES[chess.parse_square(self.t[self.i - 1])], words=said)
            return Thing("squares", number=t["number"], only=t["only"], words=said)
        if w == "back-rank":
            self.i += 1
            return Thing("line", t["colour"], where=chess.BB_RANK_1 | chess.BB_RANK_8, words="back-rank")
        if w in _LINES:
            self.i += 1
            where = chess.BB_ALL
            if self.eat("from") and SQUARE.fullmatch(self.w) and self.at(1) == "to" and SQUARE.fullmatch(self.at(2)):
                a, b = chess.parse_square(self.w), chess.parse_square(self.at(2))
                where = chess.between(a, b) | chess.BB_SQUARES[a] | chess.BB_SQUARES[b]
                self.i += 3
            return Thing("line", where=where, words=said)
        if SQUARE.fullmatch(w) and t["colour"] is not None and self.i == first + 1:  # "takes your g2"
            self.i += 1
            return Thing("piece", words=said, **t | {"where": chess.BB_SQUARES[chess.parse_square(w)]})
        if SQUARE.fullmatch(w) and (self.i == first or self.t[first:self.i] == ["the"]):
            self.i += 1
            self.eat("square")
            return Thing("square", where=chess.BB_SQUARES[chess.parse_square(w)], words=said)
        if w in _IDEAS and (self.i > first or w.endswith("s")):
            self.i += 1
            if self.w in ("attack",) and w == "double":
                self.i += 1
            to = chess.BB_ALL
            if self.w in ("on", "at") and SQUARE.fullmatch(self.at(1)):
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
            if self.at(k) in ("on", "at") and SQUARE.fullmatch(self.at(k + 1)):
                thing = replace(thing, where=thing.where & chess.BB_SQUARES[chess.parse_square(self.at(k + 1))])
                self.i += k + 2
            elif w in ("on", "along") and (m := _FILE_WORD.fullmatch(self.at(2) if follows == "the" else follows)) and m[2] == "file":
                thing = replace(thing, where=thing.where & chess.BB_FILES["abcdefgh".index(m[1])])
                self.i += 3 if follows == "the" else 2
            elif w in ("itself", "himself", "herself", "themselves"):
                self.i += 1
            elif w == "in-the-corner":
                thing = replace(thing, where=thing.where & chess.BB_CORNERS)
                self.i += 1
            elif w == "of" and follows in ("mine", "ours"):
                self.claims.append(Claim("exists", (Thing("tutor", words="my"),)))
                self.i += 2
            elif w in ("coming", "going", "stepping", "standing") and follows == "between" or w == "between" and (self.ended(1) or follows in _LINKS):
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
            elif w in ("that", "which", "who") and (does := self.attempt(lambda: self.eat(self.w) and self.relative())) or (does := self.attempt(self.relative_ing)):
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
            sees = _AIM.fullmatch(w) and w.endswith("ing@at") or any(form == "ing" and rel in ("attack", "defend", "guard", "touch") for rel, form in _VERB.get(w, ()))
            if (self.i == i and not sees and w != "undefended") or not w:  # "was on d2 covering the pawn"
                self.i = i
                return
            participle = w in _STATES or w in ("not", "no-longer", "undefended") or any(f == "part" for _, f in _VERB.get(w, ())) and not self.predicative(self.i)
            ing = any(f == "ing" for _, f in _VERB.get(w, ())) or bool(_AIM.fullmatch(w) and w.endswith("ing@at"))
            base = self.when in ("can", "will", "must", "wish", "should", "if") and any(f == "base" for _, f in _VERB.get(w, ())) and w not in PIECE

            def go_on(participle=participle, ing=ing, base=base) -> bool:
                if participle and self.last_be:
                    self.be(who, self.last_be, False, False)
                elif ing or self.predicative(self.i) or base:
                    self.one_predicate(who, self.when if base else "now" if self.when in ("must", "should", "wish") else self.when if not ing or self.when == "past" else "now", False)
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
            elif w in ("gets", "get", "got") and self.attempt(lambda no=no: self.eat("gets", "get", "got") and (self.trade(who, "now", no, "got") or True)):
                return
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
                    if no:  # "it does not have to take" claims nothing
                        self.i += k + 1 + (self.at(k) == "had")
                        return self.only_named(lambda: self.one_predicate(who, "wish", False))
                    when = "must"
                elif any(f == "part" for _, f in _VERB.get(self.at(k), ())) and self.at(k) not in PIECE and self.at(k) != "castled" or self.at(k) in ("been", "become"):
                    when = "could have" if when in ("can", "will", "should") else "past"
                elif self.at(k) == "castled":
                    no = no or any(self.at(j) in ("not", "never") for j in range(1, k))
                    self.i += k + 1
                    self.say("castled", who, no=no)
                    return self.wing()
                else:
                    self.i += 1
                    return self.have(who, _HAVE[w] if when == "now" else when, no)
            elif w in word_set("happens happen happened tends tend manages manage managed") and self.at(1) == "to":
                self.i += 1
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
        if self.t[-1] != "?":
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
            elif self.w in ("been", "being", "getting", "left") or (self.w in _PLAIN and not (self.w == "in" and self.at(1) == "check") and not (self.w in ("up", "down") and self.at(1) in _NUMBER | {"a": 1, "by": 1}) and not self.ended(1)):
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
        if "ing" in verbs or (_AIM.fullmatch(w) and w.endswith(("ing@at", "ed@at"))) or (w in _MEANT | _FACTIVE and w.endswith("ing")):
            return self.verb(who, when, no, only)
        if w in ("why", "when", "how") and who[0].sort == "this":  # "that is why your king is stuck"
            self.i += 1
            return self.clause()
        if w == "where" and who[0].sort == "square":  # "a5 is where the trouble is"
            self.named(who)
            return self.aside() and None
        if "part" in verbs and w not in ("free",) and not (w in _STATES and _STATES[w] in ("in check", "mated", "gone")):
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
        if name == "gone" and self.w == "from" and SQUARE.fullmatch(self.at(1)):
            self.i += 2
        if name in ("behind", "ahead") and not self.ended() and self.w not in _LINKS:
            if name == "behind" and (things := self.things(objects=True)):
                return self.say("place", who, things, no=no, when=when, more={"how": "behind"})
            if not (self.eat("on", "in") and self.eat("material", "points")):
                raise _Unread
        while self.w in _PLAIN and not self.ended():
            self.i += 1
        if self.w in ("on", "at") and SQUARE.fullmatch(self.at(1)):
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
        if self.w in ("from", "on", "at") and SQUARE.fullmatch(self.at(1)):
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
        if who[0].sort in ("side", "who", "tutor"):  # "you are sitting at it"
            raise _Unread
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
        if things[0].sort == "line" and things[0].where == chess.BB_ALL and w == "on":  # "both sit on that file"
            if len(who) < 2 and who[0].sort != "them":
                return False
            self.say("aligned", who, no=no, when=when, more={"line": _LINES[things[0].words.split()[-1]]})
            return True
        if things[0].sort in ("square", "line"):
            if w not in ("on", "at", "in"):
                return False
            self.say("place", who, no=no, when=when, more={"how": "on", "where": things[0].where, "own": things[0].words == "back-rank"})
        elif w in ("on", "at", "in", "to", "from", "into", "onto"):  # "is on the queen"
            return False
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
        if b.sort in ("piece", "one") and (roles := [x for x in b.near if x[0] == "does"]):
            return self.say(roles[0][1], who, roles[0][2], no=no, when=when, only=b.only)
        if b.sort == "idea":
            if a.sort == "square" and b.where == chess.BB_ALL:  # "c2 is a check"
                named = (replace(b, where=a.where),)
            return self.say("idea", named, no=no, when=when)
        if b.sort == "piece" and b.kinds == ANY and b.some and b.where == chess.BB_ALL:  # "is a loose piece", "is a busy piece"
            if _PRAISE.search(b.words):
                raise _Unread
            for _, state in (x for x in b.near if x[0] == "state"):
                self.say("state", who, no=no, when=when, more={"state": state})
            self.eat("there", "here")
            return self.named(who)
        if a.sort in ("it", "this") and all(x.sort in ("piece", "one") for x in named) and not no:
            if self.w in ("that", "who", "which") and self.at(1) in ("does", "did", "can", "is", "has"):
                raise _Unread
            self.trailing()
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
            kinds = PIECE.get(self.w)
            if not kinds or (SQUARE.fullmatch(self.at(2)) and self.at(1) in ("on", "at")):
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
        if self.phrase("none either"):  # "Your rook has no protection. Hers has none either."
            return self.say("again", who, more={"same": True})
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
        if side and self.w in _NUMBER and (self.ended(1) or self.at(1) in _LINKS or self.at(1) in ("left", "too", "each")):  # "you have six"
            self.i += 1
            self.trailing()
            return self.say("tally", who)
        if side and self.attempt(lambda: self.lacking(who, when, no)):
            return
        if side and (mine := self.amount()):
            if self.eat("for", "against") and (theirs := self.amount()):
                self.trailing()
                return self.say("balance", who, no=no, when=when, more={"diff": {k: mine.get(k, 0) - theirs.get(k, 0) for k in {*mine, *theirs}}})
            self.trailing()
            if len(mine) > 1 and (self.ended() or self.w in _LINKS):  # "two rooks and a queen": each of them
                for kind, n in mine.items():
                    kinds = frozenset({kind}) if kind else ANY
                    if n > 1:
                        self.say("number", who, n=n, when=when, more={"kinds": kinds})
                    else:
                        self.say("exists", (Thing("piece", who[0].colour, kinds, some=True, words=f"a {chess.piece_name(kind) if kind else 'piece'}"),), no=no, when=when)
                return
            self.i = i
        if side and self.w in _NUMBER and self.at(1) in PIECE and self.at(1) not in ("attacker", "attackers", "defender", "defenders"):
            n, kinds = _NUMBER[self.w], PIECE[self.at(1)]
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
            if n is None or word not in ("attacker", "attackers", "defender", "defenders", "square", "squares") or (word.startswith("square") and self.t[k + 1:k + 2] and SQUARE.fullmatch(self.t[k + 1])):
                self.i = i
                return found
            self.i = k + 1
            safe = "safe" in self.t[i:k]
            if word.startswith("square"):
                self.eat("free-squares")
                self.trailing()
                self.eat("free-squares")
                self.say("squares", who, n=n, more={"safe": safe})
                if (self.w == "," or self.w == ":" or self.w == "-") and SQUARE.fullmatch(self.at(1)) and self.ended(2):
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
            elif w in ("on", "at", "to", "into", "onto", "for") and SQUARE.fullmatch(self.at(1)) and "to" not in more:
                more["to"] = chess.BB_SQUARES[chess.parse_square(self.at(1))]
                self.i += 1
            elif w == "from" and SQUARE.fullmatch(self.at(1)):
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
            when = "past" if w.endswith("ed") or w in ("saw", "seen", "found", "forgot", "knew", "meant") else when
            liked = w in ("like", "likes", "liked", "love", "loves") and self.w == "that" and self.at(1) in ("the", "your", "foe's", "her", "his", "their", "it", "you", "she", "he")
            if w in _FACTIVE or _AIM.fullmatch(w) or liked:
                return self.seen(True, when)
            if not self.attempt(lambda: self.seen(False, when) or self.closing()):
                self.loosely()  # a belief claims nothing, but what it names has to be there
            return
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
            if who[0].sort == "this" and not more:  # "that gives check"
                return self.say("in check" if "check-give" in readings else "mated", who, no=no, when=when)
            return self.say("event", who, no=no, when=when, more={"verb": "go", "check" if "check-give" in readings else "mate": True} | more)
        if "castle" in readings:
            wing = self.eat("kingside", "queenside", "short", "long")
            self.trailing()
            return self.say("castle", who, no=no, when=when, more={"wing": {"short": "kingside", "long": "queenside"}.get(wing, wing), "still": self.still} | self.adverbs())
        if ("check" in readings or "mate" in readings) and w not in ("checks",) or (w == "checks" and who[0].sort in ("piece", "it", "one", "who", "side")):
            king = tuple(Thing("piece", t.colour, frozenset({chess.KING}), words="the king") if t.sort == "side" else t for t in self.things(objects=True))  # "checks you"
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
            if rel == "lose" and self.phrase(*(f"{a} {b}" for a in ("its", "her", "his") for b in ("protection", "protector", "defender", "only defender", "only protector", "cover", "support", "guard"))):
                self.trailing()
                return self.say("state", who, no=no, more={"state": "loose", "before": True})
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
            if not (self.eat("on", "at") and SQUARE.fullmatch(self.w)):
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
        self.phrase("out of it", "out of that", "out of this")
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
        self.eat("both")  # "attacks the knight and the rook both"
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
        if not (self.w == "on" and SQUARE.fullmatch(self.at(1))):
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
        if who[0].sort in ("side", "who", "tutor", "them", "somebody") and self.w not in _PLACES and not SQUARE.fullmatch(self.w) and not self.ended():
            return self.put(who, when, no)
        more: dict = {}
        if SQUARE.fullmatch(self.w):
            more["to"] = chess.BB_SQUARES[chess.parse_square(self.w)]
            self.i += 1
        more = self.adverbs() | more if "to" in more else self.adverbs()
        if "from" in more and "to" not in more:
            more |= self.adverbs()
        if self.w == "to" and self.attempt(lambda: self.eat("to") and self.thing()):
            raise _Unread
        if "with" in more and who[0].sort == "piece":
            raise _Unread
        if who[0].sort == "this" and more and more.keys() <= {"check", "mate"}:  # "queen to b6 would come with check"
            return self.say("in check" if "check" in more else "mated", who, no=no, when=when)
        if who[0].sort in ("side", "who", "tutor", "them", "somebody") and not more.keys() - {"with", "over"} and "with" not in more:
            return  # "you are not ready to move", "come back": people come and go
        self.say("event", who, no=no, when=when, more={"verb": "go"} | more)

    def put(self, who: tuple[Thing, ...], when: str, no: bool) -> None:
        """'moved the knight from f3 to g5', 'played bishop to e4', 'puts the rook on d1'."""
        whom = self.things(objects=True)
        if len(whom) != 1 or whom[0].sort not in ("piece", "it", "one"):
            raise _Unread
        if when == "should" and whom[0].kinds == ANY and whom[0].sort == "piece" and whom[0].where == chess.BB_ALL and not whom[0].near:
            self.trailing()  # "put the piece down", "move a piece"
            if self.closing():
                return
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
        if self.w in ("on", "at") and SQUARE.fullmatch(self.at(1)):
            where = chess.BB_SQUARES[chess.parse_square(self.at(1))]
            self.i += 2
            self.say("place", who, no=no, when=when, more={"how": "on", "where": where})
        elif not self.attempt(lambda: self.placed(who, when, no)) and self.closing():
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
        if SQUARE.fullmatch(self.w):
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


_RESULTS = {"won": ("won", "has won", "have won", "won on time"), "lost": ("lost", "has lost", "have lost", "ran out of time", "lost on time"), "resigned": ("resigned", "gave up", "has resigned", "have resigned")}
_DEFINITE = re.compile(r"""\b(?:[a-h][1-8]|[a-h]-(?:file|pawn|rook)|(?:your|foe's|her|his|their|the|that|this|white's|black's)\ (?:\w+\ ){0,2}(?:pawn|knight|bishop|rook|queen|king)|(?:you|foe|white|black|he|she|they)\ (?:are|is|have|has|had|was|were)\ .{0,20}(?:up|down|ahead|behind|mate-in-\d|winning|losing|lost|better|worse))\b""", re.X)


ANSWERS = word_set("yes no nothing nobody none never once twice zero one two three four only just exactly it is does not are do can they she he there and at all quite")


# What may not be said of a move without proof.
_VERDICT = re.compile(r"\b(?:better|best|right|wrong|good|bad|strong\w*|weak\w*|wins?|winning|loses?|losing|mistake|blunder|error|only|mates?|checks?|threat\w*|must|should|works?|fails?|free|safe|plan|answer|refut\w*)\b")


def is_idle(c: Claim) -> bool:
    """In a sentence without a chess word, about nothing that was named: 'they are stuck', 'you can do that'."""
    if c.what in ("turn", "unread", "pronoun"):
        return False
    if c.what == "idea" and c.a[0].words == "idea":  # "it's a trick, not a principle"
        return True
    if c.what == "state" and c.more["state"] in ("lost", "winning", "losing"):  # "It is lost.": the game?
        return False
    loose = all(t.sort in ("it", "this", "them", "one", "tutor", "somebody", "nobody", "move", "squares") for t in c.b)
    if c.a and c.a[0].sort in ("side", "who"):
        return loose and (c.what in ("again", "tally") or c.what in ("win", "lose") and bool(c.b))
    return loose and all(t.sort in ("it", "this", "them", "one", "tutor", "somebody", "nobody", "move") for t in c.a)


def is_general(c: Claim) -> bool:
    """Without a board, 'losing pieces for nothing' or 'a loose knight' is about chess. 'Your queen hangs' is not."""
    if c.what == "result":
        return False
    if c.what == "unread":
        return not _DEFINITE.search(c.more["words"])
    if c.what in ("balance", "number", "castled", "castle", "turn", "in check", "state") and c.a and c.a[0].sort in ("side", "who") or c.more.keys() & {"to", "at", "from"}:
        return False
    named = [t for t in (*c.a, *c.b) if t.sort in ("piece", "one", "square", "line")]
    return all(t.sort == "piece" and t.where == chess.BB_ALL and (t.kinds == ANY or t.colour is None and not t.words.startswith(("the ", "that ", "this "))) for t in named)


def _about_board(chunk: str) -> bool:
    return any(words.search(chunk) for words in (CHESS_WORDS, _WEAK, _COUNTS, _GAINS))


@lru_cache(maxsize=4096)
def spoken(sentence: str, names: Names) -> tuple[str, ...]:
    """The words of a sentence without its punctuation, to see whether it repeats a fact."""
    return tuple(w for w in _TOKEN.findall(plain(sentence, names)) if w not in _BREAKS)


@lru_cache(maxsize=4096)
def read(sentence: str, names: Names) -> tuple[Claim, ...]:
    return _Reader(sentence, names).read()
