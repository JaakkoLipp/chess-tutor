"""The words of the hint ladder: what a coach says and asks at each step, for every idea.

Placeholders, so that one sentence serves both when the student is hit and when they walked past a chance of their own:
{H} is the side that profits ("Rosa" or "you"), {V} the side that suffers, {Hs} and {Vs} are "Rosa's" and "your".
{a_move}, {a_piece} belong to H ("one enemy move" / "one of your moves"), {something}, {one} to V ("one of your pieces").
{it} is the piece in danger ("your rook on a1"), {the_it} the same seen from the other side ("the rook on a1"), {sq} its square, {them} all pieces that get hit, {doer} the piece that does it.

"played" means that it is about a move the student has made. A sentence may only be used when it is true: words before a "|" are conditions that facts.py has checked on the board
("check|Which checks could {H} give?"), "!" means not. Nothing at step 1 names a square, the piece that strikes or the
piece that falls.
"""

from __future__ import annotations

import zlib

# ---------------------------------------------------------------- step 1: the idea in general words

IDEA: dict[str, tuple[str, ...]] = {
    "loose": (
        "now alone !pawn !mate|{One} can simply be taken, and nothing protects it.",
        "now alone !pawn !mate|{One} is attacked and stands there without a protector.",
        "now alone !pawn !mate|{H_} can take {one}, and {V} cannot take back.",
        "now alone pawn !mate|Something small can be taken, and nothing protects it.",
        "now !alone cheaper !mate|{One} is protected, but {H} can take it with something worth less.",
        "now !alone cheaper !mate|{One} has a protector, but that does not help much: {H} can take it with something cheaper.",
        "now !alone !cheaper outnumbered !mate|{One} is attacked more often than it is protected.",
        "now !alone !cheaper outnumbered !mate|{One} has more attackers than protectors.",
        "now !alone !cheaper !outnumbered !mate|{One} does not have enough protection.",
        "now !alone !cheaper !outnumbered !mate|{One} is not protected well enough.",
        "alone mate at_once|{One} has no protector, and the move that takes it is mate.",
        "alone mate !at_once|{One} has no protector, and once it is taken {Vs} king does not get away.",
        "!alone mate|{One} can be taken, and {Vs} king does not get away afterwards.",
        "!now !mate|{One} ends up without enough protection a little later.",
        "!now !mate|{One} is all right for now, but not after the next few moves.",
    ),
    "fork": (
        "now check|{A_move} gives check and attacks something else at the same time.",
        "now check|{H_} {has} a check that hits something else as well.",
        "now !check two|{A_move} can attack two things at once.",
        "now !check two|{H_} can hit two things with one move.",
        "now !check !two|{A_move} can attack several things at once.",
        "!now|After one move to prepare it, {a_piece} attacks two things at once.",
    ),
    "pin": (
        "guard standing|{One} looks like a protector, but it may not leave its line: {Vs} king stands behind it.",
        "guard !standing|{One} will look like a protector, but it may not leave its line then, because {Vs} king is behind it.",
        "!guard standing|{One} is tied to its line, because {Vs} king stands behind it.",
        "!guard !standing now|{One} stands on one line with {Vs} king, and {a_move} can make use of that.",
        "!guard !standing !now|{One} can be tied to {Vs} king, so that it may no longer leave its line.",
    ),
    "skewer": (
        "king now|{Vs_} king and {another} stand on one line, and the king is in front.",
        "king !now|{Vs_} king can be driven onto one line with {another}, and then the king is in front.",
        "!king|Two of {Vs} pieces can be attacked along one line, the more valuable one in front.",
    ),
    "backrank": (
        "shut_in|{Vs_} king has no way forward, because its own pieces stand in front of it.",
        "shut_in|{Vs_} king is shut in by its own pieces.",
        "!shut_in|{Vs_} king can end up at the edge of the board with no way forward.",
    ),
    "mate": (
        "at_once|This is not about a piece: {a_move} ends the game.",
        "!at_once|This is not about a piece: {Vs} king can be caught by force.",
    ),
    "discovered": ("{A_piece} can step aside and open the line for another one behind it.",),
    "trapped": ("{One} can be attacked and then has no safe square to go to.",),
    "defender": (
        "taken|{One} protects something important, and {H} can take that protector.",
        "!taken|{One} protects something important, and {H} can lure that protector away.",
    ),
    "promotion": (
        "lost|There can soon be a new queen on the board, and it will not be yours.",
        "!lost|There can soon be a new queen on the board, and it would be yours.",
    ),
    "quiet": (
        "even|The count of the pieces hardly changes here. What gets worse is your position.",
        "even|Your position is worse after this move, although it does not show in the number of pieces.",
        "This one is not about counting pieces. Your position gets worse, and you may only feel it later.",
    ),
}

