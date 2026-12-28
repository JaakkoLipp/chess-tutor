/** The student's voice: hold to talk, or tap and just stop talking. Returns text, or a plain sentence about what is wrong. */

import { audio } from './audio';
import workletUrl from './recorder.worklet.js?url&no-inline';
import { Ear, pcm16, RATE, resample, rms } from './speech';

export type MicState = 'idle' | 'asking' | 'listening' | 'writing';

const KEEP_WARM = 20_000; // a conversation has quick answers, and opening the microphone swallows the first syllable

const PROBLEMS: Record<string, string> = {
  NotAllowedError: 'The microphone is blocked for this page. Allow it in the address bar, or type instead.',
  NotFoundError: 'No microphone found. Plug one in, or type instead.',
  NotReadableError: 'Another program is using the microphone. Close it, or type instead.',
};

export class Mic {
  state = $state<MicState>('idle');
  problem = $state('');
  /** Loudness for the rings, 0 to 1. */
  level: () => number = () => this.loud;

  private loud = 0;
  private stream: MediaStream | null = null;
  private node: AudioWorkletNode | null = null;
  private blocks: Float32Array[] = [];
  private ear = new Ear();
  private automatic = false;
  private cooling: ReturnType<typeof setTimeout> | undefined;

  constructor(private said: (text: string) => void) {}

  /** `automatic`: stop by itself after a pause. */
  async start(automatic: boolean) {
    if (this.state !== 'idle') return;
    this.problem = '';
    this.automatic = automatic;
    this.state = 'asking';
    try {
      await this.open();
    } catch (e) {
      this.state = 'idle';
      this.problem = this.explain(e);
      return;
    }
    if ((this.state as MicState) !== 'asking') return; // let go before it was ready
    this.blocks = [];
    this.ear = new Ear();
    this.node!.port.postMessage(true);
    this.state = 'listening';
  }

  /** From now on, stop by itself. For a press that turned out to be a tap. */
  letGo() {
    this.automatic = true;
  }

  async stop() {
    if (this.state === 'asking') this.state = 'idle';
    if (this.state !== 'listening') return;
    this.rest();
    if (!this.ear.heard) {
      this.state = 'idle';
      this.problem = 'I heard nothing. Try again, or type it.';
      return;
    }
    this.state = 'writing';
    try {
      const text = await this.write();
      if (text) this.said(text);
      else this.problem = 'I could not make out any words. Try again, or type it.';
    } catch (e) {
      this.problem = `${(e as Error).message || 'Listening does not work right now.'} You can type instead.`;
    }
    this.state = 'idle';
  }

  cancel() {
    if (this.state === 'writing') return;
    this.rest();
    this.state = 'idle';
  }

  private async open() {
    clearTimeout(this.cooling);
    if (!navigator.mediaDevices?.getUserMedia) throw new Error('none');
    const ctx = audio();
    await ctx.resume();
    if (!this.stream?.active) {
      this.stream = await navigator.mediaDevices.getUserMedia({ audio: { channelCount: 1, echoCancellation: true, noiseSuppression: true, autoGainControl: true } });
      if (!this.node) await ctx.audioWorklet.addModule(workletUrl);
      this.node = new AudioWorkletNode(ctx, 'recorder', { numberOfOutputs: 0 });
      this.node.port.onmessage = (e: MessageEvent<Float32Array>) => this.hear(e.data);
      ctx.createMediaStreamSource(this.stream).connect(this.node);
    }
  }

  private hear(block: Float32Array) {
    if (this.state !== 'listening') return;
    this.blocks.push(block);
    // Loudness as we feel it: 50 dB of range on a scale from 0 to 1.
    const now = Math.max(0, Math.min(1, 1 + (20 * Math.log10(rms(block) + 1e-6) + 12) / 50));
    this.loud = Math.max(now, this.loud * 0.8);
    const verdict = this.ear.hear(block, audio().sampleRate);
    if (verdict === 'nothing' || (this.automatic && verdict === 'done')) void this.stop();
  }

  private rest() {
    this.node?.port.postMessage(false);
    this.loud = 0;
    clearTimeout(this.cooling);
    this.cooling = setTimeout(() => {
      this.stream?.getTracks().forEach((t) => t.stop());
      this.stream = null;
    }, KEEP_WARM);
  }

  private async write(): Promise<string> {
    const rate = audio().sampleRate;
    const all = new Float32Array(this.blocks.reduce((n, b) => n + b.length, 0));
    let at = 0;
    for (const b of this.blocks) {
      all.set(b, at);
      at += b.length;
    }
    const [from, to] = this.ear.span;
    const speech = resample(all.subarray(Math.floor(from * rate), Math.ceil(to * rate)), rate);
    const answer = await fetch(`/api/listen?rate=${RATE}`, { method: 'POST', headers: { 'Content-Type': 'application/octet-stream' }, body: pcm16(speech) }).catch(() => null);
    const body = (await answer?.json().catch(() => null)) as { text?: string; detail?: string } | null;
    if (!answer?.ok) throw new Error(typeof body?.detail === 'string' ? body.detail : '');
    return (body?.text ?? '').trim();
  }

  private explain(e: unknown): string {
    if (!window.isSecureContext) return 'The browser only allows the microphone on a secure address (https, or localhost on this computer). You can type instead.';
    return PROBLEMS[(e as Error).name] ?? 'The microphone does not work in this browser. You can type instead.';
  }
}
