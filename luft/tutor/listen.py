"""The language model's first job: what did the student just say?

It reports observations, small things that can be read off the words. It does not judge the move, the position or the
student; diagnosis.py does that, together with the board and the clock.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from luft.board.hearsay import Hearsay
from luft.tutor.llm import LLM

INTENTS = {
    "explains": "tells what they were thinking, wanted, planned or expected with their move",
    "no_idea": "says they do not know, had no reason, or cannot see it",
    "answers": "answers the tutor's question about the position: names a move, a threat, a piece, or what went wrong",
    "why_not": "asks about another move or line: why not X, what if I play X, can I play X, what about X",
    "hint": "asks for help or a clue",
    "tell_me": "asks for the answer outright: just tell me, show me, what is the best move",
    "simpler": "does not get the idea and wants an easier example or another explanation",
    "takeback": "wants to take the move back or try again",
    "play_on": "wants to go on with the game, skip this, or move on",
    "question": "asks a general question about chess, openings, rules, a word, their progress, or this app",
    "was_it_ok": "asks whether a move that was played, their own or the opponent's, was good, fine, bad or a mistake",
    "standing": "asks who is better or winning in this game, or whether they are ahead or lost",
    "threat": "asks what the opponent wants, threatens or is up to, or why the opponent played a move",
    "progress": "asks about themselves as a player: how they are getting on, their weak points, what to work on, what the tutor remembers of them",
    "feeling": "mainly expresses a feeling: frustration, tiredness, joy, boredom",
    "goal": "says what they want to achieve or learn in general",
    "chat": "small talk or a joke",
    "quiet": "wants the tutor to be quiet or talk less",
    "resign": "wants to give up the game",
}
MOODS = ("calm", "curious", "unsure", "frustrated", "tired", "amused", "pleased")

# What a student's explanation can consist of. The names describe the words, not the mistake: whether an attack was a good
# idea or a line was counted right is for the board to say, in diagnosis.py.
REASONS = {
    "attack": "a concrete thing they were going for: attacking, threatening, chasing or trapping a piece, winning something, a fork",
    "king": "going after the ENEMY king: giving check, a mate, getting pieces near him (being in check themselves is had_to)",
    "had_to": "they were in check or something was attacked, and they did the first thing that answers it",
    "alone": "asked about the attack: nobody else was helping, it was just that one piece, or they did not think about who could help",
    "one_step": "asked about their threat: once the opponent has answered it their piece does nothing there, or they had not thought about that",
    "free": "they took something, or wanted to, because it was free, loose, hanging, offered or just standing there",
    "took_back": "they took back because something of theirs had been taken; one takes back, that is what one does",
    "trade": "they wanted to swap pieces, or thought a swap was fine, even, fair or made things simpler",
    "line": "a sequence of moves they worked out (I take, he takes, then I...), an answer they saw coming and thought was fine, or the point where their looking ahead ended",
    "expected": "a certain answer they expected, hoped for or assumed the opponent would give, or that the opponent would not notice",
    "count": "counting attackers, defenders or points on a square; having enough pieces there; being protected enough",
    "lost_track": "in their head a piece stood somewhere else, was still there or was already gone; they got lost or mixed up in the line",
    "in_between": "surprise that the opponent did not take back, did not have to answer, or could ignore their move",
    "unseen": "a certain piece or move of the opponent they did not see, or that came from nowhere",
    "carried_on": "the opponent's last move: they noticed it and thought it did nothing, or did not ask what it changed, and went on with what they had already decided",
    "guard": "their own piece had a job, was protecting or holding something, and they forgot; or they only looked at where it was going",
    "fear": "something of the opponent they were afraid of and wanted to stop, protect against or run from",
    "near": "they only looked at the pieces close by or in the fight, or at one side of the board, and not at the far end or the rest of it",
    "own_side": "they were only busy with their own ideas and did not look at the other side, or did not think about what the opponent would do",
    "aimless": "they did not know what to do, ran out of ideas, nothing was going on, any move would do",
    "plan": "a general aim without a concrete target: space, activity, development, king safety, opening or closing lines, improving a piece, attacking on one side",
    "first_look": "it was the first thing they saw, it came by itself, they did not compare it with anything or hardly thought",
    "vague": "only that it looked good, fine, okay, normal or natural, without saying what it was for",
    "winning": "they felt they were already winning, or that it was over, and eased off or wanted to finish",
    "upset": "annoyed, upset, giving up, wanting something back, or still thinking about what had happened before",
}

SCHEMA = {
    "type": "object", "additionalProperties": False,
    "required": ["reasons", "problem", "mood", "goal", "about_me", "intent"],
    "properties": {
        "reasons": {"type": "array", "maxItems": 3, "description": "the parts of their explanation, the most important first; empty if they explain nothing",
            "items": {"type": "object", "additionalProperties": False, "required": ["quote", "kind"], "properties": {
                "quote": {"type": "string", "description": "the student's exact words"}, "kind": {"type": "string", "enum": list(REASONS)}}}},
        "problem": {"type": "string", "description": "What they now say is wrong, or what the opponent can do to them, close to their words. Empty if none."},
        "mood": {"type": "string", "enum": list(MOODS)},
        "goal": {"type": "string", "description": "a goal they state for their chess in general, quoted word for word. Empty if none."},
        "about_me": {"type": "string", "description": "something lasting they say about themselves (habits, likes, fears, their life), quoted word for word. Empty if they only talk about this position, this move or this moment."},
        "intent": {"type": "string", "enum": list(INTENTS)},
    },
}

SYSTEM = """You listen for a chess tutor. A student has said something, typed or spoken, often casual, clipped or badly spelled. Fill in the form with what the words show. Quotes are copied exactly from the student. Never quote the situation or the tutor. Do not judge the move, do not solve the position, do not guess beyond the words.

