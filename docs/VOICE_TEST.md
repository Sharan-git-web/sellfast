# Voice test checklist (manual, needs a human speaking Telugu)

Status as of Phase 2: **NOT VERIFIED.** Code paths exist and the browser reports microphone permission granted and
`SpeechRecognition` present, but no real Telugu utterance has been recognised in testing yet. Do not call speech input
"tested" until the steps below pass.

## Speech input (te-IN)
Chrome (desktop or Android), internet on, mic allowed. Open the app, press 🎤 and say each phrase; the farmer bubble must show the correct Telugu text.
- [ ] "టమాటా"  - [ ] "అవును"  - [ ] "వెయ్యి కిలోలు" / "1000 కిలోలు"  - [ ] "మంచి"  - [ ] a village name  - [ ] "రెండు"
- [ ] Block the mic in site settings → a clear message + 🔄 Try again + typing still works.
- [ ] Stay silent ~12 s → listening stops with "I did not hear anything".
- [ ] Unplug/disable mic → "No microphone found".
Record: browser + version, device, result, mis-recognised words.

## Speech output
Browser voice: Chrome lists voices via `speechSynthesis.getVoices()`. This Mac (checked 2026-12-19): 210 voices, **none Telugu**
(`say -v '?'` also has none). Fix for a demo: macOS System Settings → Accessibility → Spoken Content → System Voice → Manage Voices → Telugu, then restart Chrome.
Server voice: set `SARVAM_API_KEY` (see `.env.example`); `GET /api/tts/status` must say `available: true`. The Sarvam request shape follows public docs but is unverified live (the language-field name differs between doc pages, and Telugu support must be confirmed for your model/speaker).
- [ ] Telugu reply is audibly spoken  - [ ] 🔊 replays  - [ ] with no voice, banner says text-only (never a wrong-language voice)
