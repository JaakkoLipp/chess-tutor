"""Maren without a language model: lines written by hand, filled in by code.

Some moments never need a model: the pieces are back, your sentence is in the notebook. Those lines come from here at once.
The others are used when there is no model, when it is slow, or when what it wrote did not pass the checks twice. So they
have to sound like her too. Placeholders: {Move} and {move} in words, {piece}, {foe}, {he}, {him}, {his}.

What comes round in every game has to be plain: a joke in the same place every day is a tic, however many versions of it
there are. Lines that begin with ~ are dry or have an image in them; pick() lets one through once in a while.
"""

from __future__ import annotations

import re
from functools import lru_cache

from luft.board import hints
from luft.tutor import style
from luft.tutor.spoken import agree

LINES: dict[str, tuple[str, ...]] = {
    # The first question of a talk. It says nothing about what the move was worth.
    "ask": (
        "{Move}. What did you want from it?",
        "{Move}. How did you get there?",
        "{Move}. What was the thought behind it?",
        "What was the idea?",
        "What did you have in mind there?",
        "How did you come to that one?",
        "Can you talk me through that one?",
        "How did you choose that one?",
        "What did you see that made you play {move}?",
        "What were you trying to do there?",
        "What did you think about before that move?",
        "What did you think the position needed?",
        "Which other move was in the running, and why did this one win?",
        "Can you walk me through it, from the first thing that caught your eye?",
        "What did you like about {move}?",
        "What can you tell me about {move}?",
        "What was the first thing you noticed before you moved?",
        "In one sentence, what is that move for?",
        "What did you see there?",
    ),
    "ask_now": (  # as well, while the game is going on
        "Before {foe} answers: what was the idea behind {move}?",
        "One question before {foe} moves: what was that for?",
        "If everything goes your way, what happens next?",
        "What do you expect {foe} to play now?",
        "I would like to hear the thinking before {foe} answers. Why there?",
        "What is the next move you have in mind?",
        "Where do you want to go from here?",
        "{Foe} is still thinking. What do you hope {he} plays?",
        "~How sure are you about {move}? Say it now, before you look again.",
    ),
    "ask_later": (  # and when the two of them look back
        "Do you remember the idea behind {move}?",
        "What did you expect {foe} to play here?",
        "If everything had gone your way, what was the next move going to be?",
        "{Move}. What was going through your head?",
        "How sure were you about {move}?",
        "Here you played {move}. What was it for?",
        "Back to {move}. What were you after?",
        "What was the plan at this point?",
        "What did you see in {move} at the time?",
    ),
    # The same about a move that has a character of its own.
    "ask_takes": (
        "You took on {square}. What did you have in mind?",
        "You took the {taken}. What did you expect {foe} to do?",
        "What made you take on {square}?",
        "Was taking on {square} the plan all along, or did it come up just now?",
        "You took the {taken}. How did you decide that?",
        "The {taken} is off the board. What comes next?",
        "What did you look at before you took on {square}?",
        "Why the {taken}, and why now?",
        "What did you see in taking on {square}?",
        "Was it the {taken} you were after, or something behind it?",
        "You took on {square}. What do you want to do next?",
    ),
    "ask_check": (
        "Check. What did you see after it?",
        "You gave check. What was the next move going to be?",
        "What was the check for?",
        "A check. What did you hope for?",
        "You gave check with the {piece}. What did you expect {foe} to do?",
        "Where did you want the king to go?",
        "Where does the check lead, as you see it?",
        "What do you do once the king has answered?",
        "Check with the {piece}. How did you come to it?",
    ),
    "ask_promotes": (
        "The pawn is through. What did you expect {foe} to do then?",
        "You promoted. What was the plan from there?",
        "What comes after the promotion, as you see it?",
        "A pawn at the end of its road. What were you thinking just then?",
    ),
    "ask_pawn": (
        "Why that pawn, and why now?",
        "What does the pawn do for you on {square}?",
        "A pawn does not go back. What was this one for?",
        "What is the pawn on {square} there to do?",
        "You moved the pawn to {square}. What was the reason?",
        "What does the pawn on {square} change, as you see it?",
        "You pushed a pawn. Which square did you have your eye on?",
        "What does your position get from the pawn on {square}?",
        "Which piece of yours likes that pawn on {square}?",
    ),
    "ask_queen": (
        "The queen to {square}. What is she after there?",
        "What made {square} the right square for the queen?",
        "Where was the queen going to go from {square}?",
        "What does the queen see from {square}?",
        "You moved the queen. What was she going to do next?",
        "What is the queen's job on {square}?",
        "Why the queen, and not one of the smaller pieces?",
        "Did the queen want to get to {square}, or away from where she was?",
        "The queen moves to {square}. What did you see there?",
    ),
    "ask_back": (
        "The {piece} goes back to {square}. Why?",
        "What made you bring the {piece} back to {square}?",
        "You pulled the {piece} back. What was the reason?",
        "What did you not like about the {piece}'s old square?",
        "What was the {piece} getting away from?",
        "Back to {square} with the {piece}. What comes after that?",
    ),
    "ask_castles": (
        "You castled. Why now?",
        "What made you castle at this point?",
        "You castled. What did you look at before that?",
        "What did you want the king to get away from?",
        "You castled. What is the rook going to do now?",
        "The king is over on {square} now. What did you like about that side?",
    ),
    "ask_out": (
        "The {piece} comes out. Why to {square}, and not somewhere else?",
        "What is the {piece} going to do on {square}?",
        "You brought out the {piece}. What comes after that?",
        "What made you choose {square} for the {piece}?",
        "Why the {piece} first, and not another piece?",
        "The {piece} joins the game on {square}. What is it going to do there?",
        "What was the {piece} going to do next?",
    ),
    "ask_king": (
        "Why did you move the king?",
        "What does the king want on {square}?",
        "The king to {square}. What was the reason?",
        "Where is the king going?",
        "A king move. What did you see that asked for one?",
        "Did the king want to get to {square}, or away from where it was?",
    ),
    "ask_in_check": (
        "You were in check. Which ways out did you see?",
        "There was a check to answer. How did you choose?",
        "You had to do something about the check. What did you look at?",
        "Check, and you had to answer. Why this way?",
        "How many ways out of the check did you see?",
        "Which other answer to the check did you think about?",
    ),
    "ask_piece": (
        "What did you want with the {piece} on {square}?",
        "The {piece} to {square}. What does it do there?",
        "Why the {piece}, and why to {square}?",
        "What do you like about {square} for the {piece}?",
        "What is the {piece} going to do from {square}?",
        "What can the {piece} do now that it could not do before?",
        "What is the {piece}'s job on {square}?",
        "You moved the {piece}. Was it about the old square or the new one?",
        "What did you see for the {piece} on {square}?",
        "The {piece} goes to {square}. What happens next, if you have your way?",
        "What was the {piece} missing on its old square?",
    ),
    # They have noticed something by themselves, before she has asked about it.
    "noticed_striker": (
        "The {piece}, yes. What can you see from {square} with {foe}'s eyes?",
        "Then look at that {piece} now. Where can that {piece} go?",
        "That {piece} is the one to look at. What does {foe} do with it?",
        "Good that you mention the {piece}. What can {foe} do with it now?",
        "And now that you have seen the {piece}: what happens next?",
    ),
    "noticed_bare": (  # they see that nothing protects it
        "Nothing protects the {target} now, that is right. Who can take it?",
        "The {target} is on its own now, yes. Which of {foe}'s pieces gets there?",
    ),
    "noticed_bare_before": (  # the same, and they believe that something used to
        "Nothing protects the {target}, that is right. Nothing did before your move, either. Who can take it?",
        "The {target} stands alone, yes, and it did before you moved. Which of {foe}'s pieces gets there?",
    ),
    "noticed_guard": (
        "The {piece} was guarding the {target}, yes. Who gets to the {target} now?",
        "Yes, that was the {piece}'s job. What can {foe} do to the {target} now?",
        "It was, until this move. So what happens to the {target}?",
        "That is just what the {piece} did there. Who takes the {target} now?",
    ),
    # What the next move has to do. Ways, and no move: which one works is theirs to find.
    "now_mate": (
        "That has to be stopped before anything else: give your king a free square, put something in between, or take the attacker. What do you play?",
        "Your move has to deal with the mate first. Can your king get a way out, or can you protect the square where it happens?",
    ),
    "now_into": (
        "So {land} is not a safe square for your {mover}. Before you let go of a piece, ask who can take it there. What do you play instead?",
        "Before a piece lands anywhere, look at who is aiming at that square. What do you play instead?",
    ),
    "now_into_guard": (
        "So the {taken} was not free. Before you take something, ask what protects it. What do you play instead?",
        "A capture is only free when nothing can take back. What do you play instead?",
    ),
    "now_left": (
        "So your {mover} was needed on {start}. Find a move after which your {victim} still has a protector, or bring your {victim} to safety first.",
        "Before a piece leaves its square, ask what it is protecting there. What can you play without leaving your {victim} alone?",
    ),
    "now_opened": (
        "So your {mover} was closing a line. Before a piece moves, look at what stands behind it. What do you play instead?",
        "When a piece steps off a line, something else can come through. What do you play instead?",
    ),
    "now_before": (
        "The threat was there before your move, so your move has to answer it. Here you can {ways}. What do you choose?",
        "Deal with the threat first. What works here: {ways}. What do you play?",
    ),
    "now_two": (
        "Your move has to prevent that: cover the square it comes from, or move one of the two out of the way in time. What do you play?",
        "When two things can be hit at once, act before it happens: bring one of them to safety, or guard that square. What do you play?",
    ),
    "now_any": (
        "Find a move after which {foe} cannot do that any more. What do you play?",
        "So look for another move, and check it before you play it: can {foe} still do that afterwards?",
    ),
    "again": (
        "Your move.",
        "Your turn again.",
        "Try again.",
        "Go ahead.",
        "It is your move again.",
        "What would you play now?",
        "The pieces are back. Your move.",
        "This is where you had the choice. What would you play now?",
        "Choose again.",
        "This is the position before your move. What would you play?",
        "Another try. What is it going to be?",
        "Back to where it was. What do you play?",
        "So, what else is there?",
        "Take your time. Your move.",
        "The board is as it was. What now?",
        "You have the move again.",
        "Which move do you like now?",
        "Now find a better one.",
        "And what would you play instead?",
        "~In a tournament you could not take it back. Here you can.",
    ),
    "takeback": (
        "Taken back. What would {foe} like to do here? Then move.",
        "The pieces are back. Look at {his} side first this time, then at yours.",
        "Done. Look at every piece {he} could move, then choose.",
        "Taken back. Before the next one: what is {foe} up to?",
        "As you like. This time, start with what {he} wants.",
        "What would {foe} play here, if it were {his} turn right now? Answer that first, then move.",
        "The move is off the board. Which of {his} pieces is looking your way?",
        "Back it goes. {His} pieces first, then yours.",
        "Taken back. What was {foe}'s last move for?",
        "There, as before. Which of your pieces would {he} like to have?",
        "~It never happened. Now sit in {foe}'s chair for a moment before you move.",
    ),
    "found": (
        "Yes.",
        "That is it.",
        "Right.",
        "You see it.",
        "That is the one.",
        "Yes, that is it.",
        "Right, that is it.",
    ),
    "found_foe": (  # the same, for a move of the other side
        "Yes, that is what {foe} plays.",
        "And that is what {foe} plays.",
        "That is {foe}'s move, yes.",
    ),
    "found_move": (  # their better move is the very one, and they have said themselves what it does
        "That is the move.",
        "That is the one I had in mind.",
        "That is the move I meant.",
        "Yes, that is the move I was waiting for.",
    ),
    # They have named the move, or shown it: then the nod can name it, too.
    "found_takes": (
        "Yes, the {piece}.",
        "The {piece}, yes.",
        "On {square}, yes.",
        "{Piece} takes {square}, yes.",
        "Yes, {piece} takes {square}.",
    ),
    "found_victim": (  # they have named what falls
        "Yes, the {victim} on {square}.",
        "The {victim}, yes.",
    ),
    "found_goes": (
        "{Piece} to {square}, yes.",
        "Yes, {piece} to {square}.",
        "To {square}, yes.",
        "Yes, the {piece}.",
    ),
    "found_check": (
        "Yes, and it comes with check.",
        "Yes, with check.",
        "{Piece} to {square}, with check. Yes.",
    ),
    "found_mate": (
        "Yes, and that is mate.",
        "That is mate, yes.",
        "Yes. That move ends the game.",
    ),
    "found_asked": (  # the answer came as a question: "his bishop can take it, right?"
        "Yes.",
        "Yes, that is right.",
        "Yes, that is the move.",
        "Right.",
        "Yes, {he} can.",
        "That is it, yes.",
    ),
    "no_gain": ("You do not win anything there, though.", "It does not win you a piece, though.", "That is not a gain for you, though.", "The gain is not yours, though."),
    "found_theirs": (  # "my queen goes to a8", and it is the other side's queen that does it
        "{Foe}'s {piece}, yes.",
        "Yes, {foe}'s {piece}.",
        "It is {foe}'s {piece} that does it, yes.",
        "Yes, and it is {foe}'s {piece}, not yours.",
    ),
    "not_safe": (  # "my rook is fine, isn't it?"
        "It is not, I am afraid.",
        "It looks fine, and it is not.",
        "No. Something can take it.",
        "Not quite. Somebody is after it.",
        "I would worry about it.",
    ),
    "found_guess": (  # "maybe her knight?"
        "Yes, the {piece}.",
        "The {piece}, yes.",
        "Yes, it is the {piece}.",
        "The {piece} it is.",
        "Good guess. It is the {piece}.",
        "It is the {piece}, right.",
    ),
    "first_thought": (  # "her knight? No, that does not feel right"
        "Your first thought was the right one.",
        "You had it, and then you let go of it again.",
        "That was right before you took it back.",
        "Your first guess was right.",
    ),
    "not_there_yet": (  # "the pawn on d5!", and it is still on d7
        "It is not on {square} yet, but that is where it goes.",
        "There is none on {square} yet. That is where it goes.",
        "Not there yet, but {square} is the square.",
    ),
    "show_soon": (  # "just show me": one more question, and she has heard them
        "One more question, and then I will show you.",
        "I will show you in a moment. One question first.",
        "You will get to see it. Have one more look first.",
        "One more look, and then I play it out for you.",
        "If this one does not help, I will show you.",
    ),
    "stands_elsewhere": (  # "the bishop on d7 takes it": it is the bishop, and it is on c8
        "It stands on {square}, though, not on {wrong}.",
        "It comes from {square}, not from {wrong}.",
        "It is on {square}, by the way. There is none on {wrong}.",
    ),
    "no_more_questions": (  # "why are we going in circles?"
        "All right, no more questions. This is what I mean.",
        "Then I will stop asking and show you.",
        "That was one question too many. I will show you.",
        "Enough asked. Look.",
    ),
    "why_ask_hint": (  # "why does it matter what he takes with?"
        "Because that is where the move goes wrong.",
        "Because it is the very thing the move allows.",
        "Because whoever sees that does not play the move.",
        "Because the answer is what comes next on the board.",
    ),
    "free_way": (  # "what stands in the way of your pawn?" "The one on e6", and e6 is empty
        "{fact} So what could you do there?",
        "Look again. {fact} And what does that allow you?",
        "{fact} What does that tell you?",
    ),
    "not_this": (  # two guesses for a move of their own: one is not on the board any more, and the other is not it
        "Not the {piece}.",
        "It is not the {piece}.",
        "I do not mean the {piece}.",
    ),
    "it_stands": (  # they know which piece it is, and not where it stands
        "It stands on {square}.",
        "It is the one on {square}.",
        "On {square}, that is where it stands.",
    ),
    "found_half": (  # the right move, and something else in the sentence is not right
        "The {piece} takes it, yes.",
        "Yes, the {piece} can take it.",
        "Right, the {piece} takes.",
        "It is the {piece}, yes.",
        "With the {piece}, yes.",
    ),
    "found_half_move": (
        "It is the {piece}, yes.",
        "Yes, the {piece} is the one.",
        "Right, the {piece} does it.",
    ),
    "instead": (  # the position is theirs again, and they are still talking about the first move
        "So what do you play instead?",
        "What would you play, then?",
        "Then look for a better one.",
        "And what do you play now?",
        "Which move would you rather play?",
        "Now find something else for that move.",
        "So your move has to be another one.",
        "What is your new move?",
    ),
    "not_for_free": (  # they think that nothing can take back
        "Not quite for nothing, though.",
        "It is not hanging, though.",
        "There is something to take back with, though.",
    ),
    "found_alone": (  # before anybody has asked for it
        "Yes, and you saw that without me.",
        "That is it, and I had not even asked.",
        "Yes. You found that yourself.",
        "Right, and nobody had to show you.",
        "You have just seen it yourself.",
        "~I had a hint ready for that one. It keeps.",
    ),
    "found_yours": (  # a chance of their own, and they know now what it was
        "Yes. Play it.",
        "That is it. Go ahead.",
        "That is the one. Put it on the board.",
        "You see it. Play it.",
        "Right. Then play it.",
    ),
    "found_yours_half": (  # the right move, and something else in the sentence is not there
        "The {piece} does belong on {square}, though. Play it.",
        "But {square} is right for the {piece}. Put it there.",
        "Still, {square} is the right square for the {piece}. Play it.",
    ),
    # Her second question, and they own up to it. She says it back in fewer words, and does not judge it.
    "so_attacked_alone": ("So the {piece} went alone.", "Just the {piece}, then.", "The {piece} and nobody behind it, then."),
    "so_one_move_threat": ("So the threat was all of it.", "The threat, then, but not yet the move after it.", "So it was one threat, but no next move."),
    "so_traded_without_reason": ("So the trade was there, and you made it.", "You could trade, so you did.", "No particular reason, then."),
    "so_moved_the_guard": ("So the old square did not come up.", "You had your eyes on the new square, then.", "So its old job did not come up."),
    "so_ignored_last_move": ("So {foe}'s last move went past you.", "You were busy with your own plan, then.", "So what {foe} had just done did not come up."),
    "so_relaxed_when_winning": ("So it looked won to you.", "You felt safe, then.", "So you were sure of it already."),
    "so_rushed_after_setback": ("So the moves before were still in your head.", "Part of you was still back there, then.", "Then you were still busy with what had gone wrong."),
    "so_grabbed_material": ("So it was there, and you took it.", "You saw something to take, then.", "It looked free, then."),
    "so_automatic_recapture": ("So taking back came by itself.", "The hand took back first, then.", "Taking back was the only thing on your mind, then."),
    "resume": (
        "Then we play on. We can talk about it later.",
        "Go on, then. We talk about it after the game.",
        "Fine. Play on.",
        "Then it stands. Your game.",
        "As you wish. Play on.",
        "We will leave it there for now.",
        "Then we go on, and come back to it afterwards.",
        "~I will sit on my hands.",
        "~It stays. Remind me afterwards, or I will remind you.",
        "~Then it stands. I am curious how it goes.",
    ),
    "harmless": (
        "{That}, and it does not hurt you. Keep looking.",
        "{He} could do that, and you would be fine. There is something else.",
        "If {he} plays that, nothing happens to you. What else could {he} do?",
        "{That}: that does not hurt you. Look for a move that does.",
        "{That}, and nothing comes of it. There is another move.",
        "{That}: nothing to be afraid of. What else is there?",
        "~{That}, and you are still standing. Look for one that knocks you over.",
        "~You would sleep well after that one. Look for the other.",
    ),
    "harmless_first": (  # the reply they had expected, before she has said that anything is wrong with their move
        "{That}: that one does not hurt you. Something else does.",
        "If {he} plays that, you are fine. {He} has a better one.",
        "You are ready for that one, then. {Foe} has a move you are not ready for.",
        "That one you survive. {He} has something better, though.",
        "{That}: that would suit you. What if {he} does not play it?",
        "That is the answer you hoped for. Look for one you would not like.",
    ),
    "harmless_because": (
        "{That}? {Why} Go on looking.",
        "Not that one. {Why}",
        "{Why} So it must be something else.",
        "{Why} So that one is no danger. What else is there?",
        "Let {him}. {Why}",
    ),
    "weaker": (
        "{That}, and you would not like it. But {he} has something stronger.",
        "{That}: a good move for {him}, and there is a better one.",
        "{That}: that would cost you something. {He} has a move that costs you more.",
        "{That}: that hurts, but there is a move that hurts more.",
        "{He} could play that, but {he} can do better still.",
        "~That one stings. There is another one that bites.",
    ),
    "simple": (
        "I have taken away everything that does not matter here. {Who} to move: which move is it?",
        "Fewer pieces, same idea. What is the move for {who}?",
        "I have taken some pieces off. {Who} to move.",
        "The same position with fewer pieces. {Who} to move. What is it?",
        "~This is what is left when the noise is gone. Which move does {who} have?",
        "~The same position, with the crowd sent home. {Who} to move. What is it?",
    ),
    "simple_yours": (
        "I have taken away everything that does not matter here. It is your move. Which one?",
        "Fewer pieces, same idea. What do you have here?",
        "I have taken some pieces off. It is your move.",
        "The same position with fewer pieces. What do you play?",
        "~This is what is left when the noise is gone. Which move is in there for you?",
        "~The same position, with the crowd sent home. What do you play?",
    ),
    "example": (
        "Same idea, fewer pieces, and you take {who}'s side for a moment. What do you play?",
        "A small position with the same idea. What is the move for {who}?",
        "Leave your game for a minute. In this small one, find the move for {who}.",
        "~The same idea, and nothing else on the board to distract you. {Who} to move.",
    ),
    "example_yours": (
        "Same idea, fewer pieces. It is your move.",
        "A small position with the same idea. What do you play?",
        "Leave your game for a minute. In this small one, find your move.",
        "~The same idea, and nothing else on the board to distract you. Your move.",
    ),
    "simple_found": (
        "Yes. Here is your own position again. Where is the same idea in it?",
        "Yes. Now with all the pieces back: can you see it here too?",
        "That is the idea. The full board is back. Find it once more.",
        "Yes. Your own position is back, and the same idea works there. Where?",
    ),
    "stuck": (
        "Then we take it more slowly.",
        "No hurry. One thing at a time.",
        "Let me make it smaller.",
    ),
    "care": (
        "Leave the pieces alone for a moment. The clock is not running.",
        "We can stop here, or do one easy thing and then stop. You choose.",
        "Lean back. The position will still be there in a minute.",
    ),
    "goal": (
        "Good to know what we are working for. I will hold you to it, gently.",
        "Then that is what we work for.",
        "Agreed. That is the goal, then.",
        "~That goes on the first page.",
    ),
    "quiet": (
        "I can do that. I will only speak up when it matters.",
        "Quiet it is.",
    ),
    "chat": (
        "Tell me more about that.",
        "How do you mean that?",
        "Mm. Go on.",
    ),
    "why": (
        "What did you look at this time?",
        "How did you find it?",
        "What did you check before you moved?",
        "Why this one, and not the first?",
        "What was different this time?",
        "What does this one do that the other one did not?",
        "What told you that this one is safe?",
        "Where did you look first this time?",
        "What made you change your mind?",
        "What did you see this time?",
        "What did you rule out before you played it?",
        "How did you get from the first move to this one?",
        "What did you ask yourself this time?",
        "What does this move have that the first one did not have?",
        "What did you look at before you let go of the piece?",
        "How do you know that this one holds?",
        "Which of {foe}'s pieces did you look at this time?",
        "What did you do differently?",
        "~If a friend wanted to play {move} there, what would you tell them to check?",
    ),
    "kept": (
        "Good to hear it in your words.",
        "I will come back to that.",
        "That is worth keeping.",
        "Keep that.",
        "~One day I will quote that back to you.",
        "~I am writing that down exactly as you said it.",
        "~Keep that sentence. I have.",
        "~That is worth more coming from you than from me.",
    ),
    "not_from_today": (
        "That one is not what we worked on. Today it was {what}. Once more: before you move, what do you look at from now on?",
        "I do not think the positions showed us that. They were about {what}. What do you want to check before your next move?",
    ),
    "here_is_yours": (
        "Here is one of yours, {when}, against {foe}. You played {move}.",
        "This was you, {when}, against {foe}. You played {move}.",
    ),
    "explained": ("Now you. Ready?", "Shall we try it?", "Now a few positions. Ready?"),
    "no_move_from_me": (
        "I will not pick your move for you, but I can tell you where to look.",
        "The move is yours to find. I will show you where to look.",
        "No move from me while you are playing. But here is where I would look.",
    ),
    "in_other_words": ("In other words:", "Put differently:", "Another way to say it:"),
    "his_last": ("{What} What do you do about it?", "{What} Does your next move have to deal with that?"),
    "own_sentence": (
        "Then that is your sentence.",
        "That one goes home with you.",
        "I have written it down the way you said it.",
        "Then I will hold you to it.",
        "~I could not have said it for you.",
        "~It is short enough to fit into a pocket.",
    ),
    # -- a lesson: where we left off --
    "recap_sentence": (
        "Last time you took this home: \"{Quote}\". Did it come up since?",
        "Your sentence from last time was: \"{Quote}\". Did you think of it in a game?",
        "\"{Quote}\", you wrote last time. Did you catch yourself doing it?",
    ),
    "recap_recall": (
        "You took a sentence home last time. Do you still have it?",
        "What was the sentence you took home last time?",
        "Last time you put the lesson into one sentence. Can you still say it?",
    ),
    "recap_lent": (
        "Last time I lent you a sentence: \"{Quote}\". Did you use it?",
        "You went home with a sentence of mine: \"{Quote}\". Did you think of it?",
    ),
    "recap_open": (
        "What did you notice in your games since last time?",
        "You have played since. What did you notice about yourself?",
    ),
    "recap_idle": (
        "What has stayed with you from last time?",
        "What do you still know from the last lesson?",
    ),
    "recall_yes": ("That is the one.", "You have it.", "Yes, that was it.", "You have kept it."),
    "recall_near": ("That is in it. The whole of it was: \"{Quote}\".", "Nearly. You said: \"{Quote}\".", "Part of it, yes. It went: \"{Quote}\"."),
    "recall_no": ("It was this one: \"{Quote}\".", "You said: \"{Quote}\". Now you have it again.", "Here it is: \"{Quote}\". Take it along once more."),
    "it_did": ("Then keep it.", "Then it has earned its place.", "Then it is yours by now."),
    "it_did_not": ("It takes a few weeks before that comes by itself.", "Then we take it along once more.", "That is normal. It comes with the games."),
    "noted": ("I have written that down.", "I will remember that.", "I have made a note of it."),
    "change_plan": ("Then I change my plan.", "Then that comes first today.", "I had something else in mind. Yours is better."),
    "noted_it": ("That is on my list now: {what}. It gets a lesson of its own.", "I have put that down for one of the next lessons: {what}."),
    # -- what today is about --
    "today": ("Today is about {what}.", "Today we work on {what}.", "The subject today: {what}."),
    "today_same": ("And that is what today is about: {what}.", "Then we think alike. Today is about {what}.", "That is just what I have for you today: {what}."),
    "today_again": ("The same subject as last time, on purpose: {what}.", "We stay with {what}. One more round.", "Once more, because it pays: {what}."),
    "lesson_choose": ("Shall we start with a position from your own games, or with something new?", "What first: a position of your own, or something new?", "One of your own positions first, or a new one?"),
    "lesson_ready": ("Shall we?", "Ready?", "Are you ready?"),
    # -- the end of it --
    "lesson_all": ("All {n} at the first try.", "{Right} of {n}, and each at the first try."),
    "lesson_some": ("{Right} of {n} at the first try.", "You had {right} of the {n} at the first try."),
    "lesson_none": ("None of them at the first try. Then it was the right subject.", "Not one at the first try. That is why we practise it."),
    "own_words": (
        "Now you: one sentence, starting with \"When\", about what you will do differently.",
        "Put today into one sentence for me. It starts with \"When\".",
        "What do you take home? One sentence, starting with \"When\".",
        "Before you get your homework: one sentence of your own, starting with \"When\".",
    ),
    "homework_is": ("For next time: {task}", "Your homework: {task}", "The homework is small: {task}", "Take this with you: {task}"),
    "look_at_it": ("I will ask you about it.", "The next lesson begins with it.", "We start with it when you come back."),
    "sounds_right": ("Then we know where to begin.", "Then we have a plan.", "Then that is settled."),
    "sounds_wrong": ("Then show me. That is what the next games are for.", "Then prove me wrong in the next games. I would like that.", "It was only one evening. We will see more of it."),
    "goodbye": (
        "Off you go.",
        "Until then.",
        "That is enough for one day.",
        "See you across the board.",
        "Come back when you feel like it.",
        "See you next time.",
        "~Now put the kettle on.",
        "~Go and do something else for a while. It sinks in better that way.",
        "~Mind the step on your way out.",
        "~That will do. Go and eat something.",
        "~Take the thought with you and leave the pieces here.",
        "~Let it settle.",
    ),
    "lend": (
        "Then take mine until you have a better one. {Habit}",
        "I will lend you a sentence. {Habit}",
        "No sentence yet? Here is one of mine. {Habit}",
        "Here is one you can borrow. {Habit}",
    ),
    # They have a part of the answer. She says which part is right, and asks for the rest.
    "half_guard": (  # the piece that holds everything together
        "The {piece}, yes. Everything hangs on that one.",
        "Yes, the {piece}. Without it nothing holds.",
        "Right, the {piece} is what holds it together.",
        "The {piece} is the one, yes.",
    ),
    "how_away": (
        "How could {foe} get it out of the way?", "What could make it leave its place?", "And how does {foe} get rid of it?", "What happens to it if {foe} takes something?",
    ),
    "half_falls": (  # what is lost in the end, once nothing holds it any more
        "In the end the {piece} falls, yes.",
        "The {piece} is what falls in the end, yes.",
        "It ends with the {piece}, yes.",
    ),
    "what_holds": (
        "But what keeps it safe at the moment?", "So which of your pieces is looking after it?", "What is holding it now?", "What protects it, and what else does that piece have to do?",
    ),
    "taken_again": (  # they say it themselves: something takes there once more
        "Something takes your {piece} there, yes.",
        "Yes, and then the {piece} is taken as well.",
        "And there goes the {piece}, yes.",
    ),
    "half_target": (
        "Your {piece}, yes.",
        "Yes, it is about the {piece}.",
        "Right, the {piece}.",
        "The {piece} it is.",
        "Yes. Your {piece}.",
        "You are looking at the right piece.",
        "The {piece}, yes.",
    ),
    # "I just take back with the pawn."
    "back_where": ("Take back where? Put your finger on the square.", "On which square would that be?", "Which square are we talking about?", "Where would the taking happen? Point at it."),
    "back_no": (
        "Show me that {piece}. None of yours can take on {square}.", "With which {piece}? I see none of yours that reaches {square}.",
        "Look for that {piece} again. No {piece} of yours can take on {square}. What happens then?", "No {piece} of yours reaches {square}. So what is your answer when {foe} takes?",
        "I have looked for that {piece}. None of yours can take on {square}. What is left?",
    ),
    "back_none": (
        "With what? Nothing of yours can take on {square}.", "Which piece would do it? I see none of yours that reaches {square}.",
        "I have looked for the piece that does it. Nothing of yours can take on {square}.", "Try it: which of your pieces reaches {square}? I find none.",
    ),
    "back_nothing": ("Nothing, that is so. And who takes it?", "Right, nothing of yours can. Who does {foe} take it with?", "So it would be gone. Which piece takes it?", "Nothing can, yes. Now who comes to take it?"),
    "back_could": ("You could, with the {other}. And after that, who has more?", "There is something: your {other}. Is that enough?", "Your {other} can. What have you got when the taking is over?"),
    "back_next": ("Your {piece} can, yes. And what can {foe} take after that?", "True, the {piece} takes back. What does {foe} take next?", "Yes, with the {piece}. Then it is {foe}'s move again. What is there to take?"),
    "back_then": ("Your {piece} can. And what can {foe} do to it there?", "Yes, with the {piece}. And who of {foe}'s can take after that?", "The {piece} can, and then it stands on {square}. Who is looking at it there?"),
    "back_other_then": ("Not with a {piece}. Your {other} can, and then who takes that?", "No {piece} of yours reaches {square}, but your {other} does. And what can {foe} do to it there?"),
    "not_yours": ("The {piece} on {square} is {foe}'s.", "Look again: the {piece} on {square} is not yours.", "That {piece} on {square} belongs to {foe}."),
    "is_yours": ("The {piece} on {square} is yours.", "Look again: that {piece} on {square} is your own.", "That {piece} on {square} belongs to you."),
    "back_other": (
        "Not with a {piece}. Your {other} can. And when the taking is over, who has more?", "No {piece} of yours reaches {square}, but your {other} does. Now count what each side has given.",
    ),
    "back_held": (  # it protects the square now, and it will be gone when it comes to that
        "The {piece} can, as long as it is there. What could {foe} do about that {piece}?",
        "As things stand, yes, with the {piece}. And if something happens to that {piece} first?",
        "Your {piece} holds it at the moment. How could {foe} change that?",
    ),
    "back_yes": (
        "Your {piece} can, that is so. Now count: what have you given by then, and what did you get?",
        "True, the {piece} takes back. And when the taking is over, who has more?",
        "You can. What did it cost you, and what did it cost {foe}?",
        "Your {piece} takes back, yes. Now count what is gone on each side.",
        "The {piece} takes back, yes. Is that a good trade for you?",
    ),
    "half_striker": (
        "The {piece}, yes.",
        "Yes, {foe}'s {piece}.",
        "That is the piece that does it.",
        "Right, {foe}'s {piece}.",
        "{foe}'s {piece}, yes. Go on.",
    ),
    # The same when it was a chance of their own.
    "half_theirs": (
        "{foe}'s {piece}, yes.",
        "Yes, it is about {foe}'s {piece}.",
        "Right, the {piece}.",
        "The {piece} it is.",
        "You are looking at the right piece.",
    ),
    "half_striker_yours": (
        "Your {piece}, yes.",
        "Yes, the {piece}.",
        "It was a move with the {piece}, yes.",
        "Right, your {piece}.",
        "That is the piece.",
    ),
    "which_yours": ("Which of your pieces could do something about it?", "What could you do with it?", "And the move?", "What did you have there?", "Which of yours gets to it?"),
    "where_to_yours": ("Where could it go?", "Now find its square.", "And where to?", "Which square would you give it?", "What could it do?"),
    "half_pair": (
        "The {piece} is one of the two.",
        "Your {piece}, yes, and it is not alone.",
        "The {piece}, and something else besides.",
        "That is one of them.",
        "Your {piece} is in it. Something else is too.",
    ),
    "half_first": (  # it is taken on the way, and what gets hit in the end are two others
        "It does start with your {piece}.",
        "Your {piece} is the first thing to go, yes.",
        "Yes, the {piece} is where it begins.",
    ),
    "and_after": (
        "What could come after that?",
        "And what does {foe} have next?",
        "What does that make possible?",
        "What opens up once it is gone?",
    ),
    "half_both": (
        "Your {first} and your {second}, yes. Those are the two.",
        "Yes, the {first} and the {second}.",
        "Both of them, yes: the {first} and the {second}.",
        "The {first}, and the {second} with it. That is right.",
    ),
    "not_it": (
        "Not the {piece}.",
        "The {piece} is not it.",
        "It is not about the {piece}.",
        "No, something other than the {piece}.",
        "It is another piece, not the {piece}.",
    ),
    "not_a_pawn": ("Not a pawn.", "It is none of the pawns.", "No, not a pawn this time.", "It is not about a pawn."),
    "which_of_them": (  # "maybe a pawn?", and they have five of them
        "A {piece}, yes. Which one?",
        "Yes, one of the {piece}s. Which one?",
        "It is about a {piece}, yes. You have more than one. Which?",
        "One of the {piece}s, yes. Find out which.",
    ),
    "half_hand": (  # "maybe she takes something with her knight?" It can, and another piece can do it as well
        "{foe}'s {piece} can take something, yes. What?",
        "With the {piece}, that is possible. What does it reach?",
        "Yes, {his} {piece} has something in reach. What?",
    ),
    "other_answer": (  # "look for an answer you would not like." "I don't know what you mean."
        "I mean {foe}'s next move. What else could {he} play?",
        "It is {foe}'s turn now. Leave out the move you have just named. What is there besides?",
        "Turn the board round in your head. You are {foe} now. What would you try?",
    ),
    "not_that_one": (  # "the knight on b1, then?", and it is the other knight
        "Not that {piece}. There is another one.",
        "That {piece} is not the one I mean.",
    ),
    "still_on": (  # "the pawn on d5", and that is where it can go
        "That {piece} is on {square}.",
        "It is on {square}, that {piece}.",
        "The {piece} you mean is on {square}.",
    ),
    "wrong_with_it": (  # they want to know about their move, and she has been asking for a better one
        "After your move, this can happen: {blow} And there was something better for you on the board.",
        "This is what it allows: {blow} And you had a better move.",
    ),
    "nothing_wrong": (
        "Your move loses nothing. It is only that you could have had more, and that is what I am asking about.",
        "Nothing falls because of it. Another move would have got you more, and that is the one to look for.",
    ),
    "hint_right": ("Yes, that is the one. If you do nothing:", "Yes. This is what would come next:"),
    "hint_right_mine": ("Yes, that one. And what is your move?", "Yes, it is about that one. What do you do with it?"),
    "hint_wrong": ("Not that one.", "No, that one is not it."),
    "first_rule": ("{What}: that can be trained, and we will. A first rule for it: {habit}", "Then we work on {what}. You can start with this today: {habit}"),
    "hello_moment": ("{was}. For the next game: {habit}", "{was}. So today: {habit}"),
    "own_other": ("A good rule, and I have written it down in your words. Put today's next to it: {habit}", "That one helps you in every game, so it stays as you said it. And the one from today: {habit}"),
    "lesson_later": ("And {more} more with a hint or a second try: those count, too.", "You got {more} more after a second look."),
    "own_then": ("In that game you played {move} here. What could {foe} do after it?", "You have been here before, and you played {move}. What was wrong with that?"),
    "own_then_answer": ("After {move} the answer was {reply}. Which move does not allow that?", "You played {move}, and {foe} had {reply}. What do you play so that this does not work?"),
    "takes_not_loose": ("The {piece} is the one that takes. The piece without a protector is one of yours: which of them can it reach?", "{foe}'s {piece} does the taking. What it takes is yours. Which of your pieces is on its way?"),
    "now_least": ("Every move you have still allows that. So do not fight it: where does your next move do the most good?", "That cannot be stopped any more, whatever you play. So use your move for something else. Which one?"),
    "one_thing": ("One thing for your next game: {habit}", "Take this along into the next game: {habit}"),
    "how_to_see": ("{habit} That is the question that finds this one.", "By asking the same thing every time. Here it is this: {habit}"),
    "each_capture": (  # "do I need to go through every capture?"
        "Every capture {foe} has, yes. {them}, so it does not take long.",
        "Yes, all of them. {them}. For each one ask whether you can take back.",
    ),
    "not_of_the_two": (  # a fork that begins with a capture: they name what is captured
        "Your {piece} is the first thing to fall, but I mean the two that are attacked after that.",
        "The {piece} belongs to it. But two other pieces are attacked at the same moment.",
    ),
    "after_another": (  # the right piece, and they think it is after another one
        "But it is after something else. What?",
        "Only, it goes for something else. What else can it get to?",
        "But look what else it can get at.",
    ),
    "something_does": (  # "what protects your queen?" "Nothing, really."
        "Something does. Which of your pieces looks at {square}?",
        "It has a protector. Which one?",
        "One of your pieces does protect it. Which?",
    ),
    "look_once_more": (  # they had the right piece in their hand, and put it down again
        "Look at the {piece} once more.",
        "The {piece} needs a second look.",
        "You let the {piece} go too early.",
    ),
    "no_pawn_there": (  # "isn't the pawn in the way?"
        "There is no pawn on the {file}-file.",
        "No pawn stands on the {file}-file.",
    ),
    "other_piece": (  # a chance of their own, and they guess at a piece that has no part in it
        "I was thinking of another piece.",
        "Another piece this time.",
        "I had a different piece in mind.",
        "Not that one. Another piece.",
    ),
    "loose_too": (  # the piece they guess at does hang, and something bigger is at stake
        "That {piece} is loose as well, yes. I mean something bigger.",
        "The {piece} can be taken, too, that is so. There is something bigger.",
        "True, the {piece} hangs as well. But it is not what I mean.",
    ),
    "right_question": (  # they ask back just what they are to find out
        "That is the question, yes.",
        "That is what we are looking for.",
        "Not sure is fine. Let us find out.",
        "That is just what I would like you to find out.",
    ),
    "answered_it": ("You have answered it already.", "That was the question, and you have answered it.", "You are past that one. You have told me."),
    "it_does": (  # they have the right piece, and believe that it does not get there
        "Look at that {piece} once more. It gets further than you think.",
        "It does reach, that {piece}. Follow it.",
        "Are you sure about the {piece}? Go through its squares again.",
        "Do not give up on the {piece} yet. Where can it go?",
    ),
    "half_later": (  # what comes first is another move; the piece they name takes only after it
        "The {piece} takes in the end, yes. What does {foe} play before that?",
        "The {piece} is part of it. Which move comes before that one?",
        "Yes, the {piece}, but not at once. What happens first?",
        "It ends with the {piece}, that much is right. How does it begin?",
    ),
    "no_push": (
        "No pawn move this time.",
        "It is not a pawn move.",
        "A piece, not a pawn.",
        "The move I mean is not a pawn move.",
    ),
    "not_with": (  # they guess what strikes, and she may not say yet where
        "Not with a {piece}.",
        "No, not a {piece}.",
        "It is not a {piece} that does it.",
        "A {piece} is not what I am thinking of.",
    ),
    "not_those": (  # two guesses in one breath, and neither is right
        "Neither a {piece} nor a {other}.",
        "It is neither a {piece} nor a {other}.",
        "Neither of the two.",
        "Not a {piece}, and not a {other} either.",
    ),
    "no_guard": (  # "which of your pieces is looking after it?" "The bishop, maybe?"
        "No {piece} of yours protects it.",
        "It is not a {piece} that protects it.",
        "You have no {piece} that looks at {square}.",
    ),
    "guards_too": (  # that one protects it as well, and she means the other one
        "The {piece} protects it, yes. And what else does?",
        "Yes, the {piece} does. There is one more.",
        "That is one of them. Which is the other one?",
    ),
    "king_can_stay": (  # "my guess is that she just moves the king"
        "The king can stay where it is.",
        "The king does not have to move.",
        "{Foe} has something better than a king move.",
        "There is another way out of the check, and the king stays where it is.",
    ),
    "no_need_to_block": (
        "{Foe} does not have to block.",
        "There is something better than blocking.",
        "Nothing has to go in between.",
    ),
    "that_line_near": ("Yes, on the {line}, and close by.", "On the {line}, yes. It is not far away.", "The {line} is right, and it is near."),
    "that_line": ("Yes, along the {line}.", "Along the {line}, yes."),  # "you mean like along the diagonal?"
    "other_line": ("Not along the {line}.", "Not the {line}, another line."),
    "not_a_line": ("It does not come from far away.", "No long line this time. Look close by."),
    "who_takes": (
        "Who gets to it?", "Which of {his} pieces can reach it?", "Now find the one that takes it.", "Who is looking at it from the other side?", "How does {he} get at it?", "And who takes it?", "What does {foe} take it with?",
    ),
    "which_move": (
        "What does {foe} play?", "Which move gets at it?", "How does {he} get there?", "Now the move itself.", "What would you play if you were {foe}?",
        "And what is the move?",
        "Say the move.",
        "Which square is it after?",
    ),
    "where_to": (
        "Where does it go?", "What is it after?", "And what does it want?", "What can it reach from there?", "Now find the square it goes to.", "What does it do next?",
    ),
    "what_else": (
        "What else does the same move touch?", "And the other one?", "What stands on the other end?", "Which of your pieces is in it as well?", "What is the second thing?",
        "There is a second one. Which?",
        "It does two things. What is the other?",
        "And what else?",
    ),
    "barred": (
        "The {piece} looks at it, but it may not go there: {because}.", "The {piece} would like to, but it may not: {because}.", "It looks as if the {piece} could. It may not: {because}.", "Not the {piece}: {because}.",
    ),
    "barred_too": (
        "Not the {piece}, by the way: {because}.", "The {piece} could not have done it: {because}.", "The {piece} is out of it, though: {because}.", "As for the {piece}: {because}, so it may not.",
    ),
    "partly": (
        "That is part of it.",
        "There is something in that.",
        "You are close.",
        "That belongs to it, and there is more.",
    ),
    "meant": (  # "you're saying something just takes it?"
        "Yes, that is what I mean.",
        "Just that, yes.",
        "Yes, I mean that.",
        "That is what I am saying, yes.",
    ),
    "sum": (  # who is ahead when the taking stops? They think it is them, or they ask
        "You come out of it with less than you had.",
        "When the taking stops, you have lost something.",
        "It ends with {foe} having won something.",
        "Count it once more: it is {foe} who wins something there.",
    ),
    "sum_right": (
        "Yes, {foe} wins something there.",
        "Right, it is {foe}. You come out of it with less than you had.",
        "It is {foe}, yes. Something of yours is gone when it stops.",
        "Not you, that is right.",
    ),
    "sum_bad": (  # "is it bad for me?"
        "Yes, {foe} wins something there.",
        "It is not good for you, no. Something of yours is gone when the taking stops.",
        "It costs you something, yes.",
    ),
    "back_to_it": (  # a hint is asked for after the move was taken back, and nobody has said yet what was wrong with it
        "Then your move comes first.",
        "Back to your move for a moment.",
        "First things first: your move once more.",
        "Let us see what was wrong with it first.",
    ),
    "deal": (  # they know what is coming, and not what to do about it
        "You know now what {foe} wants to do. Which of your moves takes care of it?",
        "What did you want from your first move? Perhaps another one does that without the trouble.",
        "Move away, protect, or put something in between. What is possible here?",
        "What has to be taken care of first, and which piece can do it?",
        "Take the next move that comes to mind. What does {foe} do to it?",
        "Which of your pieces can help here?",
    ),
    "deal_piece": (
        "There is a good move with your {piece} on {square}.",
        "Look at your {piece} on {square}. What could it do?",
        "Your {piece} on {square} has a good move.",
        "Try something with your {piece} on {square}.",
    ),
    "calm_1": (  # a hint in a position without a trick does not say so yet
        "What can each side take right now, and what happens after it?",
        "What would the other side play if it were their turn?",
        "Is any of your pieces in danger?",
    ),
    "calm_2": (
        "There is nothing to win here by force. Which of your pieces could stand better?",
        "I see no trick in this one. What would make your position a little better?",
        "No tactics here, as far as I can see. Which of your pieces is doing the least?",
        "This is one of the calm ones. What does your position need?",
    ),
    "calm_3": (
        "Any sound move is right here. Pick one, and tell yourself what it is for.",
        "There is more than one good answer. Move a piece to a better square, and look at the reply before you let go.",
        "Do not look for something brilliant. A move that improves one piece and loses nothing is right.",
    ),
    "who_else": ("Who else is there?", "So who does it?", "Look for another piece.", "Which other piece can do it?", "Which one is it, then?"),
    # -- was that a good move? (luft/scenes/asked.py)
    "move_best": (
        "I know nothing better there.",
        "That was the move, as far as I can see.",
        "There was nothing better.",
        "I would have gone for the same one.",
    ),
    "move_fine": (
        "Nothing wrong with that move.",
        "That move was fine.",
        "That one was all right.",
        "That one did you no harm.",
        "That move holds.",
        "~I have no quarrel with it.",
        "~You can stop worrying about that one.",
    ),
    "move_little": (
        "It gave a little away, but it did not decide anything.",
        "Not the best you had, but no disaster either.",
        "It cost you a little, no more.",
        "There was something a little better.",
    ),
    "little_and_better": (
        "It cost you a little, no more. {Better} was the stronger one.",
        "Not a disaster. I would have looked at {better} instead.",
        "There was something a little better: {better}.",
        "It gave a little away. I prefer {better} there.",
        "It decided nothing. {Better} was a little better.",
    ),
    "swapped": ("You got {what} there.", "What came off was {what}.", "That was {what}, seen from your side."),
    "foe_fine": ("Nothing wrong with {his} move.", "{His} move was fine. Look for something else.", "It was a sound move, I am afraid.", "{He} knew what {he} was doing there."),
    "foe_slip": ("No, that move gives you something.", "It was not {his} best. Something has changed for you.", "I would look at that move twice, if I were you.", "{He} has left something behind. Look around."),
    "in_the_book": (
        "We look at that one after the game.",
        "That one we talk about when the game is over.",
        "Keep the question. We come to it after the game.",
        "I will answer that, but afterwards.",
        "~There is a cross next to that move. We come to it when the game is over.",
    ),
    "had_let_go": (
        "I had let that one pass, and you are right to come back to it.",
        "I had not stopped at that one. I should have.",
        "Good that you ask. That move deserves a look.",
        "You noticed it before I said anything. Let us look.",
    ),
    "mine_elsewhere": (
        "I stopped at another move. Shall I show you?",
        "The one I stopped at is somewhere else. Do you want to see it?",
        "I have another one in mind. Shall we?",
    ),
    "which_one": ("Which move do you mean?", "Tell me which one. The piece and the square will do.", "Which one? Name the move, or its number."),
    "play_next": ("{who}, I would say. {rating} is closest to your level.", "Try {who}. That is about your level.", "{who}. {rating}, and that is where you are at the moment."),
    "play_homework": ("{who}. You still owe me that game.", "You have homework with {who}, if I may remind you.", "{who} is waiting. That was your homework."),
    "no_answer": ("I would rather not guess at that one.", "That one I cannot answer.", "I do not know that. Ask me about the board.", "There I have to pass."),
    "know_nothing_yet": (
        "Ask me again when we have played a little. I do not know you yet.",
        "I have not seen enough of you to say. Play a game first.",
        "I cannot tell yet. Play a game, and then ask me again.",
    ),
    # -- who is better?
    "stands_winning": ("You are winning.", "This is yours to win.", "You are winning, and not by a little."),
    "stands_better": ("You are better.", "Your side is the one I would take.", "You stand better."),
    "stands_bit_better": ("You are a little better.", "A shade better for you.", "Slightly in your favour."),
    "stands_level": (
        "It is level.",
        "Nobody is better at the moment.",
        "About even.",
    ),
    "stands_bit_worse": ("{Foe} is a little better.", "A shade better for {foe}.", "Slightly in {foe}'s favour."),
    "stands_worse": ("{Foe} is better.", "You are worse at the moment.", "{Foe} stands better."),
    "stands_losing": ("{Foe} is winning.", "You are losing at the moment.", "This is {foe}'s to win."),
    "not_in_pieces": ("You cannot see it by counting pieces, those are even.", "It is not about material, that is even.", "The pieces are even, so look at how they stand."),
    "it_is_over": ("That is a question for the next game. This one is over.", "This one is over. There is nothing left to weigh."),
    "rest_is_yours": ("The rest is for you to find out.", "More than that I am not saying.", "That is all you get from me."),
    "tally": ("{Good} of your {all} moves gave nothing away.", "You made {all} moves, and {good} of them gave nothing away.", "Out of {all} moves of yours, {good} gave nothing away."),
    # -- what does he want?
    "threat_yes": (
        "Yes, there is a threat.",
        "{He} is threatening something, yes.",
        "There is a threat, yes.",
    ),
    "threat_named": ("Yes, that is what {he} would like. What do you do about it?", "That is the threat, yes. What is your answer to it?", "You have seen it. Now find something against it."),
    "it_holds": ("{He} does not win anything there yet.", "At the moment nothing falls there. Keep an eye on {square}.", "For now {square} holds."),
    "drawing": (  # "what do the red arrows mean?", and there are none at the moment
        "An arrow points at a piece of yours that can be taken. Stripes are squares your pawns can no longer protect.",
        "Arrows show what can be taken from you, stripes show squares that no pawn of yours can protect any more. You can switch both off in the settings.",
    ),
    "drawing_fades": (
        "You will see less of this as you get better at seeing it yourself.",
        "I draw less of this the better you see it yourself.",
        "You can switch that off in the settings.",
    ),
    "before_a_plan": ("Before any plan, one thing.", "The plan can wait for one move.", "First things first, then the plan."),
    "no_threat": ("Nothing that hurts you right now.", "No threat that I can see.", "At the moment {he} threatens nothing.", "Nothing you have to stop."),
    "not_that_but": ("No {what}. Something else, though.", "It is not a {what}, but there is something."),
    "small_threat": ("Small things. Nothing that would change the game.", "Nothing that would change much.", "{He} could nibble at something. It would not change the game."),
    "nothing_free": ("{Foe} has nothing to take for free.", "There is nothing {foe} can take for free."),
    "check_first": ("You are in check. That comes first.", "{He} wants your king. You are in check."),
    "wait_for_it": ("Let {him} move first, and then we look.", "Wait for {his} move. Then ask me again."),
    "if_he_could": ("If it were {foe}'s move now:", "Suppose {foe} could move now.", "Give {foe} one free move:"),
    "first_you": ("In a minute. First you: what was that move for?", "I will tell you. But you go first: what did you have in mind?", "I would like to hear you first. What was the idea?", "You first. What did you want with it?"),
    # -- "help me think": no move, a direction to look in
    "think_chance": (
        "You have a chance to win something here.",
        "There is something to win for you here.",
        "Look closely: this move can win you something.",
    ),
    "think_threat": (
        "Before your own plans, look at {foe}'s threat.",
        "{Foe} is threatening something.",
        "First the other side: {foe} has a threat.",
    ),
    "think_check": ("You are in check. Take it, block it, or step away: which of the three can you do?", "Check first. Can you take the piece, put something in between, or move the king?"),
    "think_king": (
        "Your king is still in the middle. What would have to happen before you can castle?",
        "Where will your king live in this game?",
        "How safe is your king where it is?",
    ),
    "think_file": (
        "There is a column without pawns. Which of your rooks could stand on it?",
        "One of the files is open. Is there a rook of yours that would like it?",
        "Your rooks stand behind their own pawns. Is there a better place for one of them?",
    ),
    "think_last": ("What does {foe} want with that last move?", "What has changed on the board since your last move?", "What did {his} last move stop protecting?", "If {foe} could move twice in a row, what would {he} do?"),
    "think_endgame": (
        "With so few pieces left your king can fight, too. Where could it go to attack a pawn of {his} or to help one of yours?",
        "Few pieces are left, so the pawns decide. Which of yours could still get through, and can your king help it?",
    ),
    "think_lazy": (
        "Which of your pieces does the least at the moment?",
        "Which of your pieces have you not touched for a long time?",
        "Which of your pieces would you like to improve?",
        "~Which piece of yours would complain if it could talk?",
    ),
    "think_two": ("Name me two moves you like. What does each of them leave behind?", "Pick two moves and look for the answer {foe} has to each.", "Which two moves are you choosing between?"),
    # -- what was right about their idea (luft/board/credit.py), said before what is wrong with it
    "credit_checked": ("You were in check, and that had to be dealt with.", "It was check, so something had to happen.", "Yes, the check had to be answered.", "In check there is no waiting, that is true."),
    "credit_hit": ("I can see why the {piece} did not want to stay where it was.", "Yes, the {piece} was under attack.", "Your {piece} was being attacked, you are right about that.", "The {piece} had to do something, yes."),
    "credit_guards": ("It does look after your {target}.", "Your {target} has a protector now, yes.", "The {target} is protected that way, yes.", "Yes, your {target} has company now."),
    "credit_takes": ("You do get the {taken}.", "The {taken} is yours, yes.", "Yes, you can take the {taken}.", "The {taken} comes off the board, that much works."),


    "credit_fork": (
        "The {piece} does hit the king and the {target} at once.",
        "King and {target} with one {piece}, that is really there.",
        "The fork is there, king and {target}.",
    ),
    "credit_attacks": ("Your {piece} does hit the {target}.", "The {target} is under attack, that part is right.", "Yes, the {piece} attacks the {target} now.", "{foe}'s {target} is attacked, yes.", "You do go after the {target} with it."),
    "credit_castles": (
        "You have castled, and that was worth thinking about.",
        "Castled, yes. That part is done.",
        "~The king has moved house, yes.",
    ),
    "credit_out": ("It does bring the {piece} out.", "The {piece} has left its first square, yes.", "Yes, the {piece} has to come out some time."),
    # -- after the game
    "won": (
        "{How}. You won.",
        "You won, by {how}.",
        "{How}. That one is yours.",
        "That is {how}, and you win.",
        "~{How}. {foe} will want another one.",
        "~The last word was yours: {how}.",
        "~{How}, and {foe} has nothing left to say.",
    ),
    "won_resigned": (
        "{foe} resigned. You won.",
        "{foe} gives up. You win.",
        "{foe} resigns, and the game is yours.",
        "{foe} stops here. You won.",
        "~{foe} would rather start a new one. You take this one.",
        "~{foe} has seen how this ends. You win.",
    ),
    "lost": (
        "{How}. {Foe} wins.",
        "{Foe} won, by {how}.",
        "That is {how}, and {foe} wins.",
        "{How}. That one goes to {foe}.",
        "~{Foe} had the last word: {how}.",
        "~{How}, and {foe} packs up the pieces.",
    ),
    "lost_resigned": (
        "You resigned. {foe} wins.",
        "{foe} wins this one.",
        "You resigned, so the point goes to {foe}.",
        "That one goes to {foe}.",
        "You gave it up. {foe} wins.",
        "~Your king is on its side. {foe} takes this one.",
        "~{foe}'s point. The board can rest.",
    ),
    "drawn": (
        "A draw: {how}.",
        "{How}. A draw.",
        "It ends in a draw, by {how}.",
        "{How}, and you share the point.",
        "~{How}, so nobody goes home with the point.",
        "~Neither of you got there: {how}.",
    ),
    "shall_we": (
        "Shall we look at {them}?",
        "Do you want to look at {them} now?",
        "Shall I show you?",
        "Do you have a few minutes for {them}?",
        "Do you want to go back to {them}?",
        "Shall we go through {them}?",
        "Have you got five minutes for {them}?",
        "Would you like to see {them}?",
        "Do you want to talk about {them}?",
        "Shall we do that now?",
        "Do you feel like looking at {them}?",
        "~Now, or after a cup of coffee?",
        "~Come, before you forget what you were thinking.",
        "~Pull up a chair?",
    ),
    "talk_now": (  # instead of saying how many there are
        "Shall we talk about it?",
        "Do you want to go through it with me?",
        "Have you got a few minutes, or was that enough for now?",
        "I have a thought or two about it, if you have the time.",
        "Shall I ask you something about it?",
        "Would you like to go back over it?",
    ),
    "no_notes": (
        "I have no notes on this one.",
        "There was nothing in it I would have stopped you for.",
        "I found nothing to ask you about.",
        "There was no moment where I would have held you back.",
        "~I looked for something to ask you and found nothing.",
        "~My pencil stayed on the table.",
    ),
    "talked": (
        "The one moment I had in mind, we have talked about already.",
        "I have no more questions about this one.",
        "We did our talking during the game.",
        "We talked about it while you played.",
        "The rest of the game I can leave alone.",
    ),
    "where_turned": (
        "Before I show you mine: where did it turn, as you saw it?",
        "Which of your moves would you like to have back?",
        "Which move are you least sure about, now that it is over?",
        "If you could look at one position again, which one?",
        "Which moment is still in your head?",
        "You first: which position would you show me?",
        "Which of {foe}'s moves surprised you most?",
    ),
    "where_turned_long": (  # there has to be a story to tell
        "Where was it hardest to find a move?",
        "Where did you feel the game slip, one way or the other?",
        "Where did you have to think longest?",
        "What would you tell a friend about this game?",
        "Where did you feel most at home in it, and where did that end?",
    ),
    "leave_it": (
        "Then we leave that one.",
        "Another day, then.",
        "We can come back to it.",
        "Then we leave it for now.",
        "~As you like. It does not run away.",
    ),
    "illegal": ("That move is not possible: {why}.", "The rules say no: {why}.", "It would be nice, but it is not allowed: {why}.", "That one does not work, by the rules: {why}."),
    "mine_too": (
        "That is one of mine too.",
        "I had marked that one as well.",
        "That one is on my list. We start with it.",
        "Then we start there. I had it on my list.",
        "I had that one too.",
        "~We stopped at the same place, you and I.",
    ),
    "all_of_it": ("One at a time, then. This one first.", "Then we take them one by one. Here is the first.", "All of it is a lot for one evening. Let us begin with this one.", "~That bad? Then we had better start."),
    "no_board": (
        "There is no game on the board at the moment. Shall we look at your last one?",
        "Nothing is set up right now. Do you mean your last game? Then I put it on the board.",
        "I would have to see the position for that. Shall I set up your last game?",
    ),
    "no_board_yet": ("There is no game on the board yet. Play one, and ask me again.", "I would have to see the position for that. Start a game, and I can tell you."),
    "here_is": ("Move {n}, {move}.", "Here we are: move {n}, {move}.", "That was move {n}, {move}."),
    "been_through": ("That one we have been through, and you found the better move yourself.", "We have talked about that one already. You solved it.", "That one is behind us. You found the answer there."),
    "you_said": ("What you told me then: \"{words}\".", "You said about it: \"{words}\"."),
    "open_one": ("There is one you have not solved yet. Shall we take that?", "I have one that is still open. Shall I show you?"),
    "once_more": ("Do you want to go through it once more?", "Shall we look at it again?"),
    "mine_then": (
        "Then I choose. This one first.",
        "Fine, then one of mine.",
        "Then we start with this one.",
        "Good, then I begin.",
        "Then look at this with me.",
        "Then let me show you one.",
    ),
    "others": (
        "I stopped somewhere else. Look.",
        "Mine is another one.",
        "I have a different one. Look at this.",
        "That one I let pass. Here is where I stopped.",
        "Keep that. I will show you where I stopped.",
    ),
    "turned_before": (
        "By move {at} it had already turned. That happened {n} earlier. Look.",
        "That is where you felt it. It was decided {n} before that.",
        "When that came, the game was already gone. Go back {n} with me.",
        "It showed there. It began {n} before.",
    ),
    "start_fine": (
        "The opening was fine, that is so.", "Up to move {n} nothing was wrong, you are right about that.", "Yes, after {n} moves you had nothing to complain about.", "At move {n} you were still in good order, true.",
    ),
    "review_end": (
        "That is all I had on this one.",
        "That is enough for one game.",
        "We will leave it there.",
        "That is it for this game.",
        "~The rest can stay between you and the board.",
        "~Now it may be forgotten, all but the part we talked about.",
        "~That game has told us what it had to tell.",
    ),
    "the_rest": (  # she has more, and three are enough for one sitting
        "There {are} {n} more in this game. Another day.",
        "I have {n} more from this game. We can do {them} later.",
        "{N} more would be waiting here, but three are enough for today.",
    ),
    "good_move": (
        "One more, and this one is for you: your move {n}, {move}. The position needed exactly that.",
        "Before you go: your move {n}, {move}, was the one that mattered.",
        "Do you remember your move {n}, {move}? Nothing else held there.",
        "And your move {n}, {move}. It was the only one that did the job.",
        "~There is one I would frame: your move {n}, {move}. Only that one did the job.",
    ),
    "takeaway": (
        "If you keep one thing from this game, keep what you said: \"{words}\"",
        "I will leave you with your own words: \"{words}\"",
        "What you said yourself is what I would keep: \"{words}\"",
        "You said it yourself: \"{words}\"",
        "~Your own sentence for the way home: \"{words}\"",
    ),
    "then": (
        "What do you do then?",
        "What is your answer to that?",
        "And then? Your move.",
        "What do you play after that?",
        "Suppose it happens. What do you play?",
        "Let it happen. What is your move?",
        "Say {he} does it. And you?",
        "How do you answer it?",
        "~Then it had better cost {him} something. What?",
    ),
    "aloud": (  # they tell her a plan before they play it; the answer never says whether it is good
        "Say you have played it. What does {foe} do?",
        "Follow it one move further. What does {he} play then?",
        "Before you play it: what can {foe} do at once?",
        "Look at the whole board with that move already played. What do you see?",
        "What if {he} does not go along with it?",
        "Now play {foe} for a moment. How would you answer that move?",
        "How does {he} answer that?",
        "What does it do for you, and what does it leave behind?",
        "Tell me the move you would least like to see after it.",
        "Play it in your head first. Is everything of yours still protected?",
        "That is one candidate. What does {foe} do about it?",
    ),
    "insists": (
        "The same one again. What do you see in it?",
        "You come back to that one. What does it give you?",
        "The same move. What is your answer to the best reply {foe} has?",
        "It is your game, and you may keep it. What are you counting on?",
        "~Twice the same move. Convince me.",
        "~Again. Then you must know something. What is it?",
    ),
    "point": (
        "What can get at this?",
        "Look here. Who can reach it?",
        "Something can come to this. What?",
        "This is the place. What is aimed at it?",
        "Which piece can reach the ring?",
    ),
    "split": (
        "Had you seen that before you moved?",
        "Did that one cross your mind?",
        "Did you see that move before you played yours?",
        "Was that move in your head at all?",
        "Did you look at that and think it was harmless, or did you not look?",
        "Did you know that was possible?",
        "Had you thought of that one before you moved?",
        "~Seen and waved off, or not seen at all?",
        "~Be honest with me: had you looked at that one?",
    ),
    "had_not_seen": (
        "Then we know what it was.",
        "Good, that is an honest answer.",
        "That is worth knowing.",
        "Thank you, that helps me.",
        "Then it was the looking, and looking can be practised.",
        "Then you know what to look for this time.",
        "That is all right. You see it now.",
    ),
    "had_seen": (
        "So the looking was fine. The trouble came after it.",
        "Good that you had looked. Then it is about the next step.",
        "Then it was the judging, not the seeing.",
        "So it was on your list, but you let it pass.",
        "That is worth knowing.",
        "Then you were closer than I thought.",
    ),
    # They have said what they looked at before the second try, and it is just what the first move had lacked (luft/tutor/looks.py).
    # "!said": they have not said themselves what they did the first time.
    "look_saw_only_own_attack": ("!said|The first time you only asked what you could do.", "So {foe} was in the picture this time.", "That is the other half of every move."),
    "look_ignored_last_move": ("So you read {foe}'s move before you made your own.", "!said|The first time you went past that.", "Every move changes something. This time you asked what."),
    "look_moved_the_guard": ("The old square as well as the new one. That is how to do it.", "!said|The first time you only looked at where the {piece} was going.", "!said|The first time you had left out what it was holding.", "What it leaves behind: that is the half most people forget."),
    "look_missed_far_piece": ("So you looked all the way to the end this time.", "!said|The first time you stopped at the pieces nearby.", "It is a long way off, but it counts all the same."),
    "look_answered_wrong_threat": ("!said !real|The first time you were busy with the wrong threat.", "!real|So this time you looked for the real one.", "!real|First find out which one really hurts. That is what you did.", "real|So this time you asked what comes after the escape, too.", "real|One threat answered, and then a look at the next one. That is the order."),
    "look_stopped_early": ("So you did not stop where it looked good.", "!said|One move more. That is all the first try needed.", "You kept looking although it already looked fine. That is the hard part."),
    "look_assumed_reply": ("!said|The first time there was only the answer you wanted.", "This time you asked what else {he} could play.", "{Foe} does not have to play what you expect. This time you asked."),
    "look_miscounted_exchange": ("Counted, and not guessed.", "Theirs and yours. That is how to count.", "So both sides were counted this time."),
    "look_lost_track_of_board": ("So you looked at the board, not at the picture in your head.", "This time you went and looked where they really stand.", "That is the cure for it: look at what is there now."),
    "look_missed_in_between": ("Nobody has to take back. This time you asked.", "So the recapture was a question this time, not a promise.", "!said|What {he} can do instead: that was the question you had not asked."),
    "look_one_move_threat": ("What is left after the answer: that is what makes a threat worth it.", "!said|The first one was only good until {he} answered it.", "So this one is still good when {he} has answered."),
    "look_attacked_alone": ("An attack has two sides. This time you looked at both.", "So you counted heads before you went in.", "!said|The first time the {piece} went in without asking anybody."),
    "look_traded_without_reason": ("So the trade had to be good for something this time.", "What is left afterwards: that is the question with every trade."),
    "look_no_aim": ("So this move has a job.", "!said|That is a reason. The first one came without one.", "That is a reason, and a move should have one."),
    "look_weakened_own_king": ("So your king was asked this time.", "So this time your own king came into it.", "!said|The first time the king did not come up."),
    "look_automatic_recapture": ("So the hand had to wait this time.", "First the look, then the move. That is the right order.", "!said|The first time you took back before you had looked at anything."),
    "look_grabbed_material": ("So you asked about it before you touched it.", "!said|The first time it was enough that it stood there.", "That is the question to put to everything that is free."),
    "look_first_idea_only": ("!said|So this one had to answer a question. The first one did not.", "So this one had to answer a question first.", "That is what a second look is for."),
    "look_relaxed_when_winning": ("So you looked, although you were ahead.", "Ahead or not, {he} still gets a move. This time you asked about it."),
    "look_rushed_after_setback": ("That look was about this move, not about the last one.", "So the old trouble stayed out of it this time."),
    "knows_it": (  # they say themselves what they did wrong the first time
        "And you found that out yourself.",
        "You know it yourself, then.",
        "That is honest, and it helps us both.",
        "Then I do not have to tell you.",
        "Good. Then the next one will be easier to see.",
        "That is what I would have said.",
        "Then you know what it was.",
    ),
    "the_one_that_counted": (  # she protected several things, and they name one that did not matter
        "What counted was your {piece}. That was what your {mover} let go of.",
        "It was your {piece} that lost its protector, and that was the trouble.",
    ),
    "unchecked": (  # "it looked ok": the second move holds, and they had not looked
        "It holds, and this time that was luck.",
        "The move is sound. You did not know that yet when you played it.",
        "It went well this time. The next one may not, if nobody looks.",
        "It is a sound move, as it turns out. You could not know that before you let go of it.",
    ),
    "looked": (  # they have looked at the right side of the board, and it is not clear what had gone wrong the first time
        "That is worth doing every time.",
        "Do that before every move, not only after a bad one.",
        "Keep doing that.",
        "Then the second move came from a look, not from a wish.",
        "That look is all it takes. It fits into five seconds.",
    ),
    "still_the_first": (  # they are asked about the second move, and explain the first one again
        "That is how you saw {move}, too. {Habit}",
        "You are still with {move}. {Habit}",
        "That was the reason for {move}, and it did not hold. {Habit}",
    ),
    "still": (
        "That is where you looked the first time as well. {Habit}",
        "That is your side of it. {Habit}",
        "That is what you want from the move. {Habit}",
        "Now you have told me about your own side again. {Habit}",
        "~That is the wish. The check is something else. {Habit}",
    ),
    "quiet_solved": (
        "There was no trick here.",
        "Nothing could be won by force here, and you did not invent anything.",
        "This one was quiet. A sound move is all it wanted.",
        "No trick in this one, and your move is fine.",
        "Nothing to win here. Your move keeps everything in order.",
        "~A quiet position and a quiet move. They exist.",
        "~I put this one in to see whether you would chase ghosts. You did not.",
    ),
    "unsaid": (  # they took the move back and have a better one, and nobody has said yet what was wrong
        "As for {move}: {answer}",
        "And what was wrong with {move}? {answer}",
        "You took {move} back, and rightly. {answer}",
    ),
    "alone": (
        "You found that one yourself.",
        "You did not need a hint for it.",
        "I did not have to say anything.",
    ),
    "seen_it_fail": (  # the second try is a move they have just asked about, and it was played out
        "That is the one we just played out.",
        "We have just seen where that one goes.",
        "You asked about that one a minute ago, and it did not work.",
        "That one again? We have just seen what happens.",
    ),
    "play_it_out": (  # "after the trade, is my knight safe there?"
        "Show me on the board: which move comes first?",
        "Play it on the board, and we will see.",
        "Try it out. Make the move you have in mind.",
    ),
    "at_first": (  # what went wrong with the first move, when another one stands on the board. {about} begins with "you"
        "With {move}, {about}",
        "When you played {move}, {about}",
        "The first time, {about}",
        "Before that, with {move}, {about}",
    ),
    "about_first": (  # the same when it begins with something else
        "About {move}: {about}",
        "Back to {move} for a moment. {About}",
        "And {move}? {About}",
    ),
    "second_time": (  # the same thinking error twice on one day, both in the notebook
        "That is the second time today: {about}",
        "The same as before: {about}",
        "Twice today now. {About}",
    ),
    "in_points": (  # they ask why that is better
        "Count it in pawns: a knight or a bishop is three, a rook five, a queen nine. That makes {yours} for you and {theirs} for {foe}.",
        "Knights and bishops count three, rooks five, the queen nine, pawns one. You have {yours}, {foe} has {theirs}.",
        "In pawns you have {yours} and {foe} has {theirs}: three for a knight or a bishop, five for a rook, nine for the queen.",
    ),
    "resign_better": (
        "Before you do: this position is better for you. Do you still want to resign?",
        "Wait a moment. You are the one who is better here. Shall we play on?",
        "Are you sure? You stand better than {foe}.",
        "You are better here. Do you want to stop all the same?",
        "This one is going your way at the moment. Stop, or play on?",
        "I would not stop here. You are better.",
        "~Hold on. If anybody should resign here, it is {foe}.",
    ),
    "resign_behind": (  # "should I resign?"
        "You are behind, that is true. {Foe} still has to win it, and I would like to see that first.",
        "Not yet, if you ask me. You are behind, but {foe} has to show that {he} can win it.",
        "I would play on. You are behind, and there is still enough on the board to make it difficult.",
    ),
    "resign_lost": (
        "It is as good as lost. You may stop here, or you make {foe} show you how {he} does it.",
        "There is not much left in it, that is true. Stop if you want to, or play on and watch how {foe} finishes it.",
    ),
    "may_offer": (  # "can I offer him a draw?"
        "You can, and {he} decides. Shall I pass it on?",
        "Yes. {Foe} may say no. Do you want to offer it?",
    ),
    "look_through": (  # the game is over, and they want to be told something
        "The game is over, so now I can tell you more. Shall we go through it?",
        "We can look at it together now, move by move. Shall we?",
        "Then let us go back to where it happened. Shall we?",
    ),
    "resign_level": (
        "Before you do: this is about level. Do you still want to resign?",
        "Wait a moment. This game is not lost, it is about level. Shall we play on?",
        "Are you sure? The position is about level.",
        "Nothing is decided yet. Do you want to stop all the same?",
        "It is about level, as I see it. Stop, or play on?",
        "I would not stop here. It is about level.",
        "You can stop. Only, nobody is winning this at the moment. Shall we go on?",
        "Is it the position, or are you tired of it? As it stands, it is about level.",
    ),
    "resigned_early": (  # she has asked once whether they are sure. Now it is decided, and nobody needs to hear it again
        "All right. {Foe} wins.",
        "Then {foe} wins this one.",
        "The point goes to {foe}, then.",
        "Then we stop here, and {foe} wins.",
        "Then this one goes to {foe}.",
        "{Foe} wins. Later we can look at what you still had.",
        "Your decision. {Foe} wins.",
    ),
    "aside_sorry": (  # to the person, before the chess goes on; each kind once a game
        "No need to be sorry.",
        "Nothing to be sorry about.",
        "Nothing to apologise for.",
        "You do not have to be sorry here.",
    ),
    "aside_down": (
        "Leave yourself out of it. We are talking about a move.",
        "It was one move, and it says nothing about you.",
        "I would not say that about you.",
        "Do not be so hard on yourself. It is one move.",
    ),
    "aside_fed_up": (
        "Yes, that is annoying.",
        "You are allowed to be annoyed.",
        "I can see that this one annoys you.",
        "Annoying, yes. Take your time.",
    ),
    "aside_losing": (
        "One of those days, then.",
        "That is no fun. We take this one slowly.",
        "Then there is no hurry with this one.",
    ),
    "aside_sore": (
        "That stays in the head for a while.",
        "It is hard to shake something like that off.",
        "Something like that does not go away in one move.",
    ),
    "aside_tired": (
        "Then we keep it short.",
        "Then we take it slowly.",
        "A long day, then. We keep it short.",
    ),
    "aside_thanks": (
        "Gladly.",
        "You are welcome.",
        "With pleasure.",
    ),
    "their_joke": (  # they have made a joke, and nobody is there to think of a better answer
        "I will allow that one.",
        "Noted, and not in the chess column.",
        "That one goes to you.",
        "Very good. And now back to the board.",
    ),
    "aside_joy": (
        "That was fun, yes.",
        "I am glad you can laugh about it.",
        "It is nice when that happens.",
    ),
    "no_better": ("No other move does much better.", "The other moves are not much better.", "Nothing else does much better there."),  # it costs something, but so does everything else
    "a_bit_better_there": ("There is something a little better.", "You have something a little better than that."),
    "which_square": ("Where to?", "Which square?", "Where to, exactly?", "Name the square for me.", "Which one, and where to?"),  # "I would push a pawn"
    "play_it": ("Which move do you have in mind? Play it on the board.", "Show me. Play it.", "And what do you play?", "Try it on the board, then we both see it.", "What would you do about it? Play the move."),
    "as_good": (
        "That is another way, and it is just as good.",
        "That works just as well.",
        "There was more than one good move here. That is one of them.",
        "I had another one in mind. Yours is as good.",
        "More than one move does the job here, and you have one of them.",
        "~Your road, same village.",
        "~You took the other door. It leads to the same room.",
    ),
    "look_again": (
        "The pieces are back. Look again.",
        "That was not it. Look once more.",
        "Not that one. What else is there?",
        "That is not it. What else do you see?",
        "There is another move in there.",
        "Something else, then.",
        "Look for what you have not looked at yet.",
        "~It is all still there. What were you not looking at?",
        "~Let me put that back. One more look at the whole board.",
    ),
    "look_again_loses": (
        "That one costs you something.",
        "Not that one: you would lose something.",
        "That one does not hold.",
        "You lose something with that one.",
    ),
    "look_again_check": (
        "That gets you out of check, and nothing more.",
        "That answers the check. Something else answers it better.",
        "The check is dealt with that way. There is a better way, though.",
        "You are out of check then, but you can have more than that.",
    ),
    "look_again_better": (
        "You can do better than that.",
        "There is a stronger move here.",
        "That is not the most you can get here.",
        "Something else does more for you.",
    ),
    "safe": (
        "That holds.",
        "That works.",
        "That one is sound.",
        "Nothing wrong with that one.",
        "You can play that.",
    ),
    # They say something about the board, and the board can settle it.
    "so_it_is": (
        "So it is.",
        "That is so.",
        "True.",
        "You see that right.",
        "Yes, that is so.",
        "Agreed.",
        "~Yes, the board agrees.",
    ),
    "yes_asked": ("Yes.", "Yes, you can see it from here.", "It is so, yes.", "Yes, look for yourself.", "As it stands, yes."),
    "no_asked": ("No.", "No, look again.", "Not as it stands.", "No, and you can see why.", "I am afraid not."),
    "not_so": (
        "Look again.",
        "Check that once more.",
        "Not so.",
        "Have another look at that.",
        "That is not what I see.",
        "No, look at it again.",
    ),
    "look_closer": (
        "Are you sure? Look at that one again: what can it reach, and what stands in its way?",
        "I would check that once more, piece by piece.",
        "I see it differently. Look at that square again: what attacks it, and what protects it?",
    ),
    "look_at_his": (
        "Are you sure? Go through {his} pieces one by one and see whether that is still true.",
        "Check that against every piece {he} has: which squares does it reach?",
        "Say that again when you have looked at each of {his} pieces.",
    ),
    "find_out": (
        "You can see that for yourself. Go through {his} pieces one by one and ask of each: can it get there?",
        "Check it on the board: which of {his} pieces can reach that square in one move?",
        "Have a look, one piece at a time, the big ones first: which of {his} pieces can reach it?",
    ),
    "his_turn": ("But it is {foe}'s turn then.", "It is {foe}'s move next, though.", "And then {foe} gets a move.", "But {foe} moves before you do.", "Now sit on the other side for a moment."),
    "and_then": (
        "Now ask who can use that: you or {foe}?",
        "So is it a danger for you, or a chance?",
        "Next question: do you have to do something about it now, or can it wait?",
        "And what could {foe} do with that on the next move?",
        "Does your next move have to deal with that?",
    ),
    "can_take_back": ("You can take back on {square}.", "And you can take back on {square}."),
    # -- answered at once, by code (luft/scenes/ready.py)
    "how_are_you": ("Well, thank you. And you?", "Good. Better with a board in front of me. You?", "I can't complain. How was your day?", "Fine, thank you. How are you today?"),
    "why_ask": (
        "Because the board shows me the move, but not the thought behind it.",
        "The same move can come from a plan, from a feeling, or from a hurry. I would like to know which.",
        "I can see what you played. What you were after, only you know.",
        "How you found a move tells me more than the move does.",
    ),
    "ask_simply": (
        "I only mean this: why the {piece}, and why there?",
        "Put simply: what should the {piece} do for you there?",
        "What went through your head just before you moved the {piece}?",
        "What did you hope would happen after {move}?",
    ),
    "simple_again": ("Forget the big board for a minute. Here {who} to play, and one move wins something. Which one?", "Only these few pieces count now. {Who} to play: which move wins something?"),
    "retry_again": ("The position is the one before {move}, and it is your turn. Play something else.", "We are one move back. {Move} is off the board; play another move instead."),
    "split_again": ("Yes or no is enough: did you see it before you moved?", "I only want to know whether you had seen it, or whether it surprised you."),
    "and_here": (  # they speak of the old game that she has just mentioned
        "That was against {then}, yes. And here?",
        "That was the game against {then}. How was it in this one?",
        "In the game against {then}, yes. And what did you look at here?",
    ),
    "why_again": ("Tell me how you found this move. What did you look at?", "What did you check before you played it this time?"),
    "then_again": ("Suppose {foe} plays it all the same. What do you answer?", "It is the same idea of {foe}'s, against your new move. How do you meet it?"),
    "aloud_again": ("After your move it is {foe}'s turn. What would you do in {his} place?", "I mean the move after yours. What will {foe} play then?"),
    "ask_precisely": ("Ask me about one piece or one square, then I can be precise.", "Then I was not clear. Which piece or which square is it about?"),
    "puzzle_again": ("There is no trick in the question: play the move you would play in a game.", "Just play. It is your move, as in a game."),
    "not_telling": ("I am not telling. Nobody would in a game.", "That would be a hint. Do you want one?", "Look and see. In a game nobody tells you either.", "I would rather you find that out. Ask for a hint, if you want one."),
    "english_only": ("Only English, I'm afraid. The moves are the same everywhere.", "English only, sorry."),
    "can_do": (
        "Ask me why a move does not work, and I play it out for you. Ask who is better, or what the other side wants. Or tell me your plan, and I ask you about it.",
        "Say what you see, or what you are afraid of. Ask \"why not this move?\" and I show you. When you are stuck, say so.",
    ),
    "can_do_here": (
        "We can play, look at your last game, solve a few positions, or have a lesson. Say which.",
        "A game, a lesson, some positions, or a talk about your last game. You choose.",
    ),
    "delete_me": ("In the settings, at the very bottom. It deletes everything I know about you, and you can save a copy before.", "You can do that yourself: settings, at the very bottom. Save a copy first if you are not sure."),
    "slower": ("Slower, then. Is this better?", "Like this? Say so if it is still too quick."),
    "slowest": ("This is as slow as I can speak.", "I am at my slowest already."),
    "faster": ("A little quicker, then.", "Like this?"),
    "fastest": ("This is as quick as I can speak.", "I am at my fastest already."),
    "mute": ("Then I write.", "In writing from now on, then."),
    "unmute": ("There I am again. Can you hear me?", "Can you hear me now?"),
    "not_heard": ("My voice is on. Is your speaker?", "I am speaking. Have a look at the volume in the settings."),
    "never_interrupt": ("Then I keep everything for after the game.", "As you wish. We talk when the game is over."),
    "interrupt_more": ("Then I will speak up more often.", "I will stop you more often, then."),
    "bye": ("Until next time. The board stays as it is.", "See you soon, then.", "Goodbye. It was good to have you here."),
    "good_night": ("Good night.", "Sleep well. The board stays as it is.", "Good night, then. We go on where we stopped."),
    "bye_game": ("Go. The game will wait for you.", "Until later. Nothing moves here while you are away."),
    "your_level": ("About {rating}, give or take {give}. I get that from the moves you play here.", "I would put you at {rating}, give or take {give}."),
    "level_unknown": ("Too early to say. Play a game or two, then I can tell you.", "I would be guessing. I need to see you play first."),
    "harder": ("{who} is a step up: {rating}. Shall I set up the board?", "Then try {who}. {rating}, so expect resistance. Shall we?"),
    "hardest": ("{who} is the strongest I can offer: {rating}. Shall I set up the board?", "Nobody in the club is stronger than {who}: {rating}. Shall we?"),
    "easier": ("{who}, then: {rating}. Shall I set up the board?", "{who} is a little weaker, {rating}. Shall we?"),
    "easiest": ("{who} is the gentlest opponent I have: {rating}. Shall we?", "Nobody in the club is easier to beat than {who}, {rating}. Shall I set up the board?"),
    "this_first": ("This game first. If you have had enough of it, you can resign.", "One game at a time. This one is still going.", "After this one, gladly. It is still going.", "First we finish this game. Then I am all yours."),
    "harder_later": ("This one stays as it is. After it I would send you to {who}: {rating}.", "Not in the middle of a game. Next time take {who}, {rating}."),
    "easier_later": ("This one we play to the end. After it there is {who}, {rating}: a little gentler.", "Not in the middle of a game. Next time take {who}, {rating}."),
    "work_on_it": (
        "Then that is what we work on: {what}. Shall I set up a few positions?",
        "Good that you see it yourself. I have positions for exactly that: {what}. Shall we?",
        "That can be practised: {what}. Shall I put a few positions on the board?",
    ),
    "watch_for_it": ("Then this game has a second purpose: {habit}", "Good that you know it. So, in this game: {habit}", "Then we watch for it, here and now: {habit}"),
    "cards_open": (
        "Your move, as in a game. Some of these have something in them, some have nothing. I am not saying which.",
        "The same rule as in a game: nobody tells you whether there is something to find.",
        "You are to move in all of them. In some there is something to find, in others a calm move is the best there is.",
        "Not every one of these has a trick in it. Look first at what the other side wants.",
        "Take your time. Some of them want a clever move and some just want a sensible one.",
        "Your move. Whether there is something in it is the first thing to find out.",
    ),
    # Hello. How long they were away, and then one thing she remembers. Said once a day, so there have to be many.
    "hello_first": ("I am Maren. Sit down, the board is set.\nWhat brings you here?", "Come in, sit down. I am Maren.\nWhat brings you to a chess board?"),
    "nothing_to_win": (  # the best move of a quiet position has been shown
        "There was nothing to win here. It gives nothing away, and that is enough.",
        "A quiet move for a quiet position. Nothing is won, and nothing is lost.",
        "It wins nothing, because there was nothing to win.",
    ),
    "try_it_again": (  # a position of the first lesson went wrong, and what was better has not been said
        "You can try it again, if you want to. It does not count any more.",
        "Have another go at it, if you like. Or go on to the next one.",
    ),
    "best_and_yet": (  # the best move of a position in which something falls whatever they do
        "And still it is the best move there is in that position.",
        "All the same, nothing better is left by then.",
        "By then there is no better move than that one.",
    ),
    "it_can": (  # "why can't the king just take it?"
        "It can. Watch what happens then.",
        "It can. Let us see where that goes.",
        "It may. Look what comes next.",
    ),
    "yours_was_it": ("The one you played will do.", "Yours was a good move for this one."),
    "see_you_play": (  # "how do I get better?", and she has never seen them play
        "That depends on how you play, and I have not seen it yet. The first lesson shows me, in about a quarter of an hour. Shall we?",
        "Let me see you play first, then I can tell you where to begin. It takes about a quarter of an hour. Shall we?",
        "I can answer that after the first lesson. It takes about a quarter of an hour. Have you got the time?",
    ),
    "first_lesson": (  # somebody new has said something about their chess
        "Shall we begin with the first lesson? It takes about a quarter of an hour.",
        "I would like to see how you play. Have you got a quarter of an hour for a first lesson?",
        "The first lesson takes about a quarter of an hour. Shall we?",
    ),
    "hello_met": (  # they have talked with her, and nothing has been played yet
        "There you are again. We have not moved a piece yet.",
        "Good, you came back. Shall we begin with the first lesson?",
        "Come in. The last time we only got as far as talking.",
    ),
    "hello_met_goal": (
        "There you are again.\n\"{Words}\", you told me {when}. Shall we begin?",
        "Good, you came back.\nYou told me {when}: \"{words}.\" The first lesson is where that starts.",
        "Come in, sit down. I have not forgotten what you want.\n\"{Words}\", you said {when}.",
    ),
    "hello_again": (
        "There you are again.",
        "Back again? Good.",
        "Again today. I have no objection.",
        "You again. Sit down.",
        "Good, you are not done yet.",
        "I had not put the board away.",
        "name|{Name}, again. Good.",
        "evening|One more round before the day is over?",
        "night|Still awake? So am I.",
    ),
    "hello_back": (
        "There you are.",
        "Come in, sit down.",
        "Good to see you.",
        "Sit down. I have kept your place.",
        "Here you are. Good.",
        "The board is set.",
        "morning|Good morning.",
        "morning|Good morning. Sit down.",
        "afternoon|Good afternoon.",
        "evening|Good evening.",
        "evening|Good evening. How was the day?",
        "night|Still up? So am I.",
        "name|Hello, {name}.",
        "name|{Name}. Sit down.",
        "name morning|Good morning, {name}.",
        "name evening|Good evening, {name}.",
    ),
    "hello_days": (
        "There you are. It has been {n} days.",
        "{N} days. I was beginning to wonder.",
        "It has been {n} days. The board has been patient.",
        "Good to see you. {N} days is a long time.",
        "{N} days without you. It was quiet here.",
        "You were away for {n} days. How have you been?",
        "name|{Name}. It has been {n} days.",
    ),
    "hello_long": (
        "It has been a while. Good that you are back.",
        "That was a long break. Nothing here has run away.",
        "{N} days, if I count right. Sit down.",
        "You are back. I am glad.",
        "It has been about {weeks} weeks. How have you been?",
        "There you are. Everything is where you left it.",
        "name|{Name}. It has been a while.",
    ),
    "hello_won": (
        "You won the last one, against {foe}. {He} has not forgotten it.",
        "The last game was yours, against {foe}.",
        "{Foe} would like another game. {He} lost the last one.",
        "{When} you won against {foe}. I was watching.",
    ),
    "hello_lost": (
        "{Foe} won the last one. You know where to find {him}.",
        "{Foe} had the last word {when}. That can be changed.",
        "You still have a game to win back from {foe}.",
        "{Foe} won {when}. {He} will want to do it again.",
    ),
    "hello_drawn": (
        "The last game with {foe} was a draw. Somebody ought to settle that.",
        "You and {foe} shared the last one. That is an open question.",
        "{When} it was a draw with {foe}. I would like to see the next one.",
    ),
    "hello_run": (
        "You have won your last {n} games.",
        "{N} wins in a row. Somebody will have to stop you.",
        "The last {n} games were all yours. I am watching with interest.",
        "{N} in a row you have won. They are talking about it at the club.",
    ),
    "hello_lesson": (
        "The last lesson was about {goal}. Has it come up since?",
        "We were working on {goal}. Did you meet that in a game?",
        "In the last lesson we looked at {goal}. What has become of it?",
        "Did you think of {goal} since the last lesson?",
    ),
    "hello_level": (
        "You play about {n} points better than {when}.",
        "I have done the sums. That is about {n} points more than {when}.",
        "By my count you are about {n} points stronger than {when}.",
    ),
    "hello_about": (
        "You told me once: \"{words}.\" Is it still like that?",
        "\"{Words}.\" That is what you told me {when}. Has it changed?",
        "{When} you told me: \"{words}.\" How is that now?",
    ),
    # They found the first move, and the other side has answered.
    "and_now": (
        "And now?",
        "How does it go on?",
        "What was the idea?",
        "And then?",
        "Your move again.",
        "Go on.",
        "last|Now comes the reason you played it.",
        "last|And what was it all for?",
    ),
    "gets_through": ("{It} gets through now.", "Nobody catches {it} any more.", "Nothing stops {it} now.", "And {it} runs.", "{It} becomes a queen. Nobody can stop that."),
    # What it was, by its name, once they have played it to the end.
    "named_fork": ("One piece, two targets. That is a fork.", "That was a fork. One of the two always falls.", "Two at once, and only one move to save them. That is a fork."),
    "named_pin": ("It began with a pin: you attacked a piece, and it was shielding the one behind it on the same line.", "Two pieces on one line, and the one in front shields the one behind. Attacking it there is called a pin."),
    "named_skewer": ("That was a skewer. The one in front had to go, and the one behind it fell.", "The one in front had to step aside. That is a skewer, a pin the other way round."),
    "named_discovered": ("One piece stepped aside, and the one behind it did the work. That is a discovered attack.", "That was a discovered attack. The piece that moved was not the one that hit."),
    "named_defender": ("First the piece that guarded it, then the piece itself. That order wins a lot of games.", "Take away the guard, and the rest falls by itself."),
    "nothing_due": ("None of your old positions is due today. They need a few days to get cold. How about a game?", "Nothing is due today. A game would give me something new to work with."),
    "score_none": ("Then we leave them for another day.", "Another time, then."),
    "score_one": ("You found it at the first try.", "One position, one try."),
    "score_all": ("All {n} at the first try.", "{N} positions, and every one at the first try.", "Nothing to correct today: all {n} at the first try."),
    "score_some": ("{Right} of {n} at the first try.", "{Right} out of {n} without a second try.", "You solved {right} of {n} at the first try."),
    "score_zero": ("None at the first try today. That is what practice is for.", "Not one at the first try. So there was something in them for you.", "Today they were stronger than you. That changes."),
    "score_shown": ("That one you have seen now.", "That one was worth a look."),
    "back_tomorrow": ("It comes back tomorrow.", "Tomorrow you will see it again."),
    "back_tomorrow_more": ("The ones that went wrong come back tomorrow.", "What went wrong today you will see again tomorrow."),
    "homework_done": ("And that was your homework, all of it.", "With that your homework is done."),
    "homework_left": ("For your homework {left} more to go.", "Your homework wants {left} more."),
    "as_you_like": ("As you like. What would you rather do?", "Something else, then. What do you feel like?"),
    "nothing_to_review": ("There is no finished game yet. Play one, then we have something to talk about.", "We have no finished game to look at yet. That is easy to change."),
    "bored": ("Then let us change that.", "That can be helped."),
    "piece_worth": ("About {n}.", "{N}, roughly."),
    # -- small talk (luft/scenes/remarks.py)
    "rated_start": ("{n}. Then we start from there, and after a game or two I will see for myself.", "Then I begin at {n}, and your moves will tell me whether it fits."),
    "rated_elsewhere": ("On the scale I use that is a little more. I begin at {mine}.", "The scale I use runs higher than that one. I begin at {mine}, and your moves will tell me whether it fits."),
    "rated_fits": ("That fits what I see here.", "Yes, that is about what your moves say."),
    "rated_known": ("From your moves here I would have said about {rating}.", "Your moves here look more like {rating} to me so far."),
    "short_time": ("Then a few positions. That takes five minutes. Shall we?", "That is enough for a handful of positions. Shall I put them on the board?"),
    "hello_there": ("Hello.", "Hello, good to see you."),
    "glad_to_hear": ("Good.", "I like hearing that."),
    "called": ("{name}. Good to know.", "Then I will call you {name}."),
    "bad_day": ("Then we keep it small today. A few positions, or nothing at all?", "Some days are like that. Do you want to play a little, or just leave it for today?"),
    "tired_playing": ("Then stop here. The game stays open until you come back. Shall we?", "The position will still be here tomorrow. Shall we stop?"),
    "tired_after": ("Then that was the last one for today.", "Then leave the rest for tomorrow. I keep it for you."),
    "lost_here": ("I saw it. Shall we look at where it turned?", "The one against {who}, yes. Shall we go through it together?"),
    "lost_elsewhere": ("How did it happen?", "What happened in the last one?", "And how did it go wrong?"),
    "lost_to": ("How does your {who} usually do it?", "And how did your {who} do it this time?", "What does your {who} do that you do not see coming?"),
    "in_a_row": ("After two in a row I would stop for the day. What happened in the last one?", "That is when a walk helps more than another game. How did the last one end?"),
    "stuck_where": ("What makes you think so: the number, or the games themselves?", "How do you notice it? In the rating, or at the board?", "Since when? And what were you doing differently before?"),
    "stuck_but": ("Your map says something else.", "I see that differently, and I can show you where."),
    "same_as_then": (
        "It went like that against {who} {when}, too. Shall we look at it again?",
        "We have had that before, against {who} {when}. Shall I set it up?",
        "That sounds like the game against {who} {when}. Do you want to see that moment again?",
    ),
    "that_was_in": (
        "Was that against {who} {when}? Then we can look at the very move.",
        "If that was in the game with {who} {when}, I can set it up. Shall I?",
        "In the game against {who} {when}? We could look at it together.",
    ),
    "in_which_game": ("In which game was that?", "And what did you look at before you moved?", "What were you looking at instead?"),
    "hint_for_what": (
        "A hint for what? There is no position on the board. Shall I set one up?",
        "For that I need a position in front of us. Shall we take one of yours?",
        "There is nothing on the board to give a hint for. Shall we take a position?",
    ),
    "tip_of_yours": ("One, and it comes from your own games. {habit}", "The one that would have helped you most lately: {habit}"),
    "tip": (
        "One is enough. Before you let go of a piece, ask what the other side would play.",
        "Look at the checks and the captures before every move, for both sides. That is where most games turn.",
    ),
    "how_long": (
        "I do not know, and nobody else does either. A few games a week and one look back at each: that is what helps.",
        "Nobody can tell you that. It goes faster for people who look back at their own games.",
    ),
    "no_promises": (
        "I do not promise numbers. But at this level most games are decided by pieces that somebody gives away, and seeing that can be learned.",
        "Nobody can promise you that. What stands in the way is mostly small: a piece left alone, a threat not seen. That can be learned.",
    ),
    "why_unseen": ("I have not seen it yet, so I cannot tell you why. We could take a few positions and find out: {what}. Shall we?", "I would have to see you do it first. A few positions, then: {what}. Shall we?"),
    "work_on_that": ("I have positions for exactly that: {what}. Shall we?", "There are positions that train just that: {what}. Shall we take a few?"),
    "which_mistake": ("Which one do you mean?", "Which mistake is it, in your own words?"),
    "most_often": ("In {n} of our talks it came down to the same thing.", "I have written down the same reason {n} times."),
    "learned": ("You tell me. What would you do differently if we set the pieces up again?", "What is the one thing you would tell yourself before the next game?"),
    "you_said_so": ("In your own words from today: \"{quote}\".", "You put it well yourself today: \"{quote}\"."),
    "rather_play": ("Then we play. {who} has time: {rating}. Shall I set it up?", "Then a game instead. {who}, {rating}: shall we?"),
    "play_her": ("I sit beside the board, not opposite you. But {who} would play: {rating}. Shall I set it up?", "I only watch and ask. {who} has time, though: {rating}. Shall we?"),
    "a_game_with": ("Shall I set up a game?", "Would you like to play?"),
    "for_later": (  # she has let a mistake pass, and now the piece is gone
        "There goes your {piece}. We look at how that happened after the game.",
        "You have lost a {piece} there. I have marked the move, and we look at it afterwards.",
        "Your {piece} is gone. Play on, and after the game I show you the moment.",
        "That was your {piece}. I keep the move for our talk after the game.",
    ),
    "saw_it": (  # "I lost my bishop and you said nothing"
        "I saw it. I do not stop you every time, or it would be my game. Do you want to look at it now?",
        "I saw it, and I let you play on. We can look at it now, or when the game is over. Now?",
        "You are right, I said nothing. It is on the list for afterwards, but we can do it now. Shall we?",
    ),
    "saw_it_after": (
        "I saw it, and I kept it for now. Shall we look at it?",
        "I did not want to stop the game for it. Do you want to look at it now?",
    ),
    "nothing_to_stop_for": (
        "So far there was nothing I wanted to stop you for.",
        "I have been watching. There was no move yet that I would have stopped.",
    ),
    "you_are_quiet": ("You are thinking. I do not like to get in the way of that.", "I keep quiet while you think. Ask me whenever you like."),
    "you_are_funny": ("That was not the plan.", "Not on purpose."),
    "you_are_kind": ("That is kind of you.", "Kind of you to say so."),
    "joke": (
        "A knight wants to go to the bar next door. It takes him three moves.",
        "I know a good one about a stalemate, but nobody moves at the end of it.",
        "The one about the pawn is long. It goes one step at a time, and there is no way back to the beginning.",
    ),
    "i_am_here": ("I am here.", "Yes, I am listening."),
    "be_right_back": ("Go ahead. The board stays as it is.", "Nobody will touch the pieces."),
    "chess_is_hard": ("It is. For everybody, at every level.", "It is, and it stays that way. Only the questions change."),
    "fast_foe": ("Let {him}. There is no clock here.", "You do not have to keep up with {him}.", "{He} may. You take as long as you like."),
    "slow_foe": ("Let {him} think. You can use the time as well.", "Then you have time, too. What do you expect {him} to play?"),
    "with_whom": ("With which pieces?", "Who helps with that?", "Which of your pieces can join in?"),
    "and_meanwhile": ("And what does {foe} do in the meantime?", "What is the first step?", "What could {foe} do against it?"),
    "scared_of": ("Which of these would hurt?", "What could it do with its next move?"),
    "scared_one": ("How well is that protected?", "What would it cost you if it went there?"),
    "scared_not": ("So not yet.", "At the moment it only looks dangerous."),
    "annoying_foe": ("What bothers you most: one of {his} pieces, or the whole position?", "What is it that annoys you? Point at the piece.", "Which of {his} pieces would you send away if you could?"),
    "boring_position": ("Then look for something to do. What could you attack with your next move?", "What is the most annoying move you could play against {foe} now?", "Quiet is not the same as empty. What would you do if you had two moves in a row?"),
    "fell_for_it": ("So what comes next?", "Then you had something in mind. What is the next step?", "And what do you play now?"),
    "like_it_there": ("What does it do for you there?", "What do you like about it?", "What is it looking at from there?"),
    "thinking": ("Take your time.", "There is no hurry.", "I can wait."),
    "whenever": ("Whenever you like.", "Say the word when you want to go on."),
    "your_move": ("It is your move.", "Your turn.", "You are to move."),
    "understood": ("Then tell me in one sentence what it was.", "How would you explain it to somebody else?", "Say it back to me in your own words. Then it stays."),
    "and_you_saw": ("And what did you see?", "What did you find when you looked?", "Did it change your move?"),
    "then_decide": ("Then it is up to you. Your move.", "Then decide. It is your move."),
    "we_will_see": ("We will see in a moment.", "Let us see what {he} does."),
    "chase_away": ("Can {foe} chase it away from there?", "And what could {foe} do about it?"),
    "do_about_it": ("What could you do about it?", "What would stop it?"),
    "then_yours": ("Then it can wait. What would you like to do?", "So that is taken care of. And your own plans?"),
    "with_which_move": ("Which move does that?", "And with which move?"),
    "where_would_you_like_it": ("Where would you like it to stand?", "Which square would you give it, if you could?"),
    "how_to_get_there": ("How does it get there?", "And how many moves does that take?"),
    "so_your_move": (
        "Then look for a move that deals with it, and before you play it, check what {he} can take.",
        "So pick a move that fits that, and then ask what {foe} can do against it.",
        "Good to know before you move. Which move makes use of it, or stops it?",
    ),
    "and_what_then": ("And what do you do then?", "And after that?"),
    "worth_the_look": ("Then it was worth the look.", "That is the look I mean."),
    "assume_so": ("Assume {he} did. What then?", "Always assume that {he} did. What would {he} play?"),
    "if_it_is_stopped": ("And when {he} stops it, what is left?", "Suppose {he} stops it. Is your move still a good one?"),
    "quite_sure": ("Yes. What I say about the board has been checked before I say it.", "About the board, yes. An engine looks over my shoulder."),
    "doubt": ("You do not have to believe me. Which part?", "Good, then check me. What do you think is wrong?"),
    "why_fine": ("Because your chances are the same after it as before. That is all I mean by it.", "It costs you nothing: your chances did not change with it."),
    "laughs": ("Good. Chess is serious enough.", "There are worse ways to spend an evening."),
    "foe_level": ("{Foe} plays at about {rating}. That is close to your level.", "About {rating}, and that is not far from you."),
    "foe_above": ("{Foe} plays at about {rating}. That is a step above you.", "Stronger than you at the moment: about {rating}."),
    "foe_below": ("{Foe} plays at about {rating}. You are a little stronger.", "About {rating}. On paper you are the stronger one."),
    "foe_visits": ("Strong in one thing: {skill}. That is why {he} came.", "{Foe} is here for one thing: {skill}. Watch for that."),
    "tally_all": ("You made {all} moves, and not one of them gave anything away.", "{All} moves, and none of them gave anything away."),
    "no_worst": ("None of them cost you anything worth talking about.", "There is none I would call that."),
    "the_worst": ("Move {n}, {move}.", "That was move {n}, {move}."),
    "look_at_that": ("Shall we look at it?", "Shall I set it up?"),
    "your_best": ("Which one do you like best yourself?", "You first: which one are you glad about?"),
    "nothing_to_compare_yet": ("There is no game here yet that was long enough to say so.", "Not one of them was long enough to judge by."),
    "shall_we_now": ("Shall we do that now?", "Do you want to do it now?"),
    "somebody_else": ("Then somebody else. {who} plays at {rating}. Shall I set it up?", "Then {who}, if you like: {rating}. Shall we?"),
    "rather_solve": ("Then no game. A few positions instead? Five minutes.", "No game, then. Would you like a few positions?"),
    "nobody_like_that": ("There is nobody of that name in the club. {who} would play: {rating}. Shall I set it up?", "I do not know anybody by that name here. {who} has time, though: {rating}. Shall we?"),
    "keeps_games": ("The games stay. Single moments and notes you can strike out yourself, on the page where I keep them.", "I cannot take a whole game out. Single moments and notes you can, on the page where they stand."),
    "their_pace": ("How long they think is up to them. If it is me you want to hear faster, say \"speak faster\".", "Each of them has a pace of their own. Rosa is quick, Anton is not."),
    "nothing_to_compare": ("There is no second game yet that I could compare it with.", "One of the two was too short to compare."),
    "compared": ("Last time {good2} of {all2} moves gave nothing away. This time it was {good} of {all}.", "This time {good} of {all} moves gave nothing away, last time {good2} of {all2}."),
    "nothing_wrong_with_it": ("So there is nothing wrong with it.", "So yes, you can play it."),
    "good_game": ("Which of your moves did you like best?", "What did you like about it?", "Is there one move you would play again at once?"),
    "lucky": ("Where was the luck? Show me the move.", "In which move, would you say?"),
    "nervous": ("What made you nervous: the position, or that it was nearly over?", "At which move did it start?"),
    "one_more": ("Then another one? {foe} would play again.", "Shall we do that again? {foe} is still here."),
    "the_others": ("About the others we can talk.", "The others are worth a look."),
    "the_other": ("One of the others is worth a look.", "About one of the others we should talk."),
    "never_could": ("There was no move in this game with which you could have taken a {what}.", "I went through the whole game: you never had the chance to take a {what}."),
    "never_could_castle": ("There was no move in this game at which you could have castled.", "I went through the whole game: castling was never possible for you."),
    "first_time": ("There has been no last time yet. This is our first.", "This is the first time. I am as curious as you are."),
    "unsure": (
        "Say that once more, in other words?",
        "I did not catch what you mean. Which piece are you talking about?",
        "Point at it for me: which square?",
    ),
}

