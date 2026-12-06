"""End-to-end test of the WebSocket server with real audio. No pytest needed:

    ~/shruti/onnx/server/.venv/bin/python -I test_server_e2e.py

Starts the server in this process on a free port (Hindi 4-bit model, loaded from the Hugging Face cache), makes Hindi speech
with the macOS voice Lekha (`say`) and `afconvert` at test time, streams it at 16000 and 8000 Hz, and checks what comes back.
Skipped, not failed, when `say`, `afconvert` or the Lekha voice is missing. Nothing here reads any file outside this folder.
"""
import asyncio
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
import wave
from urllib.parse import quote

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import server  # noqa: E402
from websockets.asyncio.client import connect  # noqa: E402
from websockets.asyncio.server import serve  # noqa: E402
from websockets.exceptions import ConnectionClosed  # noqa: E402

PHRASE_A = "मुझे कल सुबह दस बजे डॉक्टर से मिलना है"             # "I must meet the doctor tomorrow morning at ten": a number word and a keyword
PHRASE_B = "मुझे सोमवार सुबह नौ बजे अस्पताल पहुँचना है"         # "I must reach the hospital Monday morning at nine"
CODE_OK = "नौ आठ सात छह पाँच चार तीन दो एक शून्य तीन"            # 98765432103: `python check_digit.py 9876543210` adds the 3
CODE_WRONG = "नौ आठ सात छह पाँच चार तीन दो एक शून्य सात"         # the last digit heard as 7 instead of 3
CODE_SHORT = "सात तीन नौ एक पाँच दो आठ चार छह शून्य आठ"          # 73915284608, a good code; Shruti writes साथ for सात, so a digit is lost
FINAL_KEYS = ["type", "text", "language", "start", "end", "latency_ms"]   # what a final message had before the options existed
SERVER = None
AUDIO = {}   # (text, rate) -> 16-bit mono PCM


def setUpModule():
    global SERVER
    if not (shutil.which("say") and shutil.which("afconvert")):
        raise unittest.SkipTest("macOS say / afconvert not found")
    if "Lekha" not in subprocess.run(["say", "-v", "?"], capture_output=True, text=True).stdout:
        raise unittest.SkipTest("the macOS Hindi voice Lekha is not installed")
    SERVER = server.Server(["hindi"], "4bit", 2, 2)
    for text, rate in ((PHRASE_A, 16000), (PHRASE_A, 8000), (PHRASE_B, 16000), (CODE_OK, 16000), (CODE_WRONG, 16000), (CODE_SHORT, 16000)):   # made now, so no test waits on `say` inside the event loop
        speak(text, rate)


def speak(text, rate):
    """16-bit mono PCM of `text` spoken by Lekha, at `rate` Hz. Made once per (text, rate)."""
    if (text, rate) not in AUDIO:
        with tempfile.TemporaryDirectory() as d:
            aiff, wav = os.path.join(d, "a.aiff"), os.path.join(d, "a.wav")
            subprocess.run(["say", "-v", "Lekha", "-o", aiff, text], check=True)
            subprocess.run(["afconvert", "-f", "WAVE", "-d", f"LEI16@{rate}", "-c", "1", aiff, wav], check=True)
            with wave.open(wav) as w:
                assert (w.getframerate(), w.getnchannels(), w.getsampwidth()) == (rate, 1, 2)
                AUDIO[text, rate] = w.readframes(w.getnframes())
    return AUDIO[text, rate] + bytes(rate * 2)   # plus 1 s of silence, so the pause that ends the phrase is in the audio


async def stream(ws, pcm, rate):
    frame = rate * 2 // 50   # 20 ms
    for i in range(0, len(pcm), frame):
        await ws.send(pcm[i:i + frame])


async def recv(ws):
    return json.loads(await asyncio.wait_for(ws.recv(), 60))


