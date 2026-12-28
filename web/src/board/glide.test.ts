import { read } from '@lichess-org/chessground/fen';
import { expect, test } from 'vitest';
import { plan } from './glide';

const moves = (a: string, b: string) => {
  const p = plan(read(a), read(b));
  return { moves: p.moves.map((m) => m.from + m.to).sort(), gone: p.gone, born: p.born };
};

test('a plain move and its take-back', () => {
  const [a, b] = ['rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR', 'rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR'];
  expect(moves(a, b)).toEqual({ moves: ['e2e4'], gone: [], born: [] });
  expect(moves(b, a)).toEqual({ moves: ['e4e2'], gone: [], born: [] });
});

test('castling moves king and rook', () => {
  expect(moves('4k3/8/8/8/8/8/8/R3K2R', '4k3/8/8/8/8/8/8/R4RK1').moves).toEqual(['e1g1', 'h1f1']);
});

test('a capture takes one piece off, en passant from the square beside', () => {
  expect(moves('4k3/8/8/3p4/4P3/8/8/4K3', '4k3/8/8/3P4/8/8/8/4K3')).toEqual({ moves: ['e4d5'], gone: ['d5'], born: [] });
  expect(moves('4k3/8/8/3pP3/8/8/8/4K3', '4k3/8/3P4/8/8/8/8/4K3')).toEqual({ moves: ['e5d6'], gone: ['d5'], born: [] });
});

test('a promoting pawn walks, and walks back', () => {
  const [a, b] = ['4k3/P7/8/8/8/8/8/4K3', 'Q3k3/8/8/8/8/8/8/4K3'];
  expect(moves(a, b)).toEqual({ moves: ['a7a8'], gone: [], born: [] });
  expect(moves(b, a)).toEqual({ moves: ['a8a7'], gone: [], born: [] });
});

test('in a new position no two pieces come from the same square, and they take the short way', () => {
  const p = moves('8/pppppppp/8/8/8/8/PPPPPPPP/8', '8/8/pppppppp/8/8/PPPPPPPP/8/8');
  expect(p.moves).toHaveLength(16);
  expect(p.moves).toContain('a7a6');
  expect(p.moves).toContain('h2h3');
  expect(new Set(p.moves.map((m) => m.slice(0, 2))).size).toBe(16);
});
