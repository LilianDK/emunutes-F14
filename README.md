# emunutes-F14

Gespräche mitschreiben, nach Mayring kodieren und zusammenfassen, mit eigenem Whisper und eigenem LLM.

Die Weboberfläche nimmt über das Mikrofon auf oder nimmt eine Audio- oder Videodatei an. Whisper wandelt den Ton in Text um,
ein LLM kodiert den Text und schreibt das Protokoll. Beide Modelle sind über die OpenAI-kompatible Schnittstelle angebunden
und austauschbar. Technik und Aufbau folgen [quackflow-F14](https://github.com/LilianDK/quackflow-F14).

```
Browser ──► app (FastAPI, :8766) ──► audio (FastAPI, :8001)               Datei → Abschnitte (ffmpeg)
                     │
                     ├────────────► Whisper  /v1/audio/transcriptions     Ton → Rohfassung mit Zeitmarken
                     └────────────► LLM      /v1/chat/completions         Rohfassung → Kodierung → Protokoll
```

## Start

```bash
docker login dhi.io         # einmalig, mit kostenlosem Docker-Konto
cp .env.example .env        # WHISPER_* und LLM_* eintragen
docker compose up -d --build
```

Dann http://localhost:8766 öffnen. Die Statuszeile zeigt, ob Whisper, LLM und Audio-Dienst erreichbar sind.

**Gehärtete Images:** App und Audio-Dienst bauen auf [Docker Hardened Images](https://docs.docker.com/dhi/) von `dhi.io` auf.
Sie enthalten weder Shell noch Paketmanager und laufen als Benutzer `nonroot` (65532). `docker compose exec app sh` geht
deshalb nicht, zur Fehlersuche hilft `docker debug` oder im Cluster `kubectl debug`.

**Linux ohne Docker Desktop:** In der `.env` `APP_USER=<uid>:<gid>` auf den Besitzer von `data/` setzen. Hat eine ältere Version
dort schon Dateien als root angelegt, einmalig `sudo chown -R <uid>:<gid> data` ausführen.

**Mikrofon nur über HTTPS:** Browser geben das Mikrofon nur auf `localhost` oder über HTTPS frei. Wer die App von einem
anderen Rechner aus nutzt, braucht also HTTPS davor.

## Bedienung

1. **Kodierprofil wählen**: „Besprechung“, „Auditgespräch“ oder ein eigenes.
2. **Aufnahme starten** oder eine Datei hochladen. Während der Aufnahme atmen mehrere durchsichtige Formen. Darüber läuft der Mitschnitt hoch:
   links die Rohfassung, in der Mitte die Kodierung der ersten Iteration, rechts die Themen, die das LLM daraus bildet, je mit
   kurzer Zusammenfassung und Textstelle. Steht die Kodierung still, nennt die mittlere Spalte den Grund. „Erkennung“ zeigt, wie sicher Whisper zuletzt war.
   „Verkleinern“ macht die übrige App während der Aufnahme bedienbar.
3. **Meeting beenden** startet die zweite Iteration und das Protokoll.
4. **Prüfen**: Jede Aussage hat eine Zeitmarke. Ein Klick darauf öffnet die Stelle in der Rohfassung.
5. **Exportieren** als HTML (zum Lesen und Weitergeben) oder JSON (zum Weiterverarbeiten). Beide enthalten Protokoll,
   Kategoriensystem, beide Iterationen und die Rohfassung.

Löschen geht über den Papierkorb in der Liste oder in der Ansicht rechts, jeweils nach einer Rückfrage. Danach sind Aufnahme,
Rohfassung, Kodierungen und Protokoll endgültig weg.

## Kodierung nach Mayring

Die App verbindet beide Wege der Inhaltsanalyse: Während der Aufnahme bildet sie Themen induktiv aus dem Material, danach
kodiert sie das ganze Gespräch nach den vorgegebenen Kategorien des Kodierprofils.

| Schritt | Wann | Was passiert |
|---|---|---|
| Erste Iteration | während der Aufnahme | Jede Aussage wird paraphrasiert und einem Thema zugeordnet. Themen entstehen aus dem Gespräch, ähnliche werden zusammengelegt, jedes hat eine kurze Zusammenfassung |
| Zweite Iteration | nach „Meeting beenden“ | Das ganze Material wird nach dem Kodierprofil kodiert, die erste Iteration dient als Hilfe |
| Je Kategorie | danach | Kurze Zusammenfassung jeder Kategorie |
| Reduktion | danach | Doppelte und bedeutungsgleiche Aussagen werden zusammengefasst, daraus entsteht das Protokoll |

Fallen bei der Reduktion Beschlüsse, Aufgaben oder offene Fragen weg, ergänzt die App sie wieder. Zitate, die nicht in der
Rohfassung stehen, werden erkannt. Die erste Iteration bleibt gespeichert, zwischen beiden lässt sich umschalten.

Das ersetzt keine wissenschaftliche Auswertung: Es kodiert ein Modell, ohne zweite kodierende Person und ohne Maß für die
Übereinstimmung.

## Kodierprofile

Ein Profil besteht aus Kategorien und einem System-Prompt. Zu jeder Kategorie gehören Name, Definition, Ankerbeispiel,
Kodierregel und die Form im Protokoll (Liste, Aufgaben mit Zuständigen und Frist, Themen). Die beiden Vorlagen lassen sich
anpassen und zurücksetzen, eigene Profile kommen dazu.

„Neu auswerten“ wendet ein Profil auf ein vorhandenes Gespräch an. Nur die zweite Iteration läuft neu, die Themen bleiben.
Gespräche aus Versionen vor 0.3.0 bekommen Themen, wenn sie mit einem anderen Profil neu ausgewertet werden.

Profile und Gespräche gelten je Browser. Die App hat keine Anmeldung: Die Oberfläche erzeugt eine zufällige Kennung und
schickt sie als Header `X-Workspace` mit. **Sie trennt die Daten, ist aber kein Zugriffsschutz.** Wer die Browserdaten
löscht oder den Browser wechselt, sieht seine bisherigen Gespräche nicht mehr.

## Lange Termine

- Die Aufnahme geht laufend in Stücken von 8 bis 28 Sekunden an den Server, geschnitten wird in Sprechpausen.
- Fällt die Verbindung aus, sammelt der Browser die Stücke und schickt sie nach. Wird der Tab in dieser Zeit geschlossen,
  gehen die noch nicht gesendeten Stücke verloren.
- Lange Texte werden in Abschnitten von `LLM_MAX_CHARS` Zeichen kodiert und danach zusammengeführt, nichts wird abgeschnitten.
- Nach einem Neustart des Servers läuft eine angefangene Verarbeitung weiter.

## Whisper anschließen

Es passt jeder Server mit `/v1/audio/transcriptions`. Am besten liefert er `verbose_json`, sonst fehlen genaue
Zeitmarken und die Anzeige der Erkennungsqualität.

| Server | `WHISPER_BASE_URL` | `WHISPER_MODEL` |
|---|---|---|
| vLLM | `http://<server>:8000/v1` | `openai/whisper-large-v3` |
| speaches (faster-whisper) | `http://<server>:8000/v1` | `Systran/faster-whisper-large-v3` |

speaches als Container mitstarten und das Modell einmalig laden:

```bash
docker compose --profile whisper up -d
curl -X POST http://localhost:8010/v1/models/Systran/faster-whisper-large-v3
```

Danach in der `.env` `WHISPER_BASE_URL=http://whisper:8000/v1` und `WHISPER_MODEL=Systran/faster-whisper-large-v3` setzen
und `docker compose up -d` ausführen. Ohne Grafikkarte ist large-v3 meist zu langsam für den Mitschnitt in Echtzeit. Die App
zeigt dann den Rückstand an und holt ihn nach dem Ende auf.

## LLM anschließen

| Wo läuft das Modell? | `LLM_BASE_URL` |
|---|---|
| Ollama auf demselben Rechner | `http://host.docker.internal:11434/v1` |
| LM Studio auf demselben Rechner | `http://host.docker.internal:1234/v1` |
| Ollama als Container in diesem Projekt | `http://ollama:11434/v1` |
| Server im internen Netz | z. B. `https://llm.intern.example/v1` |

```bash
docker compose --profile ollama up -d
docker compose exec ollama ollama pull gemma4
```

Der Ollama-Container kommt ebenfalls von `dhi.io` und speichert Modelle im Volume `ollama-home`. Wer ihn schon vor Version 0.3.2
genutzt hat, lädt das Modell einmal neu und kann das alte Volume `emunutes-f14_ollama` löschen.

**Ollama und lange Abschnitte:** Ollama kürzt zu lange Prompts ohne Fehlermeldung. Deshalb `OLLAMA_CONTEXT_LENGTH=16384`
setzen (im mitgelieferten Container schon eingestellt) oder `LLM_MAX_CHARS` verkleinern.

**Internes Zertifikat:** Das Zertifikat in den Container einbinden und `SSL_CERT_FILE` darauf zeigen lassen. Nur wenn das nicht
geht, `WHISPER_VERIFY_TLS=false` oder `LLM_VERIFY_TLS=false` setzen. Die App prüft dann nicht mehr, ob wirklich der eigene
Server antwortet.

**Die Live-Kodierung bleibt leer?** Die mittlere Spalte nennt den Grund. Häufig sind ein internes Zertifikat (siehe oben), eine
falsche `LLM_BASE_URL` (mit `/v1` am Ende) oder ein falscher Modellname. Im Log der App steht dazu eine Zeile
`Live-Kodierung: …`.

## Einstellungen

Alle Werte stehen mit Erklärung in [`.env.example`](.env.example), im Cluster unter `whisper.*`, `llm.*` und `langfuse.*` in
den Helm-Werten.

| Variable | Standard | Bedeutung |
|---|---|---|
| `WHISPER_BASE_URL`, `WHISPER_MODEL`, `WHISPER_API_KEY` | Port 8000, `openai/whisper-large-v3` | Whisper-Server |
| `WHISPER_CHUNK_SECONDS` | 300 | Länge der Abschnitte bei hochgeladenen Dateien |
| `LLM_BASE_URL`, `LLM_MODEL`, `LLM_API_KEY` | Port 11434, `gemma4` | LLM-Server |
| `LLM_MAX_CHARS` | 12000 | Größe der Abschnitte für die Kodierung |
| `LLM_JSON_MODE` | true | `false` fragt immer ohne `response_format`. Kennt der Server es nicht, merkt die App das selbst |
| `MAX_UPLOAD_MB` | 1000 | größte erlaubte Datei |
| `LANGFUSE_LOG_CONTENT` | false | `true` schickt Gesprächsinhalte an Langfuse |

## Datenschutz

- **Nur mit Zustimmung aufnehmen.** Nicht öffentlich gesprochene Worte ohne Einwilligung aufzunehmen, ist in Deutschland
  strafbar (§ 201 StGB). Die App weist darauf hin, holt die Zustimmung aber nicht ein.
- Der Server löscht den Ton, sobald alles transkribiert ist. Die Oberfläche hält die Aufnahme nur zum Anhören im
  geöffneten Tab. Rohfassung, Kodierungen und Protokoll bleiben, bis sie jemand löscht. Eine Löschfrist gibt es nicht.
- Ton und Text gehen nur an die eingetragenen Server. Mit Langfuse-Keys werden Dauer, Tokens und Status übertragen, Inhalte
  nur mit `LANGFUSE_LOG_CONTENT=true`.
- Es gibt keine Anmeldung. Für vertrauliche Gespräche gehört die App hinter einen Zugriffsschutz.

## Grenzen

- Keine Sprechererkennung: Die Rohfassung zeigt nicht, wer spricht. Zuständige stehen nur im Protokoll, wenn der Name fällt.
- Whisper kann bei Stille oder Lärm Sätze erfinden. Bekannte Fälle filtert die App, alle erkennt sie nicht.
- Die Aufnahme nutzt das Mikrofon des Geräts, nicht den Ton einer Videokonferenz.

## API

| Dienst | Endpunkt | Zweck |
|---|---|---|
| app | `GET/POST /api/meetings` | Gespräche auflisten, Datei hochladen |
| app | `GET/DELETE /api/meetings/{id}` | Gespräch lesen oder löschen |
| app | `POST /api/meetings/{id}/process` | neu auswerten |
| app | `GET /api/meetings/{id}/export.html` und `.json` | Export |
| app | `POST /api/recordings` | Aufnahme beginnen |
| app | `PUT /api/recordings/{id}/parts/{n}` | Stück der Aufnahme (WAV, 16 kHz) |
| app | `GET /api/recordings/{id}/live` | Mitschnitt und erste Iteration |
| app | `POST /api/recordings/{id}/finish` | Meeting beenden |
| app | `GET/POST /api/profiles`, `PUT/DELETE /api/profiles/{id}` | Kodierprofile |
| app | `GET /api/health` | Erreichbarkeit von Whisper, LLM und Audio-Dienst |
| audio | `POST /split` | Audio oder Video → ZIP mit WAV-Abschnitten |

Swagger-Doku: http://localhost:8766/docs

## Lokale Entwicklung ohne Docker

Braucht Python 3.12 und ffmpeg. `tools/mock_ai.py` spielt Whisper und LLM vor, echte Modelle sind nicht nötig.

```bash
pip install -r audio/requirements-dev.txt -r app/requirements-dev.txt
uvicorn tools.mock_ai:app --port 11434 &
(cd audio && uvicorn main:app --port 8001) &
(cd app && DATA_DIR=../data WHISPER_BASE_URL=http://localhost:11434/v1 WHISPER_MODEL=mock-whisper \
  LLM_BASE_URL=http://localhost:11434/v1 LLM_MODEL=mock-llm uvicorn main:app --port 8766)
```

Tests: `(cd app && python -m pytest -q)` und `(cd audio && python -m pytest -q)`.

## Docker Hub

`.github/workflows/docker-hub.yml` baut bei jedem Push auf `main` die Images `<benutzer>/emunutes-f14-app` und
`<benutzer>/emunutes-f14-audio`, lädt sie hoch und schreibt das neue Tag in die Helm-Werte. Dafür im GitHub-Repository unter
*Settings > Secrets and variables > Actions* `DOCKERHUB_USERNAME` und `DOCKERHUB_TOKEN` anlegen. Das Token dient auch als
Anmeldung bei `dhi.io`. Vor dem Hochladen startet `tools/smoke.sh` jedes Image und prüft es. Für Pull Requests aus Forks
läuft der Workflow nicht, weil sie keine Secrets bekommen.

Mit fertigen Images starten:

```bash
DOCKERHUB_USER=<benutzer> docker compose -f docker-compose.yml -f docker-compose.hub.yml up -d
```

## Kubernetes mit Helm und Argo CD

Der Chart liegt in [`charts/emunutesf14`](charts/emunutesf14), die Argo-CD-Anwendung in
[`argocd/application.yaml`](argocd/application.yaml). Vor dem ersten Sync in
[`values-prod.yaml`](charts/emunutesf14/values-prod.yaml) `whisper.*` und `llm.*` auf die eigenen Server einstellen.

Beide Dateien gehen von einem Repository `LilianDK/emunutes-F14` aus. Liegt es woanders, dort `repoURL` anpassen.

- **Datenspeicher:** ein PVC (5 Gi), deshalb genau ein Pod für die App. Es bleibt erhalten, wenn die App gelöscht wird.
- **Sicherheit:** Container laufen ohne Root-Rechte mit schreibgeschütztem Dateisystem (nur `/data` und `/tmp` beschreibbar).
- **Zugriff von außen:** über die HTTPRoute der Plattform auf den Service `emunutesf14` (Port 80). Sie muss Uploads bis
  `MAX_UPLOAD_MB` durchlassen.
- **Geheime Werte** gehören nicht ins Repository, sondern in ein Secret:

```bash
kubectl create namespace emunutesf14
kubectl -n emunutesf14 create secret generic emunutesf14-secrets \
  --from-literal=WHISPER_API_KEY=... --from-literal=LLM_API_KEY=...
```

Lokal prüfen: `helm lint charts/emunutesf14 -f charts/emunutesf14/values-prod.yaml --strict`

## Aussehen anpassen

Farben, Schriften und Abstände stehen in `app/static/css/theme.css`, die Farben der Aufnahme-Ansicht dort unter `--orb-…` und `--sky-…`.
Die drei atmenden Formen haben die Farben `--orb-1` bis `--orb-3`, jeweils mit `-light` und `-shade`. Größen, Drehung und Atem stehen am Anfang von `app/static/js/orb.js`.

## Versionsnummer, Release Notes und SBOM

Die Version steht in `app/VERSION`, die Release Notes in `app/RELEASE_NOTES.md`; beides zeigt die App über das Info-Symbol.
Nach Änderungen an den `requirements.txt` `tools/sbom.sh` ausführen und `sbom/` mit committen.

## Aufbau des Codes

```
app/                      Haupt-API und Oberfläche
  main.py                 API-Endpunkte
  pipeline.py             Ablauf: Transkription, beide Iterationen, Protokoll
  whisper.py              Aufrufe an Whisper, Filter für erfundene Sätze, Erkennungsqualität
  llm/                    Prompts, Antwortschema und Aufrufe an das LLM
  categories.py           Standardkategorien
  profiles.py             Kodierprofile und Vorlagen
  export.py               HTML und JSON
  storage.py              Ablage im Datenordner, getrennt je Browser
  tests/                  Tests (Whisper und LLM werden simuliert)
  static/js/              je Bereich ein Modul (recorder, segmenter, orb, livelog, viewer, profiles …)
audio/                    Microservice: Dateien umwandeln und in Abschnitte teilen
tools/mock_ai.py          Fake-Server für Whisper und LLM
tools/smoke.sh            prüft ein fertiges Image
charts/emunutesf14/       Helm-Chart
```

## Lizenz

MIT, siehe [LICENSE](LICENSE).
