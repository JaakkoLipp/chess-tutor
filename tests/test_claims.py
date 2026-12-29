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
    "Your king is not in check.", "If your knight takes on g5, her queen is gone.", "The queen no longer attacks your pawn on f2.",
    "Is her queen on g5 protected? No.", "Look at e5. Your knight on f3 covers it.", "Her queen on g5 has no protection. Her rook on h8 has none either.", "Her queen does not have to take anything.",
    "After queen to g5 your knight attacks her queen.", "After queen to g5, what does your knight see?", "Queen to g5 is the idea she had.", "You have two rooks, a queen and eight pawns.", "Seven pawns for Rosa.", "Both of her knights are defended.", "Her queen on g5, no protection on it.", "Seven pawns on her side.", "Let's look at your knight on f3. It attacks her queen.", "Her knight on d4 attacks your knight and your pawn on c2 both.", "Her knight on d4 is still there.", "Her queen on g5 is loose, and it attacks your pawn on d2.",
])
def test_true_statements_pass(text):
    assert not why(text)


@pytest.mark.parametrize("text", [
    "Your bishop on f1 is loose.", "What does her bishop on g4 want?", "Her queen on g5 is defended.", "Your knight on f3 is undefended.", "Her knight on c6 attacks your bishop on c4.",
    "Your queen on g5 is attacked.", "Rosa moved her queen from f6 to h4.", "You moved the queen.", "Your bishop takes on f7 with mate.", "Her knight on d4 is pinned.", "Your king is in check.",
    "Your knight on f3 is attacked twice.", "Rosa has three knights.", "It is Rosa's move.", "You are a rook up.", "Nothing attacks her queen on g5.", "The c-file is open.",
    "He moved the queen.", "My knight takes the queen.", "Your knight can take on e5.", "Her queen has no safe square and your rook on h1 attacks it.",
    "Your knight is on her bishop.", "Count the pawns. She's got eight.", "Eight pawns against eight.", "Fifteen pieces on the board.", "Call it level.", "I've got two rooks.", "She has two rooks and a bishop on the back rank, and a pawn on c7 that's one square from queening.", "Your knight on f3 attacks her knight on d4. Both of her knights are attacked.", "You have a pawn on a2 and one on h2, both passed.", "Your queen on d1 is a piece up.", "I count eight pawns for her.", "You have two rooks and two knights.", "Rosa has two knights and two bishops.", "I moved the queen from f6 to g5.", "I count two pawns of mine there.", "I count your material as two rooks and two bishops.", "Is her queen on g5 protected? Yes.",
    "Her queen on g5 has no protection. Her knight on d4 has none either.", "Her queen on g5 attacks your pawn on d2 along that file.", "Her queen on g5 checks you.", "You could castle and win a piece outright.",
    "Look at your knight on f3. It is doing no work at all.", "After queen to h6 your knight attacks her queen.", "Queen to h4 is the idea she had.", "Queen to g5 is the best move here.",
])
def test_false_statements_are_caught(text):
    assert why(text), text


@pytest.mark.parametrize("text", ["You are winning.", "Rosa is better here.", "You should take the knight on d4.", "Her attack on the kingside is unstoppable.", "The better move was bishop to b3."])
def test_what_nobody_can_prove_needs_a_fact(text):
    assert why(text) and "unsupported" in why(text)[0]