# The plain word at the start of the first hint: that it fails, not why. All of them say the same thing.
COST = (
    "That move costs you something, though.",
    "{Foe} has an answer to that move, though, and it costs you something.",
    "{Foe} can win something now, though.",
    "There is a problem with that move, though: {foe} can win something now.",
    "You lose something after that move, though.",
    "{Foe} comes out ahead after that move.",
)
COST_SIZED = (  # how much it is, and not what: a new learner cannot tell "a catch" from a catastrophe
    "That move costs you {size}, though.",
    "{Foe} can win {size} now, though.",
    "There is a problem with it, though: you can lose {size}.",
    "{Foe} can win {size} after that move.",
    "Now {foe} can take {size} from you, though.",
)
SIZES = ((6, "a lot"), (3, "about a whole piece"), (1, "a little material"))
MISSED_SIZED = (
    "You could have won {size} there.",
    "You had a chance to win {size}.",
    "There was a better move: one that wins {size}.",
    "{Foe} had left you {size} to win.",
)
MISSED = (
    "You could have won something there.",
    "You had a chance there, and that move lets it go.",
    "There was something to win for you.",
    "{Foe} had left you something to win.",
    "You had a better move: one that wins something.",
)
# Nothing falls: a mistake without a tactic. What the opponent gets out of it, or what the student could have done instead.
UNEASY = (
    "You lose no piece, but {foe} stands better now than a move ago.",
    "You lose no piece with that move, but your position gets worse.",
    "Your position was better before that move.",
    "Nothing is taken, and still that move makes things easier for {foe}.",
    "That move loses no piece. It does make your next moves harder.",
)
UNUSED = (
    "You lose no piece with that move, but you had a better one.",
    "There was a better move, and it was not about winning a piece.",
    "No piece is lost. But another move did more for you.",
    "You could have done more with that move.",
    "That move is not a disaster. There was a more useful one.",
)
FATAL = (
    "That one loses the game.",
    "After that you can no longer save the game.",
    "If that move stands, the game is over.",
    "{Foe} wins after that.",
    "There is no way back after that move.",
)
AS_WELL = (
    "That does not work either.",
    "{Foe} has an answer to that one, too.",
    "That one costs you something, too.",
    "{Foe} can win something after that one as well.",
    "Not that one either: look at what {foe} can do now.",
)
NOT_YET = (  # nothing goes wrong, but the chance is gone again
    "That is not it yet.",
    "There is still something better.",
    "You can do better than that.",
    "The better move is still there.",
    "Not yet. Something better is there.",
)
SHARE = (
    "{Share} of the players at your level choose it too.",
    "{Share} of the players at your level would have done the same.",
    "{Share} of the players at your level play it as well.",
)

