# The Chess.com coach: what to match and what to beat

Reference notes for Luft, researched on 27 December 2026 from public sources.

**In short.** People like the Chess.com coach because it is *there*. It answers every move in a line or two, stops you before a blunder is punished, and lets you take the move back without losing face. Where it stops short is the teaching. It often says that another move is better without saying why, you cannot ask it anything, and it hardly remembers you from one game to the next. According to a summary of an August 2026 interview with Chess.com's CEO, a chat coach that looks at a week of your games is in development. I found no sign that it has shipped.

**How sure each fact is**

* **[V]** Verified: I read the page, watched the recording or looked at the image myself.
* **[S]** Search only: the text reached me through a search tool, because the page turns automated visitors away or I did not open it. Treat it as a paraphrase.
* **[I]** My own inference or observation.

**Three things called "coach".** *Play Coach* is a game against the coach on Chess.com. *Game Review* is the coach going through a finished game. *Dr. Wolf* is a separate, older app that Chess.com owns. ElevenLabs quotes the same product manager about both ([2024][el-wolf], [2025][el-iconic]) [V]. I found no public picture of Play Coach's game screen, so the second-by-second detail below comes from a 50-second recording of Dr. Wolf. It is always labelled, and Play Coach may differ.

---

## How it works, moment to moment

### Play Coach: a game against the coach

* **Start.** You pick a colour (or random) and a level, and each level shows an approximate rating. Coach David is the default, one of four house coaches. Twelve celebrity coaches are available too, but the advice stays the same ([CheckmateX][cmx-coach], quoting the help page) [V].
* **Levels.** Ten at launch ([beta announcement][n-beta]) [S]. In August 2026 a member complained that a 400-2600 range had been cut to three easy levels ([forum][f-levels]) [S], yet in October a Reddit user still played a coach set to 1200 ([CheckmateX][cmx-coach]) [V]. So the current choice is unclear.
* **After every move** the coach comments: tips, ideas, mistakes ([CheckmateX][cmx-coach]) [V]. With *Move feedback* on, it also shows the move's label and how much it changed the evaluation ([help page][s-play]) [S].
* **Hint.** First tap: what to aim for, or highlighted pieces. Second tap: the best move ([CheckmateX][cmx-coach]) [V].
* **Undo** takes the move back so you can try again, as often as you like ([help page][s-play], [beta announcement][n-beta]) [S].
* **Four switches:** suggestion arrows, threat arrows, evaluation bar, move feedback ([CheckmateX][cmx-coach]) [V]. Suggestions are green, threats to your pieces red ([help page][s-play]) [S].
* **Leaving.** The game saves itself and resumes "exactly where you left it" ([CheckmateX][cmx-coach]) [V].
* **Cost.** Free members get one coach game a month, Gold and above have no limit ([CheckmateX][cmx-coach], quoting the help page) [V]. [LearnChess][learnchess] says three a month [V], so the number is not certain.
* **Not found:** the wording of a greeting, whether Play Coach names the opening, and whether its strength changes during a game.

### A mistake, second by second (Dr. Wolf recording)

All from the [recording][wolf-clip] in ElevenLabs' article [V]. Times are measured from the moment the piece lands.

**The opening talk** is one line: "Let's play some chess." The first comment follows the first move at once: "Freeing the bishop and queen to enter the game while establishing a pawn in the center."

**The normal rhythm.** You move. The old text fades and a new card appears after about 0.4 seconds; the voice starts after about one second. The coach finishes its sentence, waits about 0.4 seconds, plays its own move, and comments on that in a second card. Its lines have 3 to 20 words, and more than half have seven or fewer.

**The mistake.** White leaves a knight where a pawn can take it.

| Time | What happens |
|---|---|
| Just before | The coach has attacked the knight and asks: "Can you see the threat?" No reply buttons appear. |
| 0 s | The same short click as for every other move. No error sound, no flash. |
| 0.1-0.4 s | The old text fades. The hint, take-back and menu buttons go grey. |
| 0.4-1.7 s | Nothing. The board stands still. |
| 1.7 s | A card, the voice and one red-brown arrow from the pawn to the knight arrive almost together: "You are allowing one of my pawns to make a winning capture of the knight." |
| 2.1-2.3 s | Two replies slide in: "Let's play on." and "I take back my last move." |
| Take-back tapped | The piece slides back, the arrow fades, and the coach says: "I have plenty of time." |
| Next move | The player saves the knight. The coach says: "I'm ahead, but don't give up." It never says that the knight is safe now. |

![Five stages of a mistake in Dr. Wolf](screenshots/chesscom/drwolf-mistake-moment-sequence.jpg)

### Game Review: going through a finished game

