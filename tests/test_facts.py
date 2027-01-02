"""Every sentence about a mistake is checked twice: its proof is replayed on the board, and its words are read back.

Nothing in here uses the code that wrote the sentences. Only python-chess decides.
"""

import re

import chess
import pytest
import replay

from luft.board import hints
from luft.board.facts import (
    line_facts,
    mistake_facts,
    point,
    position_facts,
    purpose,
    safe_because,
    taken_back,
    why_it_holds,
)
from luft.board.model import VALUE, Fact, Line, Names

NAMES = {chess.WHITE: Names(chess.WHITE, "Rosa", "she", "her", "her"), chess.BLACK: Names(chess.BLACK)}
PIECE = "pawn|knight|bishop|rook|queen|king"
COLOURS = {"white": chess.WHITE, "black": chess.BLACK}


@pytest.fixture(scope="module")
def ladders():
    """Puzzles with a tactic, and mistakes from whole games in which nothing falls."""
    out = []
    for i, v in enumerate([*replay.verdicts(), *replay.verdicts(replay.quiet())]):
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
        case "lesser":
            return VALUE[board.piece_type_at(sq[0])] < VALUE[board.piece_type_at(sq[1])]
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
        case "same_file":
            return chess.square_file(sq[0]) == chess.square_file(sq[1])
        case "same_rank":
            return chess.square_rank(sq[0]) == chess.square_rank(sq[1])
        case "same_diagonal":
            return abs(chess.square_file(sq[0]) - chess.square_file(sq[1])) == abs(chess.square_rank(sq[0]) - chess.square_rank(sq[1])) > 0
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
        case "from_where":
            move, way, how = chess.Move.from_uci(args[0]), args[1], args[2]
            files, ranks = (abs(f(move.from_square) - f(move.to_square)) for f in (chess.square_file, chess.square_rank))
            leaps, apart = board.piece_type_at(move.from_square) == chess.KNIGHT, max(files, ranks)
            straight = {"row": ranks == 0, "file": files == 0, "diagonal": files == ranks}[way]
            return move in board.legal_moves and ("leaps" in how) == leaps and (leaps or straight and ("beside" in how) == (apart == 1) and ("far" in how) == (apart > 2))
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
        case "captures":
            return args[0] == sum(board.is_capture(m) for m in board.legal_moves)
        case "same_kind":
            return board.piece_type_at(sq[0]) == board.piece_type_at(sq[1]) and board.color_at(sq[0]) != board.color_at(sq[1])
        case "castles":
            return board.is_castling(chess.Move.from_uci(args[0]))
        case "attacked":
            return board.is_attacked_by(not board.color_at(sq[0]), sq[0])
        case "at_home":
            piece, home = board.piece_at(sq[0]), chess.Board().piece_at(sq[0])
            return piece == home and piece.piece_type in (chess.KNIGHT, chess.BISHOP)
        case "reaches":
            return args[1] == sum(board.color_at(s) != board.color_at(sq[0]) for s in board.attacks(sq[0]))
        case "no_pawns_on":
            return not any(p.piece_type == chess.PAWN and chess.square_file(s) == chess.square_file(sq[0]) for s, p in board.piece_map().items())
        case "one_of_them":
            after = played(with_turn(board, not board.turn), [args[0]])
            return sum(s in after.attacks(chess.Move.from_uci(args[0]).to_square) and after.color_at(s) == board.turn for s in sq[1:]) == 1
        case "not_before":  # the position before the opponent's last move
            old, blow = chess.Board(args[0]), chess.Move.from_uci(args[1])
            return blow not in old.legal_moves or old.piece_at(blow.to_square) != chess.Board(fact.data["before"]).piece_at(blow.to_square)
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
        # -- plain reasons (luft/board/plans.py)
        case "castling":
            return any(c in board.castling_xfen() for c in ("KQ" if args[0] == "white" else "kq"))
        case "cannot_castle":
            return not any(c in board.castling_xfen() for c in ("KQ" if args[0] == "white" else "kq"))
        case "only_king":
            return board.is_check() and {board.piece_type_at(m.from_square) for m in board.legal_moves} == {chess.KING}
        case "king_step":
            return board.piece_type_at(chess.Move.from_uci(args[0]).from_square) == chess.KING and chess.Move.from_uci(args[0]) in board.legal_moves
        case "steps_cost":
            return holds_costs(board, args[0])
        case "costs_castling":
            return holds_costs(chess.Board(fact.data["before"]), args[0])
        case "checks":
            n = 0
            for i, uci in enumerate(args[0]):
                board = played(board, [uci])
                n += i % 2 == 0 and board.is_check()
            return n == args[1] >= 2
        case "out_of_reach":
            side = board.color_at(sq[0])
            for pawn in board.pieces(chess.PAWN, not side):  # walk every enemy pawn down its own file and see what it could take
                step = 8 if board.color_at(pawn) else -8
                while 0 <= pawn < 64:
                    if sq[0] in chess.SquareSet(chess.BB_PAWN_ATTACKS[not side][pawn]):
                        return False
                    pawn += step
            return True
        case "passed":
            side, step = board.color_at(sq[0]), 8 if board.color_at(sq[0]) else -8
            guarded = chess.SquareSet()
            for pawn in board.pieces(chess.PAWN, not side):
                while 0 <= pawn < 64:
                    guarded |= chess.SquareSet(chess.BB_PAWN_ATTACKS[not side][pawn]) | chess.SquareSet([pawn])
                    pawn -= step
            way = [s for s in range(sq[0] + step, 64 if side else -1, step)]
            return board.piece_type_at(sq[0]) == chess.PAWN and not guarded & chess.SquareSet(way)
        case "steps":
            return board.piece_type_at(sq[0]) == chess.PAWN and args[1] == (8 - int(args[0][1]) if board.color_at(sq[0]) else int(args[0][1]) - 1)
        case "behind_by":
            return -balance(board, COLOURS[args[0]]) == args[1] >= 2
        case "even_since":
            old = chess.Board(args[0])
            assert old.fullmove_number <= board.fullmove_number
            return balance(old, chess.WHITE) == balance(board, chess.WHITE)
        case "home":
            return args[1] == sum(board.piece_at(s) == chess.Board().piece_at(s) for s in (range(64)) if chess.Board().piece_type_at(s) in (chess.KNIGHT, chess.BISHOP) and chess.Board().color_at(s) == COLOURS[args[0]])
        case "at_home":
            return board.piece_at(sq[0]) == chess.Board().piece_at(sq[0]) is not None
        case "could_mate":
            turned = with_turn(board, not board.turn)
            return played(turned, [args[0]]).is_checkmate()
        case "to_middle":
            return args[0][2:4] in ("d4", "e4", "d5", "e5")
        case "few":
            return not board.queens and all(balance_without_pawns(board, c) <= args[0] for c in chess.COLORS)
        case "closer":
            return near_middle(sq[1]) < near_middle(sq[0])
        case "doubled":
            old = chess.Board(fact.data["before"]) if "before" in fact.data else board
            after = played(old, [args[0]])
            return sum(1 for p in after.pieces(chess.PAWN, old.turn) if chess.square_name(p)[0] == args[1]) >= 2
    raise AssertionError(f"no second opinion on {name}")


