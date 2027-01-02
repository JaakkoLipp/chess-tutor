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

# How to look for it. Each of these is something one can do at the board in every game, and no riddle.
IDEA_ASK: dict[str, tuple[str, ...]] = {
    "loose": (
        "bare !pawn|Go through {Vs} pieces one by one: if this one is taken, can {V} take back? For which one is the answer no?",
        "now alone !pawn lost|Look at each of your pieces that is attacked right now. Which one could you not take back for?",
        "now alone lost|Check every capture {foe} has now. After which one can you not take back?",
        "now alone pawn lost|Pawns count, too. Which of yours is attacked, with nothing of yours behind it?",
        "now alone !lost|Check every capture you have now. After which one can {foe} not take back?",
        "now alone !lost|Look at each of {foe}'s pieces that you attack. Which one has no protector?",
        "!alone cheaper|Look for a place where something small attacks something bigger. Where is that?",
        "!alone cheaper lost|For each of your pieces: what is the cheapest thing that attacks it? Where is that cheaper than your piece?",
        "!alone outnumbered|On each square where something can be taken, count the attackers and the protectors. Where are there more attackers?",
        "!alone !cheaper !outnumbered|Look at every square where something can be taken and taken back. Which of them costs {V} more than it brings?",
        "!alone !cheaper !outnumbered|Play each capture through to the end: one takes, the other takes back. Which one ends badly for {V}?",
        "!now|Think one move further than usual: what could {H} do first, so that something can be taken after it?",
        "held !pawn|Which of {Vs} pieces has only one protector, and what happens if that protector has to leave?",
    ),
    "fork": (
        "check lost|Look at every check {foe} can give. Does one of them attack a second piece of yours as well?",
        "check !lost|Look at every check you can give. Does one of them attack something else as well?",
        "lost|Take {foe}'s pieces one by one and ask where each could go. From where would it attack two of your pieces?",
        "!lost|Take your own pieces one by one and ask where each could go. From where would it attack two things?",
        "two|Which two of {Vs} pieces could be attacked from one and the same square?",
    ),
    "pin": (
        "Follow every row, file and diagonal that leads to {Vs} king. Which of {Vs} pieces stands on one of them?",
        "guard|For each piece that seems to protect something: could it really move, or is the king behind it?",
        "!guard|Which of {Vs} pieces could not step aside, because the king is right behind it?",
    ),
    "skewer": (
        "now|Look along the rows, files and diagonals. Which two of {Vs} pieces stand on one line, one behind the other?",
        "king check|Look at every check {H} can give. When the king steps aside, what stands behind it?",
        "king !now|Where could {Vs} king be driven to, and what would stand behind it then?",
        "king !now|Look at the checks {H} can give, and at where {Vs} king goes after each of them. When does something stand behind it on the same line?",
        "!king|Which of {Vs} big pieces could be attacked along a line, and what stands behind it?",
    ),
    "backrank": (
        "shut_in|Imagine a check along that last row. Where could {Vs} king go?",
        "Which of {Hs} pieces could get to the row where {Vs} king stands, and who stops it there?",
        "Count only what really gets there: who protects the row where {Vs} king stands?",
    ),
    "mate": (
        "check|Go through every check {H} can give, one by one. After which one does {Vs} king have no answer?",
        "Look at the squares around {Vs} king. Which can it still go to, and which of {Hs} pieces can take them away?",
        "at_once lost|Which move of {foe}'s attacks your king so that you cannot run, take or put something in between?",
        "at_once !lost|Which of your moves attacks the king so that {foe} cannot run, take or put something in between?",
    ),
    "discovered": (
        "Which of {Hs} pieces has another one behind it on the same line? Imagine the front one gone: what does the back one attack?",
        "Which of {Hs} pieces stands in the way of another one, and could move off with a threat?",
    ),
    "trapped": (
        "For each of {Vs} pieces: if something cheap attacked it, where could it go? Which one has no good answer?",
        "Count the safe squares of {Vs} big pieces. Which one has the fewest?",
    ),
    "defender": (
        "taken|Which of {Vs} pieces is the only protector of something, and can {H} take that protector?",
        "!taken|Which of {Vs} pieces is the only protector of something, and how could {H} drive it away?",
        "For each of {Vs} pieces: what would fall if it disappeared?",
    ),
    "promotion": (
        "Look at the pawns that are far up the board. Which one can reach the last row, and who can still stop it?",
        "Count the steps to the last row, for one side and then for the other. Who is first?",
    ),
    "quiet": (
        "What was the piece doing before it moved, and who does that now?",
        "Which of your pieces is doing the least at the moment?",
        "What would {foe} like to play next?",
        "Which squares did this move give up?",
        "What can {foe} do now that {he} could not do before?",
    ),
}