1. **Opening screen.** The coach's face with one line in a bubble, the evaluation curve with coloured dots, accuracy for both players, a count for each kind of move, and one large green button ([screenshot](screenshots/chesscom/chesscom-review-summary-coach-graph-labels.jpg)) [V]. There is also an estimated rating for that one game ([help page][s-rating]) [S].
2. **Stepping through.** "Next" jumps from key move to key move ([help page][s-review]) [S]. The bubble shows the label and the move, and the piece carries the same badge on the board ([screenshot](screenshots/chesscom/chesscom-review-move-bubble-phone.jpg)) [V].
3. **At a mistake.** *Retry* lets you look for the better move before you see it, and buttons such as *Show Fork*, *Show Lost Piece* and *Show Idea* explain the point ([thechesscoach.app][tcc]) [V]. *Show* plays the line on the board, *Best* explains the best move, and *Retry* offers a hint and reacts if the second try is also bad ([app help page][s-app]) [S].
4. **Arrows.** Green: a good option. Red: a threat or a mistake. Orange: the main idea. Blue: the opponent's plan ([help page][s-arrows]) [S].
5. **Settings.** Whose arrows to show (the coach's, the best move, both, none), key moves for you or the opponent, labels on the board, skills, autoplay, delay between moves, the coach's picture ([help page][s-review]) [S].
6. **Labels** measure how much of a win you gave away, on a scale from 0 to 1. Best: nothing. Excellent: up to 0.02. Good: up to 0.05. Inaccuracy: up to 0.10. Mistake: up to 0.20. Blunder: more. Brilliant is a good sacrifice, Great a critical find, Miss a missed chance ([help page][s-labels]) [S].
7. **Turning mistakes into practice.** Inside the review that is *Retry*. I found no Chess.com feature that brings your own mistakes back days later [S]. Dr. Wolf does this ([site][wolf-site]) [V].

### What is new in 2025 and 2026

| When | What | Source |
|---|---|---|
| June 2025 | Play Coach starts | [news][n-play] [S] |
| August 2025 | Celebrity coaches; the same coach in play, review, puzzles and lessons | [news][n-choose] [S] |
| November 2025 | ElevenLabs calls the product "one-way coaching" and "the first step toward a more interactive future" | [article][el-iconic] [V] |
| March 2026 | Coach's voice in puzzles (iOS) | [changelog][n-log] [S] |
| March 2026 | Long-term goal named by its AI lead: one coach that follows you across the site and knows your strengths, weaknesses and patterns | [news][n-march] [S] |
| July 2026 | An animated coach reacts while you solve puzzles and lessons | [changelog][n-log] [S] |
| August 2026 | CEO: a chat coach that reviews a week of games is in development, "later in 2026" | [interview summary][biggo] [V] |
| About September 2026 | Course Check shows where you left your opening course | [news][n-course] [S] |
| October 2026 | Skills: points for good habits, in Play Coach and Game Review | [changelog][n-log], [help page][s-skills] [S] |
| December 2026 | New move label "Tricky" | [changelog][n-log] [S] |

**Lessons and puzzles.** Lessons are now interactive exercises led by the coach, in place of videos ([help page][s-lessons]) [S]. In the daily puzzles the coach gives a tip after a miss ([news][n-lives]) [S].

**Not found:** a live chat or voice conversation with the coach, a "coach plan", or daily training led by the coach. *Insights* gives Diamond members statistics over all their games ([help page][s-insights]) [S], but I found nothing that connects it to the coach.

---

## What it does well

This is the match list. "Why" is my inference unless a source is given. The ten that matter most to a fan, in my judgement: **1, 2, 4, 8, 9, 12, 13, 16, 18 and 19**.

### While you play

1. **Every move gets an answer, in one or two short lines, within about a second.**
   * *Why:* you never have to wonder whether that was any good, and you never have to read a paragraph.
   * *Evidence:* "Move by move, your coach will guide you with useful tips, highlight strategic ideas, and point out your mistakes." (help page, quoted by [CheckmateX][cmx-coach]) [V]. Timing from the [Dr. Wolf recording][wolf-clip] [V].
2. **The line says what the move did on this board.**
   * *Why:* you learn what to look for next time, not only that you got it right.
   * *Evidence:* Dr. Wolf on a capture: "Capturing the free knight, protecting your queen by removing its attacker, and shielding your queen." ([screenshot](screenshots/chesscom/drwolf-specific-praise-and-skill-tag.jpg)) [V]. Its developer wants "a coach who will praise your good moves and explain what they're doing" ([Popular Science][popsci]) [V].
3. **The coach explains its own moves too.**
   * *Why:* you hear how a stronger player thinks, and learn that every move wants something.
   * *Evidence:* a second card after each of its moves, such as "Here I'm defending one of my pawns." ([Dr. Wolf recording][wolf-clip]) [V].
4. **Help comes in steps: an aim or a highlight first, the move only on a second tap.**
   * *Why:* you decide how much help you get. A Dr. Wolf user praises "progressively more pointed instruction on what move to make" (App Store, Canada, June 2025) [V].
   * *Evidence:* [CheckmateX][cmx-coach] [V].
5. **Threat arrows, suggestion arrows, evaluation bar and move feedback are four separate switches.**
   * *Why:* you can be warned without being told what to play.
   * *Evidence:* [CheckmateX][cmx-coach] [V].
6. **Now and then it asks instead of telling.**
   * *Why:* it makes you look before you are told.
   * *Evidence:* "At times, he'll gently suggest you reconsider a move, or ask a question at a critical moment." ([Dr. Wolf, App Store][as-wolf]) [V].
7. **The opponent gives you chances to use what you have learned.**
   * *Why:* a lesson that comes up in your next game feels like a lesson that worked.
   * *Evidence:* Dr. Wolf users: "it creates opportunities for me to identify and recognise opportunities and patterns" (UK, March 2025); "He will occasionally throw in a mistake, and ask you if you can find it" (UK, February 2020) [V].

### When you go wrong

8. **It stops the game before it punishes a blunder, and one red arrow shows the danger.**
   * *Why:* the lesson comes while you still remember what you were thinking, and the game is not ruined.
   * *Evidence:* [Dr. Wolf recording][wolf-clip] [V]. Play Coach does it with threat highlights and "are you sure?" style prompts ([MyChessPlan][mcp-review], rival) [V]. A [video description][yt-400] calls the instant warning about a hanging piece its most useful feature [S].
9. **Taking a move back is one tap, offered in the coach's own words, and always there as a button too.**
   * *Why:* it turns the mistake into a second try. Even a rival calls the "take-back-and-retry loop" underrated ([MyChessPlan][mcp-review]) [V].
   * *Evidence:* [Dr. Wolf recording][wolf-clip]; offered even after checkmate ([screenshot](screenshots/chesscom/drwolf-takeback-offered-in-dialogue.jpg)) [V].
10. **Playing on with the mistake is an equally respectable choice.**
    * *Why:* a user likes "the opportunity to stay with your mistake and continue the game" (US, April 2024) [V].
    * *Evidence:* "Let's play on." stands above "I take back my last move." ([Dr. Wolf recording][wolf-clip]) [V].
11. **Nothing is lost by needing help.**
    * *Why:* "it's here to teach you, not punish you" (Dr. Wolf, US, August 2026) [V]. A Reddit user likes that Play Coach "allows me to abruptly stop the game without guilt." (quoted by [CheckmateX][cmx-coach]) [V].
    * *Evidence:* unlimited hints and take-backs in [Dr. Wolf][as-wolf] [V]; Play Coach is a "non-competitive learning environment" ([ElevenLabs][el-iconic]) [V]. The ordinary bots do score it: you win fewer crowns the more help you use ([CheckmateX][cmx-coach]) [V]. I found no such count for the coach.

### Voice and character

12. **It speaks, so your eyes stay on the board. The text stays, and the voice can be muted by itself.**
    * *Why:* users say that ideas "seem to sink in more" when they can keep looking at the board ([ElevenLabs][el-wolf]) [V].
    * *Evidence:* same article [V]; mute switch from the [help page][s-manage] [S].
13. **The coach is somebody, and the same somebody everywhere.**
    * *Why:* people get attached to a person: "Choose levy as ur coach trust he is super cool and supportive" (Australia, December 2026) [V].
    * *Evidence:* the chosen coach appears in play, review, puzzles and lessons ([news][n-choose]) [S]. Of 2,000 recent Chess.com reviews, 85 mention the coach and 57 of those give five stars [V].
14. **The tone is calm, adult and kind, also when you are losing.**
    * *Why:* "I love how Dr. Wolf will tell you to take a break and come back tomorrow." (US, April 2026) [V].
    * *Evidence:* "I'm ahead, but don't give up." ([Dr. Wolf recording][wolf-clip]) [V].
15. **You choose the strength by approximate rating, and you can leave and come back to the same position.**
    * *Why:* a fair game, and no need to finish it in one sitting.
    * *Evidence:* [CheckmateX][cmx-coach], quoting the help page [V].

### After the game

16. **The review opens with one sentence, one curve and one big button.**
    * *Why:* you see at once how it went, and there is nothing to decide.
    * *Evidence:* [screenshot](screenshots/chesscom/chesscom-review-summary-coach-graph-labels.jpg) [V].
17. **"Next" jumps only to the moments that matter.**
    * *Why:* a review takes a few minutes instead of forty moves.
    * *Evidence:* [help page][s-review] [S].
18. **You can try again before you see the answer, with a hint if you want one.**
    * *Why:* finding it yourself is what makes it stick.
    * *Evidence:* "Retry lets you find the better move yourself before you see it." ([thechesscoach.app][tcc]) [V]; hint and reaction from the [app help page][s-app] [S].
19. **Buttons are named after the idea and play it on the board:** *Show Fork*, *Show Lost Piece*, *Show Idea*.
    * *Why:* you watch the punishment happen instead of reading notation.
    * *Evidence:* [thechesscoach.app][tcc] [V], [app help page][s-app] [S].
20. **Words in the explanation are live.** Tap a highlighted word and its square or arrow appears on the board.
    * *Why:* many improving players still read coordinates slowly, and this saves the translation.
    * *Evidence:* [Chessdock][chessdock] [V]. In the [Dr. Wolf recording][wolf-clip] "e5" is underlined while the e5 square glows pale blue [V].
21. **One glance tells you what kind of move it was.** The badge and colour are the same on the piece, in the bubble, in the move list and in the counts.
    * *Why:* you learn the system once.
    * *Evidence:* [phone](screenshots/chesscom/chesscom-review-move-bubble-phone.jpg) and [tablet](screenshots/chesscom/chesscom-review-layout-tablet.jpg) screenshots [V].
22. **Good habits get a name and are counted in your own games.**
    * *Why:* you see progress that is not a rating. "Especially like "skills" in game review" (Australia, November 2026) [V].
    * *Evidence:* [help page][s-skills] [S]; Dr. Wolf marks topics as "Mastered" ([screenshot](screenshots/chesscom/drwolf-lesson-mastery-list.jpg)) [V].
23. **It knows your openings.** The review bubble names the opening and shows how often you have played it and how you score.
    * *Why:* "this happens to you a lot" is more interesting than theory.
    * *Evidence:* [help page][s-review], [Course Check][n-course] [S]. One forum post says a redesign removed the results [S].
24. **Your own mistakes come back as practice (Dr. Wolf).**
    * *Why:* you repair your own chess, not somebody else's.
    * *Evidence:* "Dr. Wolf remembers all your moves and goes over them again" ([App Store][as-wolf]), with spaced repetition ([site][wolf-site]) [V].
25. **There is always one obvious next step.**
    * *Why:* a beginner should not have to plan their own training.
    * *Evidence:* one glowing tile and one "Next Lesson" button ([screenshot](screenshots/chesscom/chesscom-learn-path-one-next-step.jpg)) [V].

---

## Where it falls short

Store reviews are quoted with country and month only. "Rival" marks an opinion from a site that sells its own chess product, so it has a reason to be critical. The five most worth attacking, in my judgement: **1, 3, 4, 5 and 7**.

1. **It says another move is better, but often not why.** Of 737 Dr. Wolf reviews, 36 ask for the reason behind a move or a verdict, and 25 praise the explanations (my hand count) [V]. "Ok great, but why." (US, January 2026) [V]. Members say the same about the Chess.com coach ([forum][f-why], [forum][f-notexplain]) [S]. "it names the tactic, rarely the plan" ([LearnChess][learnchess], rival) [V].
2. **The lines are generic and repeat.** "It seems really generic and never gives any actual insight for the match." (Chess.com, Canada, December 2026); "he needs a wider variety of phrases" (Dr. Wolf, US, November 2025) [V]. About Game Review: "Same coaching language for 400 ELO and 2000 ELO players." ([improvemychess][improve], rival) [V]. A member reports the same comments whichever coach you choose ([forum][f-same]) [S].
3. **You cannot talk to it, not even to answer its own questions.** "Today, Play Coach offers one-way coaching" ([ElevenLabs][el-iconic]) [V]. "And there is no one to ask." (Dr. Wolf, US, November 2025); "my only request is to be able to chat to the bots and coach" (Chess.com, Australia, October 2026) [V]. In the recording it asks "Can you see the threat?" and shows no way to reply [I].
4. **It hardly remembers you.** "a superb feedback loop with no memory and no priorities" ([MyChessPlan][mcp-review], rival); "Each review starts from zero" ([Square One][square1], rival) [V]. To be fair, Skills and Dr. Wolf's practice do carry over. I found no example of a coach saying "this is the third time".
5. **It hands you the answer.** "The app often tells me what move to make without teaching me how to analyze the position" (Dr. Wolf, US, September 2026); "I would welcome a delay before the next move is suggested to allow me to think" (Dr. Wolf, UK, January 2026) [V]. On Chess.com the second hint is already the move [V], and review arrows give the best move away unless you find the switch ([forum][f-useless]) [S].
6. **It is sometimes wrong or contradicts itself.** Dr. Wolf warned one user against moving the queen, then hinted that very move (US, April 2025) [V]. Members report a hint that was later marked an inaccuracy ([forum][f-hint]) and advice to win a piece where none could be won ([forum][f-piece]) [S]. "Treat the coach as a first draft of the story, not the story." ([ChessGrader][grader], rival) [V].
7. **Praise and labels are cheap.** "Towards the end Dr. Wolf will sometimes compliment my blunders" (US, May 2025) [V]. Chess.com's quick summary shows "3 move types (usually the flattering ones, in my experience)" (Canada, December 2026), and brilliant moves shown there can vanish in the full review (UK and Canada, December 2026) [V]. Its own store picture calls someone with 58.2 accuracy "a true endgame maestro" [V].
8. **It does not close the loop.** After the take-back in the recording the player saves the knight, and the coach talks about the score instead [I].
9. **The level does not always fit.** "I can beat a 1600 bot, but the 1600 coach destroys me." (Reddit, quoted by [CheckmateX][cmx-coach]) [V]. Levels cut to three easy ones ([forum][f-levels]) [S].
10. **You cannot look back while you play.** Only undo, no stepping through earlier positions ([forum][f-back]) [S]. A Dr. Wolf user misses the same thing (US, October 2025) [V].
11. **It nags, starts by itself and is hard to switch off.** "popping up ever now and again to nag you unless you pay up" (Chess.com, UK, December 2026) [V]. Threads ask how to disable the coach everywhere ([forum][f-disable]), complain about a waving picture ([forum][f-wave]) and a voice that starts by itself ([forum][f-voice]), and call skill points patronising ([forum][f-skill]) [S].
12. **The artificial voices put some people off.** "deeply upsetting and ruined the game for me" (Chess.com, UK, December 2026); "weird pauses in their speaking cadence" (Dr. Wolf, US, October 2025) [V].
13. **The good parts cost money.** One full review a day for free members, and explanations on every move only with Diamond ([thechesscoach.app][tcc]) [V]. 31 of the 85 coach reviews also mention limits or paying [V].
14. **The bubble gets in the way.** It can cover the evaluation bar and has to be dragged aside ([app help page][s-app]); members call it bright and slow ([forum][f-bubble]) [S].

---

## How we match it, item by item

Same numbers as in "What it does well". The note at the end compares each item with `docs/ARCHITECTURE.md`, `docs/DESIGN.md` and `DECISIONS.md` as they stood on 27 December 2026. "Covered" means that it is described there, not that it is built.

**Not in those documents yet: 3, 14, 20 and 23.**

1. React to every move within half a second, even if only with a glance, a pencil note or three words, and keep full sentences for moves that deserve one. *Partly: Maren may stay silent, so decide how present she is on ordinary moves.*
2. Every comment names a piece, a square or a threat in this position. A sentence that would fit any other game is rejected. *Covered.*
3. After each opponent move, one tap ("What does that do?") gives the reason in one sentence. The opponent waits until Maren has finished speaking. *Not yet.*
4. Each tap on "A hint" gives exactly one step more, and the move itself is always the last step. *Covered.*
5. Threat marks get their own on/off switch, apart from any suggestion. Without an evaluation bar, "Who is better?" must get an answer in words. *Partly: the overlays fade by themselves, no switch is described.*
6. Whenever Maren asks, the student can answer by voice, by text or by tapping the board. *Covered for voice and text; add tapping.*
7. Opponents steer towards the idea of the last lesson without announcing it, and Maren mentions it only once it has been found or missed. *Covered (traps).*
8. Stop before the opponent replies, hold still for about 1.7 seconds, then ask one short question. If the student does not see it, the single red arrow comes quickly, so that the question never feels like an exam. *Covered.*
9. "Take it back" is one tap in every moment and is available at any time in a game, even after checkmate. *Covered; make sure the limit of three buttons never hides it.*
10. "Play on" stands next to it in the same size, and the review comes back to the mistake without reproach. *Covered.*
11. Never count or score hints and take-backs where the student can see it. Decide whether a game with take-backs counts in the record against that opponent, and say so before it matters. *Partly.*
12. Text first, voice within half a second, marks in time with the words. One tap mutes Maren and leaves the move sounds on. *Partly: only one volume control is described. Each beat has its own audio clip, so watch the gaps between sentences.*
13. One person in the lobby, the game, the review and the cards, with steady opinions and humour. *Covered. Fans also like that the coach is the opponent, so consider letting the student play Maren.*
14. Steady warmth when the student is losing. Maren notices a run of tired games and suggests stopping for today. *Not yet.*
15. Every opponent shows an approximate rating, and closing the browser in the middle of a game loses nothing. *Covered.*
16. The review opens with one sentence from Maren about this game, the pressure curve, and one main button. Numbers come later, if at all. *Partly: the curve is described, the opening screen is not.*
17. One button leads to the next marked moment, and an ordinary game has at most five. *Covered, except for the limit.*
18. Every marked moment starts as a try, and Maren says what the second attempt changes. *Covered; it must work in the review too.*
19. Once the idea is out, the button carries its name ("Show the fork") and plays it slowly on the board. Before that, the label must not give it away. *Partly: the button is a general "Show me".*
20. Any square, piece or chess term in Maren's sentence can be tapped and lights up on the board. A term also opens a one-line explanation. *Not yet.*
21. No badges, as decided. Instead each marked moment gets one plain name and one colour, the same on the board, on the curve and in the notebook. *Partly.*
22. The fog map also clears when a good habit shows up in an ordinary game, not only after lessons. *Covered in principle; worth stating.*
23. Name the opening in plain words, say how often the student has had it and how that went, and mark the first move where they left what they know. *Not yet.*
24. Mistakes come back as cards after a day, a week and a month, with the date and the opponent, so that they feel like the student's own game. *Covered.*
25. The lobby offers one main thing to do today, with one line that says why. *Partly: a main button exists, the lobby is not described.*

---

## How we go past it

The checks and numbers are my proposals. The numbers in brackets point to "Where it falls short".

1. **A question that waits for an answer (3, 5).** At the right moment Maren asks one thing: "What did that pawn just attack?" The student taps the square, says it or types it. Nothing is drawn until they have answered or asked for help. *Check: in 20 mistake moments, no arrow, square or move appears before the first answer.*
2. **You can interrupt her (3).** "Why not just take it?" She plays your idea on the board and lets you see what happens. *Check: for 20 "why not this move?" questions, exactly that move is tried on the board.*
3. **She remembers you, with proof (4).** "That is the third loose knight this week." She says it only when the games are stored, and a tap opens them. *Check: every memory opens the positions it came from.*
4. **She closes the loop (8).** After a second try she says what it repaired, or that the problem is still there. *Check: no take-back is followed by a remark about something else.*
5. **Praise for the thinking, not for the move (7).** "You saw the pawn coming before I said a word." Routine recaptures and developing moves get a nod at most. *Check: at most one move in ten is praised, and never one that loses something.*
6. **Nothing unchecked, and honest doubt (6).** Every claim about the board is tested before she says it. When the only reason is a long computer line, she says that it is not worth memorising yet. *Check: play every hint and run it through the review; none may come back as a mistake.*
7. **A reason you can use in the next game (1, 2).** A reason has two parts: what changes on the board within two moves, and the question that would have found it. If two moves are almost equally good, she teaches the simpler one. *Check: every explanation names what is won or lost, and by which move.*
8. **One lesson per game, and then quiet (4, 11).** The review ends with one sentence to take along and one position for tomorrow. The student sets how much Maren talks, and nothing pops up by itself. *Check: outside a lesson or a game, nothing moves or speaks unless the student did something.*

---

## UI details

### Where things sit

* **Phone, review:** coach card on top, board below it, evaluation curve under the board, actions at the bottom (*Show*, *Best*, *Retry*) [V].
* **Tablet, review:** board on the left. On the right, from top to bottom: coach card, move list, curve [V].
* **Dr. Wolf, game:** portrait at the top left, speech cards beside it, three buttons right under the portrait (hint, take back, more), then the board. The student's replies sit on the right in a lighter tone, so it reads like a conversation [V].

### Rhythm (Dr. Wolf recording, measured) [V]

| Moment | Time |
|---|---|
| New text after the student's move | fades in 0.4-0.65 s after the piece lands |
| Voice after the student's move | starts after 0.8-1.1 s |
| The coach's own move | lands about 0.4 s after the voice has stopped, every time |
| First reaction to the mistake | 1.7 s |
| Threat arrow | fades in over about 0.75 s |
| Length of a spoken line | 0.5-4.4 s |
| Gap between two sentences | about 0.65 s (one user complains of "weird pauses") |

**What this means for us [I].** A language model, the checks and the speech will hardly fit into half a second. Ordinary reactions need lines prepared while the student is still thinking. A mistake is different: its natural pause of about 1.7 seconds is the time in which the real sentence can be written.

### Sound and motion

* The click is about as loud for the mistake as for any other move, and there is no "wrong" sound [V, Dr. Wolf]. I found nothing about sounds for particular labels in Game Review.
* Skills appear with a short animation, and the whole feature can be switched off ([help page][s-skills]) [S].

### Colours (sampled from the store pictures, so approximate) [V]

| Use | Colour | Use | Colour |
|---|---|---|---|
| Brilliant `!!` | `#26C2A3` teal | Light squares | `#EEEED2` |
| Great `!` | `#749BBF` blue | Dark squares | `#769655` |
| Best (star) | `#81B64C` green | Last move | `#F5F682` / `#B7C642` yellow |
| Inaccuracy `?!` | `#F7C631` yellow | Background | `#262421` |
| Mistake `?` | `#FFA459` orange | Panels | `#3B3835` |
| Miss (cross) | `#FF7769` light red | Main button | `#78AF4B` to `#68A249` green |
| Blunder `??` | `#F8412D` red | Coach's bubble | `#FFFFFF` |

Only the notable moves are coloured in the move list [V]. That restraint is what makes the colours readable [I].

### The saved pictures

They are Chess.com's own store and press material, kept small and for comparison only. Do not use them in the app.

| Picture | What it teaches us |
|---|---|
| [Mistake, five stages](screenshots/chesscom/drwolf-mistake-moment-sequence.jpg) (Dr. Wolf; captions are mine) | The best model for stopping a game: stillness, one sentence, one arrow, two replies. Stage 5 shows the loop left open. |
| [Take-back offered in dialogue](screenshots/chesscom/drwolf-takeback-offered-in-dialogue.jpg) (Dr. Wolf) | Even checkmate gets a second chance, in the coach's voice and not in a system dialog. |
| [Specific praise and skill tag](screenshots/chesscom/drwolf-specific-praise-and-skill-tag.jpg) (Dr. Wolf) | Praise lists what the move achieved, and a small tag on the board names the skill. |
| [Two cards, underlined terms](screenshots/chesscom/drwolf-two-cards-tappable-terms.jpg) (Dr. Wolf) | A principle first, then the concrete advice. It also gives the best move away at once. |
| [Lesson list](screenshots/chesscom/drwolf-lesson-mastery-list.jpg) (Dr. Wolf) | Small, plainly named skills ("Moving Hanging Pieces to Safety"), each with visible progress. |
| [Review, opening screen](screenshots/chesscom/chesscom-review-summary-coach-graph-labels.jpg) | One sentence, one curve, one button. The sentence flatters, and the table below is more than a beginner needs. |
| [Review, one move](screenshots/chesscom/chesscom-review-move-bubble-phone.jpg) | Badge, bubble and board say the same thing. The bubble gives the label and the move, but no reason. |
| [Review on a tablet](screenshots/chesscom/chesscom-review-layout-tablet.jpg) | The coach sits next to the board, at eye level, with the move list below. |
| [Learn path](screenshots/chesscom/chesscom-learn-path-one-next-step.jpg) | One glowing next step, one button. |

---

## Sources

### Read or viewed directly [V]

* Chess.com on the [App Store][as-chess] and [Google Play][gp-chess]: descriptions and pictures. 2,000 App Store reviews from Apple's public feeds (US, UK, Canada, Australia; September to December 2026).
* Dr. Wolf: [App Store][as-wolf], [website][wolf-site], and 737 App Store reviews (2018 to 2026).
* ElevenLabs on [Dr. Wolf, May 2024][el-wolf] (with the [recording][wolf-clip]) and on [Play Coach, November 2025][el-iconic].
* [Popular Science][popsci] and [ChessTech][chesstech] on how Dr. Wolf teaches.
* [Summary of the CEO's interview, August 2026][biggo].
* [CheckmateX on Chess.com's coaches, October 2026][cmx-coach] and [on Dr. Wolf][cmx-wolf]; [Chessdock][chessdock]; [ChessDrive][chessdrive]; [ChessGrader][grader].
* MyChessPlan ([one][mcp-review], [two][mcp-honest]), [LearnChess][learnchess], [Square One][square1], [thechesscoach.app][tcc], [improvemychess][improve].
* **Read the last two lines with care:** all these sites offer chess products of their own. I trust them for what they quote from Chess.com, less for their verdicts.

### Seen only through search [S]

* Chess.com help: [Play Coach][s-play], [managing the coach][s-manage], [Game Review][s-review], [Game Review in the app][s-app], [lessons][s-lessons], [arrow colours][s-arrows], [labels][s-labels], [game rating][s-rating], [Skills][s-skills], [Insights][s-insights].
* Chess.com news: Play Coach ([beta][n-beta], [launch][n-play]), [choose your coach][n-choose], [State of Chess, March 2026][n-march], [daily puzzle lives][n-lives], [Course Check][n-course], [changelog][n-log].
* The forum threads and the video linked above.

### What I could not access or verify

* **Chess.com's own pages.** They turn automated visitors away, and I did not try to get around that. Wording marked [S] has not been checked against the page.
* **Play Coach itself.** No account, no live game, no public picture of its game screen. All timings are from Dr. Wolf.
* **Reddit and YouTube.** Reddit only as quoted in an article; YouTube only titles, descriptions and comments that a search returned. One automated request that bundled a YouTube results page, Reddit's search and an Internet Archive lookup was blocked by this session's permission system, and I did not repeat it.
* **How the comments are written.** "Chess.com does not say how the explanations are generated." ([Chessdock][chessdock]) [V]. Outside articles disagree on whether they are templates or a language model.
* **Free limits.** Sources give one or three coach games a month.
* **The review counts.** Store reviews are not a fair sample of all players. I sorted the 737 Dr. Wolf reviews by hand after a word search, so other wordings may be missing.

[as-chess]: https://apps.apple.com/us/app/chess-play-learn/id329218549
[gp-chess]: https://play.google.com/store/apps/details?id=com.chess
[as-wolf]: https://apps.apple.com/us/app/learn-chess-with-dr-wolf/id1353041020
[wolf-site]: https://learnchesswithdrwolf.com/
[wolf-clip]: https://eleven-public-cdn.elevenlabs.io/payloadcms/apcktah367d-Voice-Clip_GameStart.mp4
[el-wolf]: https://elevenlabs.io/blog/chess-dot-com
[el-iconic]: https://elevenlabs.io/blog/chess-dot-com-iconic-voices
[popsci]: https://www.popsci.com/technology/artificial-intelligence-chess-program/
[chesstech]: https://www.chesstech.org/2020/teaching-through-play/
[biggo]: https://finance.biggo.com/podcast/a5b2b741283b6b6e
[cmx-coach]: https://checkmatex.app/blog/chess-com-coach-bots-which-is-best-2026
[cmx-wolf]: https://checkmatex.app/blog/dr-wolf-chess-app-review-2026
[chessdock]: https://chessdock.com/learn/chess-com-move-explanations
[chessdrive]: https://chessdrive.io/blog/chess-game-review-explained
[grader]: https://chessgrader.com/blog/is-chess-com-game-review-accurate/
[mcp-review]: https://mychessplan.com/chesscom-play-coach-review-2026-adult-improvers-coach-audit/
[mcp-honest]: https://mychessplan.com/chess-com-play-coach-mode-honest-review-adult-improvers-2026/
[learnchess]: https://learnchess.ai/blog/best-chess-apps-2026
[square1]: https://playsquareone.com/guides/game-review-vs-coach
[tcc]: https://thechesscoach.app/answers/chess-com-game-review-not-explaining-moves/
[improve]: https://www.improvemychess.co/learn/best-ai-chess-coaches-2026
[s-play]: https://support.chess.com/en/articles/10877257-how-do-i-play-against-the-coach
[s-manage]: https://support.chess.com/en/articles/10812255-how-do-i-manage-the-coach
[s-review]: https://support.chess.com/en/articles/8584089-how-does-game-review-work
[s-app]: https://support.chess.com/en/articles/10328363-how-do-i-use-game-review-on-the-app
[s-arrows]: https://support.chess.com/en/articles/17665907-what-do-the-colored-arrows-in-game-review-mean
[s-labels]: https://support.chess.com/en/articles/8572705-how-are-moves-classified-what-is-a-blunder-or-brilliant-etc
[s-rating]: https://support.chess.com/en/articles/10773754-how-is-game-rating-calculated-in-game-review
[s-skills]: https://support.chess.com/en/articles/16243840-what-are-skills-on-chess-com
[s-insights]: https://support.chess.com/en/articles/8708925-what-is-insights-on-chess-com
[s-lessons]: https://support.chess.com/en/articles/8609703-how-do-lessons-work-on-chess-com
[n-beta]: https://www.chess.com/announcements/view/new-play-coach
[n-play]: https://www.chess.com/news/view/announcing-play-coach
[n-march]: https://www.chess.com/news/view/2026-state-of-chess-march
[n-lives]: https://www.chess.com/news/view/announcing-daily-puzzle-lives-system
[n-choose]: https://www.chess.com/news/view/choose-your-coach-on-chesscom
[n-course]: https://www.chess.com/news/view/announcing-game-review-course-check
[n-log]: https://www.chess.com/blog/Product/whats-new-on-chess-com
[f-levels]: https://www.chess.com/forum/view/help-support/complaint-about-the-changes-to-play-with-the-coach
[f-why]: https://www.chess.com/forum/view/community/why-wont-chess-com-improve-the-play-coach-feature
[f-notexplain]: https://www.chess.com/forum/view/game-analysis/why-does-the-coach-occasionally-just-not-explain-why-a-move-was-evaluated-the-way-it-was
[f-same]: https://www.chess.com/forum/view/game-analysis/does-changing-the-coach-bot-in-game-review-make-any-difference
[f-useless]: https://www.chess.com/forum/view/site-feedback/game-review-is-useless
[f-hint]: https://www.chess.com/forum/view/general/trying-to-learn-from-the-coach-bot-on-chess-com
[f-piece]: https://www.chess.com/forum/view/site-feedback/coach-puzzle-giving-advice
[f-back]: https://www.chess.com/forum/view/site-feedback/play-against-coach-improvement
[f-disable]: https://www.chess.com/forum/view/help-support/please-can-we-disable-the-coach-completely-and-everywhere
[f-wave]: https://www.chess.com/forum/view/help-support/chess-puzzles-turn-off-coach-icon
[f-voice]: https://www.chess.com/forum/view/help-support/how-disable-the-audio-spoken-text-from-game-review
[f-skill]: https://www.chess.com/forum/view/site-feedback/please-get-rid-of-skill-points-in-game-review
[f-bubble]: https://www.chess.com/forum/view/community/game-review-interface-change?page=2
[yt-400]: https://www.youtube.com/watch?v=7nHxd2Yn-Q8