# How she connects a mistake with an old one, once it has been found. The end of the sentence comes from the stored row (memory.happened).
# {first}: the move they have taken back, by its name. Said only when nothing just before it makes clear which move she means.
CONNECT = (
    "Same as {when}, against {foe}: {what}.",
    "You know this one. {When}, against {foe}, {what}.",
    "You have had this before. {When}, against {foe}, {what}.",
    "Do you remember {foe}, {when}? There {what}.",
    "It happened {when}, against {foe}, as well: {what}.",
    "{Foe} did the same to you {when}: {what}.",
    "That makes two. {When}, against {foe}, {what}.",
    "~That rings a bell: {when}, against {foe}, {what}.",
)
CONNECT_LATE = (
    "{First} would have been the same as {when}, against {foe}: {what}.",
    "Do you remember {foe}, {when}? There {what}. {First} would have let it happen again.",
    "One more thing about {first}. {When}, against {foe}, {what}. It is the same kind of trouble.",
    "{Foe} caught you with that {when}: {what}. {First} would have allowed it again.",
    "You know the trouble with {first}. {When}, against {foe}, {what}.",
)
# Nothing special fell, but it came about in the same way (luft/board/cause.py). The pieces are those of the old game.
SAME_WAY = {
    "left": (
        "You had that {when}, against {foe}: your {mover} moved, and your {victim} on {land} had lost a protector.",
        "That is how your {victim} on {land} got into trouble {when}, against {foe}: the {mover} that protected it had moved away.",
        "You know this one from {foe}, {when}. There it was your {mover} that moved away from the {victim} it was protecting.",
        "{When}, against {foe}, your {mover} left in the same way. Your {victim} on {land} was what it had been protecting.",
    ),
    "left_square": (
        "Same as {when}, against {foe}: your {mover} had been covering {land}, and it moved.",
        "{When}, against {foe}, your {mover} stopped covering {land}, and {foe}'s {striker} could go there.",
        "You had that {when}, against {foe}. The square was {land}, and the {mover} that covered it had just moved.",
    ),
    "opened": (
        "{When}, against {foe}, your {mover} opened a line in the same way, with {foe}'s {striker} at the other end.",
        "You opened a line {when}, too, against {foe}: your {mover} moved, and {foe}'s {striker} had a free way.",
    ),
    "into": (
        "{When}, against {foe}, your {mover} went to {land}, and {foe}'s {striker} was looking there already.",
        "You did the same {when}, against {foe}: your {mover} went to {land}, and {foe}'s {striker} was covering it.",
        "Same as {when}, against {foe}. That time your {mover} went to {land}, where {foe}'s {striker} could take it.",
    ),
    "into_guard": (
        "{When}, against {foe}, your {mover} took a {taken} on {land}, and {foe}'s {striker} was protecting it.",
        "Same as {when}, against {foe}: your {mover} took a {taken} that {foe}'s {striker} was protecting.",
        "You took something with a protector {when}, too: {foe}'s {taken} on {land}, with a {striker} behind it.",
    ),
    "before": (
        "{When}, against {foe}, it was there before your move, too: {foe}'s {striker} could already take your {victim} on {land}.",
        "Same as {when}. {Foe}'s {striker} could already take your {victim} on {land}, and you played something else.",
        "You had one like that {when}: {foe}'s {striker} could take your {victim} on {land} before you had even moved.",
    ),
    "before_square": (  # nothing stood where the blow landed
        "{When}, against {foe}, it was there before your move, too: {foe}'s {striker} could already go to {land}.",
        "Same as {when}. {Foe}'s {striker} could already go to {land}, and you played something else.",
        "You had one like that {when}: {foe}'s {striker} could go to {land} before you had even moved.",
    ),
}
ABOUT_FIRST = ("One more thing about {first}.", "{First} was not the first of its kind.", "Before we go on, a word about {first}.", "About {first}, one thing.")
# The move is another one, and the thinking behind it is the same. The words are theirs, from that day (memory.alike).
# She has just said what the thinking was: then it is clear what "that" is.
ECHO = (
    "It was like that {when}, against {foe}, too. \"{Words}\", you said.",
    "{When} you put it like this: \"{words}\". It was the same thing.",
    "Same as {when}, against {foe}. Your words then: \"{words}\".",
    "The same thing happened {when}, against {foe}. \"{Words}\", you told me.",
    "Remember {foe}, {when}? \"{Words}\", you said.",
    "You told me about one like that {when}, against {foe}: \"{words}\".",
    "{When}, against {foe}, it was no different. You said: \"{words}\".",
    "\"{Words}\". That was you, {when}, against {foe}.",
)
ECHO_LATE = (
    "Behind {first} was the same thought as {when}, against {foe}: \"{words}\".",
    "{When} you told me: \"{words}\". {First} came about in the same way.",
    "One thing about {first}. {When}, against {foe}, you told me: \"{words}\". It fits here, too.",
    "{First} came from the same place as a move against {foe}, {when}. \"{Words}\", you said.",
    "I had to think of {foe}, {when}. \"{Words}\", you told me then. {First} was the same again.",
    "{When}, against {foe}, you told me: \"{words}\". It was no different with {first}.",
    "Do you remember {foe}, {when}? \"{Words}\", you said. And now {first}.",
    "What was behind {first} we have had before. {When}, against {foe}: \"{words}\".",
    "It was the same with {first} as with a move {when}, against {foe}. You said then: \"{words}\".",
    "\"{Words}\", you said {when}, against {foe}. Put {first} next to that.",
)
# The word at the end of "why not this move?".
THAT_IS_WHY = (
    "That is why not.",
    "So that one does not work.",
    "That is the problem with it.",
    "So that move costs you something.",
)
# A position without a trick for them. One natural move in it would have been a mistake, and they did not play it.
AVOIDED = (
    "There was nothing to win here, but one move to stay away from: {that}.",
    "It was a quiet position, with one thing to avoid: {that}.",
    "Nothing to win in this one. {That} would have been a mistake.",
    "No trick here. The move to keep away from was {that}.",
    "A quiet one. {That} would have cost you something.",
)
BEST = (
    "That is the best move here.",
    "I know nothing better here.",
    "There is nothing better on the board.",
    "I would have played that too.",
    "~If you had played that, I would have stayed in my chair.",
)
PLAYABLE = (
    "You can play that.",
    "That works.",
    "Nothing bad comes of it.",
    "That one is fine.",
    "There is nothing wrong with that one.",
    "~You could do that and sleep well.",
)
SLOWLY = (
    "No piece is lost, but your position gets worse.",
    "It loses nothing you could count. You would still be worse off than now.",
    "You lose no piece. The position gets worse all the same.",
)
WALKS_PAST = (
    "It can be played, but you had something better.",
    "That is playable. There is more in the position than that.",
    "You can do that. You can also do better.",
    "It is not punished. It just is not the most you can get here.",
)

