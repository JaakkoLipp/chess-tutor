/** Our own piece set (board/pieces/wK.svg ... bP.svg) as CSS variables --wK ... --bP, so any part of the page can use it. */

import type { Color, Role } from '@lichess-org/chessground/types';

const LETTER: Record<Role, string> = { king: 'K', queen: 'Q', rook: 'R', bishop: 'B', knight: 'N', pawn: 'P' };
const COLORS: Color[] = ['white', 'black'];

/** The CSS variable that holds the drawing of a piece. */
export const pieceVar = (color: Color, role: Role) => `var(--${color[0]}${LETTER[role]})`;

const own = import.meta.glob<string>('./pieces/*.svg', { eager: true, query: '?url', import: 'default' });

async function urls(): Promise<Record<string, string>> {
  const ours = Object.fromEntries(Object.entries(own).map(([path, url]) => [path.slice(-6, -4), url]));
  if (Object.keys(ours).length === 12) return ours;
  // Until our set is complete, borrow the one that ships with chessground.
  const { default: css } = await import('@lichess-org/chessground/assets/chessground.cburnett.css?raw');
  const found = [...css.matchAll(/piece\.(\w+)\.(\w+)\s*\{\s*background-image:\s*url\('([^']+)'\)/g)];
  return Object.fromEntries(found.map(([, role, color, url]) => [color[0] + LETTER[role as Role], url]));
}

let ready = false;

export function usePieces() {
  if (ready) return;
  ready = true;
  void urls().then((all) => {
    const style = document.createElement('style');
    const vars = Object.entries(all).map(([name, url]) => `--${name}:url("${url}");`);
    const rules = COLORS.flatMap((c) => Object.keys(LETTER).map((r) => `.cg-wrap piece.${c}.${r}{background-image:${pieceVar(c, r as Role)}}`));
    style.textContent = `:root{${vars.join('')}}${rules.join('')}`;
    document.head.append(style);
  });
}
