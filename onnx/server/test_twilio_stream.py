"""Tests for twilio_stream.py: Twilio Media Streams messages replayed through the real server. No pytest needed:

    ~/shruti/onnx/server/.venv/bin/python -I test_twilio_stream.py

NOT real Twilio: no account or phone call is involved. The messages are built to the documented format
(https://www.twilio.com/docs/voice/media-streams/websocket-messages, read 2026-12-06) and the audio is the macOS Hindi voice
Lekha, encoded to 8 kHz mu-law by Apple's afconvert. The call tests are skipped when `say`, `afconvert` or Lekha is missing.
"""
import asyncio
import base64
import contextlib
import io
import json
import os
import shutil
import struct
import subprocess
import sys
import tempfile
import unittest
import warnings

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import server  # noqa: E402
import twilio_stream  # noqa: E402
from websockets.asyncio.client import connect  # noqa: E402
from websockets.asyncio.server import serve  # noqa: E402
from websockets.exceptions import ConnectionClosed  # noqa: E402

PHRASE_A = "मुझे कल सुबह दस बजे डॉक्टर से मिलना है"             # "I must meet the doctor tomorrow morning at ten"
PHRASE_B = "मुझे सोमवार सुबह नौ बजे अस्पताल पहुँचना है"         # "I must reach the hospital Monday morning at nine"
ACCOUNT, CALL, STREAM = "AC" + "0" * 32, "CA" + "1" * 32, "MZ" + "2" * 32   # made-up ids
IDS = {"callSid": CALL, "streamSid": STREAM}
SILENCE = b"\xff"   # mu-law zero


def speak(text):
    """`text` spoken by Lekha as raw 8 kHz mu-law bytes."""
    with tempfile.TemporaryDirectory() as d:
        aiff, wav = os.path.join(d, "a.aiff"), os.path.join(d, "a.wav")
        subprocess.run(["say", "-v", "Lekha", "-o", aiff, text], check=True)
        subprocess.run(["afconvert", "-f", "WAVE", "-d", "ulaw@8000", "-c", "1", aiff, wav], check=True)
        with open(wav, "rb") as f:
            data = f.read()
    at = 12   # walk the RIFF chunks to "data" (the wave module does not read mu-law)
    while data[at:at + 4] != b"data":
        size = struct.unpack("<I", data[at + 4:at + 8])[0]
        at += 8 + size + size % 2
    return data[at + 8:at + 8 + struct.unpack("<I", data[at + 4:at + 8])[0]]


def frames(audio):
    return [audio[i:i + 160] for i in range(0, len(audio), 160)]   # 20 ms each


def start_message(parameters, tracks):
    return {"event": "start", "sequenceNumber": "1", "streamSid": STREAM,
            "start": {"accountSid": ACCOUNT, "streamSid": STREAM, "callSid": CALL, "tracks": tracks,
                      "mediaFormat": {"encoding": "audio/x-mulaw", "sampleRate": 8000, "channels": 1},
                      "customParameters": parameters}}


def media_message(seq, chunk, payload, track="inbound"):
    return {"event": "media", "sequenceNumber": str(seq), "streamSid": STREAM,
            "media": {"track": track, "chunk": str(chunk), "timestamp": str((chunk - 1) * 20),
                      "payload": base64.b64encode(payload).decode()}}


STOP = {"event": "stop", "sequenceNumber": "9999", "streamSid": STREAM, "stop": {"accountSid": ACCOUNT, "callSid": CALL}}


async def send_call(ws, audio, parameters=None, tracks=("inbound",)):
    """"connected", "start", then `audio` as inbound media messages."""
    await ws.send(json.dumps({"event": "connected", "protocol": "Call", "version": "1.0.0"}))
    await ws.send(json.dumps(start_message(parameters or {}, list(tracks))))
    for n, frame in enumerate(frames(audio), 1):
        await ws.send(json.dumps(media_message(n + 1, n, frame)))


class MuLaw(unittest.TestCase):
    def test_known_values(self):
        self.assertEqual([int(twilio_stream.ULAW[b]) for b in (0x00, 0x7F, 0x80, 0xFF)], [-32124, 0, 32124, 0])

    def test_all_256_bytes_match_the_standard_library(self):
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", DeprecationWarning)
            try:
                import audioop
            except ImportError:
                self.skipTest("no audioop (Python 3.13 and later)")
        self.assertEqual(twilio_stream.ULAW.tobytes(), audioop.ulaw2lin(bytes(range(256)), 2))


