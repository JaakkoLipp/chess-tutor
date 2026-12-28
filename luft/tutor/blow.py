"""What has become of the blow, now that the student plays something else? Said after a second try, and after an old mistake got right."""

from __future__ import annotations

import chess

from luft.board.model import Fact, Names


async def answered(analyst, rng, who: Names, was: chess.Board, blow: chess.Move, board: chess.Board, floor: float) -> Fact | None:
    """`was` is the position in which the blow landed, `board` the one with the new move on it. None when it still hurts:
    their win chance must stay above `floor` if the opponent plays it all the same. `data["legal"]`: it can still be played."""
    taken = was.piece_type_at(blow.to_square) if was.is_capture(blow) else None
    their, square = f"{who.foe}'s {chess.piece_name(was.piece_type_at(blow.from_square))}", chess.square_name(blow.to_square)
    does, still = f"take on {square}" if was.is_capture(blow) else f"go to {square}", ""
    if was.is_capture(blow) and board.color_at(blow.to_square) != who.you:  # the piece that was lost there is not there this time
        piece = f"your {chess.piece_name(taken or chess.PAWN)}"
        if was.peek().to_square == blow.to_square:  # it was the first move that put it there
            options = (f"This time {piece} stays away from {square}.", f"{piece} does not go to {square} this time.", f"Without {piece} on {square}, {their} has nothing to take there.", f"{their} does not get {piece} on {square} this time.")
        elif board.peek().from_square == blow.to_square:
            options = (f"{piece} has left {square}, so {their} has nothing to take there.", f"{piece} is away from {square} now.", f"{piece} is gone from {square} before {their} gets there.", f"{their} was after {piece} on {square}. It has moved.")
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
        text = rng.choice((f"{their} can still {does}, but it does not hurt you any more.", f"{their} can {does}, and you are fine after that.", f"If {their} wants to {does}, let it. It does not hurt you now."))
    return Fact("solved", "line", text, 4, board.fen(), data={"move": blow.uci(), "legal": bool(still), "still": still})
