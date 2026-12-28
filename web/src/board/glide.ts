/**
 * Every change of position slides. Chessground handles input and keeps the pieces in the DOM; this file moves them.
 *
 * Chessground can animate by itself, but its slides start from where a piece *should* be, so a take-back in the middle
 * of a move makes the piece jump, dropped pieces snap, and pieces in a new position may all come from the same square.
 * Here every slide starts from where the piece is on the screen right now, and runs in the browser's compositor.
 */

import type { Api } from '@lichess-org/chessground/api';
import type { Key, Piece, PieceNode, Pieces } from '@lichess-org/chessground/types';
import { pieceVar } from './pieceset';

export interface Plan {
  /** `pawn`: it promotes on arrival, so it must look like a pawn on the way. */
  moves: { from: Key; to: Key; pawn?: boolean }[];
  gone: Key[];
  born: Key[];
}

export type Landing = 'move' | 'capture' | 'scene';

// The same time for any distance, and chessground's own curve: a pure ease-out covers so much ground in its first frame
// that the piece seems to jump.
const MOVE_MS = 250;
const SCENE_MS = 450;
const DROP_MS = 90; // from the pointer to the middle of the square
const EASE = 'cubic-bezier(0.65, 0, 0.35, 1)';
const FADE = 'cubic-bezier(0.11, 0, 0.5, 0)';

const kind = (p: Piece) => `${p.color} ${p.role}`;
const file = (k: Key) => k.charCodeAt(0);
const rank = (k: Key) => k.charCodeAt(1);
const distance = (a: Key, b: Key) => (file(a) - file(b)) ** 2 + (rank(a) - rank(b)) ** 2;

/** Pair up two short lists of squares so that all pieces together travel as little as possible. */
function pair(from: Key[], to: Key[]): [Key, Key][] {
  if (from.length > to.length) return pair(to, from).map(([a, b]) => [b, a]);
  const known = new Map<number, { cost: number; pairs: [Key, Key][] }>();
  const solve = (i: number, used: number): { cost: number; pairs: [Key, Key][] } => {
    if (i === from.length) return { cost: 0, pairs: [] };
    const memo = known.get(used);
    if (memo) return memo;
    let best = { cost: Infinity, pairs: [] as [Key, Key][] };
    for (let j = 0; j < to.length; j++) {
      if (used & (1 << j)) continue;
      const rest = solve(i + 1, used | (1 << j));
      const cost = rest.cost + distance(from[i], to[j]);
      if (cost < best.cost) best = { cost, pairs: [[from[i], to[j]], ...rest.pairs] };
    }
    known.set(used, best);
    return best;
  };
  return solve(0, 0).pairs;
}

/** What has to move where so that one position becomes the other. */
export function plan(before: Pieces, after: Pieces): Plan {
  const left = new Map<string, Key[]>();
  const right = new Map<string, Key[]>();
  const collect = (into: Map<string, Key[]>, here: Pieces, there: Pieces) => {
    for (const [k, p] of here) {
      const q = there.get(k);
      if (!q || kind(p) !== kind(q)) into.set(kind(p), [...(into.get(kind(p)) ?? []), k]);
    }
  };
  collect(left, before, after);
  collect(right, after, before);

  const moves: Plan['moves'] = [];
  for (const [name, from] of left) {
    for (const [a, b] of pair(from, right.get(name) ?? [])) moves.push({ from: a, to: b });
  }
  const taken = new Set(moves.map((m) => m.from));
  const reached = new Set(moves.map((m) => m.to));
  let gone = [...left.values()].flat().filter((k) => !taken.has(k));
  let born = [...right.values()].flat().filter((k) => !reached.has(k));

  // A promoting pawn walks to the last rank as a new piece, and a take-back walks it home again.
  for (const to of [...born]) {
    const piece = after.get(to)!;
    const from = gone.find((k) => {
      const was = before.get(k)!;
      const pawns = Number(was.role === 'pawn') + Number(piece.role === 'pawn');
      const [low, high] = was.role === 'pawn' ? [k, to] : [to, k];
      const last = piece.color === 'white' ? '8' : '1';
      return was.color === piece.color && pawns === 1 && high[1] === last && Math.abs(rank(low) - rank(high)) === 1 && Math.abs(file(k) - file(to)) <= 1;
    });
    if (from) {
      moves.push({ from, to, pawn: before.get(from)!.role === 'pawn' });
      gone = gone.filter((k) => k !== from);
      born = born.filter((k) => k !== to);
    }
  }
  return { moves, gone, born };
}

interface Seen {
  el: PieceNode;
  piece: Piece;
  x: number;
  y: number;
  dragged: boolean;
}

export interface Glider {
  /**
   * Run `change` (which may rebuild the board, as a flip does) and slide every piece to its new place.
   * `scene`: this is another position, not a move, however few pieces differ.
   */
  through(change: () => void, scene?: boolean): void;
  destroy(): void;
}

export interface GliderEvents {
  landed(what: Landing, inMs: number): void;
  /** After every redraw, also when only the selection or a drawing changed. */
  drawn(): void;
}

