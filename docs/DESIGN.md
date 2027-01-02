# Luft: look and feel

*Luft* (German: air) is what chess players call the escape square you make for your king. It is also what a good teacher gives you: room to think. The name decides the look.

## The idea

**A quiet room with a board, a window, and a weather chart on the wall.** Air, fog, light and isobars, the thin contour lines on a weather chart. Things you do not understand yet are in fog. Things you have learned are clear.

It must not look like Chess.com (dark, green, badges, cartoon coach, busy), not like Lichess (grey tool), and not like a generic AI product (cream paper with a terracotta accent, purple gradients, glass cards, rounded chat bubbles, emoji, sparkles).

Four things a visitor should remember:
1. **Isobar rings** spread out from Maren's portrait in time with her voice, and run inwards when she listens.
2. **She draws on the board**: arrows and rings look like a marker stroke and draw themselves as she says the words.
3. **The fog map**: skills are hills on a contour map, and the fog over them clears as you improve.
4. **The light follows the clock**: cool fog light in the morning, lamp light on deep blue in the evening. When Maren stops the game, the room dims and only the board and her words stay lit.

## Colour

CSS variables, two themes. "Auto" picks by local time (07-18 morning, otherwise evening); the student can fix either.

| token | morning | evening | use |
|---|---|---|---|
| `--air` | `#E8EDEE` | `#0E1B21` | page |
| `--sheet` | `#F7F9F8` | `#15262D` | raised areas; flat, no glass |
| `--ink` | `#12252C` | `#E7EEEF` | text |
| `--ink-2` | `#4A6068` | `#96ABB2` | secondary text, still at least 4.5:1 |
| `--line` | `#C6D2D6` | `#29404A` | hairlines, isobars |
| `--lamp` | `#B86E0C` text, `#E39A2D` fill | `#F2AE4A` | Maren: her ink, her rings, the main button |
| `--sky` | `#24708A` | `#7FC6D9` | the student: their arrows, their rings, their words |
| `--danger` | `#C8432B` | `#FF8163` | something is under attack |
| `--good` | `#35735A` | `#7FC7A0` | it holds |

One accent at a time. Amber always means "Maren", blue always means "you". Never colour alone: danger also has a different shape.

## Type

* **Maren's words: Newsreader** (variable, optical size). Her current sentence is large (24-28 px on desktop) and set like a line in a book, never in a bubble.
* **Everything else: Schibsted Grotesk** (variable), tabular figures for ratings and moves.
* Both self-hosted through Fontsource, so the app works without the internet. Sentence case everywhere. No exclamation marks in the interface.

## The desk (the main screen)

Desktop: a slim rail on the left, the board as large as the height allows, Maren on the right (400-460 px).

* **Above the board**: the opponent's portrait, name, rating, one line of character, captured pieces. **Below**: the student.
* **Maren's side, top**: portrait (about 120 px) inside her isobar rings, then her current words in large serif. Older lines move up into a calm, smaller transcript; the student's own words are indented, in the sans, in `--sky`.
* **Maren's side, bottom**: a large round talk button (hold Space or tap), a text field ("Say it or type it"), and at most three quiet buttons that fit the moment ("Take it back", "A hint", "Show me").
* A moment dims everything except board, Maren and the talk field. The board gets an amber hairline and a small label: "Maren stopped the game". What-if positions get a dashed blue hairline and the label "What if", so nobody confuses them with the game.
* No evaluation bar while playing. In the review there is a thin pressure curve (win chance as a barometer line) with the moments marked on it.

Tablet: the same, narrower. Phone: board full width, Maren's current sentence directly under it like a subtitle with a small portrait, talk button at the thumb, everything else behind tabs.

## Board and pieces

* Squares: light `#E6E2D3` (pale sand), dark `#7F9DA4` (sea fog); evening a little dimmer. The dark squares carry a very faint isobar engraving, seen only up close. Coordinates small, inside the edge squares, numbers top right and letters bottom left; `#4B666F` on light squares and `#1C2F38` on dark ones, because Maren names squares aloud and the student has to find them.
* Last move: a lichen tint, `#9FAE4F` at about 45 %, on both squares from the first frame of the slide. Not amber: amber always means Maren. Check: a soft red glow behind the king. Legal moves: dots about 29 % of the square, corner wedges for captures. Selected: a slightly raised piece.
* Our own piece set: modern Staunton outlines drawn as SVG, one stroke weight, flat fill with one quiet inner line. White `#FBFAF5` with ink outline, black `#1C2F38` with a fine light inner line. Optically centred, filling about 80-88 % of the square height for the king. They must read instantly at 36 px and look drawn, not default, at 120 px.
* Pieces **slide**: 250 ms with chessground's own curve (soft start, soft end), the same time for any distance. A captured piece fades over the whole slide. Promotions slide first and change when they arrive. Changing to another position glides over 450 ms. A piece never jumps.
* Maren's marks: arrows as slightly tapered marker strokes with a natural small curve for knight moves (an L that bends), drawn in 300 ms; rings as one hand-drawn loop around the piece. The student can draw too (right-drag), in blue.

## People

Portraits are printed illustrations in three inks (deep blue-green, amber, off-white), with visible grain, on a plain ground. Every person is made in the same way so the cast looks like one family. No real people. Maren is in her sixties: short grey hair, reading glasses she looks over, a heavy knitted jumper, amused eyes.

## Movement and sound

* Calm. Nothing bounces, nothing pulses for attention. 150-250 ms for interface changes, 450 ms for scenes. `prefers-reduced-motion` turns slides into short fades (pieces still slide).
* Sound is wood and paper: a low tock for a move, a double tock for a capture, a brighter knock for check, a pencil scribble when Maren notes something for later, a page turn for a new scene. All quiet, one volume control. No fanfares.
* Winning feels good without confetti: the light comes up, the rings run once across the whole page.

## Words in the interface

Plain and short, from the student's side of the table. Buttons say what happens ("Take it back", "Start the lesson", "Play Rosa again"). Errors say what is wrong and what to do. No praise from the interface: only Maren praises, and rarely.

## Quality bar

Works from 360 px to 2560 px. Visible keyboard focus. Text contrast at least 4.5:1 in both themes. Screen readers hear Maren's words and moves in words. No layout shift when she starts to speak. Every screen has a designed empty state and a loading state.
