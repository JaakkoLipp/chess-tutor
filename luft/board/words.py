"""Moves to words, and words to moves.

Everything the tutor says about a move is phrased by `say`, `piece_at` and `trade`, so a move always sounds the same and
a voice can read it. Everything the student says about one is understood by `read_moves`, however it was typed or heard.
"""

from __future__ import annotations

import re
from collections import Counter
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, replace

import chess

from luft.board.model import MATE_GAIN, Line, Names

# ---------------------------------------------------------------- small words

_ONES = ["no", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten", "eleven", "twelve", "thirteen",
         "fourteen", "fifteen", "sixteen", "seventeen", "eighteen", "nineteen"]
_TENS = ["", "", "twenty", "thirty", "forty", "fifty", "sixty", "seventy", "eighty", "ninety"]


def number(n: int) -> str:
    """4 -> 'four', 0 -> 'no' (as in "no pawns"). Digits from a hundred up."""
    if n < 0 or n > 99:
        return str(n)
    if n < 20:
        return _ONES[n]
    return _TENS[n // 10] + (f"-{_ONES[n % 10]}" if n % 10 else "")


def join(items: Iterable[str], word: str = "and") -> str:
    """'a, b and c'."""
    items = list(items)
    if len(items) < 2:
        return "".join(items)
    return f"{', '.join(items[:-1])} {word} {items[-1]}"


# ---------------------------------------------------------------- pieces and moves in words


def piece_at(board: chess.Board, square: chess.Square, names: Names | None = None) -> str:
    """'your knight on g5', 'Rosa's queen on d8', or 'the white knight on g5' when nobody has a name."""
    piece = board.piece_at(square)
    if piece is None:
        raise ValueError(f"there is no piece on {chess.square_name(square)}")
    owner = names.owner(piece.color) if names else f"the {chess.COLOR_NAMES[piece.color]}"
    return f"{owner} {chess.piece_name(piece.piece_type)} on {chess.square_name(square)}"


def _on_move(board: chess.Board, colour: chess.Color) -> chess.Board:
    """The same position with `colour` to move."""
    if board.turn == colour:
        return board
    board = board.copy(stack=False)
    board.turn, board.ep_square = colour, None
    return board


def say(board: chess.Board, move: chess.Move, names: Names | None = None) -> str:
    """A move the way people say it: 'knight takes c7, check', 'castles kingside', 'pawn to e8, becoming a queen, mate'.

    With names: "Rosa's knight takes c7". When two like pieces could go there: 'the knight on b1 to d2'.
    """
    piece = board.piece_at(move.from_square)
    if piece is None:
        raise ValueError(f"there is no piece on {chess.square_name(move.from_square)}")
    board = _on_move(board, piece.color)
    after = board.copy(stack=False)
    after.push(move)
    end = ", mate" if after.is_checkmate() else ", check" if after.is_check() else ""
    if board.is_castling(move):
        side = "kingside" if board.is_kingside_castling(move) else "queenside"
        who = "" if names is None else "you " if piece.color == names.you else f"{names.foe} "
        return f"{who}{'castle' if who == 'you ' else 'castles'} {side}{end}"
    name, target = chess.piece_name(piece.piece_type), chess.square_name(move.to_square)
    twins = {m.from_square for m in board.generate_legal_moves(board.pieces_mask(piece.piece_type, piece.color), chess.BB_SQUARES[move.to_square])}
    owner = f"{names.owner(piece.color)} " if names else ""
    if len(twins | {move.from_square}) > 1:
        name, owner = f"{name} on {chess.square_name(move.from_square)}", owner or "the "
    how = "takes" if board.is_capture(move) else "to"
    passing = " en passant" if board.is_en_passant(move) else ""
    crown = f", becoming a {chess.piece_name(move.promotion)}" if move.promotion else ""
    return f"{owner}{name} {how} {target}{passing}{crown}{end}"


# ---------------------------------------------------------------- material in words

_WORTH = {1: "a pawn", 2: "two pawns", 3: "a piece", 4: "a piece and a pawn", 5: "a whole rook", 6: "two pieces",
          7: "a rook and two pawns", 8: "a rook and a piece", 9: "a whole queen"}
_RANKING = (chess.QUEEN, chess.ROOK, chess.BISHOP, chess.KNIGHT, chess.PAWN)


def material(n: int) -> str:
    """What `n` pawns' worth amounts to. Only the size is known here; use `trade` to say what was really taken."""
    n = abs(n)
    if n >= MATE_GAIN:
        return "the game"
    return _WORTH.get(n) or ("nothing" if n == 0 else "more than a queen")


def _haul(pieces: Counter) -> list[str]:
    out = []
    for kind in _RANKING:
        n, name = pieces[kind], chess.piece_name(kind)
        if n:
            out.append(f"a {name}" if n == 1 else f"{number(n)} {name}s")
    return out


def trade(board: chess.Board, line: Line | Sequence[chess.Move]) -> str:
    """What the side to move takes in this line, and what it gives up for it: 'a knight for a pawn', 'a whole rook'.

    Like pieces cancel out, so a queen trade that wins a pawn is 'a pawn'. Mate is 'the game'. The line has to end where
    the captures end, otherwise the balance is not the real one.
    """
    end = board.copy(stack=False)
    for move in getattr(line, "moves", line):
        end.push(move)
    if end.is_checkmate():
        return "the game"

    def lost(colour: chess.Color) -> Counter:
        return Counter({k: len(board.pieces(k, colour)) - len(end.pieces(k, colour)) for k in _RANKING})

    # A pawn that became a queen shows up as minus one queen lost: that is a gain for its owner, and the pawn is no loss.
    gets, gives = lost(not board.turn), lost(board.turn)
    fresh = {side: Counter({k: -n for k, n in balance.items() if n < 0}) for side, balance in (("me", gives), ("them", gets))}
    for balance, new in ((gives, fresh["me"]), (gets, fresh["them"])):
        balance[chess.PAWN] -= sum(new.values())
    gets, gives = +gets, +gives
    same = gets & gives
    traded = bool(same)
    gets, gives = gets - same, gives - same

    got, gave = _haul(gets), _haul(gives)
    got += [f"a new {chess.piece_name(k)}" for k in fresh["me"].elements()]
    gave += [f"a new {chess.piece_name(k)}" for k in fresh["them"].elements()]
    if not got and not gave:
        return "an even trade" if traded else "nothing"
    if not gave and got in (["a rook"], ["a queen"]):
        return got[0].replace("a ", "a whole ")
    return (join(got) or "nothing") + (f" for {join(gave)}" if gave else "")


# ---------------------------------------------------------------- repairing what typing and speech recognition did to it


@dataclass(frozen=True)
class Word:
    """One word, number or sign: repaired, in lower case, with its place in the original text."""

    text: str
    start: int
    end: int
    raw: str = ""


def _set(words: str) -> frozenset[str]:
    return frozenset(words.split())


_SAN = re.compile(r"(?P<piece>[kqrbn])?(?P<file>[a-h])?(?P<rank>[1-8])?(?P<x>[x:-])?(?P<to>[a-h][1-8])(?:=?(?P<crown>[qrbn]))?(?P<end>[+#])?$")
_WORDS = re.compile(r"""(?<![\w-])(?:[o0]-[o0](?:-[o0])?|[kqrbn]?[a-h]?[1-8]?[x:-]?[a-h][1-8](?:=?[qrbn])?)[+\#]?(?![\w-])
                        |[^\W\d_]+(?:['’][a-z]+)?|\d+|\S""", re.I | re.X)

# How the letter and the digit of a square get written down when they are heard. "a" and "be" are ordinary words too, so
# only plain letters with plain digits are taken at face value; everything else needs chess around it.
_LETTERS = {w: k for k, v in {"a": "a ay eh", "b": "b be bee", "c": "c see sea cee", "d": "d dee", "e": "e ee",
                              "f": "f ef eff", "g": "g gee jee", "h": "h aitch haitch age"}.items() for w in v.split()}
_DIGITS = {w: k for k, v in {"1": "1 one won", "2": "2 two to too", "3": "3 three tree free", "4": "4 four for fore",
                             "5": "5 five fife", "6": "6 six sicks", "7": "7 seven", "8": "8 eight ate"}.items() for w in v.split()}
_SURE_LETTERS, _SURE_DIGITS = _set("b c d e f g h"), _set("1 2 3 4 5 6 7 8 one two three four five six seven eight")

_PIECES = {"pawn": chess.PAWN, "knight": chess.KNIGHT, "horse": chess.KNIGHT, "horsey": chess.KNIGHT, "bishop": chess.BISHOP,
           "rook": chess.ROOK, "tower": chess.ROOK, "queen": chess.QUEEN, "king": chess.KING}
_PIECES |= {f"{w}s": k for w, k in _PIECES.items()}
_TAKES = _set("""take takes took taking taken x capture captures captured capturing grab grabs grabbed grabbing snatch snatches eat eats eating
    kill kills killed recapture recaptures recaptured recapturing retake retakes retook""")
_GOES = _set("""go goes going went move moves moved moving play plays played playing put puts putting push pushes pushed pushing bring brings brought
    bringing develop develops developed developing jump jumps jumped jumping hop hops slide slides swing swings drop drops dropped land lands step
    steps stepped retreat retreats retreated retreating advance advances advanced come comes came run runs place places shift shifts return returns
    get gets sacrifice sacrifices sac sacs""")
_CHECKS = _set("check checks checking checked")
_MATES = _set("mate mates mating checkmate checkmates")
_OWN = _set("my mine our")
_THEIR = _set("his her their opponent's opponents")

# A piece name that was mistyped. Slips that are words of their own are left alone.
_REAL = _set("pan paw paws pawns kin kings cast hen hens bishops rooks queens knights checks castles take tales queue queued check rookie roo roos")


def _slips(word: str) -> set[str]:
    """A letter dropped, doubled, or swapped with its neighbour."""
    out = {word[:i] + word[i + 1:] for i in range(1, len(word))} | {word[: i + 1] + word[i:] for i in range(len(word))}
    return out | {word[:i] + word[i + 1] + word[i] + word[i + 2:] for i in range(len(word) - 1)}


_TYPOS = {t: w for w in ("bishop", "rook", "queen", "pawn", "castle", "castles", "castling", "check", "takes", "bishops", "rooks", "queens", "pawns", "knights", "knight")
          for t in _slips(w) if len(t) > 2 and t not in _REAL}
_TYPOS |= {"nite": "knight", "knigt": "knight", "knoght": "knight", "nigth": "knight", "bishup": "bishop", "bischop": "bishop", "biship": "bishop",
           "bishob": "bishop", "quin": "queen", "qween": "queen", "kween": "queen", "kign": "king", "knig": "king", "cheque": "check", "czech": "check",
           "chekmate": "checkmate", "casteling": "castling"}
for _w in ("night", "nights"):
    _TYPOS.pop(_w, None)

# Heard instead of a piece, but real words: the neighbours decide.
_HEARD = {"night": "knight", "nights": "knights", "rock": "rook", "rocks": "rooks", "brook": "rook", "prawn": "pawn", "prawns": "pawns",
          "porn": "pawn", "pond": "pawn", "pone": "pawn", "bishops": "bishop's"}
_BEFORE_NIGHT = _set("at last all every good per one late tonight friday saturday sunday monday tuesday wednesday thursday whole long")
_AFTER_NIGHT = _set("before after shift shifts out owl time mode off solid bottom")
_ACTIONS = _TAKES | _set("""with trade trades swap exchange lose loses lost move moved attack attacks attacked defend defends protect protects pin pins
    pinned fork forks hit hits win wins won threaten threatens save sacrifice sacrificed hang hangs hung develop develops put bring play guard guards""")
_STATES = _set("attacked pinned hanging defended protected loose trapped take takes go move jump undefended stuck lost gone free")
_PLACES = _set("to on from onto into at")
_GOES_ON = _TAKES | _CHECKS | _MATES | _PLACES | _set("""and or but then with because so is was if would could can instead maybe right i he she they it which
    that now first again there followed when looks looked seemed seems threatening attacking attacks hits hitting forks forking pins as wins winning since""")
_LEADS_IN = _GOES | _set("um uh erm hmm so well maybe perhaps then and or tried try just i i'd i'll we ok okay yes no about not like do did why what")


def _square_at(words: list[Word], i: int) -> tuple[int, str, bool] | None:
    """(how many words, square, taken at face value?) when a square starts at word i."""
    if i >= len(words):
        return None
    first = words[i].text
    if re.fullmatch("[a-h][1-8]", first):
        return 1, first, True
    j = i + 2 if i + 1 < len(words) and words[i + 1].text == "-" else i + 1
    if first not in _LETTERS or j >= len(words) or words[j].text not in _DIGITS:
        return None
    return j - i + 1, _LETTERS[first] + _DIGITS[words[j].text], first in _SURE_LETTERS and words[j].text in _SURE_DIGITS


def _is_piece(words: list[Word], i: int, chess_talk: bool) -> bool:
    """Is this 'night' a knight, this 'rock' a rook?"""
    def at(j: int) -> str:
        return words[j].text if 0 <= j < len(words) else ""

    after = at(i + 1)
    if after in _TAKES | _CHECKS or _square_at(words, i + 1) or (after in _PLACES and _square_at(words, i + 2)):
        return True
    if at(i - 1) in _BEFORE_NIGHT or after in _AFTER_NIGHT or (after == "and" and at(i + 2) in ("day", "roll")):
        return False
    if words[i].text not in ("night", "nights"):
        return chess_talk
    j = i - 1
    while at(j) in _OWN | _THEIR | _set("the a other your that this white's black's"):
        j -= 1
    state = after in _set("is was are were can could would will gets got") and any(at(k) in _STATES for k in range(i + 2, i + 5))
    return state or (chess_talk and j < i - 1 and at(j) in _ACTIONS)


def _words(text: str) -> list[Word]:
    words = [Word(m.group().lower().replace("’", "'"), m.start(), m.end(), m.group()) for m in _WORDS.finditer(text)]
    chess_talk = any(w.text in _PIECES or w.text in _TAKES or w.text in _CHECKS or re.fullmatch("[a-h][1-8]", w.text) for w in words)

    pieces: list[Word] = []
    i = 0
    while i < len(words):
        w, after = words[i], words[i + 1].text if i + 1 < len(words) else ""
        gap = 2 if after == "-" else 1  # "king-side"
        beyond = words[i + gap].text if i + gap < len(words) else ""
        new, used = w.text, 1
        if w.text in _TYPOS:
            new = _TYPOS[w.text]
        elif w.text in ("king", "queen", "kings", "queens") and beyond in ("side", "sides"):
            new, used = w.text.rstrip("s") + "side", gap + 1
        elif w.text == "check" and beyond == "mate":
            new, used = "checkmate", gap + 1
        elif w.text in ("en", "on", "in", "un", "an", "and") and beyond in ("passant", "pasant", "passent", "peasant", "croissant"):
            new, used = "en passant", gap + 1
        elif w.text in _HEARD and w.text != "bishops" and _is_piece(words, i, chess_talk):
            new = _HEARD[w.text]
        elif w.text in ("tax", "tex", "text", "tags", "ticks") and pieces and pieces[-1].text in _PIECES and _square_at(words, i + 1):
            new = "takes"
        pieces.append(Word(new, w.start, words[i + used - 1].end, text[w.start:words[i + used - 1].end]))
        i += used

    out: list[Word] = []
    i = 0
    while i < len(pieces):
        found = _square_at(pieces, i)
        if found and found[0] > 1 and (found[2] or _wants_square(pieces, i, found[0])):
            last = pieces[i + found[0] - 1]
            out.append(Word(found[1], pieces[i].start, last.end, text[pieces[i].start:last.end]))
            i += found[0]
        else:
            out.append(pieces[i])
            i += 1
    return out


def _wants_square(words: list[Word], i: int, used: int) -> bool:
    """'bishop see for' is c4, 'I want to see four moves' is not."""
    def at(j: int) -> str:
        return words[j].text if 0 <= j < len(words) else ""

    def chess_word(w: str) -> bool:
        return w in _PIECES or w in _TAKES or w in _GOES or w == "back" or bool(re.fullmatch("[a-h][1-8]?", w))

    before = at(i - 1)
    led = chess_word(before) or (before in _PLACES and chess_word(at(i - 2))) or all(w.text in _LEADS_IN for w in words[:i])
    after = at(i + used)
    return led and (not after or not after[0].isalnum() or after in _GOES_ON)


def normalise(text: str) -> str:
    """Repair chess words without touching ordinary English: 'night takes e five' -> 'knight takes e5', 'at night I play' stays."""
    out, last = [], 0
    for w in _words(text):
        out.append(text[last:w.start])
        same = w.text == w.raw.lower().replace("’", "'")
        out.append(w.raw if same else w.text.capitalize() if w.raw[0].isupper() and not re.fullmatch("[a-h][1-8]", w.text) else w.text)
        last = w.end
    return "".join(out) + text[last:]
