// Läuft im Audio-Thread und reicht den Ton des Mikrofons in Blöcken weiter (js/recorder.js)
class Capture extends AudioWorkletProcessor {
  constructor() {
    super();
    this.block = new Float32Array(4096);
    this.filled = 0;
  }

  process([input]) {
    const channel = input[0];
    if (channel) {
      this.block.set(channel, this.filled);   // 4096 ist ein Vielfaches der 128 Werte je Aufruf
      this.filled += channel.length;
      if (this.filled === this.block.length) {
        this.port.postMessage(this.block, [this.block.buffer]);
        this.block = new Float32Array(4096);
        this.filled = 0;
      }
    }
    return true;
  }
}
registerProcessor("capture", Capture);