# The same when it is no small thing that they leave lying there.
WALKS_PAST_BEHIND = ("You are worse after it. You would be less so with something better.", "{Foe} stands better then. There was a better move for you.", "After that {foe} is clearly better. Something else gives you more.")
WALKS_PAST_A_LOT = (
    "That one lets a big chance go by.",
    "You leave something big lying on the board with that.",
    "There is something much better here, and it matters a good deal.",
)
STANDS_BETTER = ("After that {foe} stands better.", "And {foe} is the one who stands better then.", "{Foe} stands better after it.")


def walks_past(pick, v, foe: str) -> str:
    """An honest word about a move that misses something: whether that is a small thing or a big one, and who stands better then."""
    if v.drop < 20:
        return pick(filled(WALKS_PAST_BEHIND, foe=foe)) if v.win_after < 30 else pick(WALKS_PAST)
    return f"{pick(WALKS_PAST_A_LOT)} {pick(filled(STANDS_BETTER, foe=foe))}" if v.win_after < 40 else pick(WALKS_PAST_A_LOT)


# Said when they get one of their own old mistakes right.
REDEEMED = (
    "This one got you {when}, against {foe}. Not today.",
    "{When}, against {foe}, you walked into it. This time you did not.",
    "That is the one from {foe}. Settled.",
    "{When} it cost you something, against {foe}. Now it did not.",
    "{When} that one went to {foe}. Today it is yours.",
    "~{Foe} would not get away with it a second time.",
    "~That debt is paid. It was from {foe}.",
    "~You owed yourself that one since {foe}.",
)
MOMENTS = (  # {n}: how many, {a} and {b}: the numbers of the first two moves
    "one|I have a question about move {a}.",
    "one|Move {a} is the one I would talk about.",
    "one|At move {a} I would have liked to ask you something.",
    "one|There is one move I kept quiet about, number {a}.",
    "one|Move {a} made me curious.",
    "one|I kept one question for now. It is about move {a}.",
    "one|I would like to hear what you thought at move {a}.",
    "one|Only move {a} I would look at once more.",
    "two|Moves {a} and {b} are the ones I would talk about.",
    "two|I have two questions, about move {a} and about move {b}.",
    "two|At moves {a} and {b} I would have liked to ask you something.",
    "many|I have {n} questions for you. The first is about move {a}.",
    "many|There are {n} moves I kept quiet about.",
    "many|I kept {n} questions for now.",
    "many|{N} of your moves I would like to hear more about.",
    "many|{N} things I did not want to interrupt you for.",
)


