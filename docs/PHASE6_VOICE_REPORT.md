# Phase 6 — Telugu voice output report

## Root cause (from code + live checks, not guesses)
| # | Question | Finding |
|---|---|---|
| 1 | Telugu TTS provider configured? | **No.** `backend/.env` has no `SARVAM_API_KEY` → `GET /api/tts/status` = `available:false`, `POST /api/tts` = 501. |
| 2 | Browser fallback? | No Telugu voice on this Mac/Chrome (210 voices, none `te`), and the code correctly refuses English voices for Telugu. |
| 3 | So why silence? | Both providers were unavailable → app fell back to text. This is the primary cause. |
| 4 | Latent bug | The Sarvam request used `target_language_code`; the official docs say **`language_code`**. Even with a key, TTS would have failed (400/422). Fixed. Other facts verified from docs: endpoint `POST /text-to-speech`, header `api-subscription-key`, models `bulbul:v4-flash` / `bulbul:v3`, response `{audios:[base64]}`, errors 400/402/403/422/429/5xx. |
| 5 | Other checks | Frontend called the right port/endpoint; errors were surfaced (not swallowed); no autoplay problem was observed; JSON+data-URI audio had no content-type/empty-audio validation (added). |

## Changes
- Backend: corrected request; `bulbul:v4-flash` + documented Telugu speaker `kavitha_te_conversation` (env-overridable); WAV validation (non-empty, RIFF/WAVE); error classification without leaking secrets; `/api/tts` now returns **raw `audio/wav`** bytes; `/api/tts/status` adds language/model; `app/tools/tts_check.py` real-key check.
- Frontend: provider order **server (Sarvam) → browser only if genuine Telugu voice → text**; Blob + single `<audio>` element; validates status, content-type and size; autoplay unlock on Start Voice tap; object URLs revoked; new utterance/Stop cancels the previous one; honest states Preparing/Speaking/Completed/Failed; Replay Audio; Stop Speaking; voice mode that speaks then listens automatically; text input always available; Telugu/English labels.
- Recommendation engine and safety gates untouched.

## Results — kept strictly separate
| Item | Status |
|---|---|
| 1. Speech recognition working | **Yes** (reported by you; also observed in Chrome: mic opened automatically after the greeting) |
| 2. Real Telugu audio generation by Sarvam | **NOT VERIFIED.** No Sarvam key is available to me. Request shape matches the official docs; the live call, account TTS access and Telugu quality need your key (`tts_check`). |
| 3. Actual browser audio playback | **Verified in real Chrome with a stand-in provider.** A local fake upstream returned a 2 s tone; the real backend served `audio/wav`; Chrome's `<audio>` fired `playing` → `ended` (currentTime 0→2). Sound itself cannot be heard by Claude. |
| 4. Full voice conversation | **Partially verified**: greet → audio ended → mic opened → typed reply → next audio played; Replay played; Stop paused; consecutive replies played; failure (provider down) showed "Audio failed" with the reason and kept text. Spoken Telugu in/out end to end needs a human with a Sarvam key. |
| 5. Tests | Backend **132 passed**; frontend **21 passed**; production build OK (see below for final counts). |
| 6. Needs a real phone/human | Hearing Telugu, voice quality, Android Chrome autoplay and mic echo, real Sarvam key/credits. See `VOICE_TEST.md`. |

## Next step for you
Add `SARVAM_API_KEY` to `backend/.env` yourself (do not paste it into chat), run `python -m app.tools.tts_check out.wav`, play the file, then follow `docs/VOICE_TEST.md`.
