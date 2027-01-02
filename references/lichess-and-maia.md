# Lichess and Maia: what makes them feel good, in numbers

Reference for Luft's board and game review, 28 December 2026.

**S** = read in published code, a package or a paper. **T** = tested or measured by us. **R** = reported by others. **J** = our judgement.
Tested with chessground 10.1.1, the version `web/` uses; 10.5.0 gave the same results.

## Change these four lines in DESIGN.md first

1. **"200 ms, ease-out."** Chessground's curve is fixed, with a soft start and a soft end; only the time can be set (S). Use it with 250 ms, like lichess.org. In the first frame `ease-out` covers 13% of the way, our `--ease` token 30%, the built-in curve under 1% (T). A queen crossing seven squares would start with a jump of one or two squares, and he will see it.
2. **"Captured pieces fade in 120 ms."** By then the capturing piece is not half way (T), so the square stands empty. Fade over the whole slide.
3. **"Soft amber tint" for the last move.** At 25% strength it is half as visible as on Lichess; it needs about 50% (T). Amber also means "Maren", so another colour would be cleaner (J).
4. **Coordinates** in the colour of the opposite square reach only 2.2:1 on our board. `#4B666F` on light and `#1C2F38` on dark squares reach 4.7:1 and 4.8:1 (T). Maren names squares aloud, so he will look for them (J).

## Part A: the board

| Detail | Chessground, then lichess.org (S) | For Luft (J) |
|---|---|---|
| Slide | 200 ms, then 250 ms; phone app 150 ms. Same time for any distance | 250 ms |
| Captured piece | half transparent at once, gone when the other piece lands; the phone app fades it | fade over the slide |
| Drag | piece centres on the pointer, no scaling, no shadow; a 30% ghost stays behind. Mouse at once, finger after 3 px | add a small shadow |
| Drop, click | a dropped piece never animates, an illegal one is back at once; clicking two squares slides | same |
| Selected square | `rgba(20,85,30,.5)` | our colour |
| Legal move | dot 31% of the square wide, lichess.org about 28%; under the pointer the square fills at 30% | 28-30% |
| Capture | four corner wedges at 30%, not a ring | wedges hide less |
| Last move | both squares `rgba(155,199,0,.41)`, from the first frame of the slide | see above |
| Check | red glow, solid to 25% of the radius, gone at 89%, no pulse | same |
| Coordinates | 9 px; lichess.org bold 8-12 px, numbers top right, letters bottom left | lichess.org places |
| Premove | on; both squares `rgba(20,30,85,.5)`, the piece waits | off: look at the reply first |
| Size | rounded down so every square is a whole number of screen pixels; lichess.org adds 8 px corners and a very soft shadow | same |
| Finger | the page stops scrolling only on or near a piece. Phone app: piece twice as big, one square above the finger | copy the app |

**Arrows (S).** Right-drag is green, with Shift or Ctrl red, with Alt blue, with both yellow (`#15781B`, `#882020`, `#003088`, `#e68f00`). Drawing one again removes it; a left click clears all. Shaft 16% of a square wide, head 47% long and 62% wide, tip on the target's centre, 60% opaque. Engine arrows are wider (23%) and paler (24%). Ends snap to queen and knight lines. Everything appears at once, so Maren's 300 ms stroke needs our own layer.

**Promotion (S).** Queen, knight, rook, bishop in a column on the promotion file, board dimmed. The choice under the pointer grows from circle to glowing square in 150 ms; a click elsewhere cancels.

**Sound (S).** Capture replaces the move sound, check and mate play on top, all at the start of the slide. In the standard set check is silent. The move sound is a dry tap of about 35 ms (T).

**Keys (S).** Left and right step, up and down go to start and end, `f` flips, `x` threat, `l` engine, Space best move.

**Screen readers (S).** Chessground has nothing. The Lichess PGN viewer hides the drawn board and adds an invisible 8×8 `role="grid"` ("E4 white pawn") and an `aria-live="polite"` line ("Move 4, white, knight takes F 7 check").

### Traps (T)

1. **A promotion does not slide** with `set({fen})`, nor with `move()` and `setPieces()` in a row: the queen just appears. Lichess makes that second pair of calls for the opponent. Swap the piece when the slide is over.
2. **Raising the selected piece:** only the square gets a class. CSS `scale` throws the piece 24 px off an 80 px square. Use `translate: 0 -4%`, or more `width` and `height` with a negative margin.
3. **Gliding to another position:** pieces that exist only there pop in at full strength.
4. **`set({fen, animation: {duration: 450}})`** works, but 450 stays until we set 250 again.
5. **`check: true`** marks the king of `turnColor`. Send both.
6. **A finger drag** shows no target square without `jsHover: true`.
7. **Right-drag** always uses the brush named `green`: give that brush our blue (S).
8. **The package puts its numbers on the left but colours them for the right edge** (1.2:1), with fixed pixel offsets.
9. **Reduced motion** is ignored: pieces keep sliding, as DESIGN.md wants (S).

