"""What has become of the blow, now that the student plays something else? Said after a second try, and after an old mistake got right."""

from __future__ import annotations

import chess

from luft.board.model import Fact, Names
from luft.board.motifs import exchange


async def answered(analyst, rng, who: Names, was: chess.Board, blow: chess.Move, board: chess.Board, floor: float, targets: tuple[chess.Square, ...] = ()) -> Fact | None:
    """`was` is the position in which the blow landed, `board` the one with the new move on it, `targets` what it was after.
    None when it still hurts: their win chance must stay above `floor` if the opponent plays it all the same.
    `data["legal"]`: it can still be played. `data["news"]`: worth saying; that a piece is not where the first move would have
    put it is not."""
    taken = was.piece_type_at(blow.to_square) if was.is_capture(blow) else None
    their, square = f"{who.foe}'s {chess.piece_name(was.piece_type_at(blow.from_square))}", chess.square_name(blow.to_square)
    does, still, news = f"take on {square}" if was.is_capture(blow) else f"go to {square}", "", True
    if board.peek().to_square == blow.from_square:
        kind = chess.piece_name(was.piece_type_at(blow.from_square))
        text = rng.choice((f"You took the {kind} that would have done it.", f"The {kind} that did it is off the board now.", f"And that {kind} will not do it any more."))
    elif was.is_capture(blow) and board.color_at(blow.to_square) != who.you:  # the piece that was lost there is not there this time
        piece = f"your {chess.piece_name(taken or chess.PAWN)}"
        if was.peek().to_square == blow.to_square:  # it was the first move that put it there
            options, news = (f"This time {piece} stays away from {square}.", f"{their} does not get {piece} on {square} this time."), False
        elif board.peek().from_square == blow.to_square:
            options = (f"{piece} has left {square}, so {their} has nothing to take there.", f"{piece} is away from {square} now.", f"{their} was after {piece} on {square}, and there is nothing there now.")
        else:
            options = (f"{piece} is not on {square} any more.", f"There is no {piece.split()[1]} of yours on {square} now.")
        text = rng.choice(options)
        text = text[:1].upper() + text[1:]
    elif blow not in board.legal_moves:
        text = rng.choice((f"{their} can no longer {does}.", f"Now {their} cannot {does}.", f"With that, {their} cannot {does} any more."))
    else:
        line = (await analyst.lines(board, 1, only=(blow,)))[0]
        if 100 - line.win < floor:
            return None
        doing = does.replace("take", "taking").replace("go", "going")
        still = rng.choice((f"{their} can still {does}.", f"{their} can {does} as before.", f"Nothing stops {their} from {doing}."))
        there = board.copy(stack=False)
        there.push(blow)
        answer = line.moves[1:2] or (() if there.is_game_over() else (await analyst.lines(there, 1))[0].moves[:1])  # a line can end with the blow
        back = next((m for m in answer if m.to_square == blow.to_square and there.is_capture(m)), None)
        if not back and (takes := tuple(m for m in there.legal_moves if m.to_square == blow.to_square)) and exchange(there, blow.to_square, who.you) > 0:
            best = (await analyst.lines(there, 1, only=takes))[0]  # the best answer is another one, and simply taking it is good, too
            back = best.moves[0] if best.win >= floor else None
        gone = [t for t in targets if t != blow.to_square and was.color_at(t) == who.you and board.piece_at(t) != was.piece_at(t)]
        if back:
            piece, once = f"your {chess.piece_name(there.piece_type_at(back.from_square))}", does.replace("take", "takes").replace("go", "goes")
            takes = "takes back" if was.is_capture(blow) else "takes it"
            text = rng.choice((f"If {their} {once} now, {piece} {takes}.", f"{their} can still {does}, and then {piece} {takes}.", f"{their} can {does}, but this time {piece} {takes}."))
        elif gone:
            piece, stood = chess.piece_name(was.piece_type_at(gone[0])), chess.square_name(gone[0])
            text = rng.choice((f"{their} can still {does}, but your {piece} is not on {stood} any more.", f"If {their} wants to {does}, let it. Your {piece} has left {stood}.", f"{their} can {does}, but your {piece} has left {stood}."))
        else:
            text = rng.choice((f"{their} can still {does}, but it does not hurt you any more.", f"{their} can {does}, and you are fine after that.", f"If {their} wants to {does}, let it. It does not hurt you now."))
    return Fact("solved", "line", text, 4, board.fen(), data={"move": blow.uci(), "legal": bool(still), "still": still, "news": news})
