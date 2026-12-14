"""Shruti over a WebSocket: stream live audio in, get text back after each pause.

    python server.py --lang hindi                 # then connect to ws://localhost:8765/?sample_rate=16000

Protocol
  Connect   ws://HOST:PORT/?lang=hindi&sample_rate=16000&language=en&silence_ms=500
            lang         which loaded model to use (default: the first --lang)
            sample_rate  rate of the audio you send: 8000 to 48000 (default 16000)
            language     "en" for speech that is all English; leave it out to detect (default)
            silence_ms   how long a pause ends a phrase (default 500)
            numbers      "digits": spoken numbers become digits (Hindi and Telugu models only)
            code_digits  4 to 30, with numbers=digits: each run of 4 or more digits in a "final" is reported in "codes", valid only
                         when it is exactly this many digits and ends on its Damm check digit (see check_digit.py)
            keywords     comma-separated, URL-encoded: words to look for, even if misheard (at most 100, each 1-40 characters
                         and 1-3 words, 150 words in all)
            keyword_threshold  0 to 0.5, how far a heard word may be from a keyword (default 0.165)
  Send      binary frames: 16-bit little-endian PCM, mono, any frame size
            text {"type": "end"}: transcribe what is left, reply "done" and close
            text {"type": "keywords", "keywords": ["...", "..."]}: replace the keyword list, reply "keywords_set"
  Receive   {"type": "ready", "lang": "hi", "sample_rate": 16000}
            {"type": "speech_started", "start": 1.02}
            {"type": "final", "text": "...", "language": "hi", "start": 1.02, "end": 2.71, "latency_ms": 130}
            {"type": "keywords_set", "count": 3}
            {"type": "done"}
            {"type": "error", "message": "..."}
  Times are seconds of audio since the connection opened. latency_ms is the time from the end of the pause to the text.
  With numbers=digits, "final" has "text" with digits and "spoken_text" with Shruti's own words.
  With code_digits, "final" has "codes": [{"digits": "98765432103", "valid": true}], [] if no run of 4 or more digits was heard.
  With keywords, "final" has "keywords": [{"keyword": "...", "heard": "...", "score": 0.08}], lower score = closer, [] if none.

Phrases are cut by Silero VAD v6.3 at pauses, and at 28 s at most.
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
from indic_norm import normalize
from check_digit import find_codes
from itn import to_digits
from phonetic_match import DEFAULT_THRESHOLD, match
from phonetic_match import _words as keyword_words
from shruti_onnx import RATE, Shruti, language_code
from websockets.asyncio.server import serve

VAD_FILE = "silero_vad_v6.3.onnx"   # Silero VAD v6.3 (MIT licence), the 16 kHz file, pinned to its commit
VAD_URL = "https://raw.githubusercontent.com/snakers4/silero-vad/63d4a2a7bfce8cd9bb39ed8fa0afcb5236d73e01/src/silero_vad/data/silero_vad_16k_op15.onnx"
VAD_SHA256 = "59892301a48e373121ff29ef512598b4e5ff7ebba1a461e05d490fb3c21b354b"
WINDOW = 512             # samples per VAD step at 16 kHz (32 ms)
CONTEXT = 64             # samples of the window before, which the VAD wants in front of each step
MAX_PHRASE_S = 28.0      # stay under the model's 30 s window
MIN_SPEECH_S = 0.25      # shorter blips are dropped
PAD_S = 0.2              # audio kept before the speech starts and after it ends
NUMBER_LANGS = ("hi", "te")   # the languages itn.to_digits knows
CODE_DIGITS = (4, 30)        # the shortest and longest code_digits accepted
MAX_KEYWORDS = 100           # these limits keep matching under about 1 s for a full 28 s phrase (see README)
MAX_KEYWORD_CHARS = 40
MAX_KEYWORD_WORDS = 3
MAX_KEYWORD_WORDS_TOTAL = 150
MAX_THRESHOLD = 0.5          # above this nearly anything matches, and matching gets slower
QUEUE_PHRASES = 16           # phrases waiting for transcription per connection before the server stops reading its audio


def vad_path(folder):
    path = os.path.join(folder, VAD_FILE)
    if not os.path.exists(path):
        print(f"downloading {VAD_FILE}")
        urllib.request.urlretrieve(VAD_URL, path + ".part")
        os.replace(path + ".part", path)
    if hashlib.sha256(open(path, "rb").read()).hexdigest() != VAD_SHA256:
        raise RuntimeError(f"{path} does not match its SHA-256; delete it and run again")
    return path


class Silero:
    """Speech probability for each 512-sample window. The model takes the last 64 samples of the window before in front
    of it, and its state is carried between windows."""

    def __init__(self, session):
        self.session = session
        self.state = np.zeros((2, 1, 128), np.float32)
        self.context = np.zeros(CONTEXT, np.float32)

    def __call__(self, window):
        x = np.concatenate([self.context, window]).astype(np.float32)
        self.context = x[-CONTEXT:]
        prob, self.state = self.session.run(None, {"input": x[None], "state": self.state, "sr": np.array(RATE, np.int64)})
        return float(prob[0, 0])


def to_16k(x, rate):
    """Linear interpolation of each message on its own. Not shruti_onnx.resample: that one is made for a whole
    recording, and here the audio arrives in small pieces."""
    if rate == RATE or not len(x):
        return x
    n = int(round(len(x) * RATE / rate))
    return np.interp(np.arange(n) * rate / RATE, np.arange(len(x)), x).astype(np.float32)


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


def check_keywords(items):
    """The keyword list as stripped strings, or ValueError saying what is wrong."""
    if not isinstance(items, list):
        raise ValueError("keywords must be a list of strings")
    if len(items) > MAX_KEYWORDS:
        raise ValueError(f"at most {MAX_KEYWORDS} keywords")
    out, total = [], 0
    for k in items:
        if not isinstance(k, str):
            raise ValueError("every keyword must be a string")
        k = k.strip()
        if not 1 <= len(k) <= MAX_KEYWORD_CHARS:
            raise ValueError(f"each keyword must be 1 to {MAX_KEYWORD_CHARS} characters")
        n = len(keyword_words(k))
        if n == 0:
            raise ValueError(f"keyword {k!r} has no letters to match")
        if n > MAX_KEYWORD_WORDS:
            raise ValueError(f"each keyword must be at most {MAX_KEYWORD_WORDS} words")
        total += n
        out.append(k)
    if total > MAX_KEYWORD_WORDS_TOTAL:
        raise ValueError(f"at most {MAX_KEYWORD_WORDS_TOTAL} keyword words in all")
    return out


def find_keywords(text, lang, keywords, threshold):
    """[{"keyword", "heard", "score"}] for the keywords phonetic_match finds in `text`, in the order they were said.
    Spelling is normalised first (indic_norm) so nukta, anusvara and joiner variants cost nothing. The match runs on the
    normalised words; each hit is mapped back to the keyword as given and to the words of `text` as written. The map is by
    word, so it stays right even for a token indic_norm splits (a hyphenated word) or drops (lone punctuation)."""
    heard, origin = [], []             # normalised words, and the index of the word of `text` each came from
    spoken = text.split()
    for i, w in enumerate(spoken):
        for piece in normalize(w, lang).split():
            if piece.strip("‌‍"):   # phonetic_match ignores joiners, so a piece of only joiners is not a word
                heard.append(piece)
                origin.append(i)
    given = {}                         # normalised keyword -> the keywords (as given) that normalise to it
    for kw in keywords:
        k = normalize(kw, lang).replace("\u200c", "").replace("\u200d", "")  # joiners never count, in any script
        if k and kw not in given.setdefault(k, []):
            given[k].append(kw)
    out = []
    for hit in match(" ".join(heard), list(given), lang, threshold):
        words = " ".join(spoken[origin[hit["start_word"]]:origin[hit["end_word"] - 1] + 1])
        out += [{"keyword": kw, "heard": words, "score": hit["score"]} for kw in given[hit["keyword"]]]
    return out


def postprocess(text, lang, numbers, keywords, threshold, code_digits=None):
    """Extra fields for a "final" message, from Shruti's own text. {} when no option is on.
    lang: the model's language code. numbers: None or "digits". keywords: list of strings, may be empty.
    code_digits: None, or how many digits a code has (with numbers="digits").
    Keywords are looked for in the spoken text, before numbers become digits."""
    extra = {}
    if numbers == "digits":
        extra["text"] = to_digits(text, lang)
        extra["spoken_text"] = text
        if code_digits:
            extra["codes"] = find_codes(extra["text"], code_digits)
    if keywords:
        extra["keywords"] = find_keywords(text, lang, keywords, threshold)
    return extra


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
        self.pool = ThreadPoolExecutor(workers)  # transcription, shared by all connections
        self.text_pool = ThreadPoolExecutor(1)   # numbers and keywords, kept apart so they never hold up transcription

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
        numbers = q.get("numbers")
        if numbers not in (None, "digits"):
            raise ValueError("numbers must be 'digits', or left out to keep the spoken words")
        if numbers and code not in NUMBER_LANGS:
            raise ValueError(f"numbers=digits works for the {' and '.join(NUMBER_LANGS)} models only, not {code!r}")
        code_digits = int(q["code_digits"]) if "code_digits" in q else None
        if code_digits is not None and not numbers:
            raise ValueError("code_digits needs numbers=digits")
        if code_digits is not None and not CODE_DIGITS[0] <= code_digits <= CODE_DIGITS[1]:
            raise ValueError(f"code_digits must be between {CODE_DIGITS[0]} and {CODE_DIGITS[1]}")
        keywords = check_keywords(q["keywords"].split(",")) if "keywords" in q else []
        try:
            threshold = float(q.get("keyword_threshold", DEFAULT_THRESHOLD))
        except ValueError:
            threshold = None
        if threshold is None or not 0 <= threshold <= MAX_THRESHOLD:
            raise ValueError(f"keyword_threshold must be a number from 0 to {MAX_THRESHOLD}")
        return code, rate, language, silence_ms, numbers, keywords, threshold, code_digits

    async def handle(self, ws):
        try:
            code, rate, language, silence_ms, numbers, keywords, threshold, code_digits = self.options(ws.request.path)
        except (ValueError, KeyError) as e:
            await ws.send(json.dumps({"type": "error", "message": str(e)}))
            await ws.close(1008, "bad options")
            return
        asr = self.models[code]
        seg = Segmenter(Silero(self.vad_session), silence_ms)
        loop = asyncio.get_running_loop()

        # Phrases go through a queue to a task of their own, so this loop keeps reading the client's audio (and its replies
        # to keepalive pings) while a phrase is transcribed. Each phrase carries the keyword list in force when it ended.
        jobs = asyncio.Queue(QUEUE_PHRASES)

        async def finals():
            while (job := await jobs.get()) is not None:
                (start, x), heard, kws = job
                r = await loop.run_in_executor(self.pool, lambda: asr.transcribe(x, language=language))
                if r["text"]:
                    extra = {}
                    if numbers or kws:
                        extra = await loop.run_in_executor(self.text_pool, postprocess, r["text"], code, numbers, kws, threshold, code_digits)
                    await ws.send(json.dumps({"type": "final", "text": r["text"], "language": r["language"],
                                              "start": round(start / RATE, 2), "end": round((start + len(x)) / RATE, 2),
                                              "latency_ms": round((time.monotonic() - heard) * 1000), **extra}, ensure_ascii=False))

        await ws.send(json.dumps({"type": "ready", "lang": code, "sample_rate": rate}))
        sender = asyncio.create_task(finals())
        try:
            await self.read(ws, seg, rate, jobs, keywords, sender)
        finally:
            sender.cancel()
            await asyncio.gather(sender, return_exceptions=True)

    async def read(self, ws, seg, rate, jobs, keywords, sender):
        async for msg in ws:
            if isinstance(msg, bytes):
                if len(msg) % 2:
                    await ws.send(json.dumps({"type": "error", "message": "audio frames must be 16-bit samples (an even number of bytes)"}))
                    continue
                x = np.frombuffer(msg, "<i2").astype(np.float32) / 32768.0
                phrases, started = seg.feed(to_16k(x, rate))
                for s in started:
                    await ws.send(json.dumps({"type": "speech_started", "start": round(s / RATE, 2)}))
                for phrase in phrases:
                    await jobs.put((phrase, time.monotonic(), keywords))
            else:
                try:
                    data = json.loads(msg)
                    kind = data.get("type")
                except (ValueError, AttributeError):
                    data, kind = None, None
                if kind == "end":
                    phrase = seg.flush()
                    if phrase:
                        await jobs.put((phrase, time.monotonic(), keywords))
                    await jobs.put(None)
                    await sender  # every final is sent before "done"
                    await ws.send(json.dumps({"type": "done"}))
                    await ws.close()
                    return
                if kind == "keywords":  # a bad list is an error reply; the old list stays and the connection stays open
                    try:
                        keywords = check_keywords(data.get("keywords"))
                    except ValueError as e:
                        await ws.send(json.dumps({"type": "error", "message": str(e)}))
                    else:
                        await ws.send(json.dumps({"type": "keywords_set", "count": len(keywords)}))
                else:
                    await ws.send(json.dumps({"type": "error", "message": 'text messages must be {"type": "end"} or {"type": "keywords", ...}'}))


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
