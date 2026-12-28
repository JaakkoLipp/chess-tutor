/**
 * Plays what Maren says, beat by beat: the drawing starts, the voice speaks, the words appear in step with it.
 * Without sound the words come at reading speed. Everything can be cut off at once.
 */

import { audio, awake } from './audio';
import type { Cue, TutorMessage } from './protocol';
import { random } from './seeded';

export interface Stage {
  /** A new sentence begins; its words are still hidden. */
  begin(msg: TutorMessage, beat: number): void;
  /** Show the first `share` (0 to 1) of the sentence. */
  reveal(share: number): void;
  /** Draw or move something. Returns how long to wait before the next cue, in ms. */
  cue(cue: Cue): number;
  heard(msg: TutorMessage, beat: number, cut: boolean): void;
  /** The last word is said, or she was interrupted: put the board back. */
  finish(cut: boolean): void;
  /** Lines she did not get round to, because somebody answered before she was done. They can still be read. */
  unsaid(lines: string[]): void;
}

/** Somebody else says something, for example the opponent. Maren waits until they are done, and they wait for her. */
export interface Aside {
  aside: string; // address of the clip
}

interface Clip {
  buffer: AudioBuffer;
  loud: Float32Array; // loudness per frame, 0 to 1
  voiced: Float32Array; // share of the speech that is over after each frame; stands still in the pauses
}

const FRAME = 0.02; // seconds
const PATIENCE = 1600; // how long the words wait for the voice, in ms
const LEAD = 0.12; // words appear a touch before they are heard; the other way round looks like lag
const CHARS_PER_SECOND = 26; // reveal without sound
const READING = 17; // reading, in characters per second

const wait = (ms: number, signal: AbortSignal) =>
  new Promise<void>((done) => {
    if (signal.aborted || ms <= 0) return done();
    const end = () => {
      clearTimeout(timer);
      signal.removeEventListener('abort', end);
      done();
    };
    const timer = setTimeout(end, ms);
    signal.addEventListener('abort', end);
  });

/** Loudness over time, and from it how far the speech has got. Speech stands still in pauses, so the words do too. */
export function measure(buffer: AudioBuffer): Clip {
  const data = buffer.getChannelData(0);
  const step = Math.round(buffer.sampleRate * FRAME);
  const loud = new Float32Array(Math.max(1, Math.ceil(data.length / step)));
  for (let i = 0; i < loud.length; i++) {
    let sum = 0;
    const end = Math.min(data.length, (i + 1) * step);
    for (let j = i * step; j < end; j++) sum += data[j] * data[j];
    loud[i] = Math.sqrt(sum / step);
  }
  const top = [...loud].sort((a, b) => a - b)[Math.floor(loud.length * 0.95)] || 1;
  const voiced = new Float32Array(loud.length);
  let total = 0;
  loud.forEach((l, i) => {
    loud[i] = Math.min(1, l / top);
    total += loud[i] > 0.1 ? 1 : 0;
    voiced[i] = total;
  });
  voiced.forEach((v, i) => (voiced[i] = v / (total || 1)));
  return { buffer, loud, voiced };
}

async function load(url: string): Promise<Clip | null> {
  try {
    const answer = await fetch(url);
    return answer.ok ? measure(await audio().decodeAudioData(await answer.arrayBuffer())) : null;
  } catch {
    return null; // no voice is not a reason to say nothing
  }
}

export class Player {
  /** How loud she is right now, 0 to 1. Read once per frame by the rings. */
  level: () => number = () => 0;

  private quiet: (() => void) | null = null;
  private queue: (TutorMessage | Aside)[] = [];
  private current: { msg: TutorMessage | null; beat: number; stop: AbortController } | null = null; // beat -1: she is about to begin

  constructor(
    private stage: Stage,
    private volume: () => number,
  ) {}

  get speaking(): boolean {
    return this.current !== null;
  }

  play(msg: TutorMessage | Aside) {
    this.queue.push(msg);
    if (!this.current) void this.run();
  }

  /** Her voice was turned off: the words go on without it. */
  hush() {
    this.quiet?.();
  }

  /** The student speaks, types or moves: stop in the middle of the word. `answered`: keep what was still to come. */
  cut(answered = false) {
    const now = this.current;
    const rest = [...(now?.msg?.beats.slice(now.beat + 1) ?? []), ...this.queue.flatMap((m) => ('beats' in m ? m.beats : []))].map((b) => b.text);
    this.queue = [];
    if (!now) return;
    this.current = null;
    now.stop.abort();
    this.level = () => 0;
    if (!now.msg) return;
    if (now.beat >= 0) {
      this.stage.reveal(1);
      this.stage.heard(now.msg, now.beat, true);
    }
    if (answered) this.stage.unsaid(rest);
    this.stage.finish(true);
  }

