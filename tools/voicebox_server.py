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

ENGINES. §11 settled on Kokoro-82M and for one day this server could not run
it: Kokoro needs a phonemiser, the phonemiser is espeak-ng, and installing
espeak-ng needs a package manager. That was fixed by installing it, so Kokoro
is now the voice and the stand-in stays behind it as a fallback.

  speak   hexgrad Kokoro-82M via kokoro-onnx -- 54 voices, 24 kHz, Apache-2.0,
          ~3 s of audio in well under a second of CPU once loaded. THE voice.
  speak   facebook/mms-tts-eng -- the fallback, and only that. Kept because a
          missing 325 MB model file or a broken espeak-ng install must degrade
          to a worse voice rather than to no voice: §11 puts the caption first
          precisely so nothing in this file can stop the world.
  listen  openai/whisper-base.en -- ~145 MB, English only, and the smallest
          model that reliably transcribes a spoken sentence.

The Kokoro path needs `kokoro-onnx` importable and both model files present;
it is checked at import rather than assumed, and what actually got chosen is
reported on `/healthz` so a silent downgrade is impossible to miss.

Everything loads lazily on first use, so the server starts instantly.

    tools/voicebox.sh
"""

import io
import json
import os
import subprocess
import sys
import threading
import wave
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

PORT = 17493
TTS_MODEL = "facebook/mms-tts-eng"          # the fallback, not the voice
STT_MODEL = "openai/whisper-base.en"
MAX_BODY = 32 * 1024 * 1024        # a minute of webm is ~1 MB; this is generous
MAX_TEXT = 1200

KOKORO_DIR = Path(os.environ.get(
    "KOKORO_DIR", str(Path.home() / ".cache" / "ravio-voice")))
KOKORO_ONNX = KOKORO_DIR / "kokoro-v1.0.onnx"
KOKORO_VOICES = KOKORO_DIR / "voices-v1.0.bin"
KOKORO_DEFAULT = "af_heart"
ESPEAK_DATA = "/usr/share/espeak-ng-data"

_lock = threading.Lock()
_kok = {}
_tts = {}
_stt = {}


def log(*a):
    print("[voicebox]", *a, file=sys.stderr, flush=True)


def kokoro_possible():
    """Checked, never assumed. A downgrade has to be a fact, not a surprise."""
    if not (KOKORO_ONNX.is_file() and KOKORO_VOICES.is_file()):
        return False
    import importlib.util
    return importlib.util.find_spec("kokoro_onnx") is not None


# --- text to speech ---------------------------------------------------------

def kokoro():
    with _lock:
        if not _kok:
            log("loading Kokoro-82M from", KOKORO_DIR)
            os.environ.setdefault("ESPEAKNG_DATA_PATH", ESPEAK_DATA)
            from kokoro_onnx import Kokoro
            k = Kokoro(str(KOKORO_ONNX), str(KOKORO_VOICES))
            _kok["k"] = k
            _kok["voices"] = sorted(k.get_voices())
            log("kokoro ready,", len(_kok["voices"]), "voices")
    return _kok


def tts():
    """Load the fallback VITS once. Held under a lock: two first-requests at
    the same instant would otherwise both pay the download and both hold a
    copy."""
    with _lock:
        if not _tts:
            log("loading fallback", TTS_MODEL, "(first run downloads ~145 MB)")
            from transformers import AutoTokenizer, VitsModel
            _tts["tok"] = AutoTokenizer.from_pretrained(TTS_MODEL)
            _tts["model"] = VitsModel.from_pretrained(TTS_MODEL)
            _tts["model"].eval()
            log("fallback ready, sample rate", _tts["model"].config.sampling_rate)
    return _tts


def wav_bytes(samples, rate):
    """16-bit PCM, written with the stdlib. A WAV header is 44 bytes of
    well-documented struct and the fallback path must not need soundfile."""
    # Clipping wraps rather than saturates in int16, and a wrapped sample is a
    # click -- which is the one artefact a listener notices immediately.
    peak = float(abs(samples).max() or 1.0)
    if peak > 1.0:
        samples = samples / peak
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(int(rate))
        w.writeframes((samples * 32767.0).astype("<i2").tobytes())
    return buf.getvalue()


def synth(text, profile=None):
    if kokoro_possible():
        k = kokoro()
        voice = profile if profile in k["voices"] else KOKORO_DEFAULT
        samples, rate = k["k"].create(text, voice=voice, speed=1.0, lang="en-us")
        return wav_bytes(samples, rate)
    import torch
    t = tts()
    with torch.no_grad():
        w = t["model"](**t["tok"](text, return_tensors="pt")).waveform[0].cpu().numpy()
    return wav_bytes(w, t["model"].config.sampling_rate)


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

def profiles():
    """Real voices when Kokoro is up, one honest entry when it is not.

    The profile field in the Voicebox contract was a stub while the fallback
    was the only engine; with 54 Kokoro voices it means something, so it
    reports them rather than pretending there is one.
    """
    if not kokoro_possible():
        return [{"id": "default", "label": TTS_MODEL,
                 "why": "FALLBACK — Kokoro model files or kokoro-onnx missing"}]
    return [{"id": v, "label": v, "default": v == KOKORO_DEFAULT,
             "why": "Kokoro-82M"} for v in kokoro()["voices"]]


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
            return self._send(200, profiles())
        if path == "/healthz":
            # `engine` is the load-bearing field: it says which voice actually
            # answered, so a fallback can never be mistaken for the real one.
            kok = kokoro_possible()
            return self._send(200, {
                "ok": True,
                "engine": "kokoro-82m" if kok else TTS_MODEL,
                "fallback": not kok,
                "voices": len(_kok.get("voices") or []) if kok else 1,
                "tts_loaded": bool(_kok) or bool(_tts),
                "stt_loaded": bool(_stt),
                "stt_model": STT_MODEL})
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
                return self._send(
                    200, synth(text, (json.loads(raw).get("profile") or None)),
                    "audio/wav")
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