Kinds of reasons:
""" + "\n".join(f"- {k}: {v}" for k, v in REASONS.items()) + """

Intents:
""" + "\n".join(f"- {k}: {v}" for k, v in INTENTS.items()) + """

Examples (student -> reasons; intent):
"i saw his rook and wanted it" -> attack "saw his rook and wanted it"; explains
"there was a pawn hanging on b7 so i grabbed it" -> free "a pawn hanging on b7 so i grabbed it"; explains
"she captured so i captured, normal" -> took_back "she captured so i captured"; explains
"he goes there, i go here, and the knight drops" -> line "he goes there, i go here, and the knight drops"; explains
"wanted to hit her knight and make her deal with it" -> attack "wanted to hit her knight and make her deal with it"; explains
"took the bishop, never asked myself why he left it there" -> free "took the bishop, never asked myself why he left it there"; explains
"thought he has to take back, thats automatic" -> expected "he has to take back"; explains
"i figured he would just castle" -> expected "he would just castle"; explains
"its protected twice so it can't be lost" -> count "its protected twice"; explains
"hm the rook had left by then" -> lost_track "the rook had left by then"; explains
"i was worried about his rook coming in so i covered it" -> fear "worried about his rook coming in"; explains
"oh, my queen was needed at home" -> guard "my queen was needed at home"; explains
"wanted his queen, never noticed the bishop behind it" -> unseen "never noticed the bishop behind it", attack "wanted his queen"; explains
"just wanted to give check and see" -> king "wanted to give check"; explains
"which pieces were helping? well only the queen" -> alone "only the queen"; explains
"went for his king and never checked who else could join" -> king "went for his king", alone "never checked who else could join"; explains
"hm if she moves away then nothing i guess" -> one_step "if she moves away then nothing"; explains
"didnt really picture what he would do" -> own_side "didnt really picture what he would do"; explains
"i was completely in my own world there" -> own_side "completely in my own world"; explains
"had my eyes on the kingside the whole time" -> near "had my eyes on the kingside the whole time"; explains
"her move didnt look important, i kept to my plan" -> carried_on "her move didnt look important, i kept to my plan"; explains
"wanted to get my pieces out" -> plan "wanted to get my pieces out"; explains
"no clue, there was nothing to do" -> aimless "there was nothing to do"; explains
"idk just played it" -> first_look "just played it"; no_idea
"looked like a good move" -> vague "looked like a good move"; explains
"i saw he can take there and that was ok for me" -> line "i saw he can take there and that was ok for me"; explains
"a rook up, what can go wrong" -> winning "a rook up, what can go wrong"; explains
"still cross about that pawn" -> upset "still cross about that pawn"; explains
"no clue what i should be looking for" -> (no reasons); no_idea
"oh no the queen" after a hint -> (no reasons), problem "the queen"; answers
"can i not just check him first" -> (no reasons); why_not
"was that a blunder" -> (no reasons); was_it_ok
"i thought the trade on c6 was ok, was it?" -> (no reasons); was_it_ok
"am i still ahead here" -> (no reasons); standing
"why did he go there with the rook" -> (no reasons); threat
"what is my biggest problem at the moment" -> (no reasons); progress"""


@dataclass
class Heard:
    text: str
    intent: str = "chat"
    reasons: dict[str, str] = field(default_factory=dict)  # kind -> exact words, the most important first
    problem: str = ""
    mood: str = "calm"
    goal: str = ""
    about_me: str = ""
    mentions: list = field(default_factory=list)  # moves found by luft.board.words, not by the model
    hearsay: Hearsay | None = None  # what they say about the board, and whether it is so (luft.board.hearsay)


# "I didn't think about what she would do" expects nothing.
_NO_CLUE = re.compile(r"\b(?:not (?:\w+ )?sure|no idea|no clue|don'?t (?:\w+ )?know|dunno|can'?t say) (?:what|which|how|where)\b", re.I)
_EXPECTED = re.compile(r"\b(?:was|were|am|'m) (?:\w+ )?(?:expecting|waiting for|counting on) (?:you|him|her|them|\w+) to (?:go|play|take|move|push|answer|recapture|respond)\b", re.I)
_NO_THOUGHT = re.compile(r"\b(?:not|n'?t|never|nothing|no)\b.{0,24}\b(?:think|thinking|thought|picture|imagine|consider|look|expect|ask|check)", re.I)


def _words(text: str) -> list[str]:
    return re.findall(r"[a-z0-9]+", text.lower().replace("’", "").replace("'", ""))


def said(quote: str, text: str) -> bool:
    """Is this really a quote? Small slips are fine, invented words are not."""
    q, t = _words(quote), set(_words(text))
    return bool(q) and sum(w in t for w in q) >= 0.75 * len(q)


_HABIT = re.compile(r"\b(?:always|never|usually|normally|often|mostly|every (?:time|day|week|game|evening|morning|night)|whenever|tend to|most of the time|all the time|keep \w+ing|for years|since i)\b", re.I)
_LIFE = re.compile(r"\b(?:i ?a?'?m (?:an? |\d|old|new to|bad at|good at|not good|terrible|afraid|scared|better|a bit|colou?r)|i(?:'ve| have)? (?:work|study|live|like|love|hate|prefer|enjoy|started|learn\w*|played|got|only have|have (?:\w+ )?(?:kids?|children|time|minutes|hours?|job))|"
                   r"my (?:wife|husband|partner|sons?|daughters?|kids?|children|father|mother|dad|mum|mom|brother|sister|grand\w+|friends?|boss|job|work|school|club|coach|rating|favou?rite|openings?))\b", re.I)
_CHESS = re.compile(r"\b(?:[a-h][1-8]|pawns?|knights?|bishops?|rooks?|queens?|king|takes?|took|move[ds]?|this (?:one|position|line|idea|square)|here|now)\b", re.I)


def lasting(quote: str, text: str) -> bool:
    """May this go into the notebook? Only their own words, word for word, and only what will still be true next week."""
    q = _words(quote)
    if len(q) < 4 or not set(q) <= set(_words(text)):
        return False
    return bool(_HABIT.search(quote)) or bool(_LIFE.search(quote)) and not _CHESS.search(quote)


_NOT_SEEN = re.compile(r"^\W*(?:(?:oh|um+|uh|hm+|ehm?|well|honestly|haha|sorry|ugh|actually|okay|ok),?\s+)*(?:no|nope|nah|na|not|news|never|neither)\b|\bnews\b|\bout of the blue\b|\bnowhere\b|\bnot (?:on|in|anywhere in) my (?:map|plans?|list|head)\b|\bgiven? (?:it|that)(?: \w+){0,2} (?:no|any|a) thought\b|\bmiss(?:ed)?\b|\bonly now\b|\bsurpris|\bjust now\b|\b(?:did|had|have|was|do)(?:n'?t| not| never)\b(?:\W+\w+){0,3}?\W+(?:see|seen|spot|spotted|notice|noticed|look|looked|looking|think|thinking|consider|considered|realise|realize|aware|register|registered)\b|(?:\bnever|n'?t|\bnot)\W+(?:\w+\W+)?(?:saw|even|cross(?:ed)?|occur(?:red)?|noticed|register(?:ed)?|come to mind)\b", re.I)
_SEEN = re.compile(r"^\W*(?:(?:oh|um+|uh|hm+|ehm?|well|honestly|haha|sorry|ugh|actually|okay|ok),?\s+)*(?:yes|yeah|yep|yup|sure|i did|i had|i saw|saw it|seen it)\b|\bi (?:saw|did see|had seen|knew|noticed|spotted|did notice)\b|\blet it go\b|\bharmless\b|\bforg[eo]t (?:it|about)\b|\bseen and (?:forgotten|waved)|\bwaved (?:it|that) off\b|\bthought it was (?:ok|fine|nothing|safe)", re.I)


def had_seen(heard: Heard) -> bool | None:
    """The answer to "did you see that reply?". None when they do not say."""
    text = heard.text.replace("’", "'")
    if _NOT_SEEN.search(text) or {"unseen", "own_side", "carried_on", "guard"} & set(heard.reasons):
        return False
    return True if _SEEN.search(text) or {"line", "expected", "count"} & set(heard.reasons) else None


_OWNED_UP = re.compile(r"\b(?:did|had|have|was)(?:n'?t| not| never)\b(?:\W+\w+){0,2}?\W+(?:see|seen|spot\w*|notice\w*|look(?:ed|ing)? at|register\w*|realis\w*|realiz\w*|aware)\b|\bnever (?:even )?(?:saw|looked at|noticed|spotted|registered)\b|\b(?:missed|overlooked|forgot)\b"
                       r"|\bi (?:\w+ )?not (?:\w+ )?(?:see|look(?:ed)? at|notice|spot|check)\b|^\W*only now\b|\bi was (?:(?:only|just|all|so|too|still) )*(?:on (?:the|my|his|her|their|that) \w+|busy\b)|\bonly (?:thinking|looking|watching|staring|focus\w+)\b", re.I)


def owned_up(text: str) -> bool:
    """They say by themselves that they had not seen it, or had not looked. Then nobody has to ask."""
    return bool(_OWNED_UP.search(text.replace("’", "'")))


# "I look at what is attacked before I move" is a habit, and no wish.
_WISH = re.compile(r"\b(?:want|wanna|like to|love to|goal|aim|hop(?:e|ing)|wish|dream|plan(?:ning)? to|reach|get (?:to|past|better|good|over)|improve|become|beat|stop \w+ing|be able to|so (?:that )?i can)\b|\b\d{3,4}\b", re.I)


async def listen(llm: LLM, text: str, context: str) -> Heard:
    """`context` is what the student is reacting to: the tutor's last words and, in a moment, the move in question."""
    form = await llm.json(SYSTEM, f"SITUATION: {context}\n\nTHE STUDENT SAYS: {text}", SCHEMA, temperature=0.0, max_tokens=350)
    if form is None:
        return second_look(by_keywords(text))
    # Everything the diagnosis rests on is a quote, and code checks that the student really said it.
    reasons = {}
    for r in form["reasons"]:
        if said(r["quote"], text):
            if r["kind"] == "expected" and _NO_CLUE.search(r["quote"]):  # "I'm not sure what she will play" expects nothing
                continue
            kind = "own_side" if r["kind"] == "expected" and _NO_THOUGHT.search(r["quote"]) else "expected" if _EXPECTED.search(r["quote"]) else r["kind"]
            reasons.setdefault(kind, r["quote"])
    goal = form["goal"] if len(_words(form["goal"])) >= 2 and set(_words(form["goal"])) <= set(_words(text)) and _WISH.search(text) else ""
    intent = "answers" if form["intent"] == "takeback" and RETAKES.search(text.replace("’", "'")) else form["intent"]
    return second_look(Heard(text, intent, reasons, form["problem"], form["mood"], goal, form["about_me"] if lasting(form["about_me"], text) else ""))


