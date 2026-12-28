# Speech: what was compared, and what Luft uses

**Out:** Kokoro-82M, 8-bit ONNX, with espeak-ng phonemes. **In:** Parakeet TDT 0.6B v2, 8-bit ONNX, behind a Silero
speech detector. Both run on the CPU through onnxruntime. About 750 MB of downloads, 1.4 GB of memory with both loaded.

## Speech out

40 tutor sentences full of squares and pieces, 2 threads, 4-core machine that was also doing other work (load 4-5), so
the times are on the slow side. WER and "chess" (sentence kept every square and piece) are Parakeet writing the audio
back; UTMOS is a predictor of how natural synthetic speech sounds (1-5); pitch is the 10-90 % range in semitones.

| engine | MB | first audio, 10 words | real-time factor | UTMOS (worst) | WER | chess | pitch |
|---|---|---|---|---|---|---|---|
| **Kokoro int8** | 93 | 913 ms | 0.39 | **4.47** (4.38) | 2.8 % | 90 % | 7.8 |
| Kokoro fp32 | 326 | 1736 ms | 0.54 | 4.48 (4.42) | 2.8 % | 90 % | 8.0 |
| Kokoro fp16 | 164 | 901 ms | 0.46 | 4.39 (2.59) | 8.4 % | 85 %, two empty clips | 8.0 |
| Piper lessac medium | 63 | 112 ms | 0.04 | 4.37 (3.86) | 2.2 % | 95 % | 12.7 |
| Piper ryan high | 121 | 1015 ms | 0.30 | 4.35 (3.74) | 5.0 % | 93 % | 11.4 |
| Piper cori high | 114 | 755 ms | 0.25 | 4.15 (3.27) | 6.7 % | 85 % | 6.7 |

Kokoro was chosen for naturalness (it has no bad sentences) and for its many voices: the club needs twenty. Piper
medium is far faster and is the fallback to look at on a weak computer. Kokoro q8f16 crashed onnxruntime.
Supertonic 3, KittenTTS 0.8 and pocket-tts were downloaded but **not measured**.

Maren is 60 % `bf_emma` and 40 % `af_kore` at speed 0.85: UTMOS 4.36, median pitch 170 Hz (lower than either British
voice alone). With her voice 78 of 82 square and piece-name checks came back right, counting night/knight and
rock/rook as the same sound (`squares.py`). The four misses: "b5", "e5", "h5" written with a trailing "s", "f1" once
heard as "F wand".

## Speech in

56 things a student says, each by three synthetic speakers (336 clips, half with noise at 5-15 dB SNR).

| engine | MB | squares and pieces kept, clean | noisy | time for 4 s of speech |
|---|---|---|---|---|
| **Parakeet v2 int8** | 647 | **74 %** | **60 %** | 0.19 s (4 threads) |
| Moonshine base | 240 | 70 % | 51 % | 0.42 s* |
| Whisper base.en | 141 | 66 % | 54 % | 2.5 s* |

\* measured on a busier machine; compare accuracy, not these times. Whisper small and distil were not finished.

The average hides who is speaking (Parakeet, after `from_speech`):

| speakers | clean | noisy |
|---|---|---|
| American and British voices | 95 % | 86 % |
| plus foreign-language voices reading English | 94 % | 81 % |
| a Piper voice trained on non-native speakers | 61 % | 36 % |
| a rough "Finnish accent" (sounds swapped by rule) | 43 % | 43 % |

The last two are harsh, artificial stand-ins (the Finnish one turns every b into p and every w into v). They are not
evidence about a real speaker, in either direction: that needs a recording of the owner. Some rules in `from_speech`
were written after reading errors on this same set, so treat its numbers as slightly optimistic.

## Speed in the app

`timing.py`, 4-core machine:

| | 4 threads, load 2-6 | 2 threads, load 4-6 |
|---|---|---|
| ten-word sentence | 0.81 s | 1.23 s |
| one spoken sentence (median / worst) | 1.11 / 2.06 s | 1.41 / 3.34 s |
| real-time factor | 0.39 | 0.53 |
| transcribing 3-5 s of speech | 0.19 s | 0.24 s |

With other processes filling all cores (load 8-12) a ten-word sentence took 2-5 s.

## Licences

| part | licence |
|---|---|
| Kokoro-82M weights and ONNX export | Apache-2.0 |
| espeak-ng (in `espeakng-loader`), `phonemizer` | GPL-3.0 |
| Parakeet TDT 0.6B v2 (NVIDIA), ONNX export by istupakov | CC-BY-4.0, needs attribution |
| `onnx-asr`, Silero VAD | MIT |

## Running it again

`tts_bench.py`, `stt_bench.py` and `squares.py` compare candidates and need a scratch environment with them installed
(see each file). `samples.py` writes the clips in `samples/`; `timing.py` needs only the app.
