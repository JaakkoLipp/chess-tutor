"""What the opponents say across the board. Written by hand, and never about the position, so nothing here can be false.

Keys: hello (sitting down), table (a visitor has set up a position; it has been checked to be level), took (they have won a piece), ouch (they have lost one), won, lost, drawn (from their side).
"""

from __future__ import annotations

import random

from luft.store.db import Store
from luft.store.memory import number, record

LINES: dict[str, dict[str, tuple[str, ...]]] = {
    "pekka": {
        "hello": ("I brought my own cushion. Shall we?", "Forty years on the number six tram, and I still can't sit still.", "If it's free, I'm having it. You have been warned."),
        "took": ("Oh, was that yours?", "Finders keepers."), "ouch": ("Well. It looked free from here.", "My wife says the same about bargains."),
        "won": ("Last stop, everybody out. Good game.", "I'll be telling this one at the depot."), "lost": ("Fair and square. Same time Thursday?", "I should have stayed on the tram."), "drawn": ("Nobody pays, then. Coffee?",)},
    "rosa": {
        "hello": ("I hope you like surprises before breakfast.", "No, I don't do quiet games. Life is short.", "I sold the last lilies for this. Make it worth it."),
        "took": ("Mine now.", "You weren't using it."), "ouch": ("Fine. I have other flowers.", "Rude. Good, but rude."),
        "won": ("See? You have to ask loudly.", "I'll wrap that one up for you."), "lost": ("I regret nothing.", "She always comes home late, my queen. Again?"), "drawn": ("A draw is just a game that lost its nerve. One more?",)},
    "tomasz": {
        "hello": ("Don't mind me, I've been up since yesterday.", "Quiet night so far. Let's keep it that way.", "I play slowly when I'm awake. So, not today."),
        "took": ("There we go.", "I was wondering when you'd see that."), "ouch": ("Huh. That one woke me up.", "Noted. In very small letters."),
        "won": ("Sleep well.", "You walked in all by yourself. They always do."), "lost": ("Patient discharged. Well played.", "That's what I get for looking out of the window."), "drawn": ("Stable condition on both sides.",)},
    "ines": {
        "hello": ("I have a plan. It's the same one as last time.", "Please don't ring the bell before the roof is on.", "Everything goes in its place first. Then we talk."),
        "took": ("That wasn't load-bearing, I hope.", "Thank you. That was in the way."), "ouch": ("That was not in the drawing.", "I need a new pencil."),
        "won": ("Built to code.", "Solid. I like solid."), "lost": ("The foundations were fine. It was the rest.", "I'll redraw it. Tomorrow?"), "drawn": ("Two houses, both standing. I can live with that.",)},
    "kwame": {
        "hello": ("The dough is resting. We have time.", "I trade things. It's nothing personal.", "Up since three. Be gentle, or don't."),
        "took": ("Good weight, that one.", "Straight into the basket."), "ouch": ("You burn one tray, you bake another.", "Hm. That one goes on my account."),
        "won": ("Slow oven, good bread.", "A long walk, but we got there."), "lost": ("Well kneaded. I mean it.", "You kept your pieces on. I don't like it when people do that."), "drawn": ("Half a loaf each.",)},
    "birgit": {
        "hello": ("Move slowly and nobody gets stung.", "The bees say hello. They say it a lot.", "My knights are in a mood today."),
        "took": ("Honey tax.", "You put your hand in the hive."), "ouch": ("Ah. I've had worse, usually on the nose.", "That stung."),
        "won": ("You waved your arms. Never wave your arms.", "The hive wins in the end."), "lost": ("You stood quite still. Good beekeeper.", "I'll go and tell the bees. They like to know."), "drawn": ("Everybody back in the box.",)},
    "anton": {
        "hello": ("Listen first. Then play.", "There is no hurry. There never was.", "I tuned three pianos today. One of them forgave me."),
        "took": ("Slightly flat, that square.", "Quietly does it."), "ouch": ("Oh. A wrong note, and it was mine.", "That string was old anyway."),
        "won": ("You got nervous. It's the silence that does it.", "A long, soft pedal."), "lost": ("You heard something I didn't.", "Beautifully in tune, that."), "drawn": ("It resolved. That's enough.",)},
    "leila": {
        "hello": ("I'm on call. If I run, it isn't you.", "Take the pawn. Go on.", "Let's do this at speed."),
        "took": ("Clear!", "That's coming with me."), "ouch": ("I've had smaller scratches from bigger people.", "Good reflexes."),
        "won": ("You were stable for quite a while.", "I did say take the pawn."), "lost": ("You kept a cool head. That's most of it.", "Right. Now I need a better plan than courage."), "drawn": ("Both breathing. Good outcome.",)},
    "sorin": {
        "hello": ("Where to?", "Tell me what you don't like. I'll see what I can do.", "Every opening is a road. Most of them are being repaired."),
        "took": ("The meter is running.", "That was a toll."), "ouch": ("Traffic.", "A philosopher would call that a lesson. I call it annoying."),
        "won": ("You had the right of way, and you stopped.", "Here we are. Mind the step."), "lost": ("You drove. I was only a passenger.", "I missed the turning. Happens at my age."), "drawn": ("We went round the block. It was a nice block.",)},
    "mei": {
        "hello": ("Hello.", "Ready.", "Your move, or mine?"), "took": ("Yes.",), "ouch": ("Hm.", "Good."),
        "won": ("Thank you.", "Again, some time."), "lost": ("You played well.", "I will think about this one."), "drawn": ("Correct.",)},
    "locksmith": {
        "table": ("I've set up my own. It's level, and my rooks are both in the house.", "We start here. Both of my rooks are on, and nobody is better."),
        "hello": ("I only look at the back door. Do go on.", "People buy the big lock and leave the window open. Let's see about you.", "I'm patient. Doors are, too."),
        "took": ("Click.",), "ouch": ("Good lock.",), "won": ("The back door. It's always the back door.",), "lost": ("You had a window open for him. Clever.", "I'll put my tools away."), "drawn": ("Locked on both sides.",)},
    "magpie": {
        "table": ("I've brought a table of my own. It's level, and not very tidy.", "Somebody left these lying about. It's level, you may check."),
        "hello": ("Lovely things you have here. All looked after, are they?", "Don't mind me. Just browsing.", "I'll take whatever nobody's holding."),
        "took": ("Going spare, was it?", "Shiny."), "ouch": ("Hey. I had that in my pocket.",), "won": ("Closing time. Pleasure doing business.",), "lost": ("Everything nailed down. No fun at all.",), "drawn": ("I leave as I came. Nearly.",)},
    "juggler": {
        "table": ("We start in the middle, with everything still in the air. It's level.", "My own set-up. Nobody is ahead. Yet."),
        "hello": ("Watch my left hand. Or the right one. Up to you.", "Two things in the air, always. That's the trick, and I've just told you.", "Catch!"),
        "took": ("You caught the other one!",), "ouch": ("Dropped it.",), "won": ("And that's the show.",), "lost": ("You kept your eye on both. Nobody does that.",), "drawn": ("Everything landed. A miracle.",)},
    "tailor": {
        "table": ("I've laid it out for you already. It is level.", "We begin in the middle of the cloth. Nobody is better."),
        "hello": ("Do hold still. It won't hurt.", "One pin and it all stays in place.", "Let me take your measurements."),
        "took": ("A small alteration.",), "ouch": ("I seem to have pricked my finger.",), "won": ("A perfect fit.",), "lost": ("You simply wouldn't stand still.",), "drawn": ("We shall need a second fitting.",)},
    "fencer": {
        "table": ("My own piste, if you don't mind. Long lines, and level.", "We start where the lines are. It is level."),
        "hello": ("On guard. I shall aim at the one in front.", "Straight lines. I'm very fond of straight lines.", "Whenever you're ready."),
        "took": ("Touché.",), "ouch": ("A hit. I acknowledge it.",), "won": ("Through and through.",), "lost": ("You stepped off the line. Well done.",), "drawn": ("Honours are even.",)},
    "whisperer": {
        "table": ("We begin at my chapter. It is level.", "This is where I stopped reading. Nobody is better."),
        "hello": ("Shh. I only say things once.", "Everything I do means something. That's all I'll tell you.", "It's a reading room. Read."),
        "took": ("I did mention it.",), "ouch": ("You were listening.",), "won": ("It was all written down.",), "lost": ("You heard every word. How nice.",), "drawn": ("Closing quietly.",)},
    "accountant": {
        "table": ("I've opened the books in the middle. The account is level.", "A running account. It balances, for now."),
        "hello": ("I trust you've counted.", "Let us see whether the numbers agree.", "Everything adds up in the end. For one of us."),
        "took": ("Entered in the books.",), "ouch": ("An unexpected expense.",), "won": ("It was one short, you see. On your side.",), "lost": ("I have checked it twice. You counted correctly.",), "drawn": ("The books balance.",)},
    "auctioneer": {
        "table": ("Lot number one, already opened! Level, going once!", "We start in the middle, saves time! It's level!"),
        "hello": ("Quick now, quick, who'll start me off?", "Going fast today! Everything must go!", "Don't think, bid!"),
        "took": ("Sold!",), "ouch": ("Withdrawn, withdrawn!",), "won": ("Gone! To the gentleman with the hammer.",), "lost": ("You simply sat there and thought. It's very bad for business.",), "drawn": ("No sale today.",)},
    "gardener": {
        "table": ("I've cleared most of it already. It is level.", "The beds are nearly empty. Nobody is better, and I've got all afternoon."),
        "hello": ("I only need one of them to come up.", "Let's clear the beds first, shall we?", "I've got all afternoon."),
        "took": ("Weeding.",), "ouch": ("Slugs.",), "won": ("Look at that. It flowered.",), "lost": ("You pulled it up early. Quite right.",), "drawn": ("Bare ground. Next spring, then.",)},
}


def line(store: Store, person: str, event: str, rng: random.Random) -> str | None:
    """Something they have not said lately. None when all of it is still in the air."""
    recent = store.recent(person, 12)
    options = [x for x in LINES.get(person, {}).get(event, ()) if x not in recent]
    return rng.choice(options) if options else None


def hello(store: Store, person: str, rng: random.Random, table: bool = False) -> str | None:
    """When you have met before, sometimes they remember how it stands between you. The numbers are looked up."""
    if table:
        return line(store, person, "table", rng)
    if (r := record(store, person)) and rng.random() < 0.4:
        you, me = r.data["won"], r.data["lost"]
        if you + me >= 2 and person != "mei":
            return f"{number(me).capitalize()} to {number(you)} for me so far. Just saying." if me > you else f"{number(you).capitalize()} to {number(me)} for you. That can't stay like this." if you > me else f"{number(you).capitalize()} each. Then this one decides."
    return line(store, person, "hello", rng)