Tested at 320, 640 and 960 px. The board needs its own width and height; `touch` is our class.

```css
@keyframes taken { to { opacity: 0 } }
piece.fading { opacity: 1; animation: taken 250ms cubic-bezier(.11,0,.5,0) forwards }
.touch piece.dragging { width: 25%; height: 25%; margin: -18.75% 0 0 -6.25% }
.cg-wrap { container-type: size }
.cg-wrap coords { font: 600 clamp(9px, 1.9cqw, 15px)/1 sans-serif; opacity: 1; display: flex }
.cg-wrap coords.ranks { left: auto; right: .35em; top: .35em; width: auto; height: 100% }
.cg-wrap coords.ranks coord { transform: none }
.cg-wrap coords.files { left: 0; bottom: .35em; width: 100%; height: auto; text-align: left; text-transform: none }
.cg-wrap coords.files coord { padding-left: .35em }
```

## Part B: the Lichess game review (S)

```
Win%      = 50 + 50 * (2 / (1 + exp(-0.00368208 * centipawns)) - 1)            centipawns limited to ±1000
Accuracy% = 103.1668 * exp(-0.04354 * (Win% before - Win% after)) - 3.1669     limited to 0-100
```

`luft/board/model.py` already has the first. Lichess's code also adds 1 to each accuracy as an "uncertainty bonus".

| Pawns ahead | 0 | 0.5 | 1 | 2 | 3 | 5 | 10 |
|---|---|---|---|---|---|---|---|
| Win% | 50 | 55 | 59 | 68 | 75 | 86 | 97.5 |

| Win% points lost | 0 | 2 | 5 | 10 | 15 | 20 | 30 |
|---|---|---|---|---|---|---|---|
| Accuracy | 100 | 91 | 80 | 64 | 51 | 40 | 25 |

**Labels:** inaccuracy from **5** points of Win% lost, mistake from **10**, blunder from **15**. From an equal position that is about 0.55, 1.1 and 1.7 pawns. Game accuracy is the middle of two averages: one counts sharp phases more, the harmonic one punishes single bad moves.

### "Learn from your mistakes", step by step

1. It collects moves that lost more than 10 points or missed a mate in three or less, and skips opening moves known from master games.
2. The board goes to the position **before** the mistake. The bad move is a pale red arrow. The engine is hidden and stepping forward is blocked.
3. "Nf3 was played. Find a better move for white", a counter (2 / 5), "View the solution", "Skip this move".
4. He moves on the board. The best move, a book move or mate is right, the old move is wrong. Anything else gets "Evaluating your move ..." and is right if it loses **less than 4 points**.
5. Right: "Good move" and one large "Next".
6. Wrong: the piece goes back at once. "You can do better. Try another move for white." No limit on tries.
7. Solution: "Best was Nd5", then "Next".
8. End: "Done reviewing white's mistakes", "Do it again", "Review black's mistakes".

It never says **why** a move was bad. That gap is our whole product (J).

### The rest

* **Graph:** Win%, not pawns. Lines mark the middlegame (among other signs, 10 pieces left besides kings and pawns) and the endgame (6). Clicking "2 blunders" jumps to them.
* **Evaluation bar:** 10 px wide, linear in Win%, moves for 1 s.
* **Threat:** gives the opponent a free move and shows the best one as a red arrow.
* **Practice with computer:** hints in two steps, a circle on the piece, then the arrow.
* **Puzzles:** the opponent's move plays after 500 ms, hints come after 4 s, a wrong move goes back after 300 ms, any mate counts.
* **Explorer:** "Masters database", "Lichess database", "Player database".
* **Interactive lesson (studies):** closest to a private lesson. "What would you play in this position?", the author's hint on request, a written answer for each expected wrong move, "Retry".

## Part C: maiachess.com

Coral always means human, blue always engine (S).

| What | How it looks (S) | For a player around 800 (J) |
|---|---|---|
| Moves by rating | one line per move over ratings 600-2600, marker at your rating. Example: a tempting blunder falls from about 60% at 600 to nearly 0, the best move climbs from 6% to 78% | Strong. Say it: "Most players at your level take here" |
| Blunder meter | one bar: share of human moves that are best, OK or blunders | The clearest thing on the page |
| Human moves, engine moves | two lists of four, with percentages and evaluations | Too many numbers |
| Move map | dots: how good against how likely | Too much |
| Written sentence | "findable for skilled players" | Good if it matches the numbers: their own picture says "a crushing advantage" at -0.39 |
| Human bar, risk | winning chances for these two players, risk in the next five moves | Not on screen; useful to time Maren's stops |
| Learn from mistakes | like Lichess, but only the best move counts | 4 points of tolerance are kinder |
| Opening drills | a rating guessed from 14 moves: 1386, range 1146-1626 | Do not show guesses that wide |
| Play Maia | rating, colour, thinking time "Instant" or "Human-like" | Copy human-like thinking time |
| Hand and Brain, Bot-or-Not, puzzles, leaderboard | side games, each with its own rating | Skip |