def second_look(h: Heard) -> Heard:
    """Some phrases leave no doubt: "I stopped there", "it was guarding my knight". The model walks past them now and then,
    or gives them another name. Then the phrase decides."""
    for kind, quote in by_keywords(h.text).reasons.items():
        if kind in PLAIN and kind not in h.reasons:
            same = next((k for k, q in h.reasons.items() if k not in PLAIN and (said(q, quote) or said(quote, q))), None)
            h.reasons = {kind if k == same else k: q for k, q in h.reasons.items()} if same else {**h.reasons, kind: quote}
    if m := _SURE.search(h.text):
        clause = next((c.strip(" .,") for c in re.split(r"(?<=[.!?;])\s+", h.text) if m.group(0) in c), m.group(0))
        h.reasons = {"expected": h.reasons.get("expected", clause)} | {k: q for k, q in h.reasons.items() if k != "expected" and not (k in ("carried_on", "line", "first_look", "vague") and (said(q, clause) or said(clause, q)))}
    if "alone" in h.reasons and not _HELP.search(h.reasons["alone"]):  # "that's all I was thinking about" says nothing about who helps
        h.reasons = {("own_side" if k == "alone" else k): q for k, q in h.reasons.items() if k != "alone" or "own_side" not in h.reasons}
    if "alone" not in h.reasons:  # "I wasn't thinking about what else I could bring in" does
        h.reasons = {("alone" if k in ("own_side", "aimless", "vague", "unseen", "first_look") and _NO_HELP.search(q) else k): q for k, q in h.reasons.items()}
    if "line" in h.reasons:  # "I did not look past that" is where the line ended, and no reason of its own
        h.reasons = {k: q for k, q in h.reasons.items() if k in PLAIN or not _NO_FURTHER.search(q)}
    if "took_back" in h.reasons and _GRANTED.search(h.reasons["took_back"]):  # "I assumed the recapture was automatic": the other side's, and something else came first
        h.reasons = {("in_between" if k == "took_back" else k): q for k, q in h.reasons.items()}
    # What they own up to tells more than what they describe: "I had a line, and then I lost track of the board."
    if owned := next((k for k in ("lost_track", "line") if k in h.reasons and (k == "lost_track" or _ENDED.search(h.reasons[k]) or _NO_FURTHER.search(h.text.replace("\u2019", "'")))), None):
        h.reasons = {owned: h.reasons[owned]} | h.reasons
    return h


