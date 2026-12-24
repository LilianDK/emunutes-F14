// Gemeinsamer Zustand der Oberfläche
export const state = {
  meetings: [],       // Liste ohne Inhalte
  selectedId: null,   // Besprechung in der Ansicht rechts
  files: new Map(),   // Aufnahmen dieser Sitzung je Besprechung: zum Anhören, Speichern und Wiederholen
};

export const isRunning = (m) => ["wartet", "audio", "transkription", "kodierung1", "kodierung2", "reduktion"].includes(m.status);
