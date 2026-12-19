# Phase 6 (Android) — Telugu voice agent report

**Android status: NOT TESTED on a real phone.** Everything below marked "verified" was done on the Mac in desktop Chrome or by automated tests.

## 1. Root cause (what the code and checks show)
No Android device was available, so the Android failure itself was not observed. The causes found by inspection of code/config:
1. **API URL pointed at the phone itself.** `frontend/.env.local` had `VITE_API_BASE=http://127.0.0.1:8000`; on a phone `127.0.0.1` is the phone, so `/api/tts` (and every API call) could never reach the backend → no audio.
2. **Servers bound to localhost only** (Vite `localhost`, backend `127.0.0.1`) and CORS allowed only localhost origins — the phone could not reach them anyway.
3. **Insecure context.** `http://<LAN-IP>` is not secure, so Chrome blocks the microphone / speech recognition there.
4. Earlier (Phase 6 desktop) root cause, already fixed: no Sarvam key + wrong request field (`target_language_code` → `language_code`).
5. Codec: WAV was returned. Android Chrome plays WAV, but MP3 was requested as the safer target.

## 2. Files changed (this task)
Backend: `app/config.py` (`SARVAM_TTS_CODEC`, default mp3), `app/services/speech/tts.py` (codec param, MP3/WAV validation, MIME by codec), `app/tools/tts_check.py`, `tests/test_phase6_tts.py`, `tests/test_safety.py` (two tests pin codec to wav), `.env.example`.
Frontend: `vite.config.js` (host 0.0.0.0, API proxy), `package.json` (`dev:android`), `.env.android` (git-ignored), `src/lib/api.js` & `voice.js` (empty `VITE_API_BASE` = same origin), `src/lib/conversation.js` + `parse.js` (variety and transport-cost questions, "don't know"), `src/lib/speechErrors.js` (new), `src/hooks/useSpeech.js` (insecure-context message), `src/App.jsx` (transport rate carried into the calculation), `src/components/{Chat,Home}.jsx`, tests `conversation.test.js` (new) and `parse.test.js` (flow updated for the two new steps).
Docs: `docs/ANDROID_VOICE_TEST.md`, this report. No change to market calculation or safety logic.

## 3. Sarvam request (checked against https://docs.sarvam.ai/api-reference-docs/text-to-speech/convert.md)
`POST https://api.sarvam.ai/text-to-speech`, header `api-subscription-key` (key from `backend/.env` only), JSON:
`{"text": "<≤2500 chars>", "language_code": "te-IN", "model": "bulbul:v4-flash", "speaker": "kavitha_te_conversation", "pace": 0.95, "output_audio_codec": "mp3"}`.
`kavitha_te_conversation` is listed in the docs as a Telugu persona for `bulbul:v4-flash`. Response `{request_id, audios:[base64]}`.

## 4. Backend audio generation — verified with the real API
Real call: HTTP 200, 96,548 bytes, recognised by macOS as MPEG layer III, 22.05 kHz mono, ~6 s. Through the app endpoint (and through the Vite proxy on the LAN address): `Content-Type: audio/mpeg`, valid MP3. Empty, non-audio, WAV-when-MP3-expected, missing/empty `audios` and bad JSON are rejected with 502 (tests). Provider errors are classified (`key_rejected_or_no_tts_access`, `no_credits`, …) without secrets.
*Not verified:* that the speech is correct Telugu and pleasant — only a human listening can confirm.

## 5. Frontend playback — verified on the Mac only
Desktop Chrome via the proxy with the real backend: 6 real Sarvam responses (`audio/mpeg`, 38–170 KB) were fetched as Blobs and played; the greeting `playing → ended` (5.77 s); the new variety question was spoken; the mic reopened automatically. Earlier tests: Replay, Stop, consecutive replies, failure fallback. **Not tested on Android.**

## 6. Automated tests
Backend **138 passed**; frontend **30 passed**; production build OK; `npm audit` 0 vulnerabilities (final counts in the chat message). Added: Telugu TTS request/codec, invalid provider responses, MP3/WAV decoding checks and MIME, playback failure, replay/stop/consecutive audio, mic-permission/insecure-context messages, new conversation questions, text fallback (provider fallback tests). Existing tests were kept; three tests encoding the old question order in `parse.test.js` were extended with the two new steps.

## 7. Open the app on Android
See `docs/ANDROID_VOICE_TEST.md` — recommended: `adb reverse` + `npm run dev:android`, then open `http://localhost:5174` in phone Chrome. Alternative: `cloudflared tunnel --url http://localhost:5174` (public while running).

## 8. Needs your physical phone
Checklist items A–N in `ANDROID_VOICE_TEST.md` (all NOT TESTED), plus voice quality and speaker-echo behaviour.

## 9. Remaining issues
- Variety is collected and shown in the review but **not sent to the backend or used in market matching** (that would need a DB/schema change and live-feed variety labels differ); transport cost per km **is** used in the calculation.
- Quantity prompt still asks "kg or quintals" (needed to avoid wrong units), not quintals only.
- Auto-listening after speech can pick up the phone speaker; earphones recommended.
- `adb` is not installed on this Mac; the tunnel option needs the dev server to stay running and exposes the app publicly while up.
- Market data/verification blockers from earlier phases are unchanged.
- The Sarvam key is in the chat transcript — rotate before any public use.
