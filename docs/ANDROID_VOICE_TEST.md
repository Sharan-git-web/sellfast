# Android Chrome voice test (real phone)

Status of every line below is **NOT TESTED** until a human runs it. Claude has no Android device and did not run any of these on a phone. Write PASS / FAIL / NOT TESTED in the last column.

## Why Android needs special setup
Chrome only allows the microphone / speech recognition on a **secure context**: HTTPS, or `localhost`. A phone opening `http://192.168.x.x:5174` is *not* secure, so the mic is blocked (the app then says so and you can still type). Two ways to get a secure context:

### Option 1 (recommended): USB + `adb reverse` → phone sees `localhost`
1. Install Android platform-tools on the Mac (`brew install --cask android-platform-tools`) — `adb` was not installed when this was written.
2. On the phone: Settings → About → tap *Build number* 7 times → Developer options → enable **USB debugging**. Connect by USB, accept the prompt.
3. On the Mac:
   ```bash
   adb devices                      # phone must show as "device"
   adb reverse tcp:5174 tcp:5174    # phone's localhost:5174 -> Mac's frontend
   ```
4. Start the servers (two terminals):
   ```bash
   cd backend  && .venv/bin/python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
   cd frontend && npm run dev:android -- --port 5174 --strictPort
   ```
   `dev:android` uses `frontend/.env.android` (`VITE_API_BASE=` empty) so the phone calls the API **on the same origin**; Vite proxies `/api` and `/health` to the backend. Only the frontend port is tunnelled; the backend is never exposed to the network. (If `frontend/.env.android` is missing: `printf 'VITE_API_BASE=\n' > frontend/.env.android`.)
5. On the phone open **Chrome → `http://localhost:5174`**.

### Option 2: HTTPS tunnel (no cable)
`cloudflared` is installed on this Mac. Only tunnel the **frontend** port:
```bash
cd frontend && npm run dev:android -- --port 5174 --strictPort     # terminal 1 (+ backend as above)
cloudflared tunnel --url http://localhost:5174                      # terminal 2, prints https://<random>.trycloudflare.com
```
Open that `https://…trycloudflare.com` URL on the phone. Notes: the URL is public while it runs — anyone with it can use your Sarvam credits, so stop it (Ctrl+C) when done. Only `/api` and `/health` reach the backend; API docs and debug endpoints are not exposed. Do not tunnel port 8000.

### Option 3 (same Wi-Fi, no mic): LAN IP
`http://<Mac LAN IP>:5174` (this Mac was `192.168.10.191` on en0 when tested; check with `ipconfig getifaddr en0`). The page and **spoken replies** work; the **microphone will be blocked** (insecure context) and you must type. Useful only to test audio playback. (Chrome flag `chrome://flags/#unsafely-treat-insecure-origin-as-secure` can override this for testing; it is a security downgrade, remove it afterwards.)

Direct LAN access to the backend (`--host 0.0.0.0`, `VITE_API_BASE=http://<ip>:8000`, plus the origin in `CORS_ORIGINS`) also works for playback but exposes the API (and `/docs` in dev) to your whole network — the proxy approach above avoids that.

## Pre-flight (on the Mac)
- `GET http://localhost:5174/api/tts/status` → `"available": true`.
- `cd backend && .venv/bin/python -m app.tools.tts_check out.mp3` → `OK mime=audio/mpeg`; play `out.mp3` and hear Telugu.
- Phone media volume up, silent mode off.

## Checklist
| # | Step | Expected | Result |
|---|---|---|---|
| A | Open the app in Android Chrome | Telugu home screen with **Start Voice** | NOT TESTED |
| B | Tap **Start Voice / వాయిస్ ప్రారంభించండి** | Chrome asks for microphone permission | NOT TESTED |
| C | Tap **Allow** | No error; status shows "Preparing voice…" | NOT TESTED |
| D | Listen | You **hear** the Telugu greeting; status "Speaking…" then "Completed" | NOT TESTED |
| E | Say: "నాకు టమాటాలు అమ్మాలి." | Mic opens after the greeting ("Listening…") | NOT TESTED |
| F | Look at the screen | Your Telugu transcript appears as a chat bubble | NOT TESTED |
| G | Listen | The next question is spoken in Telugu | NOT TESTED |
| H | Answer with quantity ("ఇరవై క్వింటాళ్లు"), then variety, quality, village | Each answer is recognised and each next question is spoken | NOT TESTED |
| I | Continue to the review | Conversation continues without typing; review message lists all details | NOT TESTED |
| J | Tap **Replay Audio** | The last response plays again | NOT TESTED |
| K | While speaking tap **Stop Speaking** | Audio stops immediately | NOT TESTED |
| L | Answer again right after a reply finishes | A second spoken reply plays; no overlap of two voices | NOT TESTED |
| M | Chrome menu → Site settings → Microphone → Block, reload, tap Start Voice | Clear Telugu/English message about the blocked microphone; typing still works | NOT TESTED |
| N | Turn on airplane mode, press Replay | "Audio failed — read the text above"; Telugu text stays visible; typing works | NOT TESTED |

Also note (optional): is the voice clear and natural? Does the mic pick up the phone's own speaker (echo)? If yes, try earphones. Does the greeting start without a second tap?

## If something fails
- No sound but status says Completed → check phone media volume / Bluetooth routing; tell Claude the Chrome version.
- "browser blocked audio until you tap" → tap Start Voice or 🔊 again (autoplay policy).
- Mic message about HTTPS → you are on option 3; use option 1 or 2.
- Open `chrome://inspect` on the Mac (USB) to read the phone page's console and send the red errors.