# -- without a language model ------------------------------------------------------------------------------------------

# "If he takes, I take back with the pawn." That is a recapture, and no wish to undo the move.
_I = r"\b(?:i|we)(?:'(?:d|ll))?(?: (?:would|could|can|will|just|simply|then|also|still|always|easily|have to))*"
_PIECE = r"(king|queen|rook|bishop|knight|pawn)"
_WITH = rf"[^.,;?!]*? with (?:my (?:own )?|the |a |one of my )?{_PIECE}"
_AGAIN = r"(?:take|capture|get|grab|win) (?:(?:him|her|them|(?:the|his|her|their) \w+) )?(?:right |straight )?back\b(?! (?:my|that|this|the|a)\b)(?:" + _WITH + ")?"
RETAKES = re.compile(
    rf"{_I} (?:take|capture|get|grab|win) (?:\w+ ){{0,2}}back(?:{_WITH}| with\b)|{_I} (?:be )?(?:recaptur(?:e|ing)|retake)\b(?:{_WITH})?"
    rf"|\b(?:if|when|once|after|then|but|takes?|captures?)\b[^.?!]*?{_I} {_AGAIN}|\b(?:i|we) (?:can|could|would)(?: (?:just|then|still|always))? {_AGAIN}"
    rf"|\b(?:my|the) {_PIECE} (?:(?:can|could|would|will|just|then) )*(?:takes? (?:it |that |him |her )?back|recaptures?|retakes?)\b"
    rf"|\b(?:then|and|but) {_I} (?:trade|swap|exchange)\b(?! (?:\w+ )?(?:queen|rook|bishop|knight|pawn|piece)s?\b)", re.I)  # "takes with the pawn? But then I trade"