IDEA_ASK: dict[str, tuple[str, ...]] = {
    "loose": (
        "bare !pawn|Which of {Vs} pieces has no protector?",
        "now|What could {H} take right now?",
        "!now|What could {H} take two or three moves from now?",
        "bare !pawn|Take {Vs} pieces one by one: if this one goes, who takes back?",
        "now|Which captures are there for {H}, and which of them could {V} not answer?",
        "now lost|Be {foe} for a moment. What do you take?",
        "now lost|What is {foe} attacking at the moment, piece by piece?",
        "now lost played|Your move is on the board. What does {foe} take?",
        "now lost|It is {foe}'s turn. Which of your pieces would you worry about?",
        "now lost|If {foe} could take only one thing, what should it be?",
        "now lost|Which of {foe}'s pieces can take something with its next move?",
        "now lost played|What could {foe} take before your move, and what now?",
        "bare !pawn lost|Point at your pieces one after the other and name what protects each of them. Where do you get stuck?",
        "!alone lost|Somebody takes, somebody takes back, and so on. How does that end for you?",
        "!alone cheaper lost|Which of your pieces is worth more than what attacks it?",
        "now !lost|What are you attacking at the moment, piece by piece?",
        "now|Which capture would cost {H} nothing?",
        "bare !pawn|Who protects whom on {Vs} side, and who is left out?",
        "!alone cheaper|Where does something small attack something bigger?",
        "!alone outnumbered|Where are there more attackers than protectors?",
        "bare !pawn !lost|Which of {foe}'s pieces has nobody to look after it?",
        "!now|Which of {Vs} pieces will need a protector soon?",
        "!now|What could {H} do first, so that something can be taken after it?",
        "held !pawn|Which of {Vs} pieces depends on a single protector?",
        "held !pawn|If one of {Vs} protectors had to leave, what would fall?",
        "!alone|Which of {Vs} pieces is protected, but perhaps not well enough?",
        "!alone|If {H} starts taking, who is ahead when the taking stops?",
        "several|Where on the board is something attacked by more than one piece?",
        "!lost|Which capture did you look at before you chose, and which one not?",
    ),
    "fork": (
        "Which two of {Vs} pieces could be attacked from one and the same square?",
        "check|Which checks could {H} give, and what else would each of them touch?",
        "Where could {a_move} hurt in two places?",
        "lost|Take the enemy pieces one by one. Which of them could attack a lot with its next move?",
        "!lost|Take your own pieces one by one. Which of them could attack a lot with its next move?",
        "What could {H} attack that {V} cannot save in one move?",
        "now lost|After which move of {Hs} would you have to save two things at once?",
        "now !lost|After which of your moves would {foe} have to save two things at once?",
        "check|{H_} can give check. What else could that check attack?",
        "Which of {Vs} pieces stand so that one enemy piece could look at both?",
    ),
    "pin": (
        "Follow the lines that lead to {Vs} king. What stands on them?",
        "Which of {Vs} pieces has the king right behind it?",
        "guard|Is every piece that seems to protect something really allowed to move?",
        "guard|Which of {Vs} pieces would take back there, and is it allowed to?",
        "!guard|Which of {Vs} pieces could not walk away if it were attacked?",
        "Which of {Hs} pieces look along a whole line, and what stands at the far end?",
    ),
    "skewer": (
        "Which of {Vs} pieces stand on one line with each other, or can be brought onto one?",
        "now|Which of {Vs} pieces has something behind it that could be taken if it had to step aside?",
        "king !now|Where could {Vs} king be driven to, and what would stand behind it then?",
        "Which of {Hs} pieces work along whole lines?",
        "king check|Which checks could {H} give, and what comes into view when the king steps aside?",
        "!king|Which attack could {V} only answer by moving something big?",
        "Look behind {Vs} big pieces, along the lines. What stands there?",
    ),
    "backrank": (
        "If {Vs} king were in check along the edge, where could it go?",
        "shut_in|What stands directly in front of {Vs} king, and is that good or bad for it?",
        "Who is looking after the row where {Vs} king lives?",
        "Which of {Hs} pieces could get to that edge of the board?",
        "How would {Vs} king get some air?",
        "Suppose something big of {Hs} reached that last row. What could {V} do?",
        "What keeps {H} from giving check along the edge?",
    ),
    "mate": (
        "check|Which checks could {H} give?",
        "Which squares around {Vs} king could it still use?",
        "If {Vs} king had to run, which way would it go?",
        "How many of {Hs} pieces can get near {Vs} king, and how many of {Vs} pieces can help it?",
        "What is the most forcing move {H} could play?",
        "Leave the material aside for a moment. How safe is {Vs} king?",
        "at_once lost|Which move of {foe}'s would you have no answer to?",
        "at_once !lost|Which move would {foe} have no answer to?",
        "Which of {Hs} pieces look at the squares around {Vs} king?",
    ),
    "discovered": (
        "Which of {Hs} pieces has another one behind it on the same line?",
        "If one of {Hs} pieces stepped aside, what would the one behind it see?",
        "Which of {Hs} pieces stands in the way of another one?",
        "Which of {Hs} pieces could move with a threat of its own and open something at the same time?",
        "Which line would open if one of {Hs} pieces moved off it?",
    ),
    "trapped": (
        "For each of {Vs} pieces: if it were attacked, where would it go?",
        "Which of {Vs} pieces has the fewest squares?",
        "If {H} attacked something now, what could not get away?",
        "Which of {Vs} pieces would you move first to give it more room?",
        "Which of {Vs} pieces has run out of good squares?",
    ),
    "defender": (
        "Which of {Vs} pieces has a job it cannot leave?",
        "If one of {Vs} pieces disappeared, what would fall next?",
        "Who protects what on {Vs} side?",
        "taken|Which protector could {H} take?",
        "!taken|Which protector could {H} lure away?",
        "Which of {Vs} pieces is busier than it looks?",
    ),
    "promotion": (
        "Which piece on the board could still turn into another one?",
        "If {H} had a few moves in a row, what would they lead to?",
        "Count the steps: who gets to the other side first?",
        "What could still be done to hold it up?",
        "What has the shortest way to the last row, and who stands in front of it?",
    ),
    "quiet": (
        "What was the piece doing before it moved, and who does that now?",
        "Which of your pieces is doing the least at the moment?",
        "What would {foe} like to play next?",
        "Which squares did this move give up?",
        "If you could move one of your pieces to any square, which one and where?",
        "Whose pieces have more room, and what could you do about it?",
        "What can {foe} do now that {he} could not do before?",
        "Which part of the board is this move for, and is that where the game is?",
        "Which of {foe}'s pieces would you like to see gone, and which of yours could see to it?",
    ),
}

