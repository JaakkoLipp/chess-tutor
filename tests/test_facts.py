"""Every sentence about a mistake is checked twice: its proof is replayed on the board, and its words are read back.

Nothing in here uses the code that wrote the sentences. Only python-chess decides.
"""

import re

import chess
import pytest
import replay

from luft.board.facts import line_facts, mistake_facts, position_facts, safe_because
from luft.board.model import VALUE, Fact, Line, Names

NAMES = {chess.WHITE: Names(chess.WHITE, "Rosa", "she", "her", "her"), chess.BLACK: Names(chess.BLACK)}
PIECE = "pawn|knight|bishop|rook|queen|king"
COLOURS = {"white": chess.WHITE, "black": chess.BLACK}


@pytest.fixture(scope="module")
def ladders():
    out = []
    for i, v in enumerate(replay.verdicts()):
        you = v.board.turn
        names = NAMES[you] if i % 3 else Names.colours(you)
        out.append((v, names, mistake_facts(v, names, 700 * (i % 200))))
    return out


# ---------------------------------------------------------------- a second opinion on every claim


def played(board: chess.Board, moves: list[str]) -> chess.Board:
    board = board.copy(stack=False)
    for uci in moves:
        move = chess.Move.from_uci(uci)
        assert move in board.legal_moves, f"{uci} is not legal in {board.fen()}"
        board.push(move)
    return board


def counts(board: chess.Board, colour: chess.Color) -> dict[str, int]:
    return {chess.piece_name(k): len(board.pieces(k, colour)) for k in range(1, 6)}


def balance(board: chess.Board, colour: chess.Color) -> int:
    worth = {"pawn": 1, "knight": 3, "bishop": 3, "rook": 5, "queen": 9}
    return sum(worth[k] * n for k, n in counts(board, colour).items()) - sum(worth[k] * n for k, n in counts(board, not colour).items())


def without(board: chess.Board, square: int) -> chess.Board:
    board = board.copy(stack=False)
    board.remove_piece_at(square)
    return board


def with_turn(board: chess.Board, colour: chess.Color) -> chess.Board:
    board = board.copy(stack=False)
    board.turn, board.ep_square = colour, None
    return board


def free_captures(board: chess.Board) -> list[chess.Move]:
    """Captures that need no counting: nobody can take back, or something small takes something bigger."""
    out = []
    for m in board.legal_moves:
        if board.is_capture(m) and board.piece_at(m.to_square):
            after = played(board, [m.uci()])
            small = VALUE[board.piece_type_at(m.from_square)] < VALUE[board.piece_type_at(m.to_square)]
            if small or not any(r.to_square == m.to_square for r in after.legal_moves):
                out.append(m)
    return out


