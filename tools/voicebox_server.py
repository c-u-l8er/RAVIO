#!/usr/bin/env python3
"""A local voice server speaking the Voicebox HTTP contract.

WHY THIS EXISTS. `narrator.py` was written against jamiepine/voicebox's HTTP
surface -- `GET /profiles`, `POST /speak` -> audio -- and that client has been
in the tree since 2026-08-04. The server was never installed. Nothing has ever
listened on 17493, and `/voice.json` has reported `available: false` since the
route was added.

So this is the missing half, and it is deliberately the SAME contract rather
than a new one: a real Voicebox install can replace it later by listening on
the same port, and nothing in RAVIO changes. It adds one route Voicebox does
not have -- `POST /listen` -- because the cockpit needs an ear as well as a
mouth, and putting both behind one process keeps the voice in one place.

ENGINES, and why these. No sudo was available, so espeak-ng could not be
installed and every phonemiser-based engine (Kokoro included, which is what
§11 actually wants) was off the table. What IS installed on this box is torch
+ transformers under /usr/bin/python:

  speak   facebook/mms-tts-eng -- VITS, transformers-native, no phonemiser,
          ~145 MB, real-time on CPU. Not as good as Kokoro. It is what runs
          today without a package manager.
  listen  openai/whisper-base.en -- ~145 MB, English only, and the smallest
          model that reliably transcribes a spoken sentence.

Both load lazily on first use, so the server starts instantly and the first
request pays for the download.

    tools/voicebox.sh                 # or: /usr/bin/python tools/voicebox_server.py
"""

import io
import json
import subprocess
import sys
import threading
import wave
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

PORT = 17493
TTS_MODEL = "facebook/mms-tts-eng"
STT_MODEL = "openai/whisper-base.en"
MAX_BODY = 32 * 1024 * 1024        # a minute of webm is ~1 MB; this is generous
MAX_TEXT = 1200

_lock = threading.Lock()
_tts = {}
_stt = {}


def log(*a):
    print("[voicebox]", *a, file=sys.stderr, flush=True)


# --- text to speech ---------------------------------------------------------

def tts():
    """Load VITS once. Held under a lock: two first-requests at the same
    instant would otherwise both pay the download and both hold a copy."""
    with _lock:
        if not _tts:
            log("loading", TTS_MODEL, "(first run downloads ~145 MB)")
            from transformers import AutoTokenizer, VitsModel
            _tts["tok"] = AutoTokenizer.from_pretrained(TTS_MODEL)
            _tts["model"] = VitsModel.from_pretrained(TTS_MODEL)
            _tts["model"].eval()
            log("tts ready, sample rate", _tts["model"].config.sampling_rate)
    return _tts


def synth(text):
    """Return WAV bytes. 16-bit PCM, written with the stdlib -- soundfile is
    not installed and a WAV header is 44 bytes of well-documented struct."""
    import torch
    t = tts()
    inputs = t["tok"](text, return_tensors="pt")
    with torch.no_grad():
        wave_f = t["model"](**inputs).waveform[0].cpu().numpy()
    # VITS occasionally clips slightly; scale down rather than wrap around,
    # because a wrapped sample is a click and a click is what people hear.
    peak = float(abs(wave_f).max() or 1.0)
    if peak > 1.0:
        wave_f = wave_f / peak
    pcm = (wave_f * 32767.0).astype("<i2").tobytes()
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(int(t["model"].config.sampling_rate))
        w.writeframes(pcm)
    return buf.getvalue()


# --- speech to text ---------------------------------------------------------

def stt():
    with _lock:
        if not _stt:
            log("loading", STT_MODEL, "(first run downloads ~145 MB)")
            from transformers import pipeline
            _stt["pipe"] = pipeline("automatic-speech-recognition", model=STT_MODEL)
            log("stt ready")
    return _stt


def decode_audio(raw):
    """Anything the browser recorded -> 16 kHz mono float32.

    MediaRecorder emits webm/opus, which no Python audio library here can read.
    ffmpeg can read all of it, and is already a dependency of the §6.3
    legibility tests, so there is nothing new to install.
    """
    p = subprocess.run(
        ["ffmpeg", "-hide_banner", "-loglevel", "error", "-i", "pipe:0",
         "-f", "f32le", "-ac", "1", "-ar", "16000", "pipe:1"],
        input=raw, capture_output=True)
    if p.returncode != 0 or not p.stdout:
        raise ValueError((p.stderr or b"ffmpeg produced nothing").decode()[:300])
    import numpy as np
    return np.frombuffer(p.stdout, dtype="<f4")


def transcribe(raw):
    audio = decode_audio(raw)
    if audio.size < 16000 * 0.25:
        # A quarter second is a click on the button, not a sentence. Saying so
        # is better than handing back whatever whisper hallucinates from noise.
        return {"text": "", "why": "too short to transcribe"}
    out = stt()["pipe"]({"raw": audio, "sampling_rate": 16000})
    return {"text": (out.get("text") or "").strip(),
            "seconds": round(audio.size / 16000.0, 2)}


# --- http -------------------------------------------------------------------

PROFILES = [{"id": "default", "label": "mms-tts-eng",
             "why": "VITS, no phonemiser, runs on CPU without a package manager"}]


class Handler(BaseHTTPRequestHandler):
    server_version = "voicebox-compat/0.1"

    def log_message(self, fmt, *args):
        pass

    def _send(self, code, body, ctype="application/json"):
        if isinstance(body, (dict, list)):
            body = json.dumps(body)
        if isinstance(body, str):
            body = body.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        try:
            self.wfile.write(body)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def _body(self):
        n = int(self.headers.get("Content-Length") or 0)
        if n > MAX_BODY:
            raise ValueError("body too large")
        return self.rfile.read(n) if n else b""

    def do_GET(self):
        path = self.path.split("?")[0]
        if path == "/profiles":
            return self._send(200, PROFILES)
        if path == "/healthz":
            return self._send(200, {"ok": True, "tts_loaded": bool(_tts),
                                    "stt_loaded": bool(_stt),
                                    "tts_model": TTS_MODEL, "stt_model": STT_MODEL})
        return self._send(404, {"error": "no such route"})

    def do_POST(self):
        path = self.path.split("?")[0]
        try:
            raw = self._body()
        except ValueError as exc:
            return self._send(413, {"error": str(exc)})

        if path == "/speak":
            try:
                text = (json.loads(raw or b"{}").get("text") or "").strip()
            except ValueError:
                return self._send(400, {"error": "bad json"})
            if not text:
                return self._send(400, {"error": "nothing to say"})
            if len(text) > MAX_TEXT:
                # Refuse rather than truncate. Half a sentence spoken with
                # confidence is worse than a visible refusal.
                return self._send(413, {"error": "text over %d chars" % MAX_TEXT})
            try:
                return self._send(200, synth(text), "audio/wav")
            except Exception as exc:
                log("speak failed:", repr(exc))
                return self._send(500, {"error": repr(exc)[:300]})

        if path == "/listen":
            if not raw:
                return self._send(400, {"error": "no audio"})
            try:
                return self._send(200, transcribe(raw))
            except Exception as exc:
                log("listen failed:", repr(exc))
                return self._send(500, {"error": repr(exc)[:300]})

        return self._send(404, {"error": "no such route"})


def main():
    srv = ThreadingHTTPServer(("127.0.0.1", PORT), Handler)
    log("listening on http://127.0.0.1:%d — /profiles /speak /listen /healthz" % PORT)
    log("models load on first use, not now")
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        log("stopped")
    return 0


if __name__ == "__main__":
    sys.exit(main())