# ---------------------------------------------------------------- step 2: what is in danger

DANGER: dict[str, tuple[str, ...]] = {
    "loose": (
        "It is about {it}.", "Look at {it}.", "The piece I mean is {it}.", "Let us talk about {it}.", "I am thinking of {it}.",
        "lost|The one to worry about is {it}.", "lost|Keep an eye on {it}.", "lost|{It} is the one that needs help.", "lost|The trouble is with {it}.", "lost|What {foe} is after is {it}.",
        "!lost|The piece to look at is {it}.", "!lost|Have a look at {it}.",
    ),
    "fork": ("two|The two things are {them}.", "two|It is about {them}, both at once.", "two|I mean {them}.", "!two|What gets hit is {them}.", "!two|It is about {them}, all at once."),
    "pin": (
        "standing|{It} may not leave its line, because {Vs} king stands behind it.",
        "standing|{It} cannot step off its line: {Vs} king stands behind it.",
        "!standing now|{It} and {Vs} king stand on one line.",
        "!standing now|One line goes through {it} and {Vs} king.",
        "!standing !now|It is about {it} and {Vs} king.",
    ),
    "skewer": ("now|{Them} stand on one line.", "now|One line goes through {them}.", "!now|It is about {them}.", "!now|I mean {them}."),
    "backrank": (
        "shut_in|{Vs_} king on {king} cannot step forward: every square in front of it is taken by its own pieces.",
        "shut_in|In front of {Vs} king on {king} there is no free square, only its own pieces.",
        "!shut_in|It is about {Vs} king, and it happens at the edge of the board.",
        "!shut_in|Look at {Vs} king and at the edge of the board.",
    ),
    "mate": (
        "stuck|{Vs_} king on {king} has no square it could go to.",
        "stuck|There is no square left for {Vs} king on {king}.",
        "!stuck|{Vs_} king on {king} has {n_squares} it could go to.",
        "!stuck|{Vs_} king on {king} can still go to {n_squares}.",
    ),
    "discovered": ("What gets hit is {them}.", "It is about {them}.", "Look at {them}."),
    "trapped": ("It is about {it}.", "The piece I mean is {it}.", "Look at {it}."),
    "defender": ("What falls in the end is {it}.", "It ends with {it}.", "In the end it is about {it}."),
    "promotion": ("It happens {area}.", "Look {area}."),
    "quiet": ("There was a better move {area}.", "The better move was {area}."),
}