  private async run() {
    for (let msg = this.queue.shift(); msg; msg = this.queue.shift()) {
      const stop = new AbortController();
      if ('aside' in msg) {
        this.current = { msg: null, beat: 0, stop };
        const clip = this.volume() > 0 && (await awake()) ? await Promise.race([load(msg.aside), wait(PATIENCE, stop.signal).then(() => null)]) : null;
        if (clip && !stop.signal.aborted) await this.speak(clip, stop.signal, false, false);
        if (stop.signal.aborted) return;
        this.current = null;
        continue;
      }
      const me = (this.current = { msg, beat: -1, stop });
      const sound = this.volume() > 0 && msg.beats.some((b) => b.audio) && (await awake());
      const clips = msg.beats.map((b) => (sound && b.audio ? load(b.audio) : Promise.resolve(null)));
      for (const [i, beat] of msg.beats.entries()) {
        const clip = await Promise.race([clips[i], wait(PATIENCE, stop.signal).then(() => null)]);
        if (stop.signal.aborted) return;
        me.beat = i;
        this.stage.begin(msg, i);
        const last = i === msg.beats.length - 1;
        await Promise.all([this.cues(beat.cues, stop.signal), clip ? this.speak(clip, stop.signal) : this.read(beat.text, clips[i], last, stop.signal)]);
        if (stop.signal.aborted) return;
        this.stage.heard(msg, i, false);
        if (!last) await wait(clip ? 160 : 60, stop.signal);
      }
      if (stop.signal.aborted) return;
      this.level = () => 0;
      this.current = null;
      if (!this.queue.length) this.stage.finish(false);
    }
  }

  private async cues(cues: Cue[], signal: AbortSignal) {
    for (const cue of cues) {
      if (signal.aborted) return;
      await wait(this.stage.cue(cue), signal);
    }
  }

  /** `reveal`: the words follow the voice. `rings`: it is Maren who speaks, so her rings move. */
  private async speak(clip: Clip, signal: AbortSignal, reveal = true, rings = true) {
    const ctx = audio();
    const source = new AudioBufferSourceNode(ctx, { buffer: clip.buffer });
    const gain = new GainNode(ctx, { gain: this.volume() });
    source.connect(gain).connect(ctx.destination);
    const begin = ctx.currentTime + 0.02;
    source.start(begin);
    // A voice that stops in the middle of a word should still not click.
    const hush = () => {
      gain.gain.setTargetAtTime(0, ctx.currentTime, 0.015);
      source.stop(ctx.currentTime + 0.08);
    };
    signal.addEventListener('abort', hush);
    this.quiet = () => gain.gain.setTargetAtTime(0, ctx.currentTime, 0.03);
    const frame = (lead = 0) => Math.max(0, Math.min(clip.loud.length - 1, Math.floor((ctx.currentTime - begin + lead) / FRAME)));
    if (rings) this.level = () => clip.loud[frame()];
    const tick = () => {
      if (signal.aborted) return;
      this.stage.reveal(clip.voiced[frame(LEAD)]);
      if (frame(LEAD) < clip.loud.length - 1) requestAnimationFrame(tick);
    };
    if (reveal) tick();
    await wait((begin - ctx.currentTime + clip.buffer.duration) * 1000, signal);
    signal.removeEventListener('abort', hush);
    if (!signal.aborted && reveal) this.stage.reveal(1);
    this.level = () => 0;
  }

  private async read(text: string, voice: Promise<Clip | null>, last: boolean, signal: AbortSignal) {
    // Without a voice the rings still move with her words, only smaller.
    const rnd = random(text.length);
    const beats = Array.from({ length: 64 }, () => 0.25 + rnd() * 0.45);
    const start = performance.now();
    const seconds = text.length / CHARS_PER_SECOND;
    const passed = () => (performance.now() - start) / 1000;
    this.level = () => (passed() < seconds ? beats[Math.floor(passed() * 6) % 64] * Math.abs(Math.sin(passed() * 6 * Math.PI)) ** 0.6 : 0);

    // A clip that comes late is still worth hearing: the words stand already, the voice reads them.
    let late: Promise<void> | undefined;
    let over = false;
    void voice.then((clip) => {
      if (clip && !over && !signal.aborted) late = this.speak(clip, signal, false);
    });
    const tick = () => {
      if (signal.aborted) return;
      this.stage.reveal(Math.min(1, passed() / seconds));
      if (passed() < seconds) requestAnimationFrame(tick);
    };
    tick();
    await wait(Math.max(900, (last ? seconds : text.length / READING) * 1000), signal);
    over = true;
    await late;
  }
}
