/** Half moves that lie before a game that began from a set position. */
export function before(start?: string | null): number {
  const [, turn, , , , full] = start?.split(' ') ?? [];
  return start ? 2 * (Number(full ?? 1) - 1) + (turn === 'b' ? 1 : 0) : 0;
}

/** Which move of chess a half move belongs to. */
export const nth = (half: number) => Math.floor(half / 2) + 1;

/** The number as it is written next to a move: 17. for White, 17… for Black. */
export const numbered = (half: number) => `${nth(half)}${half % 2 ? '…' : '.'}`;