DANGER_ASK: dict[str, tuple[str, ...]] = {
    "loose": (
        "How many pieces protect {it}, and how many could take it?",
        "Which of {Hs} pieces can reach {sq}?",
        "line|Look from {sq} along the row, the file and the diagonals. Which of {Hs} pieces do you meet?",
        "held|What protects {it} at the moment, and what could {H} do about that?",
        "line|Which lines lead to {sq}, and who stands on them?",
        "Which of {Hs} pieces look at {it}?",
        "now|Suppose it gets taken on {sq}. What could {V} recapture with?",
        "Which of {Hs} pieces can get at {it}?",
    ),
    "fork": (
        "two|From which square could both be attacked at once?",
        "!two|From which square could all of that be attacked at once?",
        "What kind of piece could attack {them} at the same time?",
        "now two|Which of {Hs} pieces could attack both with its next move?",
        "now !two|Which of {Hs} pieces could attack all of them with its next move?",
        "king check two|If {Vs} king is in check, what happens to the other one?",
        "two|Which of {Hs} pieces could get to a square from where it looks at both?",
        "!two|Which of {Hs} pieces could get to a square from where it looks at them all?",
    ),
    "pin": (
        "standing|What would happen to {Vs} king if {it} moved away?",
        "Which of {Hs} pieces work along lines like that one?",
        "guard|What does {it} seem to protect, and can it really do that?",
        "!guard !standing|What could come onto that line?",
        "!guard|If {it} were attacked there, what could it still do?",
        "If the king stood one square to the side, what would be different?",
        "What may {it} still do from where it stands, and what not?",
    ),
    "skewer": (
        "Which of {Hs} pieces could come onto that line?",
        "What is left behind when the one in front steps aside?",
        "From which side could that line be attacked?",
        "From which square could one piece look at both of them?",
    ),
    "backrank": (
        "Which piece of {Hs} could give check along that edge?",
        "If there were a check along that edge, what could {V} put in between, and would it hold?",
        "Which pawn could give {Vs} king a square, if there were time?",
        "Who is protecting that row at the moment, if anyone?",
    ),
    "mate": (
        "check|Which check takes away what is left?",
        "Which of {Hs} pieces already aim at the squares around {king}?",
        "What could {V} do against a check there: run, take, or put something in between?",
        "Which squares next to {king} are blocked by {Vs} own pieces?",
        "Who could help {Vs} king, and how fast?",
    ),
    "discovered": (
        "Which line leads to {them}, and what stands on it now?",
        "Which of {Hs} pieces would strike if the one in front of it stepped aside?",
        "Where could the piece in front go to make things worse?",
        "What happens if that line opens?",
    ),
    "trapped": (
        "Where could {it} go if it were attacked?",
        "Which of the squares around {it} are safe?",
        "What could {H} attack it with?",
        "What would you have to move to give it a way out?",
    ),
    "defender": (
        "Which of {Vs} pieces protects {it}?",
        "What happens to {it} if its protector is gone?",
        "taken|Can the protector itself be taken?",
        "!taken|What could make the protector leave its post?",
        "Who else could look after {it}?",
    ),
    "promotion": (
        "Who gets there first, and who could stop it?",
        "How many moves does it take to reach the last rank?",
        "What could {V} put in the way?",
        "Is {Vs} king close enough to help?",
    ),
    "quiet": (
        "Which part of the board does {foe} look at?",
        "Which of your pieces could be placed better?",
        "What does {foe} have to do next, and can you make that harder?",
        "What changed there with your move, and for whom is that good?",
    ),
}

