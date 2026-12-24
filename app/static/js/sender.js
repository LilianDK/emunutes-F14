// Schickt die Abschnitte einer laufenden Aufnahme der Reihe nach zum Server. Fällt die Verbindung aus, warten sie hier
// und werden nachgereicht, die Aufnahme läuft weiter.
import { api } from "./api.js";

const WAITS = [1, 2, 4, 8, 15];   // Sekunden bis zum nächsten Versuch
const sleep = (s) => new Promise((done) => { setTimeout(done, s * 1000); });

export class PartSender {
  constructor(fields) {
    this.fields = fields;
    this.id = null;         // Besprechung auf dem Server
    this.queue = [];
    this.sent = 0;
    this.failures = 0;      // Fehlversuche in Folge
    this.refused = false;   // Der Server nimmt nichts mehr an, z. B. weil die Besprechung gelöscht wurde
    this.running = null;
    this.kick();
  }

  push(wav, start) {
    this.queue.push({ wav, start });
    this.kick();
  }

  kick() {
    this.running ||= this.run().finally(() => { this.running = null; });
  }

  async run() {
    while (!this.refused && (!this.id || this.queue.length)) {
      try {
        if (!this.id) this.id = (await api.startRecording(this.fields)).id;
        else {
          await api.sendPart(this.id, this.sent, this.queue[0]);
          this.queue.shift();
          this.sent += 1;
        }
        this.failures = 0;
      } catch (err) {
        if (err.status >= 400 && err.status < 500 && ![408, 429].includes(err.status)) { this.refused = true; return; }
        this.failures += 1;
        await sleep(WAITS[Math.min(this.failures, WAITS.length) - 1]);
      }
    }
  }

  /** Wartet, bis alles angekommen ist. false, wenn das nicht gelingt. */
  async drain(seconds = 45) {
    const until = Date.now() + seconds * 1000;
    while (this.queue.length || !this.id) {
      if (this.refused || Date.now() > until) { this.refused = true; return false; }
      this.kick();
      await sleep(0.2);
    }
    return true;
  }
}
