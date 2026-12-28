import { expect, test } from 'vitest';
import { curly, typeset } from './typeset';

test('apostrophes and quotation marks', () => {
  expect(curly(`You can't take back. "I didn't look", you said.`)).toBe('You can’t take back. “I didn’t look”, you said.');
  expect(curly(`She said: "Let's see." Pekka's rook`)).toBe('She said: “Let’s see.” Pekka’s rook');
  expect(curly(`I call that a 'quiet' move, and it's fine`)).toBe('I call that a ‘quiet’ move, and it’s fine');
});

test('everything that comes from the server, and nothing else changes', () => {
  const message = { t: 'state', board: { fen: '8/8/8/8/8/8/8/K6k w - - 0 1', id: 3 }, buttons: [{ label: "I'm ready" }] };
  expect(JSON.parse(JSON.stringify(message), typeset)).toEqual({ ...message, buttons: [{ label: 'I’m ready' }] });
});
