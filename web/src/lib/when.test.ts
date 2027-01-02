import { expect, test } from 'vitest';
import { when } from './when';

test('days are named the way people name them', () => {
  const now = new Date(2026, 11, 29, 9, 0);
  const at = (d: number, h: number, m: number) => new Date(2026, 11, d, h, m).toISOString();
  expect(when(at(29, 8, 5), now)).toBe('today, 08:05');
  expect(when(at(28, 23, 59), now)).toBe('yesterday, 23:59');
  expect(when(at(25, 19, 20), now)).toBe('Friday, 19:20');
  expect(when(at(12, 19, 20), now)).toBe('12 December');
  expect(when('', now)).toBe('');
});