_KEYS = (
    ("was_it_ok", ("good move?", "did i blunder", "did i mess")),
    ("standing", ("who is winning", "who's winning", "who is better", "who's better", "am i winning", "am i losing", "am i better", "am i worse", "am i lost", "how do i stand", "am i ahead")),
    ("progress", ("my weak", "work on", "my progress", "getting better", "improving", "remember about me", "my biggest problem", "what should i learn", "how did i play")),
    ("threat", ("what does he want", "what does she want", "what is he up to", "what's he up to", "what is she up to", "what's she up to", "threatening", "the threat", "why did he", "why did she")),
    ("takeback", ("take it back", "take that back", "takeback", "take back", "undo", "try again")),
    ("play_on", ("play on", "keep playing", "continue", "skip", "move on", "next")),
    ("tell_me", ("tell me", "show me", "best move", "the answer", "solution")),
    ("simpler", ("simpler", "easier", "don't get it", "dont get it", "don't understand", "dont understand")),
    ("hint", ("hint", "help", "clue")),
    ("why_not", ("why not", "why can't", "why cant", "what if", "what about", "can i play", "could i")),
    ("no_idea", ("don't know", "dont know", "no idea", "idk", "dunno", "not sure", "just moved", "just played")),
    ("resign", ("i resign", "give up")),
    ("quiet", ("be quiet", "shut up", "stop talking", "less talking")),
    ("feeling", ("frustrat", "annoy", "stupid", "hate this", "tired", "ugh")),
)


