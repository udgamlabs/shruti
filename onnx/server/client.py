"""Stream a WAV file to the Shruti WebSocket server as if it were live, and print what comes back.

    python client.py clip.wav                       # real time, 20 ms frames
    python client.py clip.wav --rate 8000 --fast    # send as phone audio, as fast as possible
    python client.py clip.wav --numbers digits --keywords "अपॉइंटमेंट,रुपये"   # numbers as digits, find these words
"""
import argparse
import asyncio
import json
import time
from urllib.parse import quote

import numpy as np
from shruti_onnx import read_audio
from websockets.asyncio.client import connect


async def main():
    p = argparse.ArgumentParser()
    p.add_argument("wav")
    p.add_argument("--url", default="ws://127.0.0.1:8765/")
    p.add_argument("--lang", help="which loaded model, e.g. hindi")
    p.add_argument("--rate", type=int, default=16000, help="sample rate to send at (default 16000)")
    p.add_argument("--language", help="en for speech that is all English")
    p.add_argument("--fast", action="store_true", help="send without waiting between frames")
    p.add_argument("--numbers", choices=["digits"], help="digits: spoken numbers come back as digits (Hindi and Telugu)")
    p.add_argument("--keywords", help='words to look for, comma-separated, e.g. "a,b,c"')
    a = p.parse_args()

    x = read_audio(a.wav)  # 16 kHz float
    if a.rate != 16000:
        n = int(round(len(x) * a.rate / 16000))
        x = np.interp(np.arange(n) * 16000 / a.rate, np.arange(len(x)), x).astype(np.float32)
    pcm = (np.clip(x, -1, 1) * 32767).astype("<i2").tobytes()
    frame = a.rate * 2 // 50  # 20 ms of 16-bit samples
    query = f"?sample_rate={a.rate}" + (f"&lang={a.lang}" if a.lang else "") + (f"&language={a.language}" if a.language else "")
    query += (f"&numbers={a.numbers}" if a.numbers else "") + (f"&keywords={quote(a.keywords)}" if a.keywords else "")

    async with connect(a.url.rstrip("/") + "/" + query) as ws:
        t0 = time.monotonic()

        async def send():
            for i in range(0, len(pcm), frame):
                await ws.send(pcm[i:i + frame])
                if not a.fast:
                    await asyncio.sleep(max(0, t0 + (i + frame) / (a.rate * 2) - time.monotonic()))
            await ws.send(json.dumps({"type": "end"}))

        sender = asyncio.create_task(send())
        async for msg in ws:
            print(f"{time.monotonic() - t0:6.2f}s  {msg}")
        await sender


if __name__ == "__main__":
    asyncio.run(main())