In rapid at 1100 the next move is a blunder (10 points) in 12% of positions, one of the next five in 36% (S).

**Maia-3 (S, paper "Chessformer", ICLR 2026).** Sizes 5M, 23M and 79M. It sees the board, both ratings (under 600 to over 2600) and up to seven earlier positions, and predicts move, result and thinking time. It matches 57.1% of human moves (5M: 55.4%, Maia-2: 52.0%). At 800 it is about 49.5%, with 5M 48.6%. There **history adds more (+1.8 points) than the biggest model (+0.9)**, so pass the earlier positions (J). As shipped it always plays its top move; an opponent must draw from the percentages or it repeats itself. Its win chance predicts human results, not the truth of a position. Code AGPL-3.0, paper CC BY 4.0.

## Part D: board and piece craft

In % of the square (T):

| | Lichess (Cburnett) | Chess.com | Median of 36 sets | For ours (J) |
|---|---|---|---|---|
| King / queen height | 78 / 78 | 85 / not measured | 83 / 81 | 85 / 82 |
| Bishop / knight / rook | 77 / 74 / 70 | 83 / not measured / 78 | 82 / 80 / 77 | 82 / 80 / 77 |
| Pawn | 71 | 69 | 71 | 69-70 |
| Space below | 10-12 | 9-10 | 8-9 | 9-10, the same for all |
| Outline | 3.3 | not measured | usually 2-4 | about 3 |

* **One ground line.** All six pieces stand on it. Never centre them vertically.
* **Optical centre.** Upright pieces have their mass within 0.5% of the middle, knights 1.6-4% to the right.
* **A dark outline.** Our white pieces reach only 1.24:1 on our light squares, less than half the colour distance on Lichess. The outline must carry them.
* **Calm squares.** Lichess brown 2.29:1, blue 2.06, green 2.69. Ours: 2.23, right.
* **Flat beats texture.** Votes noted in the Lichess code: plain brown 52 for, 1 against; blue marble 8 to 23; leather 6 to 24 (S).

**Lichess** is flat, sharp, black and white. **Chess.com** has larger, softly shaded pieces, dark grey instead of black, a yellow last move (T) and animation styles from Slow to Arcade (R). **Maia** keeps the plain package look; only the colours around the board have character (S). **SparkChess** found its old reflections too strong and made knight and bishop easier to recognise (R). **Duolingo's** review shows three kinds of moment: good moves, missed chances to retry, and mistakes, with one line each: "You left your bishop hanging here." (R) That is closest to our student (J).

## What we copy, change and skip (J)

| Copy | Change | Skip |
|---|---|---|
| Built-in slide, 250 ms; drops do not animate | Captures fade, promotions really slide | Premoves |
| Win% formula, 5 / 10 / 15 points | Coordinates that can be read | Accuracy and centipawn loss as headlines |
| Position before the mistake, bad move as an arrow, free tries | Maren asks what he was thinking and explains why | Lists of percentages, move map |
| "Good enough" within 4 points | Hints: words first, then ring, then arrow | Rating guesses from a few moves |
| Moves by rating, three-part bar | One spoken sentence, checked against the numbers | Leaderboard, Bot-or-Not |
| Big piece above the finger, spoken moves | Check is heard; arrows, pieces and colours are ours | Their piece sets: many forbid commercial use |

## Pictures

`screenshots/lichess/` (our renders of the real component unless noted):

* `chessground-default-2x-lastmove-arrow-check.png`: **compare our board with this one.** Opera Game, 1858.
* `lichess-org-values-2x-lastmove-arrow-check.png`: rebuilt from lichess.org's published styles, not a screenshot.
* `chessground-board-states-2x.png`, `chessground-slide-frames-250ms.png`: states; a capture frame by frame.
* `piece-sets-baseline-and-king-height.png`: Cburnett, Merida, MPChess (GPL), Chessnut (Apache 2.0), RhosGFX (CC0).
* `lichess-app-game-analysis-play-store.png`: store picture, © Lichess, names removed.

`screenshots/maia/`: three pictures from the Maia website code (GPL-3.0, © CSSLab, names removed) and two paper figures (CC BY 4.0). The "2025-blog" ones show an older version with ratings 1100-1900.