class Calls(unittest.IsolatedAsyncioTestCase):
    @classmethod
    def setUpClass(cls):
        if not (shutil.which("say") and shutil.which("afconvert")):
            raise unittest.SkipTest("macOS say / afconvert not found")
        if "Lekha" not in subprocess.run(["say", "-v", "?"], capture_output=True, text=True).stdout:
            raise unittest.SkipTest("the macOS Hindi voice Lekha is not installed")
        cls.server = server.Server(["hindi"], "4bit", 2, 2)
        cls.a, cls.b = speak(PHRASE_A), speak(PHRASE_B)

    async def asyncSetUp(self):
        self.srv = await serve(self.server.handle, "127.0.0.1", 0)
        self.base = f"ws://127.0.0.1:{self.srv.sockets[0].getsockname()[1]}"
        self.addAsyncCleanup(self.stop)
        self.out = io.StringIO()
        capture = contextlib.redirect_stdout(self.out)   # what the server prints for a call
        capture.__enter__()
        self.addCleanup(capture.__exit__, None, None, None)

    async def stop(self):
        self.srv.close()
        await self.srv.wait_closed()

    def printed(self):
        return [json.loads(line) for line in self.out.getvalue().splitlines()]

    async def whole_call(self, audio, parameters=None):
        """A complete call ending in "stop" -> the server's printed messages. Checks that nothing came back to "Twilio"."""
        async with connect(self.base + "/twilio") as ws:
            await send_call(ws, audio + SILENCE * 8000, parameters)
            await ws.send(json.dumps(STOP))
            self.assertEqual(await asyncio.wait_for(self.all_from(ws), 60), [])
            self.assertEqual(ws.close_code, 1000)
        return self.printed()

    async def all_from(self, ws):
        return [m async for m in ws]

    async def printed_done(self):
        async def wait():
            while '"type": "done"' not in self.out.getvalue():
                await asyncio.sleep(0.05)
        await asyncio.wait_for(wait(), 60)
        return self.printed()

    async def test_a_call_gives_the_same_text_as_the_normal_protocol(self):
        printed = await self.whole_call(self.a)
        self.assertEqual([m["type"] for m in printed], ["ready", "speech_started", "final", "done"], printed)
        self.assertTrue(all({k: m[k] for k in IDS} == IDS for m in printed), printed)
        self.assertEqual(printed[0]["sample_rate"], 8000)
        async with connect(self.base + "/?sample_rate=8000") as ws:     # the same samples, as 16-bit PCM
            pcm = twilio_stream.ULAW[np.frombuffer(self.a + SILENCE * 8000, np.uint8)].tobytes()
            for i in range(0, len(pcm), 320):
                await ws.send(pcm[i:i + 320])
            await ws.send(json.dumps({"type": "end"}))
            normal = [json.loads(m) for m in await asyncio.wait_for(self.all_from(ws), 60)]
        final, same = printed[2], next(m for m in normal if m["type"] == "final")
        self.assertEqual((final["text"], final["start"], final["end"]), (same["text"], same["start"], same["end"]))
        self.assertIn("डॉक्टर", final["text"])

    async def test_custom_parameters_are_the_options(self):
        printed = await self.whole_call(self.a, {"numbers": "digits", "keywords": "डाक्टर,अस्पताल", "silence_ms": "400"})
        final = next(m for m in printed if m["type"] == "final")
        self.assertRegex(final["text"], r"(^|\s)10(\s|$)")
        self.assertIn("दस", final["spoken_text"])
        self.assertEqual([k["keyword"] for k in final["keywords"]], ["डाक्टर"])

    async def test_only_the_inbound_track_is_transcribed(self):
        async with connect(self.base + "/twilio") as ws:
            await ws.send(json.dumps(start_message({}, ["inbound", "outbound"])))
            inbound, outbound = frames(self.a + SILENCE * 8000), frames(self.b + SILENCE * 8000)
            for n in range(max(len(inbound), len(outbound))):
                for track, audio in (("inbound", inbound), ("outbound", outbound)):
                    if n < len(audio):
                        await ws.send(json.dumps(media_message(n + 2, n + 1, audio[n], track)))
            await ws.send(json.dumps(STOP))
            await asyncio.wait_for(self.all_from(ws), 60)
        texts = [m["text"] for m in self.printed() if m["type"] == "final"]
        self.assertEqual(len(texts), 1, texts)
        self.assertIn("डॉक्टर", texts[0])
        self.assertNotIn("अस्पताल", texts[0])

    async def test_dtmf_and_mark_messages_are_ignored(self):
        async with connect(self.base + "/twilio") as ws:
            await send_call(ws, self.a[:8000])
            await ws.send(json.dumps({"event": "dtmf", "streamSid": STREAM, "sequenceNumber": "52",
                                      "dtmf": {"track": "inbound", "digit": "1"}}))
            await ws.send(json.dumps({"event": "mark", "streamSid": STREAM, "sequenceNumber": "53", "mark": {"name": "x"}}))
            for n, frame in enumerate(frames(self.a[8000:] + SILENCE * 8000), 51):
                await ws.send(json.dumps(media_message(n + 3, n, frame)))
            await ws.send(json.dumps(STOP))
            self.assertEqual(await asyncio.wait_for(self.all_from(ws), 60), [])
        self.assertEqual([m["type"] for m in self.printed()], ["ready", "speech_started", "final", "done"])

    async def test_a_dropped_connection_still_gives_the_last_phrase(self):
        ws = await connect(self.base + "/twilio")
        await send_call(ws, self.a)      # no pause at the end and no "stop"
        await asyncio.sleep(0.5)
        ws.transport.abort()             # the network goes away, with no closing handshake
        printed = await self.printed_done()
        self.assertIn("डॉक्टर", next(m for m in printed if m["type"] == "final")["text"])

    async def test_a_bad_parameter_is_printed_and_closes_the_call(self):
        async with connect(self.base + "/twilio") as ws:
            await ws.send(json.dumps(start_message({"lang": "tamil"}, ["inbound"])))
            with self.assertRaises(ConnectionClosed) as cm:     # the first thing that comes back is the close, no message
                await asyncio.wait_for(ws.recv(), 10)
            self.assertEqual(cm.exception.rcvd.code, 1008)
        [error] = self.printed()
        self.assertEqual((error["type"], error["callSid"]), ("error", CALL))

    async def test_a_stream_that_ends_before_start_prints_nothing(self):
        async with connect(self.base + "/twilio/") as ws:    # a trailing slash is the same path
            await ws.send(json.dumps({"event": "connected", "protocol": "Call", "version": "1.0.0"}))
            with self.assertRaises(asyncio.TimeoutError):    # no "ready" comes back, as the normal protocol would send
                await asyncio.wait_for(ws.recv(), 0.5)
        self.assertEqual(self.out.getvalue(), "")
        printed = await self.whole_call(self.a)              # and the server carries on
        self.assertEqual([m["type"] for m in printed], ["ready", "speech_started", "final", "done"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
