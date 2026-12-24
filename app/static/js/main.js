// Einstieg: alle Bereiche verdrahten und Daten laden
import { initAccordion } from "./accordion.js";
import { checkHealth } from "./health.js";
import { initMeetings } from "./meetings.js";
import { initNotes } from "./notes.js";
import { initProfiles } from "./profiles.js";
import { initRecorder } from "./recorder.js";
import { initTheme } from "./settings.js";
import { initUpload } from "./upload.js";
import { initViewer } from "./viewer.js";

initTheme();
checkHealth();
initNotes();
initAccordion();
initUpload();
initRecorder();
initViewer();
await initProfiles();
initMeetings();
setInterval(checkHealth, 60000);