LAUGH = re.compile(r"\b(?:ha(?:ha)+h?|he(?:he)+|lol|lmao|rofl|jk|just (?:kidding|joking)|joking)\b|[\U0001F600-\U0001F606\U0001F609\U0001F61C\U0001F602\U0001F923]|[:;]-?[)DPp](?!\w)", re.I)  # somebody is joking
_THEY = r"(?:he|she|they|you|it|(?!the |my |a |i )\w+)"
_THEIR = r"(?:his|her|their|the)"
_REASONS = {kind: re.compile(pattern, re.I) for kind, pattern in {
    "count": r"\bcount\w*|\b(?:attackers?|defenders?)\b|\btakes? takes?\b",
    "guard": r"\b(?:was|were|been|still|it's|is) (?:\w+ ){0,2}(?:guard|protect|defend|cover|hold)ing\b|\bforgot\b.*\b(?:guard|protect|defend|cover|hold)\w*|\bnot think about my \w+ on\b",
    "lost_track": r"\blost track\b|\bstill\b[^.?!]*\bin my head\b|\b(?:couldn'?t|could not|can'?t) (?:\w+ )?(?:remember|recall|picture|tell) (?:any ?more )?where\b|\bgot (?:lost|mixed up|muddled)\b|\bstill (?:had|saw|thought)\b.*\bin my head\b|\bin my head\b.*\bstill\b|\bthought (?:my|the|his|her|their) \w+ was (?:still )?(?:on|there)\b",
    "upset": r"\bstill (?:\w+ ){0,2}(?:annoyed|angry|mad|upset|fuming|stuck on|thinking about (?:losing|that|the last))\b|\bafter (?:i )?los(?:t|ing)\b|\btilt\w*",
    "winning": r"\b(?:was|am|i'm|were) (?:just |already |totally |way )?(?:winning|ahead|up)\b|\balready won\b|\bgame was (?:over|won)\b",
    "expected": rf"\b(?:thought|figured|assum\w+|expect\w*|sure|hop(?:ed|ing)|waiting for|thinking) (?:that )?(?:{_THEY}(?:'d| would| will| had to| have to| has to| must| play| takes?| go)|them to|\w+ will)\b",
    "took_back": r"\b(?:took|take|taking) (?:it |that )?back\b|\brecaptur\w+",
    "trade": r"\btrad(?:e|ed|ing)\b|\bswap\w*|\bexchang\w+",
    "in_between": rf"\b(?:something|anything) else first\b|\bin between\b|\bdidn'?t have to take\b|\b{_THEY} (?:had|has) to take back\b",
    "alone": r"\b(?:could|can|might) (?:have )?(?:join|help)\w*|\b(?:on (?:its|her|his) own|alone|by itself|who else was coming)\b",
    "carried_on": r"\balready (?:decided|made|had|planned|picked)\b|\bi'd already \w+\b|\b(?:went|go|going) (?:ahead|on) with (?:the|my) plan\b|\bbefore (?:your|his|her|their|that) (?:last )?move\b",
    "free": r"\bfor free\b|\bfree (?:pawn|piece|knight|bishop|rook|queen)\b|\b(?:was|is|looked) free\b|\bhang(?:s|ing)\b|\bjust (?:took|grabbed)\b|\bsaw the \w+ and took\b|\bfor nothing\b|\bunprotected\b|\bundefended\b",
    "line": rf"\band then\b|\bif {_THEY} takes?\b|\bthen (?:he|she|they)\b|\b(?:a few|two|three|some) moves ahead\b|\bstopped (?:looking|there|calculating)\b|\band stopped\b|\bi (?:(?:just|then|sort of|kind of|simply) )*stopped\b(?! (?:him|her|them|his|the|it|that)\b)|\bjust takes it\b",
    "fear": rf"\b(?:afraid|scared|worried|nervous)\b|\b{_THEY} (?:was|is|were) (?:going to|threatening|attacking)\b|\bto (?:stop|block|avoid)\b",
    "had_to": r"\b(?:only (?:move|square)|had to|no (?:other )?choice|forced)\b",
    "unseen": r"\b(?:didn'?t|did not|never) (?:even )?(?:see|saw|notice\w*|register|spot\w*)\b|\bmissed\b|\boverlooked\b|\bblanked\b|\bcross\w* my mind\b",
    "king": rf"\b(?:near|after|at|attack\w*|on) (?:{_THEIR}|your) king\b|\b(?:check)?mate\b|\bgive check\b",
    "attack": r"\b(?:attack|threat|hit|chas|pressur|trap)\w*|\b(?:go(?:ing)? after|get at)\b|\b(?:wanted|want|going) to (?:win|take|get) (?:his|her|their|the|on)\b|\bwhat (?:i|can i|could i)\b.*\bdo to it\b|^(?:\w+ )?was (?:just )?looking at (?:his|her|their) \w+ on\b",
    "near": r"\b(?:near|around|close to|next to|in|right in) the (?:action|fight|middle of it|thick of it)\b|\b(?:only|just|mostly|mainly|kept) (?:\w+ ){0,2}(?:look\w*|star\w+|watch\w*|focus\w*)[^.?!;]{0,30}\b(?:kingside|queenside|centre|center|middle|corner|(?:one|this|that) side|pieces (?:close|near)\w*|nearby)\b|\bnever looked (?:that far|over there|at the (?:other side|far end))\b|\bfar (?:away )?(?:from everything|over there|corner)\b",
    "own_side": rf"\b(?:didn'?t|did not|never|wasn'?t|not sure i) (?:\w+ ){{0,3}}(?:look|think|check|consider|ask|take stock|picture)\w* (?:\w+ ){{0,4}}(?:{_THEIR}|her|them|that|{_THEY} (?:could|can|would|might|do)|back)\b|\b(?:only|just) (?:\w+ ){{0,2}}(?:my own|mine|my|looking at|staring at)\b|\bweren'?t (?:really )?part of it\b",
    "aimless": r"\bdidn'?t (?:really )?know what\b|\bno (?:real )?(?:idea|plan)\b|\bnothing (?:else |better )?to do\b|\bjust (?:make|made) a move\b",
    "first_look": r"\bfirst (?:thing|move|idea|one)\b|\b(?:right|straight) away\b|\bquick\w*|\b(?:didn'?t|wasn'?t) (?:really )?(?:think\w*$|thinking\b|look at anything|compare)|\bwent with it\b|\bjust (?:kind of |sort of )?(?:moved|played|threw)\b|\bautopilot\b|\breflex\b|\bno reason\b",
    "plan": r"\bdevelop\w*|\bspace\b|\bopen (?:up )?(?:the|a)\b|\bcent(?:er|re)\b|\bcastl\w*|\bbetter square\b|\bin mind\b|\bwanted my \w+ on\b|\b(?:had|following) (?:a|the) plan\b|\bpush(?:ed|ing)? (?:it|my|the)\b",
    "vague": r"\blook(?:ed|s)? (?:ok|okay|good|fine|natural|safe|normal)\b|\bseemed\b|\bfelt\b",
}.items()}


