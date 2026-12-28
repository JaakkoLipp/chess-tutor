"""The people you play against.

The regulars are a small chess club that meets on Thursdays. They know each other and talk about each other.
The visitors are the bosses: each one is very good at exactly one thing, and turns up when that thing is your weak spot.

`style` holds weights for the features in play.py. A weight nudges the choice between moves that people of this rating
really play (Maia-3); it never invents a move nobody would make. Ratings are Lichess ratings.
"""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class Person:
    id: str
    name: str
    rating: int
    he: str
    him: str
    his: str
    job: str
    line: str  # one sentence of character, shown under the name
    look: str  # for the portrait
    voice: str  # what the voice should sound like
    style: dict[str, float] = field(default_factory=dict)
    openings: tuple[str, ...] = ()  # preferred first moves, as SAN sequences from the start
    pace: float = 1.0  # how long they think, relative to normal
    attacks: str | None = None  # visitors only: the skill they test (see lessons/skills.py)

    @property
    def visitor(self) -> bool:
        return self.attacks is not None


SHE, HE, THEY = ("she", "her", "her"), ("he", "him", "his"), ("they", "them", "their")


def _p(id, name, rating, pronouns, job, line, look, voice, **kw) -> Person:
    return Person(id, name, rating, *pronouns, job, line, look, voice, **kw)


REGULARS = (
    _p("pekka", "Pekka", 620, HE, "retired tram driver", "If it's free, it's his. He has been wrong about what is free before.",
       "man of 71, round face, white moustache, flat cap, buttoned cardigan, delighted half-smile", "older man, slow, cheerful",
       style={"capture": 1.4, "greed": 1.2}, openings=("e4 e5 Nf3", "e4 e5 Bc4"), pace=0.8),
    _p("rosa", "Rosa", 740, SHE, "florist", "The queen comes out on move two. She has never apologised for it.",
       "woman of 45, dark curly hair tied up with a scarf, big earrings, chin raised, daring look", "woman, bright, quick",
       style={"queen_early": 1.8, "king_hunt": 0.9, "check": 0.6}, openings=("e4 e5 Qh5", "e4 e5 Bc4 Nc6 Qh5", "e4 c5 Qh5", "e4 e6 Qh5", "e4 d5 exd5 Qxd5", "d4 e5 dxe5 Qh4", "e4 e5 Nf3 Qf6"), pace=0.7),
    _p("tomasz", "Tomasz", 830, HE, "night nurse", "Sets small traps and looks out of the window while you walk into them.",
       "man of 34, tired friendly eyes, short beard, hooded jacket over a nurse's tunic, trying not to smile", "young man, low, dry",
       style={"threat": 1.2, "check": 0.5}, openings=("e4 e5 Nf3 Nc6 Bc4", "e4 c5"), pace=0.6),
    _p("ines", "Ines", 910, SHE, "architecture student", "Builds the same house every game and gets annoyed when you ring the bell.",
       "woman of 24, straight black fringe, round glasses, pencil behind the ear, precise and a little stern", "young woman, clear, exact",
       style={"trade": -1.2, "quiet": 1.1, "castle": 0.8}, openings=("d4 d5 Bf4", "d4 Nf6 Bf4"), pace=1.2),
    _p("kwame", "Kwame", 1000, HE, "baker", "Trades everything that can be traded, then out-walks you with his king.",
       "man of 52, bald, broad, flour on a dark apron, calm heavy-lidded gaze, arms folded", "man, deep, unhurried",
       style={"trade": 1.5, "king_walk": 0.6}, openings=("d4 d5 c4", "e4 e6"), pace=1.0),
    _p("birgit", "Birgit", 1120, SHE, "beekeeper", "Says a knight is just a bee with better manners.",
       "woman of 60, long grey plait, weathered face, canvas jacket, amused squint", "older woman, warm, slightly rough",
       style={"knight": 1.3, "outpost": 0.8}, openings=("Nf3 d5 g3", "e4 Nf6"), pace=1.1),
    _p("anton", "Anton", 1250, HE, "piano tuner", "Moves a pawn one square and waits for you to get nervous.",
       "man of 48, thin, long fingers near his chin, rollneck jumper, listening expression", "man, soft, careful",
       style={"small_step": 1.5, "quiet": 0.8, "capture": -0.6}, openings=("c4 e5", "d4 Nf6 c4"), pace=1.5),
    _p("leila", "Leila", 1400, SHE, "paramedic", "Gives you a pawn with a smile. The smile is the warning.",
       "woman of 38, short dark hair, leather jacket, scar through one eyebrow, bright alert eyes", "woman, confident, fast",
       style={"gambit": 1.3, "king_hunt": 1.2, "check": 0.4}, openings=("e4 e5 f4", "d4 d5 c4 e5"), pace=0.8),
    _p("sorin", "Sorin", 1600, HE, "taxi philosopher", "Asks what you dislike about your position, then plays that.",
       "man of 57, heavy eyebrows, unshaven, worn corduroy jacket, one raised eyebrow", "man, gravelly, ironic",
       style={"restrict": 6.0, "threat": 0.5}, openings=("e4 c6", "d4 Nf6 c4 g6"), pace=1.0),
    _p("mei", "Mei", 1850, SHE, "translator", "Has said eleven words since spring. Nine of them were 'check'.",
       "woman of 31, sleek black bob, high collar, perfectly neutral face, steady eyes", "woman, quiet, minimal",
       style={}, openings=("Nf3 d5 d4", "e4 e5 Nf3"), pace=1.2),
)