def balance_without_pawns(board: chess.Board, colour: chess.Color) -> int:
    n = counts(board, colour)
    return 3 * n["knight"] + 3 * n["bishop"] + 5 * n["rook"] + 9 * n["queen"]


def near_middle(square: int) -> int:
    return min(chess.square_distance(square, chess.parse_square(s)) for s in ("d4", "e4", "d5", "e5"))


def holds_costs(old: chess.Board, uci: str) -> bool:
    letters = "KQ" if old.turn else "kq"
    return any(c in old.castling_xfen() for c in letters) and not any(c in played(old, [uci]).castling_xfen() for c in letters)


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


def test_why_a_second_move_is_good(ladders):
    """Whatever they play instead: what she says about it has to be so on the board after it."""
    said = 0
    for v, names, _ in ladders:
        moves = sorted(v.board.legal_moves, key=lambda m: m.uci())
        for move in (v.best[0].moves[0], *moves[:: max(1, len(moves) // 6)]):
            if f := why_it_holds(v, move, names):
                assert f.fen == played(v.board, [move.uci()]).fen() and well_formed(f.text) and not f.text.startswith("It ")
                assert all(holds(f, claim) for claim in f.data["proof"]) and not read_back(f, names), (v.board.fen(), move.uci(), f.text)
                said += 1
    assert said > 1000


def test_what_comes_after_taking_back(ladders):
    """"And then I take back." The recapture is possible, and so is what follows it."""
    follows = sums = 0
    for v, names, _ in ladders:
        if v.kind != "allowed" or not v.reply.moves:
            continue
        before = played(v.board, [v.move.uci()])
        taken = played(before, [v.reply.moves[0].uci()])
        for back in [m for m in taken.legal_moves if m.to_square == v.reply.moves[0].to_square and before.is_capture(v.reply.moves[0])]:
            after = played(taken, [back.uci()])
            for line in [Line((m,), None, None) for m in after.legal_moves] + [Line((), None, None)]:
                f = taken_back(v, back, line, names)
                if f is None:
                    continue
                assert all(holds(f, claim) for claim in f.data["proof"]), f.text
                assert f.data["before"] == taken.fen() and well_formed(f.text) and f"{chess.piece_name(taken.piece_type_at(back.from_square))}" in f.text.split(",")[0] and re.match(r"Your \w+ can take back|You could take back with", f.text), f.text
                if uci := f.data["next"]:
                    follows += 1
                    end, victim, square = played(after, [uci]), after.piece_type_at(chess.Move.from_uci(uci).to_square), uci[2:4]
                    assert f.fen == end.fen() and (f"takes your {chess.piece_name(victim)} on {square}" in f.text if victim else f"to {square}" in f.text or "becomes a" in f.text or "castles" in f.text or "en passant" in f.text), f.text
                    assert ("mate" in f.text) == end.is_checkmate() and (", check" in f.text) == (end.is_check() and not end.is_checkmate()), f.text
                else:
                    sums += 1
                    lost, _ = material_change(v.board, after, names.you)
                    assert f.fen == after.fen() and lost and all(k in f.text for k in lost), f.text
    assert follows > 15 and sums > 10, (follows, sums)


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
        there = played(v.board, [v.move.uci()])
        hit = {chess.piece_name(there.piece_type_at(s)) for s in there.attacks(v.move.to_square) if there.color_at(s) == there.turn}
        said = ""
        for f in facts:
            if not 1 <= f.reveals <= 3:
                continue
            for text in (f.text, *f.data["ask"], *(f.data.get("whole") or ())):
                context = (v.board.fen(), v.move.uci(), f.reveals, text)
                if f.reveals == 1:  # nothing is named, except what their own move went for
                    assert not re.search(r"\b[a-h][1-8]\b", text), context
                    named = set(re.findall(r"\b(pawn|knight|bishop|rook|queen)s?\b", text))
                    assert named <= (hit if v.idea.id == "quiet" else {"queen", "pawn"} if v.idea.id == "promotion" else set()) | ({"pawn"} if v.plain.endswith("free_pawn") else set()), context
            said += f" {f.text}" + "".join(f" {q}" for q in (*f.data["ask"], *(f.data.get("whole") or ())))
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
                assert len(ask) >= (1 if f.data.get("whole") or f.data.get("plain") else 2) and len(set(ask)) == len(ask), (v.idea.id, f.reveals, ask)
                assert all(well_formed(q) and q.endswith("?") for q in ask), ask
                whole = f.data.get("whole") or []
                assert not whole or len(set(whole)) == len(whole) and (len(whole) >= 2 or v.plain), (v.idea.id, f.reveals, whole)
                assert all(well_formed(q) and q.endswith("?") for q in whole), whole


def test_most_quiet_mistakes_have_a_plain_reason(ladders):
    quiet = [v for v, *_ in ladders if v.idea.id == "quiet"]
    assert len(quiet) >= 60
    assert sum(bool(v.plain) for v in quiet) >= 0.7 * len(quiet)
    assert len({v.plain for v in quiet}) >= 10


def test_the_wording_changes_from_mistake_to_mistake(ladders):
    first = [next(f.text for f in facts if f.reveals == 1) for v, _, facts in ladders if v.idea.id == "loose"]
    assert len(set(first)) >= 3


# ---------------------------------------------------------------- lines and positions


def test_a_line_is_told_until_it_is_decided():
    board = chess.Board("r3k3/8/8/1N6/8/8/8/4K3 w q - 0 1")
    line = Line(tuple(map(chess.Move.from_uci, ["b5c7", "e8d8", "c7a8", "d8c8", "e1d2"])), 500)
    facts = line_facts(board, line, Names(chess.BLACK, "Rosa", "she", "her", "her"))
    assert [f.text for f in facts[:-1]] == [
        "Rosa's knight to c7, check. It also attacks your rook on a8.",
        "Your king steps away to d8.",
        "Rosa's knight takes your rook on a8.",
    ]
    assert facts[-1].text in [t.format(lost="a rook") for t in hints.LOST]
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
    assert re.search("(?:got|for) a queen", count.text)


def test_why_a_piece_is_safe():
    n = Names(chess.WHITE, "Ines", "she", "her", "her")
    b = chess.Board("rnb1k1nr/pppp1ppp/8/2b5/3NP2q/6P1/PPP2P1P/RNBQKB1R b KQkq - 0 5")
    assert safe_because(b, chess.D4, n).text == "Your knight on d4 is attacked, but your queen on d1 protects it."
    assert safe_because(b, chess.B1, n).text == "Nothing of Ines's looks at your knight on b1."
    assert safe_because(b, chess.E4, n) is None  # it hangs
    assert safe_because(b, chess.H4, n) is None  # not theirs


def test_the_point_of_a_move():
    n = Names(chess.WHITE, "Tomasz", "he", "him", "his")
    b = chess.Board("r1bqkb1r/1pp2ppp/p1np1n2/4p3/2B1P3/P1N2N2/1PPP1PPP/R1BQK2R w KQkq - 0 6")
    f = point(b, chess.Move.from_uci("f3g5"), n)
    assert f.text == "Your knight to g5. It attacks Tomasz's pawn on f7 together with your bishop on c4, and only his king protects it."
    assert all(holds(f, claim) for claim in f.data["proof"])
    assert point(b, chess.Move.from_uci("d2d3"), n) is None


def test_the_pieces_of_a_mistake_are_remembered():
    from luft.store.memory import happened

    assert "your knight on e5" in " ".join(happened("loose", [["knight", "e5"]]))
    assert all("{" not in t for t in happened("fork", [["king", "e8"], ["rook", "a8"]]))
    assert happened("fork", []) == ("one enemy move hit two of your pieces at once",)
    assert "rook on a1" in happened("defender", [["bishop", "b2"], ["rook", "a1"]])[0]


def test_a_question_does_not_repeat_the_name_that_has_just_been_said(ladders):
    from luft.board.facts import _NAMED, _shorter

    seen = 0
    for _, _, facts in ladders:
        for f in (f for f in facts if f.id in ("danger", "who") and f.data.get("ask")):
            named = [m[0].lower() for m in _NAMED.finditer(f.text)]
            if len(named) == 1:
                seen += 1
                assert not any(named[0] in q.lower() for q in f.data["ask"]), (f.text, f.data["ask"])
    assert seen > 20
    assert _shorter("Where could Rosa's knight on f3 go?", "It is about Rosa's knight on f3.") == "Where could that knight go?"
    assert _shorter("What could your bishop on c1 do?", "Look at your bishop on c1 and your bishop on f1.") == "What could your bishop on c1 do?"


def test_a_pawn_that_only_the_king_protects():
    """"What does he want?" after 3...Bc5 had no answer at all: nobody can take back on f2 before somebody has taken there."""
    b = chess.Board()
    for san in "e4 e5 Nf3 Nc6 Bc4 Nf6 d3 Bc5".split():
        b.push_san(san)
    n = Names(chess.WHITE, "Tomasz", "he", "him", "his")
    assert purpose(b, n).text == "His bishop on c5 attacks your pawn on f2 now, and your king protects it."
    assert safe_because(b, chess.F2, n).text == "Your pawn on f2 is attacked, but your king protects it."
    b = chess.Board("rnb1k1nr/pppp1ppp/1q6/2b1p3/4P3/3P1N2/PPP2PPP/RNBQKB1R w KQkq - 0 4")  # with the queen behind the bishop he does not
    assert safe_because(b, chess.F2, n) is None


def test_on_the_other_side_of_the_board_it_is_not_your_rook():
    """"Sit on Rosa's side for a moment. What do you take your pawn with?" Over there it is not your pawn."""
    from luft.board import hints
    for ways in hints.ONE_BREATH.values():
        for t in ways:
            if "side for a moment" in t or "if you were {foe}" in t:
                assert "{it}" not in t, t