_ALL = [t for v in (*LINES.values(), COST, MISSED, UNEASY, UNUSED, FATAL, AS_WELL, SHARE, CONNECT, CONNECT_LATE, ECHO, ECHO_LATE, THAT_IS_WHY, BEST, PLAYABLE, SLOWLY, WALKS_PAST, WALKS_PAST_A_LOT, STANDS_BETTER, REDEEMED, MOMENTS) for t in v] + [t for v in SAME_WAY.values() for t in v]
_DRY = re.compile("|".join(re.sub(r"\\\{\w+\\\}", ".{1,80}?", re.escape(t[1:])) for t in _ALL if t[0] == "~"))
APART = 25  # of her lines between two dry ones
SOME = 0.07  # how often a dry one is wanted at all
FAR = 1500  # how many of her lines she looks back for a dry one she has used before
LATELY = 400  # and for a plain one


def pick(options, recent: list[str], rng) -> str:
    """One of these. A plain line may come back, nobody notices "Your move." A dry one (it begins with ~) is noticed: it comes
    once in a long while, never close to another one, and no image is used twice in the same stretch. `recent`: newest first."""
    plain, dry = [o for o in options if o[:1] != "~"], [o[1:] for o in options if o[:1] == "~"]
    if dry and (not plain or rng.random() < SOME) and not any(_DRY.search(t) for t in recent[:APART]):
        far = "\n".join(recent)
        if fresh := [o for o in dry if o not in far and not style.worn(o, recent)]:
            return rng.choice(fresh)
    if not plain:
        return rng.choice(dry)
    said = [_bare(r) for r in recent[:LATELY]]
    age = {o: next((i for i, r in enumerate(said) if _bare(o) in r), LATELY) for o in plain}
    rested = [o for o in plain if age[o] >= 0.7 * max(age.values())]  # one of those that have not been used for longest
    return rng.choice([o for o in rested if not style.worn(o, recent)] or rested)


