"""One-shot REAL check of the configured Telugu TTS provider. Run:  python -m app.tools.tts_check [out.mp3]
Prints only non-secret facts (status, bytes, duration). Never prints the key. Saves the audio you can play to hear it."""
import sys
from .. import config
from ..services.speech.tts import get_provider, TTSError

SAMPLE = "నమస్కారం! నేను మీ సెల్ స్మార్ట్ సహాయకుడిని. మీ టమాటా పంట ఎన్ని కిలోలు?"


def main() -> int:
    out = sys.argv[1] if len(sys.argv) > 1 else "tts_check.mp3"
    p = get_provider()
    print(f"provider={p.name} configured={p.available()} model={config.SARVAM_TTS_MODEL} speaker={config.SARVAM_TTS_SPEAKER or '(default)'}")
    if not p.available():
        print("FAIL not_configured: set SARVAM_API_KEY in backend/.env (git-ignored)")
        return 2
    try:
        audio, mime = p.synthesize(SAMPLE, "te-IN")
    except TTSError as e:
        print(f"FAIL {e}")
        return 1
    ext = "mp3" if mime == "audio/mpeg" else "wav"
    if not out.endswith("." + ext):
        out = out.rsplit(".", 1)[0] + "." + ext
    open(out, "wb").write(audio)
    print(f"OK mime={mime} bytes={len(audio)} codec={config.SARVAM_TTS_CODEC} -> {out}")
    print("NOW PLAY THE FILE and confirm you hear Telugu (this script cannot hear it).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
