"""demo.html in a real headless Chromium, with a WAV file as the microphone, against the real server. No pytest needed:

    pip install playwright && playwright install chromium
    ~/shruti/onnx/server/.venv/bin/python -I test_demo.py

The speech is the macOS Hindi voice Lekha played in as a fake microphone, not a person at a real one. Skipped when
Playwright, `say`, `afconvert` or the Lekha voice is missing.
"""
import asyncio
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import server  # noqa: E402
from websockets.asyncio.server import serve  # noqa: E402

try:
    from playwright.async_api import async_playwright
except ImportError:
    async_playwright = None

PAGE = pathlib.Path(__file__).resolve().with_name("demo.html").as_uri()   # opened from disk, the strictest case
SPOKEN = ("[[slnc 2000]] मुझे कल सुबह दस बजे डॉक्टर से मिलना है "
          "[[slnc 1500]] मुझे सोमवार सुबह नौ बजे अस्पताल पहुँचना है [[slnc 2000]]")
SERVER = WAV = None


def setUpModule():
    global SERVER, WAV
    if async_playwright is None:
        raise unittest.SkipTest("playwright is not installed")
    if not (shutil.which("say") and shutil.which("afconvert")):
        raise unittest.SkipTest("macOS say / afconvert not found")
    if "Lekha" not in subprocess.run(["say", "-v", "?"], capture_output=True, text=True).stdout:
        raise unittest.SkipTest("the macOS Hindi voice Lekha is not installed")
    folder = tempfile.TemporaryDirectory()
    unittest.addModuleCleanup(folder.cleanup)
    aiff, WAV = os.path.join(folder.name, "mic.aiff"), os.path.join(folder.name, "mic.wav")
    subprocess.run(["say", "-v", "Lekha", "-o", aiff, SPOKEN], check=True)
    subprocess.run(["afconvert", "-f", "WAVE", "-d", "LEI16@48000", "-c", "1", aiff, WAV], check=True)
    SERVER = server.Server(["hindi"], "4bit", 2, 2)


class Demo(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.srv = await serve(SERVER.handle, "127.0.0.1", 0)
        self.address = f"ws://127.0.0.1:{self.srv.sockets[0].getsockname()[1]}/"
        self.playwright = await async_playwright().start()
        self.addAsyncCleanup(self.stop)

    async def stop(self):
        await self.playwright.stop()   # closes the browser too
        self.srv.close()
        await self.srv.wait_closed()

    async def open(self, query="", microphone="--use-fake-ui-for-media-stream"):
        """The page in a new browser, `microphone` being the flag that allows or refuses it."""
        browser = await self.playwright.chromium.launch(channel="chromium", args=[
            microphone, "--use-fake-device-for-media-stream", f"--use-file-for-fake-audio-capture={WAV}%noloop"])
        page = await browser.new_page()
        self.errors, self.sockets = [], []
        page.on("pageerror", lambda e: self.errors.append(str(e)))
        page.on("websocket", lambda ws: self.sockets.append(ws.url))
        await page.goto(PAGE)
        await page.fill("#url", self.address + query)
        return page

    async def status_is(self, page, text):
        await page.wait_for_function("text => document.querySelector('#status').textContent.includes(text)", arg=text, timeout=60000)

    async def lines(self, page, count):
        await page.wait_for_function("n => document.querySelectorAll('#text li').length >= n", arg=count, timeout=60000)
        return await page.locator("#text li").all_inner_texts()

    async def test_speech_appears_as_text_and_stop_finishes(self):
        page = await self.open("?numbers=digits&keywords=अस्पताल")
        await page.click("#button")
        first, second = await self.lines(page, 2)
        self.assertRegex(first, r"10 बजे डॉक्टर")
        self.assertRegex(second, r"9 बजे अस्पताल.*\[अस्पताल\]")
        await page.click("#button")
        await self.status_is(page, "stopped")
        self.assertEqual(await page.inner_text("#button"), "Start")
        self.assertIn("sample_rate=16000", self.sockets[0])
        self.assertEqual(self.errors, [])

    async def test_a_refused_option_shows_the_server_message(self):
        page = await self.open("?lang=tamil")
        await page.click("#button")
        await self.status_is(page, "is not loaded")
        await page.wait_for_function("document.querySelector('#button').textContent === 'Start'")
        self.assertEqual(self.errors, [])

    async def test_no_server(self):
        page = await self.open()
        await page.fill("#url", "ws://127.0.0.1:1/")
        await page.click("#button")
        await self.status_is(page, "could not reach the server")
        self.assertTrue(await page.is_enabled("#button"))

    async def test_the_server_stopping_is_shown(self):
        page = await self.open()
        await page.click("#button")
        await self.status_is(page, "listening")
        self.srv.close()
        await self.status_is(page, "connection was lost")
        self.assertEqual(await page.inner_text("#button"), "Start")

    async def test_a_refused_microphone_is_shown(self):
        page = await self.open(microphone="--deny-permission-prompts")
        await page.click("#button")
        await self.status_is(page, "Permission denied")
        self.assertEqual(await page.inner_text("#button"), "Start")
        self.assertTrue(await page.is_enabled("#button"))
        self.assertEqual(self.sockets, [])   # the server was never contacted


if __name__ == "__main__":
    unittest.main(verbosity=2)