async def read_until(ws, kind):
    """Messages up to and including the first one of this type."""
    msgs = []
    while not msgs or msgs[-1]["type"] != kind:
        msgs.append(await recv(ws))
        assert msgs[-1]["type"] != "error", msgs[-1]
    return msgs


class Server(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.srv = await serve(SERVER.handle, "127.0.0.1", 0)
        self.port = self.srv.sockets[0].getsockname()[1]
        self.addAsyncCleanup(self.stop)

    async def stop(self):
        self.srv.close()
        await self.srv.wait_closed()

    def url(self, **query):
        return f"ws://127.0.0.1:{self.port}/?" + "&".join(f"{k}={quote(str(v))}" for k, v in query.items())

    async def whole_clip(self, text, rate, **query):
        """Stream one phrase, send end, return every message the server sent."""
        async with connect(self.url(sample_rate=rate, **query)) as ws:
            await stream(ws, speak(text, rate), rate)
            await ws.send(json.dumps({"type": "end"}))
            return [json.loads(m) async for m in ws]

    async def only_final(self, text, rate, **query):
        msgs = await asyncio.wait_for(self.whole_clip(text, rate, **query), 120)
        self.assertEqual([m["type"] for m in msgs if m["type"] != "speech_started"], ["ready", "final", "done"], msgs)
        return next(m for m in msgs if m["type"] == "final")

    async def test_numbers_and_keyword_come_back(self):
        for rate in (16000, 8000):
            with self.subTest(rate=rate):
                plain = await self.only_final(PHRASE_A, rate)
                final = await self.only_final(PHRASE_A, rate, numbers="digits", keywords="डाक्टर, अस्पताल")   # डाक्टर: another spelling of डॉक्टर
                self.assertEqual(final["spoken_text"], plain["text"])                    # Shruti's own words, as without the option
                self.assertIn("दस", final["spoken_text"])
                self.assertRegex(final["text"], r"(^|\s)10(\s|$)")                       # दस became 10
                self.assertNotIn("दस", final["text"])
                self.assertEqual(final["text"], final["spoken_text"].replace("दस", "10"))
                found = {k["keyword"]: k for k in final["keywords"]}
                self.assertEqual(list(found), ["डाक्टर"], final)                         # अस्पताल was not said
                self.assertEqual(found["डाक्टर"]["heard"], "डॉक्टर")                     # the word as Shruti wrote it
                self.assertIsInstance(found["डाक्टर"]["score"], float)
                self.assertTrue(0 < found["डाक्टर"]["score"] <= 0.165, found)
                self.assertEqual(list(final)[:6], FINAL_KEYS)                            # the old fields are still first, in order

    async def test_a_spoken_code_is_checked(self):
        for text, codes in ((CODE_OK, [{"digits": "98765432103", "valid": True}]),
                            (CODE_WRONG, [{"digits": "98765432107", "valid": False}]),    # right length, wrong check digit
                            (CODE_SHORT, [{"digits": "3915284608", "valid": False}])):    # 10 digits: one was not heard
            with self.subTest(text=text):
                final = await self.only_final(text, 16000, numbers="digits", code_digits=11)
                self.assertEqual(final["codes"], codes, final)
                self.assertEqual(list(final)[:6], FINAL_KEYS)
                self.assertEqual(list(final)[6:], ["spoken_text", "codes"])
        self.assertNotIn("codes", await self.only_final(CODE_OK, 16000, numbers="digits"))   # nothing changes unless asked for

    async def test_a_quiet_voice_is_still_heard(self):
        # This sentence at 1/100 of the volume `say` makes: the VAD used before v6.3 found no speech in it at all.
        loud = np.frombuffer(speak("आज मौसम बहुत अच्छा है", 16000), "<i2")   # "the weather is very nice today"
        async with connect(self.url()) as ws:
            await stream(ws, np.round(loud / 100).astype("<i2").tobytes(), 16000)
            await ws.send(json.dumps({"type": "end"}))
            msgs = [json.loads(m) async for m in ws]
        self.assertIn("मौसम", " ".join(m["text"] for m in msgs if m["type"] == "final"), msgs)

    async def test_only_keywords(self):
        final = await self.only_final(PHRASE_B, 16000, keywords="अस्पताल,टिकट", keyword_threshold="0.1")
        self.assertNotIn("spoken_text", final)
        self.assertIn("नौ", final["text"])                                              # numbers were not asked for
        self.assertEqual([(k["keyword"], k["heard"], k["score"]) for k in final["keywords"]], [("अस्पताल", "अस्पताल", 0.0)])

    async def test_no_option_changes_nothing(self):
        for rate in (16000, 8000):
            with self.subTest(rate=rate):
                msgs = await asyncio.wait_for(self.whole_clip(PHRASE_A, rate), 120)
                self.assertEqual(msgs[0], {"type": "ready", "lang": "hi", "sample_rate": rate})
                final = next(m for m in msgs if m["type"] == "final")
                self.assertEqual(list(final), FINAL_KEYS)
                self.assertIn("दस", final["text"])                                      # words, not digits
                self.assertNotRegex(final["text"], r"\d")
                self.assertEqual(msgs[-1], {"type": "done"})

    async def test_keywords_message_in_the_middle_of_a_stream(self):
        rate = 16000
        async with connect(self.url(sample_rate=rate, numbers="digits")) as ws:
            self.assertEqual((await recv(ws))["type"], "ready")
            await stream(ws, speak(PHRASE_A, rate), rate)
            first = (await read_until(ws, "final"))[-1]
            self.assertNotIn("keywords", first)                                          # no list yet
            self.assertIn("दस", first["spoken_text"])

            await ws.send(json.dumps({"type": "keywords", "keywords": ["अस्पताल", " डॉक्टर "]}))
            self.assertEqual(await recv(ws), {"type": "keywords_set", "count": 2})
            await stream(ws, speak(PHRASE_B, rate), rate)
            second = (await read_until(ws, "final"))[-1]
            self.assertEqual([(k["keyword"], k["heard"]) for k in second["keywords"]], [("अस्पताल", "अस्पताल")])   # डॉक्टर is not in phrase B
            self.assertRegex(second["text"], r"(^|\s)9(\s|$)")                           # numbers=digits still on

            await ws.send(json.dumps({"type": "keywords", "keywords": ["टिकट"]}))      # replaces, does not add
            self.assertEqual(await recv(ws), {"type": "keywords_set", "count": 1})
            await stream(ws, speak(PHRASE_B, rate), rate)
            third = (await read_until(ws, "final"))[-1]
            self.assertEqual(third["keywords"], [])

            await ws.send(json.dumps({"type": "keywords", "keywords": []}))             # an empty list turns matching off
            self.assertEqual(await recv(ws), {"type": "keywords_set", "count": 0})
            await stream(ws, speak(PHRASE_B, rate), rate)
            fourth = (await read_until(ws, "final"))[-1]
            self.assertNotIn("keywords", fourth)

            await ws.send(json.dumps({"type": "end"}))
            self.assertEqual([json.loads(m) async for m in ws], [{"type": "done"}])

    async def test_bad_keywords_message_is_an_error_and_the_connection_stays_open(self):
        async with connect(self.url(keywords="अस्पताल")) as ws:
            await recv(ws)
            bad = [{"type": "keywords", "keywords": "अस्पताल"}, {"type": "keywords", "keywords": ["क"] * 201},
                   {"type": "keywords", "keywords": ["क" * 61]}, {"type": "keywords", "keywords": [""]},
                   {"type": "keywords", "keywords": ["   "]}, {"type": "keywords", "keywords": ["क", 5]},
                   {"type": "keywords", "keywords": None}, {"type": "keywords"}]
            for msg in bad:
                await ws.send(json.dumps(msg))
                reply = await recv(ws)
                self.assertEqual(reply["type"], "error", msg)
                self.assertTrue(reply["message"])
            # the list from the URL is still in force: it was never replaced
            await stream(ws, speak(PHRASE_B, 16000), 16000)
            final = (await read_until(ws, "final"))[-1]
            self.assertEqual([k["keyword"] for k in final["keywords"]], ["अस्पताल"])
            await ws.send(json.dumps({"type": "keywords", "keywords": ["क" * 12 + " ख" * 2] * 50}))   # the limits themselves are allowed
            self.assertEqual(await recv(ws), {"type": "keywords_set", "count": 50})

    async def test_other_text_messages_are_still_an_error(self):
        async with connect(self.url()) as ws:
            await recv(ws)
            for text in ('{"type": "hello"}', "not json", "[1, 2]", '{"keywords": ["क"]}', "5"):
                await ws.send(text)
                self.assertEqual(await recv(ws), {"type": "error", "message": 'text messages must be {"type": "end"} or {"type": "keywords", ...}'}, text)

    async def test_bad_options_are_rejected_at_connect(self):
        for query in ({"numbers": "words"}, {"numbers": "digit"}, {"keywords": ",".join(["क"] * 101)}, {"keywords": "अस्पताल,,डॉक्टर"},
                      {"keywords": "क" * 41}, {"keywords": ","}, {"keywords": "क ख ग घ"}, {"keyword_threshold": "0.6"},
                      {"keyword_threshold": "-0.1"},
                      {"keyword_threshold": "abc"}, {"code_digits": "11"}, {"numbers": "digits", "code_digits": "3"},
                      {"numbers": "digits", "code_digits": "31"}, {"numbers": "digits", "code_digits": "x"}, {"sample_rate": 100}):   # the last one is an old option, for comparison
            with self.subTest(query=query):
                async with connect(self.url(**query)) as ws:
                    reply = await recv(ws)
                    self.assertEqual(reply["type"], "error")
                    self.assertTrue(reply["message"])
                    with self.assertRaises(ConnectionClosed) as cm:
                        await asyncio.wait_for(ws.recv(), 10)
                    self.assertEqual(cm.exception.rcvd.code, 1008)

    async def test_the_limits_are_accepted_at_connect(self):
        for query in ({"keywords": ",".join(["क"] * 100)}, {"keywords": "क" * 40}, {"keywords": "क ख ग"}, {"keyword_threshold": "0"},
                      {"keyword_threshold": "0.5"}, {"numbers": "digits", "code_digits": "4"}, {"numbers": "digits", "code_digits": "30"}):
            with self.subTest(query=query):
                async with connect(self.url(**query)) as ws:
                    self.assertEqual((await recv(ws))["type"], "ready")
                    await ws.send(json.dumps({"type": "end"}))
                    self.assertEqual(await recv(ws), {"type": "done"})

    async def test_audio_is_read_while_a_phrase_is_processed(self):
        # The server must keep reading a client's audio (and its keepalive replies) while an earlier phrase is still being
        # processed. Slow keyword matching down to 3 s: speech_started for phrase B must arrive before the final of phrase A.
        real = server.postprocess
        server.postprocess = lambda *a: (__import__("time").sleep(3), real(*a))[1]
        try:
            async with connect(self.url(keywords="डॉक्टर")) as ws:
                await recv(ws)
                await stream(ws, speak(PHRASE_A, 16000), 16000)
                await stream(ws, speak(PHRASE_B, 16000), 16000)
                await ws.send(json.dumps({"type": "end"}))
                kinds = [m["type"] for m in await read_until(ws, "done")]
        finally:
            server.postprocess = real
        self.assertEqual(kinds.count("final"), 2, kinds)
        self.assertLess(kinds.index("speech_started", kinds.index("speech_started") + 1), kinds.index("final"), kinds)


if __name__ == "__main__":
    unittest.main(verbosity=2)