export function glider(api: Api, on: GliderEvents): Glider {
  const running = new Map<Element, Animation>();
  let ghosts: HTMLElement;
  let sceneNext = false;

  function pieces(): PieceNode[] {
    return [...api.state.dom.elements.board.children].filter((el): el is PieceNode => el.tagName === 'PIECE');
  }

  /** Where chessground wants the piece to be. */
  function target(el: PieceNode): { x: number; y: number } {
    const [x, y] = (el.style.transform.match(/-?[\d.]+(?=px)/g) ?? ['0', '0']).map(Number);
    return { x, y };
  }

  /** Where the piece is. While it slides, only the computed style knows. */
  function placeOf(el: PieceNode): { x: number; y: number } {
    if (!running.has(el)) return target(el);
    const m = new DOMMatrixReadOnly(getComputedStyle(el).transform);
    return { x: m.e, y: m.f };
  }

  function look(): Map<Key, Seen> {
    const seen = new Map<Key, Seen>();
    for (const el of pieces()) {
      const [color, role] = el.cgPiece.split(' ') as [Piece['color'], Piece['role']];
      seen.set(el.cgKey, { el, piece: { color, role }, ...placeOf(el), dragged: !!el.cgDragging });
    }
    return seen;
  }

  function slide(el: PieceNode, from: { x: number; y: number }, ms: number) {
    const to = el.style.transform;
    running.get(el)?.cancel();
    const a = el.animate([{ transform: `translate(${from.x}px, ${from.y}px)` }, { transform: to }], { duration: ms, easing: EASE });
    el.classList.add('gliding');
    running.set(el, a);
    a.onfinish = a.oncancel = () => {
      if (running.get(el) !== a) return;
      running.delete(el);
      el.classList.remove('gliding');
    };
  }

  function stayPawn(el: PieceNode, ms: number) {
    el.style.backgroundImage = pieceVar(el.cgPiece.startsWith('white') ? 'white' : 'black', 'pawn');
    setTimeout(() => (el.style.backgroundImage = ''), ms);
  }

  function fadeAway(was: Seen, ms: number) {
    const ghost = document.createElement('piece');
    ghost.className = was.el.cgPiece;
    ghost.style.transform = `translate(${was.x}px, ${was.y}px)`;
    ghosts.append(ghost);
    const a = ghost.animate([{ opacity: 1 }, { opacity: 0 }], { duration: ms, fill: 'both', easing: FADE });
    a.onfinish = () => ghost.remove();
  }

  function settle(before: Map<Key, Seen>) {
    const { state } = api;
    const held = state.draggable.current?.orig;
    const p = plan(new Map([...before].map(([k, s]) => [k, s.piece])), state.pieces);
    const origin = new Map(p.moves.map((m) => [m.to, m.from]));
    const born = new Set(p.born);
    // One move, a castling or a take-back of two half-moves is a move. Anything bigger is another position.
    const scene = sceneNext || p.moves.length > 2 || p.born.length > 2 || p.gone.length > 2;
    sceneNext = false;
    const ms = scene ? SCENE_MS : MOVE_MS;
    let dropped = false;

    for (const el of pieces()) {
      const key = el.cgKey;
      el.classList.toggle('lifted', key === state.selected && key !== held);
      if (key === held) {
        running.get(el)?.cancel();
        continue;
      }
      if (born.has(key)) {
        running.get(el)?.cancel();
        el.animate([{ opacity: 0 }, { opacity: 1 }], { duration: scene ? 260 : 140, delay: scene ? 140 : 0, fill: 'backwards' });
        continue;
      }
      const from = before.get(origin.get(key) ?? key);
      if (!from) continue;
      const moved = origin.has(key);
      const still = from.el === el && running.has(el);
      if (!moved && still) continue; // on its way to this very square already
      const to = target(el);
      if (Math.abs(from.x - to.x) + Math.abs(from.y - to.y) < 0.5) {
        if (moved) running.get(el)?.cancel();
        continue;
      }
      if (from.dragged && moved) dropped = true;
      slide(el, from, from.dragged && moved ? DROP_MS : ms);
      if (p.moves.some((m) => m.to === key && m.pawn) && !from.dragged) stayPawn(el, ms);
    }
    for (const key of p.gone) fadeAway(before.get(key)!, dropped ? DROP_MS : ms);

    if (scene) on.landed('scene', 0);
    else if (p.moves.length) on.landed(p.gone.length ? 'capture' : 'move', dropped ? 0 : ms * 0.7);
  }

  /** Put ourselves between chessground's state and its renderer. Needed again after every rebuild of the board. */
  function hook() {
    const { dom } = api.state;
    const render = dom.redrawNow;
    let queued = false;
    dom.redrawNow = (skipSvg) => {
      const before = look();
      render(skipSvg);
      settle(before);
      on.drawn();
    };
    dom.redraw = () => {
      if (queued) return;
      queued = true;
      requestAnimationFrame(() => {
        queued = false;
        if (!dom.destroyed) dom.redrawNow();
      });
    };
    ghosts = document.createElement('div');
    ghosts.className = 'ghosts';
    dom.elements.container.append(ghosts);
  }
  hook();

  return {
    through(change, scene = false) {
      const before = look();
      const dom = api.state.dom;
      sceneNext = scene;
      change();
      if (api.state.dom !== dom) {
        hook();
        settle(before);
      } else {
        dom.redrawNow();
      }
    },
    destroy() {
      for (const a of running.values()) a.cancel();
    },
  };
}
