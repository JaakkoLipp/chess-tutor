/**
 * Wood and paper, made on the spot. A knock on wood is a few modes that die within milliseconds plus the click of the
 * first contact; no two knocks are the same, so every sound is computed again with slightly different numbers.
 */

import { audio, awake } from './audio';
import { prefs } from './prefs.svelte';

type Wave = Float32Array<ArrayBuffer>;
/** frequency in Hz, strength, time constant in ms */
type Mode = [number, number, number];

const vary = (amount: number) => 1 + (Math.random() * 2 - 1) * amount;
const wave = (rate: number, seconds: number): Wave => new Float32Array(Math.ceil(rate * seconds));

function add(into: Wave, from: Wave, at: number, gain = 1): Wave {
  for (let i = 0; i < from.length && at + i < into.length; i++) into[at + i] += from[i] * gain;
  return into;
}

/** One-pole filters, enough to colour noise. */
function lowpass(x: Wave, rate: number, hz: number): Wave {
  const k = 1 - Math.exp((-2 * Math.PI * hz) / rate);
  let y = 0;
  return x.map((v) => (y += k * (v - y))) as Wave;
}
const highpass = (x: Wave, rate: number, hz: number): Wave => {
  const low = lowpass(x, rate, hz);
  return x.map((v, i) => v - low[i]) as Wave;
};

function knock(rate: number, modes: Mode[], pitch: number, click: number): Wave {
  const out = wave(rate, 0.16);
  for (const [hz, strength, tau] of modes) {
    const w = (2 * Math.PI * hz * pitch * vary(0.012)) / rate;
    const k = Math.exp(-1000 / (tau * vary(0.12) * rate));
    let a = strength * vary(0.15);
    const phase = Math.random() * 0.6;
    for (let i = 0; i < out.length; i++, a *= k) out[i] += a * Math.sin(w * i + phase);
  }
  // Felt meets wood: a click of about 3 ms without much treble.
  const noise = wave(rate, 0.02).map((_, i) => (Math.random() * 2 - 1) * Math.exp(-i / (rate * 0.0013))) as Wave;
  add(out, highpass(lowpass(noise, rate, 3200), rate, 500), 0, click);
  // The table and the wall answer very quietly.
  const dry = lowpass(out.slice() as Wave, rate, 1400);
  add(out, dry, Math.round(rate * 0.0083), 0.14);
  add(out, dry, Math.round(rate * 0.0191), 0.07);
  // No click at the very first sample.
  const soft = Math.round(rate * 0.0006);
  for (let i = 0; i < soft; i++) out[i] *= i / soft;
  return out;
}

// Short: a wooden knock is over after 40 ms. What rings longer sounds like a drum.
const PIECE: Mode[] = [
  [96, 0.6, 9],
  [236, 0.4, 7.5],
  [528, 0.95, 5.6],
  [786, 0.7, 4.8],
  [1170, 0.38, 3.4],
  [1730, 0.18, 2.3],
];
const RAP: Mode[] = [
  [178, 0.25, 8],
  [655, 0.7, 8],
  [983, 0.75, 7],
  [1490, 0.42, 4.6],
  [2260, 0.22, 2.8],
];

export const makers = {
  move: (rate: number) => knock(rate, PIECE, vary(0.05), 0.8),
  capture(rate: number) {
    // Two pieces touch, then one stands: a light tock and a fuller one.
    const out = wave(rate, 0.26);
    add(out, knock(rate, PIECE, 1.32 * vary(0.04), 1), 0, 0.62);
    return add(out, knock(rate, PIECE, 0.94 * vary(0.04), 0.8), Math.round(rate * 0.062 * vary(0.12)), 1);
  },
  check: (rate: number) => knock(rate, RAP, vary(0.03), 0.9),
  /** A soft low note, half felt piano, half cello: the game stands still. */
  stopped(rate: number) {
    const out = wave(rate, 1.9);
    for (const [ratio, strength, tau] of [[1, 1, 0.62], [2, 0.34, 0.4], [3, 0.13, 0.26], [4.02, 0.05, 0.16], [1.498, 0.16, 0.55]]) {
      const w = (2 * Math.PI * 146.8 * ratio) / rate;
      for (let i = 0; i < out.length; i++) {
        const t = i / rate;
        out[i] += strength * Math.sin(w * i) * (1 - Math.exp(-t / 0.022)) * Math.exp(-t / tau);
      }
    }
    const tail = Math.round(rate * 0.1);
    for (let i = 0; i < tail; i++) out[out.length - 1 - i] *= i / tail;
    return out;
  },
  /** A few quick strokes of a pencil on paper. */
  pencil(rate: number) {
    const strokes = 4 + Math.floor(Math.random() * 3);
    const out = wave(rate, 0.11 * strokes + 0.12);
    let at = 0;
    for (let s = 0; s < strokes; s++) {
      const length = 0.055 + Math.random() * 0.05;
      const grain = 90 + Math.random() * 60; // the teeth of the paper under the lead
      const stroke = wave(rate, length).map((_, i) => {
        const t = i / (rate * length);
        const teeth = 0.55 + 0.45 * Math.sin(2 * Math.PI * grain * (i / rate) + 3 * Math.sin(40 * t));
        return (Math.random() * 2 - 1) * Math.sin(Math.PI * t) ** 0.7 * teeth;
      }) as Wave;
      add(out, highpass(lowpass(lowpass(stroke, rate, 5200 * vary(0.15)), rate, 6500), rate, 1700), Math.round(at * rate), 0.55 * vary(0.3));
      at += length + 0.018 + Math.random() * 0.035;
    }
    return out;
  },
  /** A page turns: air first, then the sheet falls flat. */
  page(rate: number) {
    const out = wave(rate, 0.52);
    let y = 0;
    for (let i = 0; i < out.length; i++) {
      const t = i / out.length;
      const hz = 700 + 3600 * Math.sin(Math.PI * Math.min(1, t * 1.25)) ** 2;
      y += (1 - Math.exp((-2 * Math.PI * hz) / rate)) * (Math.random() * 2 - 1 - y);
      const flutter = 0.75 + 0.25 * Math.sin(2 * Math.PI * 23 * t + 5 * t * t);
      out[i] = y * (Math.sin(Math.PI * t ** 0.8) ** 1.6 * flutter + 0.7 * Math.exp(-(((t - 0.8) / 0.035) ** 2)));
    }
    return highpass(out, rate, 420);
  },
};

export type Sound = keyof typeof makers;

/** Everything sits well below her voice. */
const LEVEL: Record<Sound, number> = { move: 0.34, capture: 0.36, check: 0.26, stopped: 0.16, pencil: 0.2, page: 0.26 };

async function make(what: Sound, inMs = 0) {
  if (!prefs.sounds || prefs.volume === 0) return;
  const due = performance.now() + inMs;
  if (!(await awake())) return;
  const ctx = audio();
  const data = makers[what](ctx.sampleRate);
  const buffer = ctx.createBuffer(1, data.length, ctx.sampleRate);
  buffer.copyToChannel(data, 0);
  const source = new AudioBufferSourceNode(ctx, { buffer });
  const gain = new GainNode(ctx, { gain: LEVEL[what] * prefs.volume });
  source.connect(gain).connect(ctx.destination);
  source.start(ctx.currentTime + Math.max(0, due - performance.now()) / 1000);
}

export const move = (inMs?: number) => void make('move', inMs);
export const capture = (inMs?: number) => void make('capture', inMs);
export const check = (inMs = 175) => void make('check', inMs);
export const stopped = () => void make('stopped', 120);
export const pencil = () => void make('pencil');
export const page = () => void make('page');