# Step 2 in one breath. A person does not announce the piece and then ask about it ("The piece I mean is your rook. Who can
# reach it?"), they ask about the piece. Where the sentence in front says more than which piece it is, it stays (pin, mate).
ONE_BREATH: dict[str, tuple[str, ...]] = {
    "loose": (
        "Which of {Hs} pieces can reach {it}?",
        "now line|Which lines lead to {it}, and who stands on them?",
        "now line|Follow the open lines from {it}. Which of {Hs} pieces do you meet?",
        "now !alone|If {it} is taken, what could {V} take back with?",
        "now !alone|How many pieces protect {it}, and how many could take it?",
        "now !alone cheaper|Something worth less than {it} can take it. What could that be?",
        "now !alone outnumbered|Count for {it}: how many attack it, and how many protect it?",
        "now alone bare|Nothing protects {it}. Which of {Hs} pieces can make use of that?",
        "held|What protects {it} at the moment, and what could {H} do about that?",
        "now lost|What could {foe} take {it} with?",
        "now lost|Go through {foe}'s pieces one by one. Which of them can take {it}?",
        "now lost|{It} can be taken. By what?",
        "now lost|What does {it} have to be afraid of?",
        "now lost|Somebody can take {it}. Who?",
        "now lost|Sit on {foe}'s side for a moment. What do you take {the_it} with?",
        "now lost|Which of {foe}'s pieces is happy to see {it} there?",
        "now lost|One of {foe}'s pieces is looking at {it}. Which one?",
        "now lost alone|{It} is on its own there. Who can get to it?",
        "now lost|What would you play against {the_it} if you were {foe}?",
        "now !lost|{It} can be taken. With what?",
        "now !lost|Go through your own pieces one by one. Which of them can take {it}?",
        "now !lost|How would you get at {it}?",
        "!now|What could happen to {it} two or three moves from now?",
        "!now|What could {H} do first, so that {it} can be taken after it?",
        "!now|What would have to change before {H} can take {it}?",
        "!now !bare|Who looks after {it}, and for how long?",
    ),
    "fork": (
        "two|From which square could {them} be attacked at the same time?",
        "two|What kind of piece could attack {them} with one move?",
        "two|Where would one of {Hs} pieces have to stand to hit {them} together?",
        "two now|Which of {Hs} pieces can go to a square from where it attacks {them}?",
        "two !now|Which of {Hs} pieces could attack {them} after one move to prepare it?",
        "two king check|When {Vs} king is in check, who looks after {other}?",
        "!two|From which square could {them} all be attacked at the same time?",
        "!two|What kind of piece could attack {them} with one move?",
        "!two|Where would one of {Hs} pieces have to stand to hit {them} together?",
        "!two|Which of {Hs} pieces can go to a square from where it attacks {them}?",
    ),
    "skewer": (
        "!now|From which side could a line run through {them}?",
        "!now|Which of {Hs} pieces could attack {them} along one line?",
        "!now|Where could {them} end up on one line?",
        "!now|If {them} stood on one line, which would be in front?",
    ),
    "discovered": (
        "Which line leads to {them}, and what stands on it now?",
        "Which of {Hs} pieces would hit {them} if the one in front of it stepped aside?",
        "What has to step aside before {them} can be attacked along a line?",
        "Which of {Hs} pieces looks towards {them}, with another one in the way?",
    ),
    "trapped": (
        "Where could {it} go if it were attacked?",
        "Which of the squares around {it} are safe?",
        "What could {H} attack {it} with?",
        "What would have to move to give {it} a way out?",
        "Which squares does {it} still have?",
    ),
    "defender": (
        "Which of {Vs} pieces protects {it}?",
        "What happens to {it} if its protector is gone?",
        "taken|Can the protector of {it} be taken?",
        "!taken|What could make the protector of {it} leave its post?",
        "Who else could look after {it}?",
    ),
    "promotion": (
        "Who gets to the last row first {area}?",
        "How many moves does it take to make a new queen {area}?",
        "What could {V} put in the way {area}?",
        "Is there a pawn {area} that is hard to stop?",
    ),
    "quiet": (
        "What is there to do {area}?",
        "Which of your pieces would you like to have {area}?",
        "What could you have done {area} instead?",
        "Where {area} could one of your pieces do more?",
    ),
}