def holds(fact: Fact, claim: list) -> bool:
    board = chess.Board(fact.fen)
    if claim[0] == "after":
        board, claim = played(board, claim[1]), claim[2:]
    elif claim[0] == "before":
        board, claim = chess.Board(fact.data["before"]), claim[1:]
    name, args = claim[0], claim[1:]
    sq = [chess.parse_square(a) if isinstance(a, str) and re.fullmatch("[a-h][1-8]", a) else a for a in args]
    match name:
        case "piece":
            return board.piece_at(sq[0]) == chess.Piece.from_symbol(args[1])
        case "legal":
            return chess.Move.from_uci(args[0]) in board.legal_moves
        case "check":
            return board.is_check()
        case "mate":
            return board.is_checkmate()
        case "stalemate":
            return board.is_stalemate()
        case "dead_draw":
            return board.is_insufficient_material()
        case "attacks":
            return sq[1] in board.attacks(sq[0]) and board.color_at(sq[0]) == (not board.color_at(sq[1]))
        case "not_attacks":
            return sq[1] not in board.attacks(sq[0])
        case "guards":
            return sq[1] in board.attacks(sq[0]) and board.color_at(sq[0]) == board.color_at(sq[1])
        case "covers":
            return sq[1] in board.attacks(sq[0]) and board.piece_at(sq[1]) is None
        case "no_guard":
            return not board.attackers(board.color_at(sq[0]), sq[0])
        case "not_attacked":
            return not board.attackers(not board.color_at(sq[0]), sq[0])
        case "cheaper":
            m = chess.Move.from_uci(args[0])
            return VALUE[board.piece_type_at(m.from_square)] < VALUE[board.piece_type_at(m.to_square)]
        case "outnumbered":
            side = board.color_at(sq[0])
            return len(board.attackers(not side, sq[0])) > len(board.attackers(side, sq[0]))
        case "no_retake":
            return not any(m.to_square == sq[0] for m in board.legal_moves)
        case "pinned":
            side = board.color_at(sq[0])
            king, open_ = board.king(side), without(board, sq[0])
            fresh = open_.attackers(not side, king) - board.attackers(not side, king)
            return bool(fresh) if sq[1] is None else sq[1] in fresh
        case "behind":
            by, front, back = sq
            return front in board.attacks(by) and back not in board.attacks(by) and back in without(board, front).attacks(by)
        case "aligned":
            return bool(chess.ray(*sq))
        case "between":
            return sq[1] in chess.SquareSet.between(sq[0], sq[2])
        case "shut_in":
            side = COLOURS[args[0]]
            king = board.king(side)
            step = 8 if side == chess.WHITE else -8
            files = [f for f in (-1, 0, 1) if 0 <= chess.square_file(king) + f < 8]
            return chess.square_rank(king) == (0 if side == chess.WHITE else 7) and all(board.color_at(king + step + f) == side for f in files)
        case "king_steps":
            side = COLOURS[args[0]]
            turned = with_turn(board, side)
            return args[1] == sum(m.from_square == board.king(side) and not turned.is_castling(m) for m in turned.legal_moves)
        case "king_can":
            side = not board.turn
            turned = with_turn(board, side)
            return chess.Move(board.king(side), sq[0]) in turned.legal_moves
        case "takers":
            return args[1] == len({m.from_square for m in board.legal_moves if m.to_square == sq[0]})
        case "trapped":
            return all(board.is_attacked_by(not board.turn, m.to_square) for m in board.legal_moves if m.from_square == sq[0])
        case "count":
            old, you = chess.Board(args[0]), chess.Board(args[0]).turn
            return args[1:] == material_change(old, board, you if fact.data.get("you") is None else COLOURS[fact.data["you"]])
        case "area":
            return args[1] == ("queenside" if args[0][0] in "abc" else "centre" if args[0][0] in "de" else "kingside")
        case "worse":
            return args[0] - args[1] >= 5
        case "even":
            old = chess.Board(args[0])
            return abs(balance(board, chess.WHITE) - balance(old, chess.WHITE)) <= 1
        case "played":
            return played(chess.Board(args[0]), [args[1]]).fen() == board.fen()
        case "standing":
            old = chess.Board(args[0])
            old.push(chess.Move.null())
            return chess.Move.from_uci(args[1]) in old.legal_moves
        case "line_mates":
            return played(chess.Board(fact.data["before"]), args[0]).is_checkmate()
        case "line_wins":
            old = chess.Board(fact.data["before"])
            return balance(played(old, args[0]), old.turn) > balance(old, old.turn)
        case "nothing_free":
            return not free_captures(board)
        case "nothing_free_for":
            return not free_captures(with_turn(board, COLOURS[args[0]]))
        case "no_checks":
            turned = with_turn(board, COLOURS[args[0]])
            return not any(turned.gives_check(m) for m in turned.legal_moves)
        case "can_check":
            turned = with_turn(board, board.color_at(sq[0]))
            return any(turned.gives_check(m) for m in turned.legal_moves if m.from_square == sq[0])
        case "extra":
            mine, theirs = counts(board, COLOURS[args[0]]), counts(board, not COLOURS[args[0]])
            return args[1:] == [{k: a[k] - b[k] for k in a if a[k] > b[k]} for a, b in ((mine, theirs), (theirs, mine))]
    raise AssertionError(f"no second opinion on {name}")


def material_change(old: chess.Board, new: chess.Board, you: chess.Color) -> list[dict[str, int]]:
    """What you have lost and what the other side has lost, without what both have lost and without promoted pawns."""
    out = []
    for side in (you, not you):
        was, now = counts(old, side), counts(new, side)
        gone = {k: was[k] - now[k] for k in was}
        gone["pawn"] += sum(v for v in gone.values() if v < 0)
        out.append({k: v for k, v in gone.items() if v > 0})
    both = {k: min(out[0].get(k, 0), out[1].get(k, 0)) for k in out[0]}
    return [{k: v - both.get(k, 0) for k, v in part.items() if v > both.get(k, 0)} for part in out]


def read_back(fact: Fact, names: Names) -> list[str]:
    """Every "your knight on g5" in the text has to stand on the board it is about."""
    boards = [chess.Board(fact.fen)] + [chess.Board(fact.data[k]) for k in ("before", "from") if k in fact.data]
    wrong = []
    foe = re.escape(names.owner(not names.you))
    for owner, piece, square in re.findall(rf"\b(your|{foe}) ({PIECE}) on ([a-h][1-8])", fact.text, re.I):
        colour = names.you if owner.lower() == "your" else not names.you
        want = chess.Piece(chess.PIECE_NAMES.index(piece), colour)
        if not any(b.piece_at(chess.parse_square(square)) == want for b in boards):
            wrong.append(f"{owner} {piece} on {square}")
    return wrong