@lru_cache(maxsize=4096)
def _bare(text: str) -> str:
    """The same sentence about Rosa's knight and about Tomasz's rook is the same sentence."""
    return style.shape(text)


_SAME_WORD = (r"\bshow", r"\blook", r"\btalk", r"\bback\b", r"\bask\b", r"\bminutes\b")


def shall_we(before: str, them: str) -> tuple[str, ...]:
    """The question behind it, and not with the same word again: 'I would like to show you one moment. Shall I show you?'"""
    return tuple(q for q in lines("shall_we", them=them) if not any(re.search(w, before) and re.search(w, q) for w in _SAME_WORD))


def moments(at: list[int], number: str, recent: list[str], rng) -> str:
    """What there is to talk about after a game. `at`: the numbers of the moves, in the order of the game. `number`: how many, as a word."""
    flags = {"one"} if len(at) == 1 else {"many", "two"} if len(at) == 2 else {"many"}
    return pick(filled(hints.usable(MOMENTS, flags), n=number, a=str(at[0]), b=str(at[min(1, len(at) - 1)])), recent, rng)


def connect(m, rng, last: list[str] = (), first: str = "") -> str:
    """The sentence that ties this moment to an old one. Everything in it comes from the stored row. `first`: the move that is
    meant, at the end of the talk, when another one stands on the board."""
    return _tie(CONNECT_LATE if first else CONNECT, m, rng, last, what=rng.choice(m.data["what"]), first=first)