## What we could not reach

* **lichess.org and maiachess.com** answered with a bot check. We tried once each and stopped. Nothing here was watched on the live sites; they may differ from their code.
* The Lichess accuracy page and Chess.com's animation help were readable only as search summaries. The formulas match the Lichess code.
* Nothing usable on Chessable's board.

## Sources

Lichess code at [`bdedaa8`](https://github.com/lichess-org/lila/tree/bdedaa80093366c4d7ef8538893724b55ddbee24): [preferences](https://github.com/lichess-org/lila/blob/bdedaa80093366c4d7ef8538893724b55ddbee24/modules/pref/src/main/Pref.scala), [board votes](https://github.com/lichess-org/lila/blob/bdedaa80093366c4d7ef8538893724b55ddbee24/modules/pref/src/main/Theme.scala), [labels](https://github.com/lichess-org/lila/blob/bdedaa80093366c4d7ef8538893724b55ddbee24/modules/tree/src/main/Advice.scala), [accuracy](https://github.com/lichess-org/lila/blob/bdedaa80093366c4d7ef8538893724b55ddbee24/modules/analyse/src/main/AccuracyPercent.scala), [learn from mistakes](https://github.com/lichess-org/lila/blob/bdedaa80093366c4d7ef8538893724b55ddbee24/ui/analyse/src/retrospect/retroCtrl.ts), [practice](https://github.com/lichess-org/lila/blob/bdedaa80093366c4d7ef8538893724b55ddbee24/ui/analyse/src/practice/practiceCtrl.ts), [interactive lesson](https://github.com/lichess-org/lila/blob/bdedaa80093366c4d7ef8538893724b55ddbee24/ui/analyse/src/study/gamebook/gamebookPlayCtrl.ts), [puzzles](https://github.com/lichess-org/lila/blob/bdedaa80093366c4d7ef8538893724b55ddbee24/ui/puzzle/src/ctrl.ts), [graph](https://github.com/lichess-org/lila/blob/bdedaa80093366c4d7ef8538893724b55ddbee24/ui/chart/src/acpl.ts), [sound](https://github.com/lichess-org/lila/blob/bdedaa80093366c4d7ef8538893724b55ddbee24/ui/site/src/sound.ts), [board styles](https://github.com/lichess-org/lila/blob/bdedaa80093366c4d7ef8538893724b55ddbee24/ui/lib/css/theme/board/_chessground.scss), [piece licences](https://github.com/lichess-org/lila/blob/bdedaa80093366c4d7ef8538893724b55ddbee24/COPYING.md). [Win% code](https://github.com/lichess-org/scalachess/blob/952c5271103a0fdc26f3e320c3278aa5fea375d2/core/src/main/scala/eval.scala), [game phases](https://github.com/lichess-org/scalachess/blob/952c5271103a0fdc26f3e320c3278aa5fea375d2/core/src/main/scala/Divider.scala), [phone board](https://github.com/lichess-org/flutter-chessground/blob/927bb4e330887df61497cdba32570e9939687c87/lib/src/board_settings.dart), [accuracy page](https://lichess.org/page/accuracy).

Packages: [@lichess-org/chessground](https://www.npmjs.com/package/@lichess-org/chessground) (`src/state.ts`, `src/anim.ts`, `src/svg.ts`, `assets/`), [@lichess-org/pgn-viewer](https://www.npmjs.com/package/@lichess-org/pgn-viewer) 2.7.3.

Maia: website code at [`f096dbb`](https://github.com/CSSLab/maia-platform-frontend/tree/f096dbbae217993153566b64b79b0cdcd6c36540) ([moves by rating](https://github.com/CSSLab/maia-platform-frontend/blob/f096dbbae217993153566b64b79b0cdcd6c36540/src/components/Analysis/MovesByRatingArea.tsx), [blunder meter](https://github.com/CSSLab/maia-platform-frontend/blob/f096dbbae217993153566b64b79b0cdcd6c36540/src/components/Analysis/BlunderMeter.tsx), [risk table](https://github.com/CSSLab/maia-platform-frontend/blob/f096dbbae217993153566b64b79b0cdcd6c36540/src/constants/typicalDanger.ts)), [paper](https://arxiv.org/abs/2605.19091), [model code](https://github.com/CSSLab/maia3).

Others: [SparkChess redesign](https://www.sparkchess.com/old-vs-new-the-sparkchess-board-redesign.html), [Chess.com piece animation](https://support.chess.com/en/articles/15880023-how-do-i-change-piece-animations), [Duolingo game review](https://blog.duolingo.com/chess-game-review/). Chess.com sizes were measured in `screenshots/chesscom/chesscom-review-layout-tablet.jpg`.
