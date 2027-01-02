"""What Maren may say about chess in general. Written by hand, so that it is true.

The language model knows a lot about chess and gets some of it wrong. So it only words what is here. A question that is not
covered gets an honest answer: she would rather look it up.
"""

from __future__ import annotations

import re
from dataclasses import dataclass


@dataclass(frozen=True)
class Entry:
    id: str
    words: str  # a pattern that finds it in what the student says
    text: str  # what is true about it
    more: tuple[str, ...] = ()  # other ways to say it. An entry with these is said word for word: it is about her, and nothing may be added
    ways: tuple[str, ...] = ()  # the same in other words, for the questions that come again and again
    exact: bool = False  # a rule of the game: said word for word, because half a rule is a wrong one


def _moves(piece: str) -> str:
    return rf"\bhow (?:does|do|can|is|may) (?:a |the |my |his )?(?:{piece})s? (?:\w+ )?(?:move|go|capture|take|jump|work)|\bhow (?:to|do i|can i) move (?:a |the |my )?(?:{piece})|\bhow (?:a|the) (?:{piece}) moves\b"


ENTRIES = (
    # hers
    Entry("favourite_opening", r"\byour favou?rite (?:\w+ )?(?:opening|defen[cs]e|gambit)\b|\b(?:what|which) opening do you (?:like|prefer|play|love)\b", "The Italian, for a lesson: both sides get their pieces out, and nothing is decided by move ten.",
          ("If a program may have one: the Italian. Everybody's pieces come out, and the middlegame is still ahead.",)),
    Entry("favourite_piece", r"\byour favou?rite (?:chess ?)?(?:piece|figure)\b|\b(?:what|which) piece do you (?:like|prefer|love)\b", "The knight. It does not care what stands in its way.",
          ("The knight. Everything else goes in a straight line.",)),
    Entry("favourite_player", r"\byour favou?rite (?:chess ?)?(?:player|grandmaster|champion|game)\b", "Capablanca. His games look simple, and that is the hard part.",
          ("For a lesson, Capablanca. You can say in one sentence what each of his moves is for.",)),
    # tactics
    Entry("fork", r"\bforks?\b|forking", "A fork is one piece attacking two things at the same time. The other side can only save one of them. Knights are famous for it because nothing can block a knight."),
    Entry("pin", r"\bpin(?:s|ned|ning)?\b", "A pin is when a piece cannot move, or should not, because something more valuable stands behind it on the same line. A piece pinned to its king is not allowed to move off that line."),
    Entry("skewer", r"skewer", "A skewer is a pin turned around: the valuable piece stands in front. It has to step aside, and the piece behind it is taken."),
    Entry("backrank", r"back[- ]?rank", "The back rank is the row where your king starts. If your own pawns shut the king in and no rook or queen guards the row, one check along it is mate. An open square for the king, or a rook that stays home, stops it."),
    Entry("discovered", r"discover", "A discovered attack happens when one piece steps aside and the piece behind it suddenly attacks something. If that something is the king, it is a discovered check, and the piece that moved can do what it likes."),
    Entry("out_of_check", r"\b(?:deal with|get out of|answer|stop|escape|respond to|react to) (?:the |a |my |his |her )?check\b(?! ?mate)", "There are three ways out of a check: the king moves away, something goes in between, or the piece that gives check is taken. If one of them works, the check is dealt with.", exact=True),
    Entry("double_check", r"double check", "In a double check two pieces give check at once. Blocking or taking one of them does not help; the king has to move."),
    Entry("loose", r"\bloose\b|\bhanging\b|undefended|unprotected|en prise", "A loose piece is one that nobody protects. Loose pieces are what most tactics live on, because an attack on them comes with a gain."),
    Entry("exchange", r"\bthe exchange\b|exchange up|exchange down", "Winning the exchange means getting a rook for a knight or a bishop."),
    Entry("sacrifice", r"sacrific", "A sacrifice gives up material on purpose for something else: an attack, a mate, time, or a better position. If you cannot say what you get, it is not a sacrifice, it is a gift."),
    Entry("zwischenzug", r"zwischenzug|in[- ]between move|intermezzo", "An in-between move is a move, often a check, that you play before the capture everybody expects."),
    # values and counting
    Entry("values", r"\bworth\b|\bvalues?\b|points?\b.*(?:piece|queen|rook)|how (?:much|many points)|\bcounts? (?:for )?more\b|\bmore than (?:a|one|two|three) (?:pawn|knight|bishop|rook)s?\b", "Roughly: a pawn is one, a knight or a bishop three, a rook five, a queen nine. They are only a guide; what a piece can do on this board matters more."),
    Entry("how_to_count", r"\bhow (?:do|to|should|can|would) (?:i |you |we |one )?count\b", "Count the attackers and the defenders of that square. Then go through it in order: who takes first, who takes back, each side with its cheapest piece first. Compare what is gone when the taking stops.", ways=(
            "Say it out loud, capture by capture: who takes, what it takes, who takes back. Each side begins with its cheapest piece. When nobody wants to take any more, see who has lost more.",
            "Two counts. First how many pieces of each side look at the square, then what they are worth. With as many defenders as attackers a piece is usually safe, unless a cheap piece attacks an expensive one.",
            "Tell it like a story: this one takes, that one takes back, this one takes again. After each step ask who is ahead, because either side may stop there.",
            "Put the pieces in line, the cheapest first, and let them take in turn. Keep a running score in pawns. If your side is behind at the point where you have to stop, do not start.",
            "Stay with one square. Who can take there, and what is each of them worth? Then play it through in your head with the cheapest first, until one side would rather not go on.",
          ), exact=True),
    Entry("counting", r"how (?:do|to|should) (?:i|you) count|attackers|defenders", "On a square where pieces will be traded, count the attackers and the defenders, and look at the values: who takes first, who takes back, who is left. With as many defenders as attackers a piece is usually safe, unless a cheap piece attacks an expensive one."),
    Entry("trade_or_not", r"\b(?:should|shall|good|bad|better|when|is it|do i|do you|does it|must)\b.*\b(?:trad|swap|exchang)\w*\b.*\b(?:ahead|winning|better|behind|losing|worse|(?:up|down) (?:a|an|material|in))\b", "When you are ahead, yes: the fewer pieces there are, the more your extra one counts. When you are behind, keep the pieces on.", ways=(
            "If you have more than the other side, trade. If you have less, do not. And trade pieces before pawns, because you need a pawn at the end.",
            "Ahead, yes. Each trade makes your extra piece weigh more. Behind, no: you need something left to make trouble with.",
            "Imagine the board with everything traded but your extra piece. That is why you trade when you are ahead, and why you do not when it is the other side's.",
            "With more, trade. With less, keep things complicated. And when it is level, look for a trade that gets rid of your worst piece or their best one.",
            "The side that has more wants an empty board, the side that has less wants a full one. So ahead, yes, and pieces rather than pawns.",
            "It depends on who has the extra piece. If it is you, every fair trade brings you closer to an ending that nearly wins itself. If it is them, leave the pieces where they are.",
          ), exact=True),
    Entry("trade", r"\btrad(?:e|es|ing)\b|swap", "When you are ahead, yes: the fewer pieces there are, the more your extra one counts. It also helps when you are being attacked. When you are behind, or when you are the one who attacks, keep the pieces on."),
    Entry("ahead", r"\b(?:i'?m|i am|when|if|being)\b.{0,14}\b(?:ahead|winning|up a)\b|\bconvert\b|\b(?:won|winning) position\b|\bwith an extra (?:piece|pawn|queen|rook|knight|bishop)\b", "When you are ahead, nothing has to happen quickly. Look first at what the other side can still do to you, trade pieces when you can, and then bring a pawn to the other end."),
    Entry("behind", r"\b(?:i'?m|i am|when|if|being)\b.{0,14}\b(?:behind|losing|worse|down a)\b|\blost position\b", "When you are behind, keep the pieces on and keep asking questions: checks, threats, things that can go wrong. At this level games turn round all the time, as long as the other side has to think."),
    Entry("blunder", r"\bblunder\w*\b.*\b(?:stop|avoid|less|how|why|check)\b|\b(?:stop|avoid|how|prevent)\b.*\b(?:blunder\w*|hang(?:ing)? (?:my )?pieces|losing (?:my )?pieces|careless\w*|oversights?)\b|\bblunder check\b", "Two looks before you let go of a piece. First at the square it lands on: who can take it there? Then at the square it leaves: what was it protecting? Most accidents happen in one of these two places.", ways=(
            "Two questions before you let go of a piece: who can take it where it lands, and what did it guard where it stood? That catches most of them.",
            "First find your move, then ask what the other side would take after it, and only then play it. It costs five seconds.",
          ), exact=True),
    Entry("attacking", r"\bhow\b.*\battack\b.*\bkings?\b|\bhow\b.*\bking'?s? attack\b|\battack (?:the|a|his|her) (?:castled )?king\b.*\bhow\b", "Count helpers: bring more pieces to his king than he has around it. Open a line for them, with a pawn if you must, and keep your own king safe before you start. A queen alone is not an attack."),
    Entry("resigning", r"\b(?:should|when)\b.*\bresign\w*\b|\bresigning\b", "At your level, seldom. A queen behind is not lost against somebody who loses queens as well. Resign when you no longer want to look at it, and not before."),
    # rules
    Entry("knight_moves", _moves("knight|horse"), "Two squares straight and one to the side, like the letter L. It is the only piece that jumps over others, and it always lands on the other colour.", exact=True),
    Entry("bishop_moves", _moves("bishop"), "Diagonally, as far as the way is clear. So it stays on its colour for the whole game.", exact=True),
    Entry("rook_moves", _moves("rook|tower"), "Straight, forwards, backwards or sideways, as far as the way is clear.", exact=True),
    Entry("queen_moves", _moves("queen"), "Straight or diagonally, as far as the way is clear. A rook and a bishop in one.", exact=True),
    Entry("king_moves", _moves("king"), "One square in any direction, never onto a square that is attacked. And once in a game it may castle.", exact=True),
    Entry("pawn_moves", _moves("pawn"), "One square forwards, or two from where it starts. It takes diagonally, one square ahead, and it never goes back.", exact=True),
    Entry("check", r"\bwhat(?:'s| is| does)? (?:a |it |being )?(?:in )?check(?: mean)?\W*$", "Check means that the king is attacked. You must deal with it at once: take the attacker, put something in between, or move the king.", exact=True),
    Entry("mate", r"\bwhat(?:'s| is| does)? (?:a )?(?:check)?mate(?: mean)?\W*$|\bhow (?:do|can|does) (?:i|you|one|we|a game) (?:win|end)(?: (?:a|the|this) (?:game|match)(?: of chess)?| at chess| in chess)?\W*$", "Checkmate: the king is attacked, and nothing gets him out of it. Then the game is over.", exact=True),
    Entry("always_castle", r"\b(?:always|really|ever) (?:have to |need to |want to |should )?castle\b|\bwhy (?:do|should|would) (?:i|we|people|you|one) (?:\w+ )?castle\b|\bdo (?:i|you|we) (?:\w+ )?(?:have|need) to castle\b|\bwhat is castling (?:good )?for\b|\bwhy (?:is|should|does|would) castl\w+\b|\bwhy castle\b|\bcastling (?:good|useful|important)\b", "Nearly always, and early. In the middle the king is in everybody's way, and the rook in the corner does nothing. When the queens are gone it matters less.", exact=True, ways=(
        "You do not have to. But a king in the middle is easy to get at while the queens are on, and castling brings a rook into the game as well.",)),
    Entry("for_beginners", r"\b(?:good|ok|okay|easy|hard|right|too (?:hard|difficult)) for (?:a |an? absolute )?(?:beginners?|me|my level|someone like me)\b|\bat my level\b", "At your level every opening is fine that puts a pawn in the centre and brings the pieces out. Take one and stay with it for a while.", exact=True),
    Entry("castling", r"castl", "You castle by moving the king two squares towards a rook, and the rook lands on the other side of it. Neither may have moved before, nothing may stand between them, and the king may not be in check, pass through an attacked square, or land on one."),
    Entry("en_passant", r"en passant|passant", "If a pawn moves two squares and lands right next to your pawn, you may take it as if it had moved only one. You may do that only on the very next move."),
    Entry("promotion", r"promot", "A pawn that reaches the last rank becomes a queen, a rook, a bishop or a knight, whatever you choose. You can have several queens."),
    Entry("stalemate", r"stalemate", "Stalemate means the side to move has no legal move and is not in check. The game is a draw, however much material the other side has."),
    Entry("draws", r"\bdraws?\b|repetition|fifty", "A game is drawn by stalemate, by agreement, when the same position comes up three times, after fifty moves by each side without a capture or a pawn move, or when neither side has enough pieces left to mate."),
    Entry("notation", r"notation|\b[a-h][1-8]\b.*\bmean|\bwhat does [kqrbn]?[a-h]?x?[a-h][1-8]\b|\bhow (?:do i|to) read (?:the )?moves\b", "Files are the letters a to h from White's left to right, ranks are the numbers one to eight from White's side. K, Q, R, B and N stand for king, queen, rook, bishop and knight; a pawn move is just the square."),
    # thinking
    Entry("think", r"how (?:do|should|to) (?:i|you)? ?think|what should i (?:look|think)|thought process|calculate|calculat", "Start with the other side: what does their last move want? Then look at checks, captures and threats, yours and theirs. Pick two or three moves worth thinking about, follow each until nothing can be taken any more, and look once more at the whole board before you let go."),
    Entry("cct", r"checks,? captures", "Checks, captures, threats: look at these first, in that order, for both sides. They are the moves that force something, so they are the ones that hurt."),
    Entry("no_plan", r"\b(?:what|how)\b.*\b(?:don'?t|do not|no|without|haven'?t|can'?t (?:find|think of|see|make))\b.{0,20}\b(?:plan|idea what to (?:do|play))\b|\bwhat\b.*\b(?:don'?t|do not) know what to (?:do|play)\b", "Then look for your worst piece, the one that does the least, and find it a better square. That is a plan, and a good one most of the time.", ways=(
            "Ask each of your pieces what it is doing. The one without an answer gets a better square. That is a plan.",
            "Then do small useful things: a knight nearer to the middle, a rook on an open file, an escape square for the king. A plan often turns up on the way.",
            "Look at the board from the other side and ask what they would like to do next. Then make that harder for them. Nobody will call it brilliant, but it works.",
            "Find a pawn of theirs that no other pawn protects, and point two pieces at it. Now you have something to do.",
            "Three questions: is my king safe, is every piece in the game, is there an open file for a rook? The first no tells you what to do.",
          ), exact=True),
    Entry("plan", r"\bplans?\b|don'?t know what to do|no idea what to do", "When nothing is being attacked, look for your worst piece and find it a better square. That is a plan, and a good one most of the time."),
    Entry("time", r"time (?:trouble|control)|how long should i|clock|blitz|bullet|rapid", "At your level slower games teach more. Fifteen minutes with a few seconds per move is a good length: enough time to look at the reply before every move."),
    Entry("improve", r"get better|improve|practi[cs]e|study|train", "Three things help most at this level: play slower games, look at your own mistakes afterwards, and solve easy puzzles often rather than hard ones rarely."),
    Entry("books", r"\bbooks?\b", "Logical Chess, Move by Move, by Irving Chernev: he explains every single move of whole games. And Bobby Fischer Teaches Chess, if you want to see more mates.", exact=True, ways=(
        "One that explains every move: Logical Chess by Irving Chernev. For mating patterns, Bobby Fischer Teaches Chess.",)),
    Entry("greatest", r"\b(?:best|greatest|strongest)\b.*\b(?:ever|of all time|in the world|in history)\b|\bwho is the best (?:chess )?player\b", "People will argue about that as long as there are chessboards. Kasparov, Fischer and Carlsen are named most often. Take the one whose games you can follow.", exact=True),
    Entry("tilt", r"tilt|losing streak|keep losing", "After two losses in a row, stop. The third game is played by your anger, and it plays badly."),
    # openings
    Entry("first_move", r"\b(?:best|good) (?:first|opening|starting) move\b|\bfirst move\b.*\b(?:best|good|play)\b|\bwhat should i (?:play|open with|start with) (?:first|as white|on move one)\b", "One of the two pawns in the middle, two squares forward. It takes a place in the centre and lets a bishop out in the same move.", ways=(
            "King's pawn or queen's pawn, two squares. Both take room in the middle and open the way for a bishop.",
            "Begin in the middle: one of the two centre pawns, two squares forward. Neither of them is wrong.",
          ), exact=True),
    Entry("fianchetto", r"fianch?et+o", "A fianchetto is a bishop next to the corner: the knight's pawn goes one square forward and the bishop takes its place. From there it looks along the longest diagonal.", exact=True),
    Entry("play_black", r"\b(?:what|which|good|best|easy|simple|recommend\w*|suggest\w*)\b.*\b(?:opening|defen[cs]e|play)s?\b.*\b(?:as|with|for) black\b|\b(?:as|with|for) black\b.*\b(?:what|which|good|best|easy|simple)\b.*\b(?:opening|defen[cs]e|play)", "With Black, answer the king's pawn with yours, to e5, and the queen's pawn with yours, to d5. Then knights, bishops, castle. You need nothing more for a long time.", ways=(
            "Meet the king's pawn with your king's pawn, and the queen's pawn with your queen's pawn. Then bring out the knights and bishops and castle. That will do for a long time.",
            "Take your share of the middle: e5 against the king's pawn, d5 against the queen's pawn. Then the pieces come out and the king goes to safety. The names can wait.",
          ), exact=True),
    Entry("play_white", r"\b(?:what|which) openings? (?:should|could|can|do|would|must) (?:i|you|we)\b|\b(?:good|best|easy|easiest|simple) openings?\b|\b(?:recommend|suggest)\w*\b.*\bopenings?\b|\bopenings? (?:to|should i) (?:learn|play)\b", "The Italian, for now: king's pawn two squares, knight to f3, bishop to c4, then castle. Every move does something, and there is little to learn by heart.", ways=(
            "King's pawn two squares, then knight to f3, bishop to c4, and castle. It is called the Italian, and it is enough for a long time.",
            "Try the Italian. King's pawn, king's knight, king's bishop to c4, castle: four moves, and your king is safe and two pieces are out.",
            "One you do not have to learn by heart. Pawn to e4, knight to f3, bishop to c4, and castle: that is the Italian, and you will understand every move of it.",
            "Take the Italian. The pawn goes to e4, the knight to f3 looks at the middle, the bishop on c4 looks at f7, and then the king goes to safety.",
            "Something simple, and the same one for a while: pawn to e4, knight to f3, bishop to c4, castle. That is the Italian, and soon you will know the middlegames that come out of it.",
            "The Italian would suit you now. King's pawn, king's knight, bishop to c4, king into the corner. Play it ten times before you judge it.",
          ), exact=True),
    Entry("opening", r"\bopenings?\b|first moves|start the game", "In the opening put a pawn in the centre, bring out knights and bishops, castle, and connect the rooks. Move each piece once if you can, and leave the queen at home for a while."),
    Entry("center", r"cent(?:er|re)", "The centre is the four squares in the middle: d4, e4, d5 and e5. Pieces that stand there, or look at it, reach both sides of the board quickly."),
    Entry("development", r"develop", "Development means bringing your pieces from their first squares to places where they do something. A piece at home does not take part in the game."),
    Entry("queen_early", r"queen (?:out )?early|early queen", "A queen that comes out early gets chased by smaller pieces, and each chase gives the other side a free developing move. People do it because it wins quickly against anyone who does not look at what she attacks.", exact=True),
    Entry("italian", r"italian", "The Italian game starts with king's pawn two squares on both sides, knights out to f3 and c6, and White's bishop to c4, where it looks at f7."),
    Entry("scholars", r"scholar|four[- ]move mate|4 move mate", "Scholar's mate is an early attack on f7 with White's queen and the bishop on c4. Black's queen on e7 protects f7 against both of them. After that White's queen is out too early, and Black's pieces come out while she runs."),
    Entry("fried_liver", r"fried liver", "The Fried Liver is White's knight going to g5 against f7, with the bishop on c4 behind it. When Black's knight has taken back on d5, White takes on f7 with the knight and pulls the king out. Black avoids it by moving the attacked knight to a5 instead of taking back."),
    Entry("spanish", r"ruy lopez|spanish", "The Spanish starts like the Italian, but White's bishop goes one square further, to b5, and looks at the knight that protects e5."),
    Entry("scandinavian", r"scandinavian|center[- ]counter", "The Scandinavian is Black answering pawn to e4 with the pawn to d5 at once. When the queen takes back on d5, White brings a knight to c3 and wins a move by attacking her."),
    Entry("queens_gambit", r"queen'?s gambit", "The Queen's Gambit is White's pawn to d4 and then the pawn to c4. If Black takes it, White gets the centre and usually wins the pawn back."),
    Entry("london", r"\blondon\b", "The London system is White's pawn to d4 with the bishop to f4, a pawn on e3 and a knight on f3. It is easy to learn because White plays nearly the same moves against everything."),
    Entry("sicilian", r"sicilian", "The Sicilian is Black answering king's pawn to e4 with the pawn to c5. It fights for d4 from the side and leads to uneven positions."),
    Entry("french", r"french defen", "The French is Black answering pawn to e4 with the pawn to e6, and then pawn to d5. It is solid; the bishop on c8 is the piece to worry about."),
    Entry("caro", r"caro", "The Caro-Kann is Black answering pawn to e4 with the pawn to c6, and then pawn to d5. It is solid, and the bishop on c8 usually gets out."),
    Entry("gambit", r"gambit", "A gambit offers a pawn in the opening for quick development. The simple answer is often to take it, develop, and give the pawn back at a good moment."),
    # middlegame
    Entry("open_file", r"open file|\bfiles?\b", "An open file is a column without pawns. Rooks belong there, because it is their way into the other camp."),
    Entry("weak_square", r"weak square|\bholes?\b|outpost", "A weak square is one that your pawns can no longer protect. If an enemy piece settles there, only pieces can chase it away."),
    Entry("bishop_pair", r"bishop pair|two bishops", "Two bishops together cover both colours. They get stronger when the board opens up."),
    Entry("bad_bishop", r"bad bishop|good bishop", "A bishop is called bad when its own pawns stand on its colour and shut it in."),
    Entry("bishop_knight", r"bishop or (?:a )?knight|knight or (?:a )?bishop|better.*(?:bishop|knight)", "Neither is better by itself. Bishops like open boards and play on both sides, knights like closed positions and good squares in the centre."),
    Entry("king_safety", r"king safe|safety", "Keep the pawns in front of a castled king where they are unless you must move them. Every pawn step there leaves a square behind that it no longer protects."),
    Entry("luft", r"\bluft\b", "Luft is German for air. In chess it means a pawn move in front of your castled king that gives it a square to escape to, so the back rank cannot kill it."),
    Entry("tempo", r"tempo", "A tempo is one move's worth of time. You win one when you develop a piece and attack something at once, because the other side has to answer."),
    Entry("overloaded", r"overload\w*", "A piece is overloaded when it has to protect two things at once. Take one of them, and it can no longer look after the other.", exact=True),
    Entry("battery", r"\bbattery\b", "A battery is two pieces behind each other on the same line, such as queen and bishop, both looking at the same square.", exact=True),
    Entry("minor", r"\b(?:minor|major|heavy|light) pieces?\b", "Knights and bishops are the minor pieces, rooks and queens the major ones.", exact=True),
    Entry("wings", r"\b(?:king|queen)[- ]?side\b.*\b(?:mean|what|which)\b|\b(?:what|which|where)\b.*\b(?:king|queen)[- ]?side\b", "The kingside is the half of the board where the kings start, files e to h. The queenside is the other half, files a to d.", exact=True),
    Entry("tactics", r"\bwhat\b.*\b(?:tactics?|strategy|strategic|positional)\b|\bdifference between tactics\b", "Tactics are short runs of moves that force something: a piece is won, or the king is caught. Strategy is slower: better squares, a safer king, weaker pawns on the other side.", exact=True),
    Entry("doubled", r"doubled pawns?", "Doubled pawns stand behind each other on the same file. They cannot protect each other, and the front one is in the way of the other.", exact=True),
    Entry("isolated", r"isolated pawns?|\bisolani\b", "An isolated pawn has no pawn of its own on the files next to it. So only pieces can protect it, and the square in front of it is a good place for an enemy knight.", exact=True),
    Entry("initiative", r"initiative", "You have the initiative when you make the threats and the other side answers them."),
    Entry("passed_pawn", r"passed pawn|passer", "A passed pawn has no enemy pawn in front of it, on its own file or the ones next to it. It wants to run; the best piece to stop it is a knight or a king."),
    # endgame
    Entry("zugzwang", r"zugzwang", "Zugzwang means that you have to move, and every move makes things worse. It happens mostly in endings, when few pieces are left.", exact=True),
    Entry("perpetual", r"perpetual", "Perpetual check means that one side gives check again and again and the king cannot escape. The game ends in a draw. It saves many lost games.", exact=True),
    Entry("smothered", r"smothered", "A smothered mate is a mate by a knight against a king whose own pieces take away all its squares.", exact=True),
    Entry("endgame", r"endgame|end game", "In the endgame the king becomes a strong piece. Bring it to the centre, push your passed pawns, and put rooks behind them."),
    Entry("opposition", r"opposition", "Two kings are in opposition when they face each other with one square between them. The side that does not have to move is the one who holds it, because the other king must give way."),
    Entry("kq_mate", r"mate with (?:a |the )?(?:king and )?queen|queen mate", "To mate with king and queen: put the queen a knight's move away from the lonely king and follow it to the edge, then bring your own king close and give mate. Look out for stalemate."),
    Entry("kr_mate", r"mate with (?:a |the )?(?:king and )?rook|rook mate|ladder", "To mate with king and rook: cut the king off with the rook, bring your king opposite to it, and check from the side when the kings face each other. That drives it back one row at a time."),
    Entry("pawn_pushes", r"\bpush(?:ing)? (?:my |the |your )?pawns?\b", "A pawn cannot go back, and the squares it has passed are no longer protected by it. Push in the centre early, leave the pawns in front of your castled king alone, and push a passed pawn in the endgame.", exact=True),
    Entry("under_attack", r"\b(?:defend|stop|beat|handle) (?:against )?(?:an? |the )?early attack", "An early attack usually aims at one square with two pieces. Protect that square once more, or swap one of the attackers off. When nothing falls, the attacker has pieces standing about, and you have yours in the game.", exact=True),
    Entry("how_far", r"\bhow (?:many moves|far) (?:ahead|deep)\b", "My move, the answer, and my move after that: three steps are enough for most positions at your level. Seeing those every time is worth more than seeing ten now and then.", exact=True),
    Entry("take_back", r"\balways (?:take|recapture) back\b|\balways recapture\b", "Mostly yes, but not without looking. There may be a check or a bigger capture first, and it matters which piece takes back.", exact=True),
    # this app and me
    Entry("scale", r"\b(?:lichess|chess\.?com|fide|uscf)\b[^.?!]*\b(?:or|number|rating|scale|level|points?|elo)\b[^.?!]*\?|\b(?:what|which) (?:scale|site|kind of (?:rating|number))\b|\bwhat (?:does|is|do you mean (?:by|with)) (?:that |this |the |a |your )?(?:number|\d{3,4})\b|\bwhere (?:does|did|do you get) (?:that|the|this) (?:number|\d{3,4})\b",
          "That number is my own estimate. I compare your moves with what people of each level play on Lichess, so it is closest to a Lichess rating. On Chess.com the same player usually has a lower number.",
          ("It is an estimate of mine, from your moves. It goes by the scale of Lichess. On Chess.com the numbers at your level are usually lower.",), exact=True),
    Entry("rating", r"\belo\b|rating|my level", "A rating only compares you with the people you play. It goes up and down by a hundred points without meaning anything."),
    Entry("maren", r"\b(?:who|what) are you(?: (?:exactly|really|actually|anyway))?(?:\W*$|[?.!,]| and\b)|\bare you (?:an? |even |really |actually )*(?:ai|real|human|person|bot|robot|machine|computer|program|software|alive|chatgpt|gpt|engine|stockfish)\b|\byour name\b|\b(?:talking|speaking) to an? (?:ai|real|human|person|bot|machine|computer)\b",
          "No person, no. I am a program with a drawn face and a voice, and I run on your computer. An engine checks what is true on the board, and I may not tell you anything it cannot confirm.",
          ("I am Maren, and I am software. The chess I tell you has been checked by an engine first, and what I remember of you is written in the notebook.",
           "A program, if that is what you are asking. The board is real, your moves are real, and an engine looks over my shoulder.")),
    Entry("biography", r"\bhow old are you\b|\bhow long have you (?:been|taught|played)\b|\bwhere (?:are you from|do you (?:live|come from)|did you learn)\b|\bdo you (?:have (?:any )?(?:kids|children|a (?:husband|wife|family|cat|dog|life))|sleep|eat|get tired|play (?:chess )?yourself)\b|\byour (?:own )?(?:age|life|family|past|childhood|rating|elo)\b|\bwho taught you\b",
          "There is no life story behind me, I am a program. What I can tell you about is your chess.",
          ("I have no age and no trophies. I am a program that has read every game you played here.",
           "Nothing to tell there. I am software, and I started with you.")),
    Entry("memory", r"do you remember|what do you know about me|forget", "I remember your games, the mistakes we talked about and what you told me. You can read all of it in the notebook, and cross out what you do not like."),
)


