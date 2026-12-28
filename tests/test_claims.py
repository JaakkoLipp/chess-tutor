"""Nothing false, nothing unproven and nothing secret may pass; what is true, and ordinary talk, has to."""

import chess
import pytest

from luft.board import claims
from luft.board.model import Fact, Names

ROSA = Names(chess.WHITE, "Rosa", "she", "her", "her")
# White: Ke1 Qd1 Ra1 Rh1 Bc4 Nf3, pawns a2 b2 c2 d2 e4 f2 g2 h2. Black: Ke8 Qg5 Ra8 Rh8 Bc8 Nc6 Nd4, pawns a7 b7 c7 d7 f7 g7 h7.
BEFORE = chess.Board("r1b1k2r/pppp1ppp/2n2q2/8/2BnP3/5N2/PPPP1PPP/R2QK2R b KQkq - 0 1")
NOW = BEFORE.copy(stack=False)
NOW.push_san("Qg5")
CTX = claims.Context(ROSA, now=NOW, before=BEFORE)


def why(text: str, ctx: claims.Context = CTX) -> list[str]:
    return [f"{p.kind}: {p.why}" for p in claims.check(text, ctx)]


@pytest.mark.parametrize("text", [
    "Your knight on f3 attacks her queen on g5.", "Her queen on g5 is attacked by your knight.", "Your knight takes the queen on g5, and nothing takes back.", "Nothing defends her queen on g5.",
    "Rosa moved her queen from f6 to g5.", "She moved the queen. It is loose now.", "Her knight on d4 attacks your knight on f3 and your pawn on c2.", "Your knight on f3 is attacked once and defended twice.",
    "Your bishop on c4 looks at f7.", "The pawn on f7 is defended only by the king.", "You can still castle.", "Rosa has two knights.", "It is your move.", "Her queen on g5 also hits the pawn on g2.",
    "Your king is not in check.", "If your knight takes on g5, she loses her queen for nothing." if False else "If your knight takes on g5, her queen is gone.", "The queen no longer attacks your pawn on f2.",
])
def test_true_statements_pass(text):
    assert not why(text)


@pytest.mark.parametrize("text", [
    "Your bishop on f1 is loose.", "What does her bishop on g4 want?", "Her queen on g5 is defended.", "Your knight on f3 is undefended.", "Her knight on c6 attacks your bishop on c4.",
    "Your queen on g5 is attacked.", "Rosa moved her queen from f6 to h4.", "You moved the queen.", "Your bishop takes on f7 with mate.", "Her knight on d4 is pinned.", "Your king is in check.",
    "Your knight on f3 is attacked twice.", "Rosa has three knights.", "It is Rosa's move.", "You are a rook up.", "Nothing attacks her queen on g5.", "The e-file is open." if False else "The c-file is open.",
    "He moved the queen.", "My knight takes the queen.", "Your knight can take on e5.", "Her queen has no safe square and your rook on h1 attacks it.",
])
def test_false_statements_are_caught(text):
    assert why(text), text


@pytest.mark.parametrize("text", ["You are winning.", "Rosa is better here.", "You should take the pawn on d4.", "Her attack on the kingside is unstoppable.", "The better move was bishop to b3."])
def test_what_nobody_can_prove_needs_a_fact(text):
    assert why(text) and "unsupported" in why(text)[0]


@pytest.mark.parametrize("text", [
    "Take your time.", "What were you hoping for?", "Say what you see before you touch anything.", "Look at the board from the other side.", "Before you let go of a piece, ask what the reply is.",
    "Fifty years, and I still find crumbs in the set at closing.", "You can do that. It's allowed.", "Slow players win games.", "They're stuck, and so are we all.", "What does Rosa want to do next?",
])
def test_ordinary_talk_passes(text):
    assert not why(text)


def test_a_cited_fact_may_be_said_in_other_words():
    fact = Fact("better", "better", "Better was bishop to b3.", 4, data={"move": "c4b3", "before": NOW.fen()})
    ctx = claims.Context(ROSA, now=NOW, before=BEFORE, cited=(fact,))
    assert not why("Better was bishop to b3.", ctx) and not why("The better move was the bishop to b3.", ctx)
    assert why("Better was bishop to d3.", ctx)


def test_the_line_that_is_shown():
    boards = [NOW.copy(stack=False)]
    for san in ("Nxg5", "Nxc2+", "Qxc2"):
        boards.append(boards[-1].copy(stack=False))
        boards[-1].push_san(san)
    ctx = claims.Context(ROSA, now=boards[1], before=NOW, line=tuple(boards[1:]))
    assert not why("Your knight takes the queen on g5. Then her knight takes on c2 with check.", ctx)
    assert why("Then her knight takes on f3 with mate.", ctx)


def test_without_a_board_only_definite_claims_need_a_fact():
    nowhere = claims.Context(ROSA)
    for text in ("Losing pieces for nothing. Yes, that wears a person down.", "Hanging something. I'd like to see that.", "Losing a piece and then it's over.", "Queens like open lines."):
        assert not why(text, nowhere), text
    for text in ("Your queen is hanging.", "Her bishop takes on f7.", "You are a rook up.", "You had mate in two."):
        assert why(text, nowhere), text


def test_the_student_saw_what_a_fact_tells():
    before = chess.Board("Q5k1/3r1ppp/8/8/8/8/5PPP/6K1 b - - 0 1")
    after = before.copy(stack=False)
    after.push_san("Rd8")
    fact = Fact("line1", "line", "Rosa's rook goes in between on d8.", 4, after.fen(), data={"move": "d7d8", "before": before.fen()})
    ctx = claims.Context(ROSA, now=before, cited=(fact,))
    assert not why("You saw the rook in between on d8.", ctx)
    assert why("You saw the bishop in between on d8.", ctx) and why("You saw the rook in between on e8.", ctx)


SECRET = (
    Fact("idea", "idea", "One of Rosa's pieces is not protected.", 1, NOW.fen(), data={"idea": "loose"}),
    Fact("danger", "danger", "It is about Rosa's queen on g5.", 2, NOW.fen(), (chess.G5,)),
    Fact("who", "piece", "It is your knight on f3 that does it.", 3, NOW.fen(), (chess.F3,)),
    Fact("answer", "answer", "Your knight takes Rosa's queen on g5.", 4, data={"move": "f3g5", "before": NOW.fen()}),
)


@pytest.mark.parametrize("text", ["Have you looked at Nxg5?", "Can your knight take something?", "What about g5?", "Knight takes queen.", "Something is hanging.", "Look at the knight on f3."])
def test_secrets_stay_secret(text):
    blind = claims.Context(ROSA, now=NOW, secret=SECRET)
    assert any(p.kind == "leak" for p in claims.check(text, blind)), text


def test_what_was_told_is_no_secret():
    ctx = claims.Context(ROSA, now=NOW, before=BEFORE, cited=SECRET[:2], secret=SECRET[2:])
    assert not why("It is about Rosa's queen on g5.", ctx) and not why("Who protects her queen?", ctx)
    assert any(p.kind == "leak" for p in claims.check("Your knight takes the queen.", ctx))