def same_way(m, rng, last: list[str] = (), first: str = "") -> str:
    """The old mistake came about in the same way."""
    c = m.data["cause"]
    way = SAME_WAY.get(f"{c.kind}_square" if not c.words["victim"] else c.kind) or SAME_WAY[c.kind]
    return (f"{pick(filled(ABOUT_FIRST, first=first), list(last), rng)} " if first else "") + _tie(way, m, rng, last, **c.words)


def echo(m, rng, last: list[str] = (), first: str = "") -> str:
    """The same for the thinking behind the move, with what they said about it then."""
    return _tie(ECHO_LATE if first else ECHO, m, rng, last, words=m.data["quote"], first=first)


def _tie(forms, m, rng, recent, /, **more: str) -> str:
    return pick(filled(forms, when=m.when, foe=m.foe, **more), list(recent), rng)


_FILLER = re.compile(r"^(?:(?:so|well|oh|um+|uh+|hm+|yeah|yes|ok(?:ay)?|honestly|i mean|i guess|like|and|but|then|sorry|to be honest|ha(?:ha)?)\b[\s,.…-]*)+", re.I)
_LOOKS = re.compile(r"\bi (?:\w+ )?(?:look|check|ask|count|saw|see|went|follow|thought about|kept|made sure|compar)\w*", re.I)


