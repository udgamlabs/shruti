"""Shruti over a WebSocket: stream live audio in, get text back after each pause.

    python server.py --lang hindi                 # then connect to ws://localhost:8765/?sample_rate=16000

Protocol
  Connect   ws://HOST:PORT/?lang=hindi&sample_rate=16000&language=en&silence_ms=500
            lang         which loaded model to use (default: the first --lang)
            sample_rate  rate of the audio you send: 8000 to 48000 (default 16000)
            language     "en" for speech that is all English; leave it out to detect (default)
            silence_ms   how long a pause ends a phrase (default 500)
  Send      binary frames: 16-bit little-endian PCM, mono, any frame size
            text {"type": "end"}: transcribe what is left, reply "done" and close
  Receive   {"type": "ready", "lang": "hi", "sample_rate": 16000}
            {"type": "speech_started", "start": 1.02}
            {"type": "final", "text": "...", "language": "hi", "start": 1.02, "end": 2.71, "latency_ms": 130}
            {"type": "done"}
            {"type": "error", "message": "..."}
  Times are seconds of audio since the connection opened. latency_ms is the time from the end of the pause to the text.

Phrases are cut by Silero VAD (the same silero_vad.onnx as onnx/samples/cpp) at pauses, and at 28 s at most.
"""
import argparse
import asyncio
import hashlib
import json
import os
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import parse_qs, urlparse

import numpy as np
import onnxruntime as ort
from shruti_onnx import RATE, Shruti, language_code, resample
from websockets.asyncio.server import serve

VAD_URL = "https://github.com/k2-fsa/sherpa-onnx/releases/download/asr-models/silero_vad.onnx"
VAD_SHA256 = "9e2449e1087496d8d4caba907f23e0bd3f78d91fa552479bb9c23ac09cbb1fd6"
WINDOW = 512             # samples per VAD step at 16 kHz (32 ms)
MAX_PHRASE_S = 28.0      # stay under the model's 30 s window
MIN_SPEECH_S = 0.25      # shorter blips are dropped
PAD_S = 0.2              # audio kept before the speech starts and after it ends


def vad_path(folder):
    path = os.path.join(folder, "silero_vad.onnx")
    if not os.path.exists(path):
        print("downloading silero_vad.onnx")
        urllib.request.urlretrieve(VAD_URL, path + ".part")
        os.replace(path + ".part", path)
    if hashlib.sha256(open(path, "rb").read()).hexdigest() != VAD_SHA256:
        raise RuntimeError(f"{path} does not match its SHA-256; delete it and run again")
    return path


class Silero:
    """Speech probability for each 512-sample window, with the model's state carried between windows."""

    def __init__(self, session):
        self.session = session
        self.h = np.zeros((2, 1, 64), np.float32)
        self.c = np.zeros((2, 1, 64), np.float32)

    def __call__(self, window):
        prob, self.h, self.c = self.session.run(None, {"x": window[None], "h": self.h, "c": self.c})
        return float(prob[0, 0])


class Segmenter:
    """Feeds 16 kHz audio through the VAD and returns finished phrases as (start sample, samples)."""

    def __init__(self, vad, silence_ms, start_threshold=0.5, end_threshold=0.35):
        self.vad = vad
        self.on, self.off = start_threshold, end_threshold
        self.silence = int(silence_ms / 1000 * RATE)
        self.pad = int(PAD_S * RATE)
        self.audio = np.zeros(0, np.float32)  # everything not yet passed to the VAD, plus recent history
        self.offset = 0                       # sample index of self.audio[0] since the connection opened
        self.done = 0                         # samples of self.audio already passed to the VAD
        self.start = None                     # sample index where the current phrase started
        self.quiet = 0                        # samples of quiet since the last speech
        self.last_end = 0                     # where the last phrase ended, so phrases never overlap

    def feed(self, x):
        """-> (phrases, sample indexes where speech started)"""
        self.audio = np.concatenate([self.audio, x])
        phrases, started = [], []
        while len(self.audio) - self.done >= WINDOW:
            p = self.vad(self.audio[self.done:self.done + WINDOW])
            self.done += WINDOW
            now = self.offset + self.done
            if self.start is None:
                if p >= self.on:
                    self.start = max(self.offset, self.last_end, now - WINDOW - self.pad)
                    self.quiet = 0
                    started.append(self.start)
            else:
                self.quiet = self.quiet + WINDOW if p < self.off else 0
                if self.quiet >= self.silence or now - self.start >= MAX_PHRASE_S * RATE:
                    phrase = self._cut(min(now, now - self.quiet + self.pad))
                    if phrase:
                        phrases.append(phrase)
            if self.start is None:  # keep only enough history for the padding before the next phrase
                drop = max(0, self.done - self.pad - WINDOW)
                self.audio, self.offset, self.done = self.audio[drop:], self.offset + drop, self.done - drop
        return phrases, started

    def flush(self):
        """End of audio: the phrase in progress, if any."""
        if self.start is None:
            return None
        return self._cut(self.offset + len(self.audio))

    def _cut(self, end):
        start, self.start, self.last_end = self.start, None, end
        x = self.audio[start - self.offset:end - self.offset]
        return (start, x) if len(x) >= MIN_SPEECH_S * RATE else None