VISITORS = (
    _p("locksmith", "The Locksmith", 0, SHE, "locks and safes", "She does not chase your king. She locks the door and waits for a rook.",
       "woman of 55, silver hair pulled back, magnifier loupe on a cord, ring of old keys in her hand, patient smile", "woman, low, patient",
       style={"back": 1.8, "heavy_file": 1.0, "trade_minor": 0.8, "motif": 2.0}, attacks="backrank", pace=1.1),
    _p("magpie", "The Magpie", 0, HE, "second-hand dealer", "Anything you leave unattended is his by closing time.",
       "slim man of 40, black-and-white coat, slicked hair, several rings, head tilted like a bird, glittering eyes", "man, light, sly",
       style={"attack_loose": 1.6, "motif": 2.0}, attacks="loose", pace=0.7),
    _p("juggler", "The Juggler", 0, THEY, "street performer", "Always two things in the air. You can only catch one.",
       "person of 35, bowler hat, patched waistcoat, one hand open upwards, mischievous grin", "light, playful",
       style={"double": 1.6, "knight": 0.8, "motif": 2.2}, attacks="fork", pace=0.8),
    _p("tailor", "The Tailor", 0, HE, "alterations while you wait", "One long pin and your best piece stays exactly where it is.",
       "man of 66, half-moon glasses, measuring tape round the neck, pins between his lips, fastidious", "older man, thin, precise",
       style={"pins": 1.8, "pile": 0.6, "bishop": 0.4, "motif": 2.2}, attacks="pin", pace=1.2),
    _p("fencer", "The Fencer", 0, SHE, "fencing teacher", "One thrust through two targets. She only aims at the first.",
       "woman of 42, white high-collared jacket, hair in a tight bun, upright, cool level stare", "woman, crisp, cool",
       style={"skewers": 2.0, "in_line": 0.9, "line_piece": 0.5, "check": 0.5, "motif": 2.2}, attacks="skewer", pace=0.9),
    _p("whisperer", "The Whisperer", 0, SHE, "librarian, night shift", "Every quiet move of hers asks for something. She will not say it twice.",
       "woman of 50, pale, cardigan, finger near her lips, knowing eyes, hair in a loose knot", "woman, near a whisper",
       style={"threat": 1.6, "quiet": 0.6}, attacks="threats", pace=1.0),
    _p("accountant", "The Accountant", 0, HE, "books and audits", "Piles everything onto one square and asks if you have counted.",
       "man of 58, thin tie, sleeve garters, green eyeshade, tired exact look, pencil", "man, flat, exact",
       style={"pile": 1.8, "trade": -0.5, "motif": 1.4}, attacks="calculation", pace=1.1),
    _p("auctioneer", "The Auctioneer", 0, HE, "auction house", "Going once, going twice. He wants you to answer before you think.",
       "man of 47, loud checked suit, gavel in hand, leaning forward, mouth open mid-sentence", "man, fast, ringing",
       style={"bait": 1.6, "threat": 0.6, "motif": 1.0}, attacks="patience", pace=0.15),
    _p("gardener", "The Gardener", 0, SHE, "allotment no. 12", "Clears the board, plants one pawn, and has all afternoon.",
       "woman of 68, straw hat, earthy hands, sun-lined face, serene and stubborn", "older woman, gentle, slow",
       style={"trade": 1.4, "passed_pawn": 1.5}, attacks="endgame", pace=1.3),
)

EVERYONE = {p.id: p for p in REGULARS + VISITORS}
