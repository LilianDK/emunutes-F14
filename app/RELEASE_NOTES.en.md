# Release Notes

<!-- English version of RELEASE_NOTES.md, shown when the app is switched to English. Keep the versions of both files the same. -->

## Summary

emunutes-F14 transcribes conversations, codes them using Mayring's qualitative content analysis and creates minutes from them. Whisper turns the recording into text, a language model takes care of coding and minutes. Both models run on your own servers and can be exchanged.

## Versions

### 0.5.0
- Coding profiles are now available in German and English: whoever changes a description, definition, anchor example or coding rule in one language overwrites the other version. Your own LLM translates in the background and catches up on what is left over without a connection
- Under “Translations”, every translation is listed with source, direction, time, model and prompt version

### 0.4.0
- The whole app is now available in English as well: the button “EN” or “DE” at the top right switches the language, and the browser remembers the choice

### 0.3.4
- A notice at the top of every page now says that emunutes-F14 is a prototype and that user-centred tests are under way

### 0.3.3
- Security: packages for the web server and file uploads in the app and the audio service updated (FastAPI, Starlette, uvicorn, python-multipart). This fixes 14 known vulnerabilities, nothing changes in how the app is used

### 0.3.2
- App and audio service run on hardened Docker images without a shell or package manager, and always without root rights

### 0.3.1
- New colours for the orbit: ultramarine at the back, pink in the middle, lilac with peach and blue at the front. It now looks painted in gouache, with visible brush strokes and translucent layers
- A subtle painted world of clouds with small stars lies behind the recording. The icon in the browser tab matches it

### 0.3.0
- Live coding now works inductively: during the recording the language model forms topics from what is said, assigns new statements, merges similar topics and briefly summarises each one. Every topic shows the number of passages and the latest quote
- The coding profile (e.g. decision, task, open question) applies to the second iteration after “End meeting”
- If coding stands still, the transcript now permanently states the reason, for example a certificate that is not trusted. Previously the message disappeared after every new section
- Fixed: if the LLM server does not know the JSON mode, the app asks again without it. Endless or unusable answers no longer stop the coding, and an unreachable server is reported after 10 seconds instead of 10 minutes
- HTML and JSON export contain the topics with their summary and all passages

### 0.2.2
- The info icon next to the version number is now as tall as the number and sits on the same line. It is easier to click than before

### 0.2.1
- The orbit now consists of three transparent layers in purple, blue-violet and blue. They sway, turn slowly and breathe calmly. When someone speaks, they pulse directly with the voice
- A subtle outer space with delicate nebulae and small stars lies behind the recording
- The icon in the browser tab shows the same shapes. They breathe while recording is in progress
- Meetings can now be deleted directly in the list, including failed ones. The app asks for confirmation first
- Fixed: after “Analyse again” the view on the right closed

### 0.2.0
- Third column: next to the raw version and the coding there is now a short summary for each category. It updates during the recording
- “End meeting” recreates the summaries for each category from the second iteration. They are also part of the HTML and JSON export
- Friendlier orbit: round, soft paths and floating points of light in purple and light blue instead of flashes, plus a calm breathing

### 0.1.0
- Recording directly in the browser, with a pause function. While it runs, an orbit pulses and reacts to the voice
- The transcript runs along above the orbit: the raw version on the left, the first coding on the right, plus an indicator of how good the recognition is
- Long meetings: the recording is continuously saved in small pieces and cut during pauses in speech
- “End meeting” starts the second iteration of coding across all the material and then the minutes
- Coding profiles with adjustable categories, templates for meetings and audit interviews
- Upload of audio and video files
- Time stamps lead from the minutes to the passage in the raw version
- Export as HTML and JSON