class Server:
    def __init__(self, langs, variant, threads, workers):
        here = os.path.dirname(os.path.abspath(__file__))
        so = ort.SessionOptions()
        so.intra_op_num_threads, so.inter_op_num_threads = 1, 1
        self.vad_session = ort.InferenceSession(vad_path(here), so, providers=["CPUExecutionProvider"])
        self.models = {}
        for lang in langs:
            code = language_code(lang)
            print(f"loading {code} ({variant})")
            self.models[code] = Shruti.load(code, variant=variant, threads=threads)
        self.default = language_code(langs[0])
        self.pool = ThreadPoolExecutor(workers)  # transcription runs here, so the server keeps reading audio meanwhile

    def options(self, path):
        q = {k: v[-1] for k, v in parse_qs(urlparse(path).query).items()}
        code = language_code(q["lang"]) if "lang" in q else self.default
        if code not in self.models:
            raise ValueError(f"lang {code!r} is not loaded; this server has: {', '.join(self.models)}")
        rate = int(q.get("sample_rate", RATE))
        if not 8000 <= rate <= 48000:
            raise ValueError("sample_rate must be between 8000 and 48000")
        language = q.get("language") or None
        if language not in (None, "en", code):
            raise ValueError(f"language must be 'en' or {code!r}, or left out to detect")
        silence_ms = int(q.get("silence_ms", 500))
        if not 100 <= silence_ms <= 5000:
            raise ValueError("silence_ms must be between 100 and 5000")
        return code, rate, language, silence_ms

    async def handle(self, ws):
        try:
            code, rate, language, silence_ms = self.options(ws.request.path)
        except (ValueError, KeyError) as e:
            await ws.send(json.dumps({"type": "error", "message": str(e)}))
            await ws.close(1008, "bad options")
            return
        asr = self.models[code]
        seg = Segmenter(Silero(self.vad_session), silence_ms)
        loop = asyncio.get_running_loop()

        async def send_final(phrase):
            heard = time.monotonic()
            start, x = phrase
            r = await loop.run_in_executor(self.pool, lambda: asr.transcribe(x, language=language))
            if r["text"]:
                await ws.send(json.dumps({"type": "final", "text": r["text"], "language": r["language"],
                                          "start": round(start / RATE, 2), "end": round((start + len(x)) / RATE, 2),
                                          "latency_ms": round((time.monotonic() - heard) * 1000)}, ensure_ascii=False))

        await ws.send(json.dumps({"type": "ready", "lang": code, "sample_rate": rate}))
        async for msg in ws:
            if isinstance(msg, bytes):
                if len(msg) % 2:
                    await ws.send(json.dumps({"type": "error", "message": "audio frames must be 16-bit samples (an even number of bytes)"}))
                    continue
                x = np.frombuffer(msg, "<i2").astype(np.float32) / 32768.0
                phrases, started = seg.feed(resample(x, rate))
                for s in started:
                    await ws.send(json.dumps({"type": "speech_started", "start": round(s / RATE, 2)}))
                for phrase in phrases:
                    await send_final(phrase)
            else:
                try:
                    kind = json.loads(msg).get("type")
                except (ValueError, AttributeError):
                    kind = None
                if kind == "end":
                    phrase = seg.flush()
                    if phrase:
                        await send_final(phrase)
                    await ws.send(json.dumps({"type": "done"}))
                    await ws.close()
                    return
                await ws.send(json.dumps({"type": "error", "message": 'text messages must be {"type": "end"}'}))


async def main():
    p = argparse.ArgumentParser(description="Shruti speech-to-text over a WebSocket.")
    p.add_argument("--lang", default="hindi", help="models to load, comma-separated: hindi,tamil (default hindi)")
    p.add_argument("--host", default="127.0.0.1", help="use 0.0.0.0 to accept other machines (default 127.0.0.1)")
    p.add_argument("--port", type=int, default=8765)
    p.add_argument("--int8", action="store_true", help="the low-memory build: about 120 MB per model instead of about 1 GB")
    p.add_argument("--threads", type=int, default=2, help="threads per transcription (default 2)")
    p.add_argument("--workers", type=int, default=2, help="transcriptions run at once across all connections (default 2)")
    a = p.parse_args()
    server = Server([x for x in a.lang.split(",") if x], "int8" if a.int8 else "4bit", a.threads, a.workers)
    async with serve(server.handle, a.host, a.port) as ws_server:
        print(f"listening on ws://{a.host}:{a.port}/  models: {', '.join(server.models)}")
        await ws_server.serve_forever()


if __name__ == "__main__":
    asyncio.run(main())
