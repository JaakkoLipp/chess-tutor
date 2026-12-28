import { read } from '@lichess-org/chessground/fen';
import { expect, test } from 'vitest';
import { readMove, sayMove, type Dests } from './moves';

const start = read('rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR');
const dests: Dests = { e2: ['e3', 'e4'], b2: ['b3', 'b4'], g1: ['f3', 'h3'], b1: ['a3', 'c3'] };

test('typed moves', () => {
  expect(readMove('Nf3', start, dests)).toEqual(['g1f3']);
  expect(readMove('nf3', start, dests)).toEqual(['g1f3']);
  expect(readMove('e4', start, dests)).toEqual(['e2e4']);
  expect(readMove('b4', start, dests)).toEqual(['b2b4']);
  expect(readMove('g1f3', start, dests)).toEqual(['g1f3']);
  expect(readMove('Nd2', start, dests)).toEqual([]);
});

test('two knights, a bishop typed in lower case, castling and promotion', () => {
  const two = read('4k3/P7/8/8/2p5/1N3N2/8/R3KB1R');
  const d: Dests = { b3: ['d2'], f3: ['d2'], f1: ['c4'], e1: ['g1', 'c1'], a7: ['a8'] };
  expect(readMove('Nd2', two, d)).toEqual(['b3d2', 'f3d2']);
  expect(readMove('Nbd2', two, d)).toEqual(['b3d2']);
  expect(readMove('bc4', two, d)).toEqual(['f1c4']);
  expect(readMove('Bxc4', two, d)).toEqual(['f1c4']);
  expect(readMove('0-0', two, d)).toEqual(['e1g1']);
  expect(readMove('O-O-O', two, d)).toEqual(['e1c1']);
  expect(readMove('a8=N', two, d)).toEqual(['a7a8n']);
  expect(readMove('a8', two, d)).toEqual(['a7a8q']);
});

test('moves in words', () => {
  expect(sayMove('g1f3', start)).toBe('knight to f3');
  expect(sayMove('e1g1', read('4k3/8/8/8/8/8/8/4K2R'))).toBe('castles short');
  expect(sayMove('e5d6', read('4k3/8/8/3pP3/8/8/8/4K3'))).toBe('pawn takes d6');
});