# Words that ask for something only in a short sentence or at its start. "My eyes just skipped right over it" asks for nothing, and "I know what I do next" neither.
_LOOSE = {"skip", "next", "continue", "move on", "help", "easier", "take back", "try again"}
_FIRST = r"^\W*(?:(?:ok(?:ay)?|please|well|so|just|maren|can|could|may|we|i|you|let'?s|let us|(?:i )?want to|i'd like to|give me|a|to|me|sorry|no|yes|then)\b\W*)*"


def _wants(low: str, keys: tuple[str, ...]) -> bool:
    return any(_has(low, (k,)) and (k not in _LOOSE or len(low.split()) <= 8 or any(re.search(_FIRST + re.escape(k), clause) for clause in re.split(r"[.!?;,]\s+", low))) for k in keys)


def _has(text: str, keys: tuple[str, ...]) -> bool:
    """Whole words, or their beginning: there is no "ugh" in "though"."""
    return any(re.search(rf"\b{re.escape(k)}", text) for k in keys)


_NO_FURTHER = re.compile(r"(?:\bnot|n'?t|\bnever) (?:\w+ ){0,2}(?:look|think|go|see|follow|calculat|play)\w* (?:it |any )?(?:past|beyond|further|to the end)\b(?! than (?:my|the)\b)", re.I)
# "I figured that's what he would do", "I already had my reply ready": an answer they were sure of, whatever else it sounds like.
_SURE = re.compile(r"\b(?:thought|figured|knew|sure|guess(?:ed)?|assumed)\b[^.?!]{0,16}\b(?:what|how) \w+ (?:would|will|was going to)\b|\b(?:had|have) (?:already )?(?:my|the|an) (?:reply|answer|next move) (?:all )?(?:ready|planned|prepared)\b|\balready (?:had|knew|have|know) (?:my (?:reply|answer|next move)|what (?:to|i(?:'d| would| was (?:going to|gonna)| wanted to)) (?:do|play|answer))\b", re.I)
_HELP = re.compile(r"\b(?:help\w*|join\w*|alone|by (?:it|him|her)self|on (?:its|his|her) own|only|support\w*|back(?:ed)? up|pitch\w* in|others?|others|nobody|no one|no ?thing|rest|with (?:it|her|him)|just (?:the|that|my|one|a)|along)\b", re.I)
_NO_HELP = re.compile(r"\b(?:what|who|which) else\b[^.?!]{0,30}\b(?:bring|brought|join|help|come|came|coming|support|back|use)\w*|\b(?:other|rest of (?:my|the)) pieces\b[^.?!]{0,30}\b(?:help|join|come|bring|support|back)\w*|"
                      r"\b(?:have|had|bring|brought|with) (?:any(?:one|body|thing)|nobody|no one|nothing)(?: else)? (?:to (?:help|support|join)|with (?:it|her|him)|in mind|behind)\b|\b(?:just|only) (?:my |the )?(?:queen|knight|bishop|rook) (?:and (?:nothing|nobody|no one|vibes|hope)|alone|by (?:it|her|him)self)\b|"
                      r"\b(?:without|no) (?:any )?(?:help|helpers|support|back-?up)\b", re.I)