# "What do you mean, no protector?" The word they ask about, in one plain sentence.
MEANS: tuple[tuple[str, str], ...] = (
    (r"protect\w*|guard\w*|defend\w*|cover\w*|alone", "A piece is protected when you could take back if somebody took it."),
    (r"cost\w*|for free|nothing", "A capture costs nothing when nobody can take back."),
    (r"two (?:things|pieces)|both|same time|at once|two places", "One piece can attack two others with the same move. Then you may only have time to save one of them."),
    (r"lines?\b", "A line is a row, a file or a diagonal. Queens, rooks and bishops go along lines."),
    (r"in between|in the way", "In between means on a square between the piece that attacks and the piece that is attacked."),
    (r"lur\w+|busy|busier|a job", "A piece that protects something is not free to go where it likes. When it has to leave, what it protected stands alone."),
    (r"back rank|last row|step forward", "The back rank is the row where your pieces started. A king there needs a way out if a rook or queen comes to that row."),
    (r"pinned|\bpin\b", "A piece is pinned when something more valuable stands behind it on the same line."),
    (r"taking stops|taking is over|takes back|exchange", "One side takes, the other takes back, and so on. When nobody wants to go on, count what each side has lost."),
    (r"check\w*", "A check is a move that attacks the king. It has to be answered at once."),
)

# ---------------------------------------------------------------- step 3: who does it, or the question that finds it

