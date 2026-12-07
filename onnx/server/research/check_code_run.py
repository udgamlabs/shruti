"""Does the check digit on spoken codes catch wrong numbers, through the real server? macOS only (uses `say` and `afconvert`).

    python check_code_run.py N [raw.jsonl]       # run from onnx/server; N random codes, each said clean and on a crude phone line

Each code is 10 random digits (the first 6-9) plus the Damm check digit. The macOS Hindi voice Lekha says the digits (at 140,
175 and 210 words per minute in turn); the audio goes over a WebSocket to a Hindi server with numbers=digits&code_digits=11,
and the "codes" in the replies are compared with what was said. "Phone line" = 300-3400 Hz band plus white noise at 10 dB
SNR, my own crude design, not a real telephone channel. One synthetic voice, no real callers.
"""
import asyncio
import json
import os
import subprocess
import sys
import tempfile
import wave

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import check_digit  # noqa: E402
import server  # noqa: E402
from websockets.asyncio.client import connect  # noqa: E402
from websockets.asyncio.server import serve  # noqa: E402

WORDS = ["शून्य", "एक", "दो", "तीन", "चार", "पाँच", "छह", "सात", "आठ", "नौ"]


def make_codes(n, seed=12):
    rng = np.random.default_rng(seed)
    out = []
    for _ in range(n):
        d = str(rng.integers(6, 10)) + "".join(str(x) for x in rng.integers(0, 10, 9))
        out.append(d + check_digit.check_digit(d))
    return out


def say(text, wpm):
    with tempfile.TemporaryDirectory() as d:
        aiff, wav = os.path.join(d, "a.aiff"), os.path.join(d, "a.wav")
        subprocess.run(["say", "-v", "Lekha", "-r", str(wpm), "-o", aiff, text], check=True)
        subprocess.run(["afconvert", "-f", "WAVE", "-d", "LEI16@16000", "-c", "1", aiff, wav], check=True)
        with wave.open(wav) as w:
            return np.frombuffer(w.readframes(w.getnframes()), "<i2").astype(np.float32) / 32768


def phone_line(x, seed, snr_db=10.0):
    X = np.fft.rfft(x)
    f = np.fft.rfftfreq(len(x), 1 / 16000)
    X[(f < 300) | (f > 3400)] = 0
    y = np.fft.irfft(X, len(x)).astype(np.float32)
    rms = float(np.sqrt(np.mean(y ** 2)) + 1e-9)
    return y + np.random.default_rng(seed).standard_normal(len(y)).astype(np.float32) * rms / 10 ** (snr_db / 20)


async def hear(port, x):
    pcm = (np.clip(x, -1, 1) * 32767).round().astype("<i2").tobytes() + bytes(32000)   # 1 s of silence ends the last phrase
    async with connect(f"ws://127.0.0.1:{port}/?lang=hindi&numbers=digits&code_digits=11", max_size=None) as ws:
        await ws.recv()
        for i in range(0, len(pcm), 640):
            await ws.send(pcm[i:i + 640])
        await ws.send('{"type": "end"}')
        finals = []
        while (m := json.loads(await asyncio.wait_for(ws.recv(), 120)))["type"] != "done":
            if m["type"] == "final":
                finals.append(m)
        return finals


def judge(truth, finals):
    """What a client would do: take the code the server calls valid; with no check, take the 11-digit run."""
    runs = [c for m in finals for c in m["codes"]]
    valid = [c["digits"] for c in runs if c["valid"]]
    eleven = [c["digits"] for c in runs if len(c["digits"]) == 11]
    return dict(truth=truth, phrases=len(finals), runs=[c["digits"] for c in runs],
                check_accepts=bool(valid), check_right=bool(valid) and valid[0] == truth,
                length_accepts=bool(eleven), length_right=bool(eleven) and eleven[0] == truth)


async def main(n, raw):
    s = server.Server(["hindi"], "4bit", 2, 2)
    rows = {"clean": [], "phone line": []}
    async with serve(s.handle, "127.0.0.1", 0, max_size=None) as srv:
        port = srv.sockets[0].getsockname()[1]
        for i, truth in enumerate(make_codes(n)):
            x = say(" ".join(WORDS[int(d)] for d in truth), (140, 175, 210)[i % 3])
            for name, audio in (("clean", x), ("phone line", phone_line(x, i))):
                r = judge(truth, await hear(port, audio))
                rows[name].append(r)
                if raw:
                    open(raw, "a", encoding="utf-8").write(json.dumps(dict(r, cond=name, idx=i), ensure_ascii=False) + "\n")
    for name, rs in rows.items():
        k = len(rs)
        print(f"{name}: {k} codes, split into more than one phrase: {sum(r['phrases'] > 1 for r in rs)}")
        print(f"  right number heard (11-digit run equal to the code): {sum(r['length_right'] for r in rs)} of {k}")
        la, lr = sum(r["length_accepts"] for r in rs), sum(r["length_accepts"] and r["length_right"] for r in rs)
        print(f"  length check only: accepted {la}, of which wrong {la - lr}")
        ca, cr = sum(r["check_accepts"] for r in rs), sum(r["check_accepts"] and r["check_right"] for r in rs)
        print(f"  length + check digit: accepted {ca}, of which wrong {ca - cr}; asked again {k - ca}")


if __name__ == "__main__":
    asyncio.run(main(int(sys.argv[1]), sys.argv[2] if len(sys.argv) > 2 else None))
