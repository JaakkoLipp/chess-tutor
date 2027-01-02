import { expect, test } from 'vitest';
import { curly, tidy, typeset } from './typeset';

test('apostrophes and quotation marks', () => {
  expect(curly(`You can't take back. "I didn't look", you said.`)).toBe('You can’t take back. “I didn’t look”, you said.');
  expect(curly(`She said: "Let's see." Pekka's rook`)).toBe('She said: “Let’s see.” Pekka’s rook');
  expect(curly(`I call that a 'quiet' move, and it's fine`)).toBe('I call that a ‘quiet’ move, and it’s fine');
});

test('everything that comes from the server, and nothing else changes', () => {
  const message = { t: 'state', board: { fen: '8/8/8/8/8/8/8/K6k w - - 0 1', id: 3 }, buttons: [{ label: "I'm ready" }] };
  expect(JSON.parse(JSON.stringify(message), typeset)).toEqual({ ...message, buttons: [{ label: 'I’m ready' }] });
});

test('their own words, as a sentence', () => {
  expect(tidy('when i like a move, i look for a second one')).toBe('When I like a move, I look for a second one');
  expect(tidy('i’m sure he can take it, i’ll look first')).toBe('I’m sure he can take it, I’ll look first');
  expect(tidy('e4 is my first move')).toBe('e4 is my first move');
  expect(tidy('I looked at his checks, i.e. the queen')).toBe('I looked at his checks, i.e. the queen');
});