WHO: tuple[str, ...] = (
    "now|It is {doer} that does it.",
    "now|The piece to watch is {doer}.",
    "now|Watch {doer}.",
    "now|The move belongs to {doer}.",
    "now|Keep your eye on {doer}.",
    "now|Everything here turns on {doer}.",
    "!now|It starts with {doer}.",
    "!now|{Doer} begins.",
)
# The square was already named, so naming the piece too would give the whole move away. Where it comes from can be said.
WHO_HIDDEN: tuple[str, ...] = (
    "one_taker far|It comes from far away, along the {way}.",
    "one_taker !far !beside !leaps|It comes along the {way}, and not from far away.",
    "one_taker leaps|It does not come in a straight line.",
    "one_taker beside|It stands right next to {sq}.",
    "!one_taker|{N_takers} of {Hs} pieces can take on {sq}.",
)
WHO_ASK: tuple[str, ...] = (
    "Which squares can {doer} reach in one move?",
    "check|Where could {doer} give check?",
    "What does {doer} attack from each square it can go to?",
    "Where would {doer} do the most damage?",
    "Try {doer} on every square it can reach. Where does it hurt?",
    "!lost|If you moved {doer} first, what would {foe} have to do?",
    "lost|Which move with {doer} would you like least?",
    "!lost|Which move with {doer} would {foe} like least?",
)
WHO_HIDDEN_ASK: tuple[str, ...] = (
    "one_taker|Which of {Hs} pieces is that?",
    "one_taker|Which piece is it?",
    "one_taker|What could that be?",
    "one_taker|Do you see it?",
    "!one_taker|Which ones are they?",
    "!one_taker|Which one would you use?",
    "!one_taker|Does it matter which of them goes first?",
    "!one_taker|Can you name them?",
)
WHO_HIDDEN_BREATH: tuple[str, ...] = (
    "one_taker far|It comes from far away, along the {way}. Which of {Hs} pieces is that?",
    "one_taker far|Look from {sq} along the {way}. Who is at the other end?",
    "one_taker far|The {way} through {sq} is open. Who stands at the end of it?",
    "one_taker far|Nothing close to {sq} does it. What stands further away on the same {way}?",
    "one_taker !far !beside !leaps|Look along the {way} from {sq}. Which of {Hs} pieces do you meet?",
    "one_taker !far !beside !leaps|It comes along the {way}, and not from far away. Which of {Hs} pieces is that?",
    "one_taker !far !beside !leaps|The {way} through {sq} is the one to look at. Who stands on it?",
    "one_taker !far !beside !leaps|It is on the same {way} as {sq}, two squares away. What is it?",
    "one_taker leaps|It does not come in a straight line. Which of {Hs} pieces is that?",
    "one_taker leaps|Rows, files and diagonals do not help you here. What else gets to {sq}?",
    "one_taker leaps|Leave the lines aside. What reaches {sq} without one?",
    "one_taker leaps|It is not on a line with {sq}, and it gets there all the same. Which piece can do that?",
    "one_taker beside|It stands right next to {sq}. Which of {Hs} pieces is that?",
    "one_taker beside|You do not have to look far. What stands on a square beside {sq}?",
    "one_taker beside|Look at the squares around {sq}. Who stands there and can take?",
    "one_taker beside|It has only one step to go to {sq}. Which piece is that?",
    "!one_taker|{N_takers} of {Hs} pieces can take on {sq}. Which ones are they?",
    "!one_taker|{N_takers} of {Hs} pieces can take on {sq}. Does it matter which of them goes first?",
    "!one_taker|Name every piece of {Hs} that can take on {sq}. Which one would you use?",
    "!one_taker|There is more than one way to take on {sq}. How many do you see?",
    "!one_taker check|One of the captures on {sq} is check as well. Which one?",
)
WHO_QUIET: tuple[str, ...] = ("It was a move with {better_piece}.", "{Better_piece} could have done more.", "I was thinking of {better_piece}.", "The piece for it was {better_piece}.", "The better move belonged to {better_piece}.", "Look at {better_piece}.")
WHO_QUIET_ASK: tuple[str, ...] = (
    "What is {better_piece} doing at the moment, and what could it do?",
    "Which squares can {better_piece} go to?",
    "If {better_piece} moved, what would it look at from there?",
    "What would {foe} like less: a move with {better_piece}, or the one you played?",
)

# ---------------------------------------------------------------- questions around the ladder

