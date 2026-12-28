import { expect, test } from 'vitest';
import { Ear, pcm16, resample, rms } from './speech';

const RATE = 48000;
const tone = (hz: number, seconds: number, gain: number, rate = RATE) => Float32Array.from({ length: seconds * rate }, (_, i) => gain * Math.sin((2 * Math.PI * hz * i) / rate));
const noise = (seconds: number, gain: number) => Float32Array.from({ length: seconds * RATE }, () => gain * (Math.random() * 2 - 1));

/** Seconds until the ear has decided, and what. */
function listen(...parts: Float32Array[]) {
  const ear = new Ear();
  let time = 0;
  for (const p of parts) {
    for (let i = 0; i + 1024 <= p.length; i += 1024) {
      time += 1024 / RATE;
      const v = ear.hear(p.subarray(i, i + 1024), RATE);
      if (v !== 'go on') return { v, time, ear };
    }
  }
  return { v: 'go on', time, ear };
}

test('waits through a short pause and ends after a long one, also in a noisy room', () => {
  for (const hiss of [0.0005, 0.01]) {
    const r = listen(noise(0.5, hiss), tone(180, 1, 0.2), noise(0.9, hiss), tone(180, 1, 0.2), noise(4, hiss));
    expect(r.v).toBe('done');
    expect(r.time).toBeGreaterThan(4.8);
    expect(r.time).toBeLessThan(5.2);
    expect(r.ear.span[0]).toBeCloseTo(0.15, 1);
  }
});

test('gives up when nobody speaks', () => {
  expect(listen(noise(9, 0.004)).v).toBe('nothing');
});

test('resampling keeps speech and removes what 16 kHz cannot carry', () => {
  const low = resample(tone(440, 0.5, 0.5), RATE);
  expect(low.length).toBe(8000);
  expect(rms(low.subarray(400, 7600))).toBeCloseTo(0.5 / Math.SQRT2, 2);
  expect(rms(resample(tone(11000, 0.5, 0.5), RATE).subarray(400, 7600))).toBeLessThan(0.01);
});

test('16 bit samples, clipped instead of wrapped around', () => {
  const view = new DataView(pcm16(Float32Array.from([0, 0.5, -1, 3])));
  expect([0, 2, 4, 6].map((at) => view.getInt16(at, true))).toEqual([0, 16383, -32767, 32767]);
});
