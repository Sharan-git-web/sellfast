# Telugu voice test guide (Phase 6)

## One-time setup (backend only — the key never goes in the frontend)
1. Get a Sarvam API key that includes **Text-to-Speech** (a key does not automatically include it).
2. Put it in `backend/.env` (git-ignored): `SARVAM_API_KEY=...`
   Optional: `SARVAM_TTS_MODEL=bulbul:v4-flash`, `SARVAM_TTS_SPEAKER=kavitha_te_conversation` (Telugu voice named in Sarvam's docs; names are model-specific — for `bulbul:v3` use e.g. `kavitha`).
3. Check the provider for real (prints no secret):
   `cd backend && .venv/bin/python -m app.tools.tts_check out.wav`
   Expect `OK mime=audio/wav bytes=… duration=…s`. **Open `out.wav` and listen — you must hear Telugu.** Failures print a reason: `key_rejected_or_no_tts_access` (403), `no_credits` (402), `bad_request` (400, often speaker/model mismatch), `rate_limited` (429).
4. Restart the backend; `GET /api/tts/status` should say `"available": true`.

## Desktop Chrome test
1. Start backend (`uvicorn app.main:app --host 127.0.0.1 --port 8000`) and frontend (`npm run dev`).
2. Open the app, tap **Start Voice / వాయిస్ ప్రారంభించండి**. Allow the microphone.
3. You should **hear** the Telugu greeting; the bar shows *Preparing voice → Speaking → Completed*.
4. After the greeting the mic opens (*Listening*). Say "టమాటా" in Telugu. The text appears; you hear the next question.
5. Press **Replay Audio** (hear it again), **Stop Speaking** (stops at once), and answer by typing (text fallback works throughout).
6. Failure check: stop the backend and press Replay. Expect "Audio failed — read the text above" and the reason; text stays visible.

## Android phone test (Chrome)
1. Phone and computer on the same Wi-Fi. Run the frontend with `npm run dev -- --host` and the backend with `--host 0.0.0.0`; set `VITE_API_BASE=http://<computer-ip>:8000` and add the page origin to `CORS_ORIGINS`. (Microphone needs HTTPS or localhost: use an `adb reverse tcp:5174 tcp:5174` + `tcp:8000 tcp:8000` USB tunnel and open `http://localhost:5174` on the phone.)
2. Raise media volume. Tap **Start Voice**, allow the mic, and repeat the steps above.
3. Note whether the greeting is audible, understandable Telugu, and whether the mic hears you after it ends (speaker echo can disturb recognition — try earphones).

## What cannot be tested by Claude
Hearing sound, voice quality/pronunciation, and Android behaviour need a human. See `PHASE6_VOICE_REPORT.md`.
