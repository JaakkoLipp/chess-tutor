"""The way people talk. Maren's sentences are written out in full in this program, so that every check can read them and two of
them are easy to compare. On their way out to the student they get their short forms: "that is it" becomes "that's it".
"""

from __future__ import annotations

import re

_DONE = ("been|got|had|seen|heard|taken|given|done|made|told|lost|won|put|left|found|thought|said|known|come|gone|kept|felt|met|played|moved|looked|asked|counted|started|learned|swapped|traded|"
         "walked|noticed|missed|stopped|answered|pushed|castled|cleared|tried|worked|talked|changed|shown|written|earned|settled|brought|just|already|never|always")
_ON = r"(?=\s+[\w\"“])"  # something has to follow it: "that's it", but "yes, it is"

# "I like it. It is yours" and "one like it is in my notebook": after these words the short form would be wrong, or hard to hear.
_STANDS_ALONE = re.compile(r"\b(?:as|than|where|how|what|who|which|when|way|here|there|of|in|from|like|with|on|at|for|to|by|about|behind|under|over|out|up|down|after|before|how \w+|(?:that|who|which|what) (?:\w+ )?(?:did|does|do|done|took|takes|had|has|made|hits?|protects|protected|guards|guarded|covers|covered|attacks|attacked|saw|sees))\s+$", re.I)
_ASKED = re.compile(r"\b(?:could|would|should|might|must|may|can|will)\s+$", re.I)  # "what could you have done"

_SHORT: tuple[tuple[re.Pattern, str, re.Pattern | None], ...] = tuple((re.compile(p, re.I), r, but) for p, r, but in (
    (r"\bcannot\b", "can't", None),
    (r"\bwill not\b", "won't", None),
    (r"\b(it|that|he|she|there) is not\b(?=\s+\w)", r"\1's not", _STANDS_ALONE),
    (r"\b(you|we|they) are not\b(?=\s+\w)", r"\1're not", _STANDS_ALONE),
    (r"\b(do|does|did|is|are|was|were|has|have|had|would|could|should) not\b", r"\1n't", None),
    (rf"\b(it|that|there|here|he|she) is{_ON}", r"\1's", _STANDS_ALONE),
    (r"\b(what|who|where) is(?=\s+(?!(?:it|he|she|they|we|you|that|this)\b)\w)", r"\1's", None),  # "what is it that gets worse?"
    (rf"\b(you|we|they) are{_ON}", r"\1're", _STANDS_ALONE),
    (rf"\b(I) am(?: (not))?{_ON}", r"\1'm \2", _STANDS_ALONE),
    (rf"\b(I|you|we|they) have(?=\s+(?:{_DONE})\b)", r"\1've", _ASKED),
    (rf"\b(I|you|we|they|he|she) will{_ON}", r"\1'll", None),
    (rf"\b(I|you|we|they|he|she) would{_ON}", r"\1'd", None),
    (r"(?:(?<=^)|(?<=[.!?:;,] )|(?<=\bso )|(?<=\bthen )|(?<=\bnow )|(?<=\band )|(?<=\bbut ))(let) us\b", r"\1's", None),
))
_QUOTED = re.compile(r"(\"[^\"]*\"|“[^”]*”)")  # somebody's own words stay as they were


def spoken(text: str) -> str:
    """The sentence the way it is said aloud."""
    return "".join(part if i % 2 else _shorten(part) for i, part in enumerate(_QUOTED.split(text)))


def _shorten(text: str) -> str:
    for pattern, short, but in _SHORT:
        def put(m: re.Match, short=short, but=but) -> str:
            return m.group(0) if but and but.search(m.string[: m.start()]) else m.expand(short).rstrip()

        text = pattern.sub(put, text)
    return text


# The Juggler is "they", and so is the other side in a position without names. The sentences are written for "he".
_ARE = {"is": "are", "was": "were", "has": "have", "does": "do", "goes": "go", "tries": "try"}
_BETWEEN = r"(?: (?:just|only|really|now|already|simply|still|even|then|first|also|never|always|soon))*"
_THEY = re.compile(rf"\b(they{_BETWEEN}) (?!(?:always|sometimes|perhaps|as|its|this|thus|us|less|both|does they)\b)([a-z]+s)\b", re.I)
_DO_THEY = re.compile(r"\b(is|was|has|does)( not|n't)?(?= they\b)", re.I)


def agree(text: str) -> str:
    """"They wants your king" -> "They want your king", "how does they answer" -> "how do they answer"."""
    def plural(word: str) -> str:
        low = word.lower()
        new = _ARE.get(low) or (low[:-2] if low.endswith(("sses", "shes", "ches", "xes")) else low if low.endswith("ss") else low[:-1])
        return new[:1].upper() + new[1:] if word[:1].isupper() else new

    text = _DO_THEY.sub(lambda m: plural(m[1]) + (m[2] or ""), text)
    return _THEY.sub(lambda m: f"{m[1]} {plural(m[2])}", text)