def well_formed(text: str) -> bool:
    return text == text.strip() and text[0].isupper() and text[-1] in ".?" and not re.search(r"[{}|!]|  |'s's|\bnone\b", text)


# ---------------------------------------------------------------- the tests


def test_every_fact_is_proven(ladders):
    checked = 0
    for v, names, facts in ladders:
        for f in facts:
            assert f.data.get("proof") or f.id == "time", f.text  # the clock is the only thing the board cannot prove
            for claim in f.data.get("proof", []):
                assert holds(f, claim), (v.board.fen(), v.move.uci(), f.id, f.text, claim)
                checked += 1
            assert not read_back(f, names), (v.board.fen(), v.move.uci(), f.text)
    assert checked > 2000


def test_the_ladder_has_every_step_and_ends_with_the_answer(ladders):
    for v, _, facts in ladders:
        assert {f.reveals for f in facts} == {0, 1, 2, 3, 4}, v.board.fen()
        assert [f.reveals for f in facts if f.id != "standing"] == sorted(f.reveals for f in facts if f.id != "standing")
        assert len({f.id for f in facts}) == len(facts)
        assert next(f for f in facts if f.reveals == 4).kind == "answer"


def test_moves_can_be_played_out(ladders):
    for v, _, facts in ladders:
        board = v.board.copy(stack=False)
        if v.kind == "allowed":
            board.push(v.move)
        for f in facts:
            if f.kind in ("answer", "line"):
                assert f.data["before"] == board.fen()
                board = played(board, [f.data["move"]])
                assert f.fen == board.fen()
            if f.kind == "count":
                assert f.data["count"] is True and "move" not in f.data and f.fen == board.fen()


def test_hints_do_not_give_the_move_away(ladders):
    for v, names, facts in ladders:
        start = v.board.copy(stack=False)
        if v.kind == "allowed":
            start.push(v.move)
        answer = (v.reply if v.kind == "allowed" else v.best[0]).moves[0]
        piece = chess.piece_name(start.piece_type_at(answer.from_square))
        doer = names.owner(start.turn)
        said = ""
        for f in facts:
            if not 1 <= f.reveals <= 3:
                continue
            for text in (f.text, *f.data["ask"]):
                context = (v.board.fen(), v.move.uci(), f.reveals, text)
                if f.reveals == 1:
                    assert not re.search(r"\b[a-h][1-8]\b", text), context
                    assert not re.search(r"\b(pawn|knight|bishop|rook)s?\b", text), context
                    assert "queen" not in text or v.idea.id == "promotion", context
            said += f" {f.text}" + "".join(f" {q}" for q in f.data["ask"])
        names_piece = re.search(rf"{re.escape(doer)} {piece}\b", said, re.I)
        assert not (names_piece and chess.square_name(answer.to_square) in said), (v.board.fen(), v.move.uci(), said)
        better = v.best[0].moves[0]
        mine = chess.piece_name(v.board.piece_type_at(better.from_square))
        target = chess.square_name(better.to_square)
        assert not re.search(rf"\b{mine} (?:takes|to|goes to) {target}\b", said), (v.board.fen(), said)


def test_every_step_comes_with_good_questions(ladders):
    for v, _, facts in ladders:
        for f in facts:
            assert well_formed(f.text), f.text
            if 1 <= f.reveals <= 3 or f.id == "move":
                ask = f.data["ask"]
                assert 4 <= len(ask) <= 6 and len(set(ask)) == len(ask), (v.idea.id, f.reveals, ask)
                assert all(well_formed(q) and q.endswith("?") for q in ask), ask


def test_the_wording_changes_from_mistake_to_mistake(ladders):
    first = [next(f.text for f in facts if f.reveals == 1) for v, _, facts in ladders if v.idea.id == "loose"]
    assert len(set(first)) >= 3


# ---------------------------------------------------------------- lines and positions


def test_a_line_is_told_until_it_is_decided():
    board = chess.Board("r3k3/8/8/1N6/8/8/8/4K3 w q - 0 1")
    line = Line(tuple(map(chess.Move.from_uci, ["b5c7", "e8d8", "c7a8", "d8c8", "e1d2"])), 500)
    facts = line_facts(board, line, Names(chess.BLACK, "Rosa", "she", "her", "her"))
    assert [f.text for f in facts] == [
        "Rosa's knight to c7, check. It also attacks your rook on a8.",
        "Your king steps away to d8.",
        "Rosa's knight takes your rook on a8.",
        "After that you have a rook less.",
    ]
    assert facts[-1].data["count"] is True


def test_a_harmless_line_says_so():
    line = Line(tuple(map(chess.Move.from_uci, ["e2e4", "e7e5", "g1f3", "b8c6", "f1b5"])), 30)
    facts = line_facts(chess.Board(), line, Names(chess.WHITE))
    assert facts[-1].text == "After that nobody has won or lost a piece."
    assert len(facts) == 4