_GRANTED = re.compile(r"\b(?:assum\w+|figured|expected|counted on|took (?:it|that) for granted)\b(?! (?:that )?(?:i|we)\b)", re.I)
_ENDED = re.compile(r"\bstop(?:ped|ping)?\b|\b(?:didn'?t|did not|never|not) (?:\w+ ){0,2}(?:further|past that|beyond|to the end)\b", re.I)
PLAIN = {"count", "guard", "near", "lost_track", "upset", "winning", "took_back", "in_between", "carried_on", "line"}


_WAS_IT = re.compile(r"\bwas\b[^.!?]{0,40}\b(?:ok|okay|fine|good|bad|right|wrong|mistake|blunder)\b[^.!?]{0,12}\?|\bwas (?:that|it|this) (?:ok|okay|fine|good|bad|right|wrong|a mistake|a blunder)\b", re.I)


def by_keywords(text: str) -> Heard:
    """Rougher than the model, but she still understands the usual reasons. The quotes are the student's words, as always."""
    low = re.sub(r"\b(?:any|some|more|most|less|as)(?:thing)? annoying\b", "", text.lower().replace("’", "'"))  # "anything annoying I could play" is about the board
    h = Heard(text, intent="was_it_ok" if _WAS_IT.search(low) else next((name for name, keys in _KEYS if _wants(low, keys) and not (name == "takeback" and RETAKES.search(low))), "explains"))
    if h.intent == "no_idea" and re.search(r"\b(?:one|piece|king|queen|rook|bishop|knight|pawn) (?:that )?i(?:'ve)? just (?:moved|played)\b", low):
        h.intent = "answers"  # "the one I just moved" names a piece, "I just moved" does not
    for clause in re.split(r"(?<=[.!?;])\s+|,\s+(?=(?:so|but|and i|i )\b)", text.replace("’", "'")):
        for kind, pattern in _REASONS.items():
            if len(h.reasons) < 3 and kind not in h.reasons and pattern.search(clause):
                h.reasons[kind] = clause.strip(" .,")
                break  # one reason for each clause, the most telling one
    if _has(low, ("ugh", "stupid", "hate", "frustrat", "annoy")):
        h.mood = "frustrated"
    return h