def about_her(text: str) -> bool:
    """Do they ask who or what she is? That gets an honest answer, whatever else is going on."""
    return any(e.more for e in find(text, 1))


_ASKS = re.compile(r"\?\s*$|^\W*(?:(?:and|but|so|ok|okay|hm+|um+|well|wait|sorry|maren)\b\W*)*(?:what|how|why|when|which|who|where|is|are|do|does|did|can|could|should|shall|would|will|may|explain|tell|teach|show|remind|define)\b", re.I)
_REFERS = re.compile(r"\b(?:what|how|why)\b.{0,12}\b(?:that|it|this|those|they|them)\b", re.I)


_NEAREST = {"type": "object", "additionalProperties": False, "required": ["id"], "properties": {"id": {"type": "string"}}}
_PICKS = """A chess student has asked a question. Below are the only answers there are, each with its id.
Reply with the id of the answer that really answers the question, or with "none". An answer about a related topic that leaves the question open is "none".
A question about this very position, a move in it, or who stands better is always "none".

"""


async def nearest(llm, text: str) -> Entry | None:
    """The same question in other words: "why does she bring her queen out so soon?" The model only says which of these texts
    answers it. What the student gets to hear is the text."""
    if not llm.ready or len(text.split()) < 3:
        return None
    out = await llm.json(_PICKS + "\n".join(f"{e.id}: {e.text[:150]}" for e in ENTRIES if not e.more), text, _NEAREST, max_tokens=20)
    return next((e for e in ENTRIES if out and e.id == out["id"] and not e.more), None)


def find(text: str, limit: int = 2) -> list[Entry]:
    """What they ask about. When there is a question in it, the word has to be in the question: "What would he play... I'd grab
    the pawn, that's my level of strategy" does not ask what strategy is. "You said fork. What is that?" does."""
    low = text.lower().replace("’", "'")
    said = re.split(r"(?<=[.?!\u2026])\s+", low)
    asks = [i for i, s in enumerate(said) if _ASKS.search(s)]
    if asks:
        points_back = max((i for i in asks if _REFERS.search(said[i])), default=None)
        low = " ".join(said[i] for i in asks) if points_back is None else " ".join(said[: points_back + 1])  # what comes after the question is not what it is about
    return [e for e in ENTRIES if re.search(e.words, low)][:limit]