def test_facts_about_a_position_are_proven(ladders):
    for v, names, _ in ladders[::3]:
        for board in (v.board, played(v.board, [v.move.uci()])):
            facts = position_facts(board, names)
            assert len(facts) >= 3
            for f in facts:
                assert well_formed(f.text) and 1 <= f.reveals <= 3
                assert not read_back(f, names), (board.fen(), f.text)
                for claim in f.data["proof"]:
                    assert holds(f, claim), (board.fen(), f.text, claim)


@pytest.mark.parametrize(("fen", "text"), [
    ("4k3/p7/8/8/8/8/P7/R3K3 w - - 0 1", "You are ahead by a rook."),
    ("r3k3/pp6/8/8/8/8/P7/4K3 w - - 0 1", "Rosa is ahead by a rook and a pawn."),
    ("4k1n1/p7/8/8/8/8/P7/R3K3 w - - 0 1", "You have a rook for a knight."),
    ("r3k3/p7/8/8/8/8/PPP5/4K3 w - - 0 1", "Rosa has a rook for two pawns."),
    ("4k1n1/p7/8/8/8/8/P7/2B1K3 w - - 0 1", "You have a bishop for a knight."),
    ("4k3/p7/8/8/8/8/P7/4K3 w - - 0 1", "Both sides have the same material."),
])
def test_material_is_told_in_pieces_not_in_points(fen, text):
    facts = position_facts(chess.Board(fen), NAMES[chess.WHITE])
    assert next(f.text for f in facts if f.id == "material") == text


@pytest.mark.parametrize(("fen", "a", "b", "text"), [
    ("rn2kbnr/pp2q1pp/8/2ppB3/3Q4/2N2P1P/PPP2PP1/R3KB1R w KQkq - 0 10", "e5", "g7", "Your bishop stands between your king and Rosa's queen on e7. It may not leave that line."),
    ("rn2kbnr/pp2q1pp/8/2ppB3/3Q4/2N2P1P/PPP2PP1/R3KB1R w KQkq - 0 10", "e1", "g1", "Something still stands between your king and that rook."),
    ("rnbqk1nr/pppp1ppp/8/4p3/1b1P4/5N2/PPP1PPPP/RNBQKB1R w KQkq - 0 3", "h2", "h3", "You are in check from Rosa's bishop on b4. That move does not stop it."),
    ("4k3/8/8/2b5/8/8/8/4K2R w K - 0 1", "e1", "f2", "Your king may not go to f2: Rosa's bishop on c5 looks at that square."),
    ("rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1", "e2", "e5", None),
])
def test_why_a_piece_may_not_go_there(fen, a, b, text):
    from luft.board.facts import refused

    board = chess.Board(fen)
    f = refused(board, chess.parse_square(a), chess.parse_square(b), Names(board.turn, "Rosa", "she", "her", "her"))
    assert (f and f.text) == text


def test_a_line_does_not_end_in_the_middle_of_an_exchange():
    # Castling lets the queen take on e5; in the end White gets her for the rook and the bishop.
    b = chess.Board("r3kbnr/pp1nq1pp/8/2ppB3/Q7/2N2P1P/PPP2PP1/R3KB1R w KQkq - 2 11")
    line = Line(tuple(chess.Move.from_uci(u) for u in "e1c1 e7e5 d1d5 e5e1 d5d1 e1d1 c3d1 e8c8".split()), 520, None)
    count = next(f for f in line_facts(b, line, Names(chess.WHITE, "Tomasz", "he", "him", "his")) if f.kind == "count")
    assert "got a queen" in count.text


def test_why_a_piece_is_safe():
    n = Names(chess.WHITE, "Ines", "she", "her", "her")
    b = chess.Board("rnb1k1nr/pppp1ppp/8/2b5/3NP2q/6P1/PPP2P1P/RNBQKB1R b KQkq - 0 5")
    assert safe_because(b, chess.D4, n).text == "Your knight on d4 is attacked, but your queen on d1 protects it."
    assert safe_because(b, chess.B1, n).text == "Nothing of Ines's looks at your knight on b1."
    assert safe_because(b, chess.E4, n) is None  # it hangs
    assert safe_because(b, chess.H4, n) is None  # not theirs


def test_the_pieces_of_a_mistake_are_remembered():
    from luft.store.memory import happened

    assert "your knight on e5" in " ".join(happened("loose", [["knight", "e5"]]))
    assert all("{" not in t for t in happened("fork", [["king", "e8"], ["rook", "a8"]]))
    assert happened("fork", []) == ("one enemy move hit two of your pieces at once",)
    assert "rook on a1" in happened("defender", [["bishop", "b2"], ["rook", "a1"]])[0]