@pytest.mark.parametrize("text", [
    "Take your time.", "What were you hoping for?", "Say what you see before you touch anything.", "Look at the board from the other side.", "Before you let go of a piece, ask what the reply is.",
    "Fifty years, and I still find crumbs in the set at closing.", "You can do that. It's allowed.", "Slow players win games.", "They're stuck, and so are we all.", "Count them. Attackers, defenders, and what each one is worth.", "If it still looks good, play it.", "Checks, captures, threats.", "Count the checks before you trust the move.", "The player who loses a game learns something.", "You said it is attacked. Attacked by what?",
    "Your knight on f3 attacks her queen, and it stands as it is.", "In chess, a pin ties a piece down.", "A piece that's attacked twice and defended once is a piece in trouble.", "What does Rosa want to do next?",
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


def test_a_move_of_a_cited_fact_may_be_named():
    fact = Fact("still", "danger", "Rosa's knight takes c2 is still possible, but it does not hurt you any more.", 2, NOW.fen(), data={"move": "d4c2", "before": NOW.fen()})
    ctx = claims.Context(ROSA, now=NOW, before=BEFORE, cited=(fact,))
    assert not why("The knight taking c2 is still there, but it does not hurt you now.", ctx)
    assert why("The knight taking b2 is still there, but it does not hurt you now.", ctx)


def test_what_breaks_the_check_is_a_problem(monkeypatch):
    monkeypatch.setattr(claims._Judge, "sentence", lambda self, sentence: 1 / 0)
    assert [p.kind for p in claims.check("Good morning.", CTX)] == ["unsupported"]


def test_who_has_castled():
    after = NOW.copy(stack=False)
    after.push_san("O-O")
    ctx = claims.Context(ROSA, now=after, before=NOW)
    assert not why("You have not castled yet.") and why("You have castled.")
    assert not why("You have castled.", ctx) and why("You have not castled.", ctx)


def test_castling_is_a_move_of_the_king():
    after = NOW.copy(stack=False)
    after.push_san("O-O")
    told = Fact("moved", "move", "You moved the king from e1 to g1.", 1, after.fen())
    for cited in ((), (told,)):
        ctx = claims.Context(ROSA, now=after, before=NOW, cited=cited)
        assert not why("You moved the king from e1 to g1.", ctx) and not why("You castled kingside.", ctx)
        assert why("You moved the queen from e1 to g1.", ctx)


@pytest.mark.parametrize(("text", "fine"), [
    ("Before you moved it, where could that bishop on f8 go?", False),
    ("What did the bishop on f8 do before you moved it?", False),
    ("When you moved your knight, what changed?", False),
    ("Before you moved the pawn, what did it protect?", True),
    ("When you moved it, what did the pawn on d5 protect?", True),
    ("Before you moved, where could that bishop on f8 go?", True),
])
def test_a_piece_they_never_moved(text, fine):
    board = chess.Board("rnbqkbnr/pp3ppp/2p5/3p4/2PP1N2/5N2/PP3PPP/R1BQKB1R b KQkq - 0 9")
    ctx = claims.Context(Names(chess.BLACK, "Rosa", "she", "her", "her"), now=board, before=board, played=chess.Move.from_uci("d5c4"))
    assert (not claims.check(text, ctx)) == fine


# White: Ra1 Bc1 Qd1 Ke1 Rh1 Nf3 Na4 Bc4, pawns a2 b2 c2 d3 e4 f2 g2 h2. The knight on a4 is attacked and stands alone.
LOOSE_KNIGHT = claims.Context(Names(chess.WHITE, "Tomasz", "he", "him", "his"), now=chess.Board("r1bqk2r/p1pp1ppp/2n2n2/1pb1p3/N1B1P3/3P1N2/PPP2PPP/R1BQK2R w KQkq - 0 7"))
TIDY = claims.Context(Names(chess.WHITE, "Tomasz", "he", "him", "his"), now=chess.Board("r1bqkb1r/pppp1ppp/2n2n2/4p3/2B1P3/3P1N2/PPP2PPP/RNBQK2R b KQkq - 0 4"))


@pytest.mark.parametrize("text", [
    "All your pieces are protected.", "Every piece of yours is protected.", "Your pieces are all protected.", "Your pieces are protected.", "Everything you have is protected.", "Both your knights are protected.",
    "Your knights are attacked.", "Both of your bishops are attacked.", "Each of your knights is attacked.", "None of your pieces is attacked.", "Nothing of yours is attacked.", "Neither of your knights is attacked.",
    "Three of your pieces are attacked.", "All of his knights attack your pawn on e4.", "All his pieces are protected.",
])
def test_all_means_every_one_of_them(text):
    assert why(text, LOOSE_KNIGHT), text


@pytest.mark.parametrize("text", [
    "Both your knights are protected.", "Your knights are protected.", "Neither of your bishops is attacked.", "Neither of your rooks is protected.", "Your rooks are not protected.", "None of his pieces attacks your queen.",
    "All your pieces are still on the board.", "Every piece needs a job.", "Before you move, see that every piece of yours is protected.", "Are all your pieces protected?", "Look at each of his pieces.",
])
def test_what_is_true_of_all_of_them_passes(text):
    assert not why(text, TIDY)
