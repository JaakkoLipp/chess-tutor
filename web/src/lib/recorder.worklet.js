// Runs on the audio thread: hands the microphone over in blocks of 1024 samples while `recording` is on.
class Recorder extends AudioWorkletProcessor {
  constructor() {
    super();
    this.block = new Float32Array(1024);
    this.fill = 0;
    this.recording = false;
    this.port.onmessage = (e) => {
      this.recording = e.data;
      this.fill = 0;
    };
  }

  process([input]) {
    const samples = input[0];
    if (!this.recording || !samples) return true;
    for (let i = 0; i < samples.length; i++) {
      this.block[this.fill++] = samples[i];
      if (this.fill === this.block.length) {
        this.port.postMessage(this.block.slice());
        this.fill = 0;
      }
    }
    return true;
  }
}
registerProcessor('recorder', Recorder);