PLAYED_ASK: tuple[str, ...] = (
    "What was this move meant to do?",
    "What do you expect {foe} to answer?",
    "Which other move did you look at?",
    "What were you looking at when it was your turn?",
    "What does the piece do on its new square that it could not do before?",
    "If {foe} did nothing, what would you play next?",
)
STANDING_ASK: tuple[str, ...] = (
    "What did {foe}'s last move do?",
    "Before you moved: what would {foe} have played if you had passed?",
    "Did you see it when it was your turn, or only now?",
    "What did {foe} want, one move ago?",
)
# About a better move that does nothing special, but after which no capture of {foe} wins anything.
# "some": there are captures. Each of them can be answered by taking back, and none of them wins anything.
CALM_NOW: tuple[str, ...] = (
    "some|Whatever {he} takes now, you can take back.",
    "some|{Foe} can take something, but it wins nothing.",
    "some|None of {foe}'s captures wins anything now.",
    "some|If {foe} takes something, you take back.",
    "!some|There is nothing {foe} can take now.",
    "!some|{Foe} cannot take anything at all now.",
    "{Foe} has nothing to take for free now.",
    "Nothing of yours is hanging now.",
)
CALM: tuple[str, ...] = (
    "some|Whatever {foe} takes then, you can take back.",
    "some|None of {foe}'s captures wins anything after that.",
    "!some|There is nothing {foe} can take after that.",
    "After that {foe} has nothing to take for free.",
    "Nothing of yours is hanging after that.",
)
# The end of a line that is played out. {Who} is "You" or a name; {lost} and {got} are what each side has given.
NO_RETAKE: tuple[str, ...] = ("{Who} cannot recapture.", "{Who} cannot take back there.", "There is nothing {who} can take back with.", "{Who} cannot take back.", "Nothing can take back there.", "No piece can recapture.")
MATED: tuple[str, ...] = ("That ends the game.", "And that ends the game.", "And the game is over.")
LOST: tuple[str, ...] = ("After that you have {lost} less.", "That leaves you {lost} down.", "When it is over, you have lost {lost}.", "That costs you {lost}.", "So you lose {lost}.", "In the end you have lost {lost}.", "The price is {lost}.")
GOT: tuple[str, ...] = ("After that {foe} {has} {got} less.", "That leaves {foe} {got} down.", "When it is over, {foe} {has} lost {got}.", "That costs {foe} {got}.", "In the end {foe} {has} lost {got}.")
SWAPPED: tuple[str, ...] = ("You have given {lost} and got {got} for it.", "When it is over, you have given {lost} for {got}.", "That is {lost} of yours for {got}.", "You get {got} for {lost}.", "In the end you have swapped {lost} for {got}.", "So you give {lost} and get {got}.")
AFTER_ASK: tuple[str, ...] = (
    "Which of your moves would have dealt with that?",
    "Now that you have seen it: what would you change one move earlier?",
    "Could you have stopped it, and with how many different moves?",
    "What would you look for next time, before you let go of the piece?",
    "Where would you have had to look to see it coming?",
)

# ---------------------------------------------------------------- choosing


def usable(options: tuple[str, ...], flags: set[str]) -> list[str]:
    """The sentences whose conditions hold."""
    out = []
    for text in options:
        needs, bar, rest = text.partition("|")
        if not bar:
            out.append(text)
        elif all((need[1:] not in flags) if need[0] == "!" else (need in flags) for need in needs.split()):
            out.append(rest)
    return out


def pick(options: list[str], seed: str, n: int = 1) -> list[str]:
    """`n` of them, always the same ones for the same position, but not the same ones in every position."""
    if not options:
        return []
    start = zlib.crc32(seed.encode()) % len(options)
    turned = options[start:] + options[:start]
    return [x for x in options if x in turned[:n]] if n > 1 else turned[:1]


def fill(text: str, words: dict[str, str]) -> str:
    """Put the words in. {One} is {one} with a capital, {Vs_} is {Vs} with a capital."""
    values = dict(words)
    for key, value in words.items():
        capital = value[:1].upper() + value[1:]
        values.setdefault(key[:1].upper() + key[1:], capital)
        values[key + "_"] = capital
    return text.format(**values)
