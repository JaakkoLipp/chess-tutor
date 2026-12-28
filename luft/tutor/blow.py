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
        piece = chess.piece_name(taken or chess.PAWN)
        text = rng.choice((f"This time your {piece} is not on {square}, so there is nothing to take there.", f"Nothing of yours stands on {square} now. {their} has nothing to take there.",
                           f"No {piece} of yours on {square} this time, and nothing for {their} to take there.", f"Your {piece} is not on {square} any more, and that was the piece {their} was after.",
                           f"There is no {piece} of yours on {square} now for {their} to take.", f"{their} was after your {piece} on {square}. It is not there any more.",
                           f"What {their} took on {square} is not there this time."))
    elif blow not in board.legal_moves:
        text = rng.choice((f"{their} can no longer {does}.", f"Now {their} cannot {does}.", f"That takes it away: {their} cannot {does} any more.", f"{their} would like to {does}, and cannot.",
                           f"And {their} cannot {does} now.", f"With that on the board, {their} cannot {does}."))
    else:
        line = (await analyst.lines(board, 1, only=(blow,)))[0]
        if 100 - line.win < floor:
            return None
        doing = does.replace("take", "taking").replace("go", "going")
        still = rng.choice((f"{their} can still {does}.", f"{their} may {does} all the same.", f"Nothing stops {their} from {doing}."))
        text = rng.choice((f"{their} can still {does}, but it does not hurt you any more.", f"{their} can {does}, and nothing comes of it.", f"{their} may {does} now. You are fine after that.",
                           f"If {their} wants to {does}, let it. It does not hurt you now."))
    return Fact("solved", "line", text, 4, board.fen(), data={"move": blow.uci(), "legal": bool(still), "still": still})
