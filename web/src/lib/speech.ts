/** The arithmetic of listening, apart from the browser so that it can be tested: when speech ends, and 16 kHz PCM. */

export const RATE = 16000;

const PAUSE = 1.5; // seconds of silence that end an answer; people who talk about chess stop to think
const MIN_SPEECH = 0.25;
const NOTHING = 7; // give up when nobody says anything
const LONGEST = 45;

export type Verdict = 'go on' | 'done' | 'nothing';

/** Decides from the loudness alone whether somebody is speaking. The noise floor follows the room. */
export class Ear {
  speech = 0;
  private silence = 0;
  private time = 0;
  private floor = 0;
  private first = -1;
  private last = 0;

  hear(block: Float32Array, rate: number): Verdict {
    const seconds = block.length / rate;
    const loud = rms(block);
    this.time += seconds;
    // Falls at once to a quieter room, rises slowly, so that a long sentence is not taken for noise.
    this.floor = this.floor === 0 ? Math.max(loud, 1e-4) : loud < this.floor ? loud * 0.6 + this.floor * 0.4 : this.floor * (1 + 0.12 * seconds);
    if (loud > Math.max(this.floor * 2.8, 0.006)) {
      if (this.first < 0) this.first = this.time - seconds;
      this.last = this.time;
      this.speech += seconds;
      this.silence = 0;
    } else {
      this.silence += seconds;
    }
    if (this.time > LONGEST || (this.speech >= MIN_SPEECH && this.silence > PAUSE)) return 'done';
    return this.speech < MIN_SPEECH && this.time > NOTHING ? 'nothing' : 'go on';
  }

  get heard(): boolean {
    return this.speech >= MIN_SPEECH;
  }

  /** The part worth sending, in seconds, with a little air around it. */
  get span(): [number, number] {
    return [Math.max(0, this.first - 0.35), this.last + 0.35];
  }
}

export function rms(block: Float32Array): number {
  let sum = 0;
  for (const v of block) sum += v * v;
  return Math.sqrt(sum / (block.length || 1));
}

/** Windowed-sinc resampling. The browser's own way down to 16 kHz interpolates without a filter and folds hiss into speech. */
export function resample(x: Float32Array, from: number, to = RATE): Float32Array {
  if (from === to) return x;
  const ratio = from / to;
  const half = Math.ceil(12 * ratio);
  const out = new Float32Array(Math.floor(x.length / ratio));
  for (let i = 0; i < out.length; i++) {
    const at = i * ratio;
    let sum = 0;
    let weight = 0;
    for (let j = Math.max(0, Math.ceil(at - half)); j <= Math.min(x.length - 1, at + half); j++) {
      const d = (j - at) / ratio;
      const w = (d === 0 ? 1 : Math.sin(Math.PI * d) / (Math.PI * d)) * (0.5 + 0.5 * Math.cos((Math.PI * (j - at)) / (half + 1)));
      sum += x[j] * w;
      weight += w;
    }
    out[i] = sum / weight;
  }
  return out;
}

/** 16 bit, little endian: what the server's ears expect. */
export function pcm16(x: Float32Array): ArrayBuffer {
  const view = new DataView(new ArrayBuffer(x.length * 2));
  x.forEach((v, i) => view.setInt16(i * 2, Math.max(-1, Math.min(1, v)) * 32767, true));
  return view.buffer;
}