# What the word means, or why it is bad, in one sentence. She says it the first few times an idea comes up, and then no more.
MEANING: dict[str, tuple[str, ...]] = {
    "loose": (
        "alone !mate|A piece without a protector is lost for nothing when it is taken.",
        "alone !mate|To protect a piece means: when it is taken, something else can take back.",
        "!alone cheaper !mate|Taking back does not make up for it: a pawn counts one, a knight or a bishop three, a rook five, a queen nine.",
        "!alone !cheaper outnumbered !mate|When more pieces attack a square than protect it, the attacker usually comes out ahead there.",
    ),
    "fork": ("That is called a fork. Usually only one of the two can be saved.", "That is called a fork: one move, two targets, and time to save only one of them."),
    "pin": ("That is called a pin: the piece in front may not step aside, because the king would be in check.",),
    "skewer": ("That is called a skewer: the piece in front has to move, and then the one behind it can be taken.",),
    "backrank": ("That is called a weak back rank: one check along that row, and there is no square to run to.",),
    "mate": ("Mate counts more than any piece, so look for it first.",),
    "discovered": ("That is called a discovered attack: one piece moves, and the one behind it attacks.",),
    "trapped": ("A piece that cannot get away is as good as lost when something cheaper attacks it.",),
    "defender": ("When the protector is gone, what it protected can be taken.",),
    "promotion": ("A pawn that reaches the last row may turn into a queen.",),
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
        "now alone lost|{Foe} can take {it}, and you cannot take back. What can {he} take it with?",
        "now alone lost|It is about {it}: nothing of yours can take back there. Which of {foe}'s pieces can reach {sq}?",
        "now alone lost line|{It} has no protector. Follow the row, the file and the diagonals from {sq}: which of {foe}'s pieces do you meet?",
        "now alone !lost|You can take {it}, and {foe} cannot take back. With which piece?",
        "now alone !lost|It is about {it}: {foe} has nothing to take back with there. Which of your pieces can reach {sq}?",
        "now !alone cheaper lost|{It} is protected, but something cheaper can take it. Which of {foe}'s pieces is that?",
        "now !alone cheaper lost|Something that is worth less than {it} attacks it. What attacks {sq}?",
        "now !alone cheaper !lost|{It} is protected, but something cheaper of yours can take it. Which piece is that?",
        "now !alone outnumbered|It is about {it}. List the pieces that can take on {sq}, then the ones that protect it. Which list is longer?",
        "now !alone outnumbered|Count on {sq}: how many of {Hs} pieces can take {it}, and how many protect it?",
        "now !alone !cheaper !outnumbered|Suppose {it} is taken. What could {V} take back with, and what comes after that?",
        "now !alone !cheaper !outnumbered|It is about {it}. Play it through on {sq}, one capture after the other: who is ahead when it stops?",
        "!now bare|Nothing protects {it}. It is not attacked yet, so how could {H} get at it?",
        "!now !bare|It is about {it}. It is not in danger yet. Which move of {Hs} would change that?",
        "!now bare|{It} has no protector. What could {H} do first, so that it can be taken after that?",
        "!now !bare|{It} looks safe now. What could {H} do first, so that it can be taken after that?",
        "held|{It} has only one protector. What could {H} do about that protector?",
    ),
    "fork": (
        "two now|One of {Hs} pieces can attack {them} with its next move. Which piece, and from which square?",
        "two now|{Them} can be attacked from one square. Which of {Hs} pieces can get there with its next move?",
        "two !now|After one move to prepare it, one of {Hs} pieces can attack {them} together. From which square?",
        "two !now|It is about {them}: after one more move, one piece can attack both. Where would it have to stand?",
        "two king check now|A check can hit {other} at the same time. Which of {Hs} pieces can give it?",
        "!two now|One of {Hs} pieces can attack {them} with one move. From which square?",
        "!two|Where would one of {Hs} pieces have to stand to attack {them} at the same time?",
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
    "now|It is {doer} that does it. Go through the squares it can reach: what does it attack from each of them?",
    "now check|It is {doer} that does it. Where can it give check, and what else does it attack from there?",
    "now|Watch {doer}. On which square would it do the most damage?",
    "!now|It starts with {doer}. Go through the squares it can reach: what does it do from each of them?",
    "!now|{Doer} begins. Where could it go, and what would be possible after that?",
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
    "one_taker far|The piece that takes on {sq} comes from far away. Go along the {way} from {sq} until you meet it. What is it?",
    "one_taker far|Look from {sq} along the {way}, further than the next few squares. Which of {Hs} pieces looks back at you?",
    "one_taker !far !beside !leaps|Look from {sq} along the {way}, only two squares. Which of {Hs} pieces can take there?",
    "one_taker !far !beside !leaps|The piece that takes on {sq} stands on the same {way}, two squares away. What is it?",
    "one_taker leaps|The piece that takes on {sq} does not come along a line, it jumps. What is it?",
    "one_taker leaps|Rows, files and diagonals do not help you here: it gets to {sq} with a jump. Which of {Hs} pieces can do that?",
    "one_taker beside|The piece that takes on {sq} stands on a square right beside it. What is it?",
    "one_taker beside|Look only at the squares around {sq}. Which of {Hs} pieces stands there and can take?",
    "!one_taker|{N_takers} of {Hs} pieces can take on {sq}. Which ones are they?",
    "!one_taker|{N_takers} of {Hs} pieces can take on {sq}. Name them. Which one would you use first if you were {him}?",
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
MATED_LATER: tuple[str, ...] = ("It ends in mate.", "In the end it is mate.", "There is no way out after that: it ends in mate.")
MATED: tuple[str, ...] = ("That ends the game.", "And that ends the game.", "And the game is over.")
LOST: tuple[str, ...] = ("After that you have {lost} less.", "When it is over, you have lost {lost}.", "That costs you {lost}.", "So you lose {lost}.", "In the end you have lost {lost}.", "The price is {lost}.")
GOT: tuple[str, ...] = ("After that {foe} {has} {got} less.", "When it is over, {foe} {has} lost {got}.", "That costs {foe} {got}.", "In the end {foe} {has} lost {got}.")
SWAPPED: tuple[str, ...] = ("You give {lost} there, and you get {got} for it.", "When it is over, you have given {lost} for {got}.", "That is {lost} of yours for {got}.", "You get {got} for {lost}.", "In the end you have swapped {lost} for {got}.", "So you give {lost} and get {got}.")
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
