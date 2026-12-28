/** Moves as people type and hear them. Only for input and screen readers: the server decides what is legal. */

import type { Key, Piece, Pieces, Role } from '@lichess-org/chessground/types';
import type { Square } from '../lib/protocol';

const LETTERS: Record<string, Role> = { k: 'king', q: 'queen', r: 'rook', b: 'bishop', n: 'knight' };
export const PROMOTIONS: { role: Role; letter: string }[] = [
  { role: 'queen', letter: 'q' },
  { role: 'knight', letter: 'n' },
  { role: 'rook', letter: 'r' },
  { role: 'bishop', letter: 'b' },
];

export type Dests = Partial<Record<Square, Square[]>>;

export const isPromotion = (piece: Piece | undefined, to: string) => piece?.role === 'pawn' && (to[1] === '8' || to[1] === '1');

/** The legal moves that `text` could mean, as UCI. Accepts "Nf3", "nf3", "e4", "exd5", "e8=Q", "O-O", "0-0" and "g1f3". */
export function readMove(text: string, pieces: Pieces, dests: Dests): string[] {
  const t = text.trim().replace(/[+#!?.\s]/g, '').replace(/0/g, 'O');
  const legal = Object.entries(dests).flatMap(([from, tos]) => (tos ?? []).map((to) => ({ from, to, piece: pieces.get(from as Key)! })));

  if (/^o-?o(-?o)?$/i.test(t)) {
    const file = /^o-?o-?o$/i.test(t) ? 'c' : 'g';
    return legal.filter((m) => m.piece.role === 'king' && m.from[0] === 'e' && m.to[0] === file).map((m) => m.from + m.to);
  }
  const uci = t.toLowerCase().match(/^([a-h][1-8])-?([a-h][1-8])([qrbn])?$/);
  if (uci) return legal.filter((m) => m.from === uci[1] && m.to === uci[2]).map((m) => suffix(m, uci[3]));

  const san = t.match(/^([KQRBNkqrn])?([a-h])?([1-8])?[x:-]?([a-h][1-8])(?:=?([QRBNqrbn]))?$/);
  if (!san) return [];
  const [, letter, file, rank, to, promotion] = san;
  const found = legal
    .filter((m) => m.to === to && m.piece.role === (letter ? LETTERS[letter.toLowerCase()] : 'pawn'))
    .filter((m) => (!file || m.from[0] === file) && (!rank || m.from[1] === rank))
    .map((m) => suffix(m, promotion?.toLowerCase()));
  // "bc4" is a pawn from the b-file. When no pawn can do that, it was a bishop typed in a hurry.
  if (!found.length && !letter && file === 'b') return legal.filter((m) => m.to === to && m.piece.role === 'bishop').map((m) => m.from + m.to);
  return found;
}

const suffix = (m: { from: string; to: string; piece: Piece }, promotion?: string) =>
  m.from + m.to + (isPromotion(m.piece, m.to) ? (promotion ?? 'q') : '');

export function sayPiece(piece: Piece | undefined): string {
  return piece ? `${piece.color} ${piece.role}` : 'empty';
}

/** "knight to f3", "pawn takes d5, check": a move in words, given the board before it. */
export function sayMove(uci: string, before: Pieces, check = false): string {
  const [from, to] = [uci.slice(0, 2) as Key, uci.slice(2, 4) as Key];
  const piece = before.get(from);
  if (!piece) return uci;
  const tail = check ? ', check' : '';
  if (piece.role === 'king' && from[0] === 'e' && (to[0] === 'g' || to[0] === 'c')) return `castles ${to[0] === 'g' ? 'short' : 'long'}${tail}`;
  const takes = before.has(to) || (piece.role === 'pawn' && from[0] !== to[0]);
  const becomes = uci[4] ? `, becomes a ${LETTERS[uci[4]]}` : '';
  return `${piece.role} ${takes ? 'takes' : 'to'} ${to}${becomes}${tail}`;
}

const LINES = { straight: [[1, 0], [-1, 0], [0, 1], [0, -1]], slant: [[1, 1], [1, -1], [-1, 1], [-1, -1]] };
const JUMPS = [[1, 2], [2, 1], [2, -1], [1, -2], [-1, -2], [-2, -1], [-2, 1], [-1, 2]];

/** The king of `color` if it is in check. Lines Maren plays on the board come without this, and the glow belongs there too. */
export function checked(pieces: Pieces, color: 'white' | 'black'): Square | null {
  const king = [...pieces].find(([, p]) => p.role === 'king' && p.color === color)?.[0];
  if (!king) return null;
  const [x, y] = [king.charCodeAt(0) - 97, king.charCodeAt(1) - 49];
  const at = (dx: number, dy: number) => pieces.get((String.fromCharCode(97 + x + dx) + (y + dy + 1)) as Key);
  const foe = (p: Piece | undefined, ...roles: Role[]) => !!p && p.color !== color && roles.includes(p.role);
  const ray = ([dx, dy]: number[], ...roles: Role[]) => {
    for (let i = 1; i < 8; i++) {
      const p = at(dx * i, dy * i);
      if (p) return foe(p, ...roles);
    }
    return false;
  };
  const up = color === 'white' ? 1 : -1;
  const hit =
    LINES.straight.some((d) => ray(d, 'rook', 'queen')) ||
    LINES.slant.some((d) => ray(d, 'bishop', 'queen')) ||
    JUMPS.some(([dx, dy]) => foe(at(dx, dy), 'knight')) ||
    [-1, 1].some((dx) => foe(at(dx, up), 'pawn'));
  return hit ? (king as Square) : null;
}
