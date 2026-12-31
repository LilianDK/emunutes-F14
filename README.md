# emunutes-F14

Transcribe conversations, code them following Mayring and summarise them, with your own Whisper and your own LLM.

The web interface records through the microphone or accepts an audio or video file. Whisper turns the sound into text,
an LLM codes the text and writes the minutes. Both models are connected through the OpenAI-compatible API
and can be exchanged. Technology and structure follow [quackflow-F14](https://github.com/LilianDK/quackflow-F14).

```
Browser ──► app (FastAPI, :8766) ──► audio (FastAPI, :8001)               file → sections (ffmpeg)
                     │
                     ├────────────► Whisper  /v1/audio/transcriptions     sound → raw transcript with time stamps
                     └────────────► LLM      /v1/chat/completions         raw transcript → coding → minutes
```

## Getting started

```bash
docker login dhi.io         # once, with a free Docker account
cp .env.example .env        # fill in WHISPER_* and LLM_*
docker compose up -d --build
```

Then open http://localhost:8766. The status line shows whether Whisper, the LLM and the audio service are reachable.

**Hardened images:** App and audio service build on [Docker Hardened Images](https://docs.docker.com/dhi/) from `dhi.io`.
They contain neither a shell nor a package manager and run as the user `nonroot` (65532). `docker compose exec app sh`
therefore does not work; use `docker debug` for troubleshooting, or `kubectl debug` in the cluster.

**Linux without Docker Desktop:** In `.env`, set `APP_USER=<uid>:<gid>` to the owner of `data/`. If an older version has
already created files there as root, run `sudo chown -R <uid>:<gid> data` once.

**Microphone only over HTTPS:** Browsers release the microphone only on `localhost` or over HTTPS. Anyone using the app from
another computer therefore needs HTTPS in front of it.

## Usage

1. **Choose a coding profile**: “Meeting”, “Audit interview” or your own.
2. **Start recording** or upload a file. During the recording several transparent shapes breathe. The live transcript scrolls above them:
   the raw transcript on the left, the coding of the first iteration in the middle, and on the right the topics the LLM forms from it, each with a
   short summary and passage. If coding stands still, the middle column names the reason. “Recognition” shows how confident Whisper was most recently.
   “Minimise” makes the rest of the app usable during the recording.
3. **End meeting** starts the second iteration and the minutes.
4. **Check**: Every statement has a time stamp. Clicking it opens the passage in the raw transcript.
5. **Export** as HTML (for reading and passing on) or JSON (for further processing). Both contain the minutes, the
   category system, both iterations and the raw transcript.

Delete with the bin icon in the list or in the view on the right, each time after a confirmation. The recording,
raw transcript, codings and minutes are then gone for good.

## Languages

The interface is available in German and English. The button in the header shows the language you can switch to (“EN” or “DE”).
The browser remembers the choice; without one, the app starts in German. Switching keeps everything that has been typed.

- The switch covers the interface, the messages of the server and the release notes.
- Coding profiles are translated in both directions, see below. Transcripts, codings, minutes, profile names and everything else that people or the models wrote stay as they are.
- The language of a recording is a separate setting in the form “New meeting”.

German is the language in the code. The English texts are in `app/static/js/lang-en.js` (German text → English text), and
`app/static/js/lang.js` applies them to the page. Elements with `translate="no"` are never translated.
`app/tests/test_lang.py` fails if a text of the page or a message of the server has no English version.

### Translation of the coding profiles

In the coding profiles, German and English have equal rank. Whoever changes a text in one language makes it the source, and the connected LLM overwrites the other version in the background. A translation never starts another one.

- **Fields:** description, definition, anchor example and coding rule. Entries of fewer than three words are the same in both languages.
- **Not translated:** names of profiles and categories, and the system prompt, because the model has to receive exactly the wording someone wrote. Transcripts, codings and minutes reproduce the conversation and stay in its language.
- **Without a model:** the text is saved, both languages show the original, and the form says “Übersetzung ausstehend” (translation pending). The app tries again after every save and every 5 minutes. Profiles from before this function count as German and are translated the same way.
- **Check:** an answer that is empty, far too long or short, or that has lost a number is rejected, and the translation stays pending until the next restart or change.
- **Lineage:** `data/translations.db` records source, translation, direction, time, model and prompt version of every translation. There is no login, so no person is recorded. The form shows the list under “Übersetzungen” (translations), the API under `GET /api/profiles/{id}/translations`. The server log contains direction, model and prompt version, but neither texts nor the ID of the browser. If a profile is deleted, its translations are deleted as well.
- **API:** the header `X-Language: de` or `en` sets the language of the profile texts in requests and answers, without it German applies. The coding itself uses the German version.

The rules and the prompt are in `app/bilingual.py`, the storage is in `app/bilingual_texts.py`, and `app/translations.py` connects both to the profiles.

## Coding following Mayring

The app combines both ways of content analysis: during the recording it forms topics inductively from the material, afterwards
it codes the whole conversation using the predefined categories of the coding profile.

| Step | When | What happens |
|---|---|---|
| First iteration | during the recording | Every statement is paraphrased and assigned to a topic. Topics emerge from the conversation, similar ones are merged, and each has a short summary |
| Second iteration | after “End meeting” | All the material is coded using the coding profile, with the first iteration as an aid |
| Per category | afterwards | Short summary of every category |
| Reduction | afterwards | Duplicate statements and statements with the same meaning are merged, which results in the minutes |

If decisions, tasks or open questions are lost during the reduction, the app adds them again. Quotes that are not in the
raw transcript are detected. The first iteration stays stored, and you can switch between the two.

This does not replace a scientific evaluation: a model does the coding, without a second human coder and without a measure of
agreement.

## Coding profiles

A profile consists of categories and a system prompt. Every category has a name, a definition, an anchor example,
a coding rule and its form in the minutes (list, tasks with responsible person and deadline, topics). The two templates can be
adjusted and reset, and you can add your own profiles.

“Analyse again” applies a profile to an existing conversation. Only the second iteration runs again, the topics stay.
Conversations from versions before 0.3.0 get topics when they are evaluated again with a different profile.

Profiles and conversations apply per browser. The app has no sign-in: the interface generates a random identifier and
sends it as the header `X-Workspace`. **It separates the data but is no access protection.** Anyone who deletes the browser
data or changes browser no longer sees their previous conversations.

## Long meetings

- The recording continuously goes to the server in pieces of 8 to 28 seconds, cut during pauses in speech.
- If the connection fails, the browser collects the pieces and sends them later. If the tab is closed during this time,
  the pieces not yet sent are lost.
- Long texts are coded in sections of `LLM_MAX_CHARS` characters and then merged; nothing is cut off.
- After a restart of the server, processing that had started continues.

## Connecting Whisper

Any server with `/v1/audio/transcriptions` works. Ideally it returns `verbose_json`; otherwise exact
time stamps and the display of recognition quality are missing.

| Server | `WHISPER_BASE_URL` | `WHISPER_MODEL` |
|---|---|---|
| vLLM | `http://<server>:8000/v1` | `openai/whisper-large-v3` |
| speaches (faster-whisper) | `http://<server>:8000/v1` | `Systran/faster-whisper-large-v3` |

Start speaches as a container alongside the app and load the model once:

```bash
docker compose --profile whisper up -d
curl -X POST http://localhost:8010/v1/models/Systran/faster-whisper-large-v3
```

Then set `WHISPER_BASE_URL=http://whisper:8000/v1` and `WHISPER_MODEL=Systran/faster-whisper-large-v3` in `.env`
and run `docker compose up -d`. Without a graphics card, large-v3 is usually too slow for a real-time transcript. The app
then shows the backlog and catches up after the end.

## Connecting the LLM

| Where does the model run? | `LLM_BASE_URL` |
|---|---|
| Ollama on the same computer | `http://host.docker.internal:11434/v1` |
| LM Studio on the same computer | `http://host.docker.internal:1234/v1` |
| Ollama as a container in this project | `http://ollama:11434/v1` |
| Server in the internal network | e.g. `https://llm.intern.example/v1` |

```bash
docker compose --profile ollama up -d
docker compose exec ollama ollama pull gemma4
```

The Ollama container also comes from `dhi.io` and stores models in the volume `ollama-home`. Anyone who used it before version 0.3.2
loads the model again once and can delete the old volume `emunutes-f14_ollama`.

**Ollama and long sections:** Ollama shortens prompts that are too long without an error message. Therefore set `OLLAMA_CONTEXT_LENGTH=16384`
(already set in the container provided) or reduce `LLM_MAX_CHARS`.

**Internal certificate:** Mount the certificate into the container and point `SSL_CERT_FILE` to it. Only if this is not
possible, set `WHISPER_VERIFY_TLS=false` or `LLM_VERIFY_TLS=false`. The app then no longer checks whether it is really your own
server that answers.

**The live coding stays empty?** The middle column names the reason. Common causes are an internal certificate (see above), a
wrong `LLM_BASE_URL` (with `/v1` at the end) or a wrong model name. The log of the app contains a line
`Live-Kodierung: …` about it.

## Settings

All values are explained in [`.env.example`](.env.example); in the cluster they are under `whisper.*`, `llm.*` and `langfuse.*` in
the Helm values.

| Variable | Default | Meaning |
|---|---|---|
| `WHISPER_BASE_URL`, `WHISPER_MODEL`, `WHISPER_API_KEY` | port 8000, `openai/whisper-large-v3` | Whisper server |
| `WHISPER_CHUNK_SECONDS` | 300 | length of the sections for uploaded files |
| `LLM_BASE_URL`, `LLM_MODEL`, `LLM_API_KEY` | port 11434, `gemma4` | LLM server |
| `LLM_MAX_CHARS` | 12000 | size of the sections for coding |
| `LLM_JSON_MODE` | true | `false` always asks without `response_format`. If the server does not know it, the app notices by itself |
| `MAX_UPLOAD_MB` | 1000 | largest file allowed |
| `LANGFUSE_LOG_CONTENT` | false | `true` sends the contents of conversations to Langfuse |

## Data protection

- **Only record with consent.** Recording words not spoken in public without consent is a criminal offence in Germany
  (section 201 of the Criminal Code). The app points this out but does not obtain the consent.
- The server deletes the sound as soon as everything has been transcribed. The interface keeps the recording only for listening in the
  open tab. Raw transcript, codings and minutes stay until someone deletes them. There is no retention period.
- Sound and text only go to the servers entered. With Langfuse keys, duration, tokens and status are transferred, contents
  only with `LANGFUSE_LOG_CONTENT=true`.
- There is no sign-in. For confidential conversations the app belongs behind an access control.

## Limits

- No speaker recognition: the raw transcript does not show who is speaking. Responsible people are only in the minutes if the name is mentioned.
- Whisper can invent sentences during silence or noise. The app filters known cases but does not recognise all of them.
- The recording uses the microphone of the device, not the sound of a video conference.

## API

| Service | Endpoint | Purpose |
|---|---|---|
| app | `GET/POST /api/meetings` | list conversations, upload a file |
| app | `GET/DELETE /api/meetings/{id}` | read or delete a conversation |
| app | `POST /api/meetings/{id}/process` | evaluate again |
| app | `GET /api/meetings/{id}/export.html` and `.json` | export |
| app | `POST /api/recordings` | start a recording |
| app | `PUT /api/recordings/{id}/parts/{n}` | piece of the recording (WAV, 16 kHz) |
| app | `GET /api/recordings/{id}/live` | live transcript and first iteration |
| app | `POST /api/recordings/{id}/finish` | end the meeting |
| app | `GET/POST /api/profiles`, `PUT/DELETE /api/profiles/{id}` | coding profiles |
| app | `GET /api/health` | reachability of Whisper, LLM and audio service |
| app | `GET /api/release-notes?lang=de` or `en` | release notes in the given language |
| audio | `POST /split` | audio or video → ZIP with WAV sections |

Swagger documentation: http://localhost:8766/docs

## Local development without Docker

Requires Python 3.12 and ffmpeg. `tools/mock_ai.py` simulates Whisper and the LLM, real models are not needed.

```bash
pip install -r audio/requirements-dev.txt -r app/requirements-dev.txt
uvicorn tools.mock_ai:app --port 11434 &
(cd audio && uvicorn main:app --port 8001) &
(cd app && DATA_DIR=../data WHISPER_BASE_URL=http://localhost:11434/v1 WHISPER_MODEL=mock-whisper \
  LLM_BASE_URL=http://localhost:11434/v1 LLM_MODEL=mock-llm uvicorn main:app --port 8766)
```

Tests: `(cd app && python -m pytest -q)` and `(cd audio && python -m pytest -q)`.

## Docker Hub

On every push to `main`, `.github/workflows/docker-hub.yml` builds the images `<user>/emunutes-f14-app` and
`<user>/emunutes-f14-audio`, uploads them and writes the new tag into the Helm values. For this, create `DOCKERHUB_USERNAME` and
`DOCKERHUB_TOKEN` in the GitHub repository under *Settings > Secrets and variables > Actions*. The token also serves as the
sign-in for `dhi.io`. Before the upload, `tools/smoke.sh` starts every image and checks it. The workflow does not run for pull requests
from forks because they do not get any secrets.

Start with the finished images:

```bash
DOCKERHUB_USER=<user> docker compose -f docker-compose.yml -f docker-compose.hub.yml up -d
```

## Kubernetes with Helm and Argo CD

The chart is in [`charts/emunutesf14`](charts/emunutesf14), the Argo CD application in
[`argocd/application.yaml`](argocd/application.yaml). Before the first sync, set `whisper.*` and `llm.*` in
[`values-prod.yaml`](charts/emunutesf14/values-prod.yaml) to your own servers.

Both files assume a repository `LilianDK/emunutes-F14`. If it is located elsewhere, adjust `repoURL` there.

- **Data storage:** one PVC (5 Gi), therefore exactly one pod for the app. It is kept when the app is deleted.
- **Security:** containers run without root rights and with a read-only file system (only `/data` and `/tmp` are writable).
- **Access from outside:** through the HTTPRoute of the platform to the service `emunutesf14` (port 80). It must allow uploads up to
  `MAX_UPLOAD_MB`.
- **Secret values** do not belong in the repository but in a secret:

```bash
kubectl create namespace emunutesf14
kubectl -n emunutesf14 create secret generic emunutesf14-secrets \
  --from-literal=WHISPER_API_KEY=... --from-literal=LLM_API_KEY=...
```

Check locally: `helm lint charts/emunutesf14 -f charts/emunutesf14/values-prod.yaml --strict`

## Adjusting the look

Colours, fonts and spacing are in `app/static/css/theme.css`, the colours of the recording view under `--orb-…` and `--sky-…` there.
The three breathing shapes have the colours `--orb-1` to `--orb-3`, each with `-light` and `-shade`. Sizes, rotation and breathing are at the beginning of `app/static/js/orb.js`.

## Version number, release notes and SBOM

The version is in `app/VERSION`, the release notes in `app/RELEASE_NOTES.md` (German) and `app/RELEASE_NOTES.en.md` (English); the app shows
them behind the info icon. Both files get an entry for every version.
After changes to a `requirements.txt`, run `tools/sbom.sh` and commit `sbom/` as well.

## Structure of the code

```
app/                      main API and interface
  main.py                 API endpoints
  pipeline.py             sequence: transcription, both iterations, minutes
  whisper.py              calls to Whisper, filter for invented sentences, recognition quality
  llm/                    prompts, answer schema and calls to the LLM
  categories.py           default categories
  profiles.py             coding profiles and templates
  export.py               HTML and JSON
  storage.py              storage in the data folder, separate per browser
  tests/                  tests (Whisper and the LLM are simulated)
  static/js/              one module per area (recorder, segmenter, orb, livelog, viewer, profiles …)
  static/js/lang.js       language button; lang-en.js holds the English texts
audio/                    microservice: convert files and split them into sections
tools/mock_ai.py          fake server for Whisper and the LLM
tools/smoke.sh            checks a finished image
charts/emunutesf14/       Helm chart
```

## Licence

MIT, see [LICENSE](LICENSE).
