# The pieces

Twelve hand-built SVGs, drawn for Luft and not traced from another set. `../pieceset.ts` loads them by file name.

**Proportions** (viewBox 0 0 100 100, so every number is a percentage of the square, outline included)

| | king | queen | bishop | knight | rook | pawn |
|---|---|---|---|---|---|---|
| height | 85 | 82 | 80.5 | 79.5 | 76 | 69.5 |
| width | 65 | 78 | 59 | 61 | 61 | 54 |

All feet end at y = 90.5. Turned pieces are symmetrical about x = 50; the knight's mass sits 1.5 to the right.

**Lines**

* Outline 3, round joins. Lines that run from edge to edge (collars, battlement): 1.9.
* Lines that end inside a piece are filled shapes, pointed at both ends like the mark of a gouge. Every piece has exactly
  one quiet line, on its right flank.
* Black pieces have a light rim of 1.1 around the outline, so they do not melt into the dark squares.

**Colours**

| | fill | outline | inner lines | quiet line |
|---|---|---|---|---|
| white | `#FBFAF5` | `#1C2F38` | `#1C2F38` | `#93A7AE` |
| black | `#1C2F38` | `#1C2F38`, rim `#C9D8DC` | `#C9D8DC` | `#6F8C97` |

**Changing a shape:** white and black share the same paths. In a black file the silhouette stands twice, first as the
light rim, then as the piece, so a new outline has to go into three places. On a turned piece mirror every point: x
becomes 100 - x. Check the result at 36 px and at 120 px, on both square colours.