def essence(text: str, looked: re.Pattern) -> str:
    """The one sentence of theirs that is worth keeping, word for word. Empty when there is none."""
    parts = [_FILLER.sub("", p).strip(" ,;-") for p in re.split(r"(?<=[.!?…])\s+|\s+(?:—|–|-)\s+(?=(?:i|this time|before)\b)", " ".join(text.split()), flags=re.I)]
    good = [p for p in parts if 4 <= len(p.split()) <= 24 and "?" not in p]
    if not good:
        return ""
    best = max(good, key=lambda p: (bool(looked.search(p)), bool(_LOOKS.search(p)), -abs(len(p.split()) - 12)))
    return best[:1].upper() + best[1:]


def lasting(sentence: str, looked: re.Pattern) -> bool:
    """How they looked is worth reading again before the next game. "The pawn on e4 just takes it" is not."""
    return bool(looked.search(sentence) or _LOOKS.search(sentence)) and not re.search(r"\b[a-h][1-8]\b|\bnow\b", sentence)


def lines(kind: str, **words: str) -> tuple[str, ...]:
    return filled(LINES[kind], **words)


_UNCLEAR = re.compile(r"\b(?:that|it)\b(?! (?:position|helps)\b)", re.I)


def verdict(pool: tuple[str, ...], after: str, foe: str) -> tuple[str, ...]:
    """The plain word that the move fails. `after`: "credit" (something was right about it), "remark" (she has spoken of something
    else) or nothing. "Though" needs something to stand against, and after a remark "that" would be the wrong thing."""
    out = pool if after == "credit" else tuple(t.replace(", though", "") for t in pool)
    if after == "remark":
        out = tuple(re.sub(r"\b(t)(?:he|hat) move\b", lambda m: "Your move" if m[1] == "T" else "your move", t, flags=re.I) for t in out)
        out = tuple(t for t in out if not _UNCLEAR.search(t)) or out
    return filled(out, foe=foe)


def filled(pool: tuple[str, ...], **words: str) -> tuple[str, ...]:
    words |= {k[:1].upper() + k[1:]: v[:1].upper() + v[1:] for k, v in list(words.items())}
    out = (t.format(**words) for t in pool)
    return tuple(agree(t) for t in out) if words.get("he") == "they" else tuple(out)
