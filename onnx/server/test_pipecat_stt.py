"""pipecat_stt.py inside real Pipecat pipelines, against the real server. No pytest needed:

    pip install shruti-onnx websockets -r requirements-pipecat.txt
    python -I test_pipecat_stt.py

The server runs in this process on a free port. The speech is the macOS Hindi voice Lekha, played into the pipeline in real
time as a microphone would. Skipped when Pipecat, `say`, `afconvert` or the Lekha voice is missing.
"""
import asyncio
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
import wave

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import server  # noqa: E402
from websockets.asyncio.server import serve  # noqa: E402

try:
    import pipecat_stt  # noqa: E402
    from pipecat.audio.vad.silero import SileroVADAnalyzer
    from pipecat.frames.frames import EndFrame, ErrorFrame, InputAudioRawFrame, TranscriptionFrame
    from pipecat.pipeline.pipeline import Pipeline
    from pipecat.pipeline.worker import PipelineParams, PipelineWorker
    from pipecat.processors.aggregators.llm_context import LLMContext
    from pipecat.processors.aggregators.llm_response_universal import LLMContextAggregatorPair, LLMUserAggregatorParams
    from pipecat.processors.frame_processor import FrameProcessor
    from pipecat.transcriptions.language import Language
    from pipecat.workers.runner import WorkerRunner
except ImportError:
    pipecat_stt = None
    FrameProcessor = object

PHRASE_A = "मुझे कल सुबह दस बजे डॉक्टर से मिलना है"
PHRASE_B = "मुझे सोमवार सुबह नौ बजे अस्पताल पहुँचना है"
SERVER = None
AUDIO = {}   # (spoken text, rate) -> 16-bit mono PCM


def setUpModule():
    global SERVER
    if pipecat_stt is None:
        raise unittest.SkipTest("pipecat is not installed")
    if not (shutil.which("say") and shutil.which("afconvert")):
        raise unittest.SkipTest("macOS say / afconvert not found")
    if "Lekha" not in subprocess.run(["say", "-v", "?"], capture_output=True, text=True).stdout:
        raise unittest.SkipTest("the macOS Hindi voice Lekha is not installed")
    for text, rate in ((PHRASE_A, 16000), (PHRASE_A, 8000), (PHRASE_A, 48000), (PHRASE_B, 16000)):
        speak(text, rate)
    SERVER = server.Server(["hindi"], "4bit", 2, 2)


def speak(text, rate):
    if (text, rate) not in AUDIO:
        with tempfile.TemporaryDirectory() as d:
            aiff, wav = os.path.join(d, "a.aiff"), os.path.join(d, "a.wav")
            subprocess.run(["say", "-v", "Lekha", "-o", aiff, text], check=True)
            subprocess.run(["afconvert", "-f", "WAVE", "-d", f"LEI16@{rate}", "-c", "1", aiff, wav], check=True)
            with wave.open(wav) as w:
                AUDIO[text, rate] = w.readframes(w.getnframes())
    return AUDIO[text, rate]


def silence(seconds, rate):
    return bytes(int(seconds * rate) * 2)


class Keep(FrameProcessor):
    """Remembers the frames the tests look at, in the order they pass."""

    def __init__(self):
        super().__init__()
        self.frames = []

    async def process_frame(self, frame, direction):
        await super().process_frame(frame, direction)
        if isinstance(frame, (TranscriptionFrame, ErrorFrame, EndFrame)):
            self.frames.append(frame)
        await self.push_frame(frame, direction)

    def texts(self):
        return [f.text for f in self.frames if isinstance(f, TranscriptionFrame)]


class Pipecat(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.connections, self.paths = [], []
        self.srv = await serve(self.handle, "127.0.0.1", 0)
        self.port = self.srv.sockets[0].getsockname()[1]
        self.url = f"ws://127.0.0.1:{self.port}/"
        self.addAsyncCleanup(self.stop)

    async def handle(self, ws):
        self.connections.append(ws)
        self.paths.append(ws.request.path)
        await SERVER.handle(ws)

    async def stop(self):
        self.srv.close()
        await self.srv.wait_closed()

    async def run_pipeline(self, play, rate=16000, options=None, after_stt=()):
        """upstream -> ShrutiSTTService -> after_stt -> downstream. `play` is given a function that feeds audio."""
        upstream, downstream = Keep(), Keep()   # errors travel upstream, text and the end downstream
        stt = pipecat_stt.ShrutiSTTService(url=self.url, options=options)
        worker = PipelineWorker(Pipeline([upstream, stt, *after_stt, downstream]), params=PipelineParams(audio_in_sample_rate=rate),
                                enable_rtvi=False)

        async def feed(pcm):   # 20 ms every 20 ms
            step = rate // 50 * 2
            loop = asyncio.get_running_loop()
            due = loop.time()
            for i in range(0, len(pcm), step):
                await worker.queue_frame(InputAudioRawFrame(audio=pcm[i:i + step], sample_rate=rate, num_channels=1))
                due += 0.02
                await asyncio.sleep(max(0, due - loop.time()))

        async def drive():
            await play(feed)
            await worker.queue_frame(EndFrame())

        runner = WorkerRunner(handle_sigint=False)
        await runner.add_workers(worker)
        await asyncio.wait_for(asyncio.gather(runner.run(), drive()), 90)
        return upstream, downstream

    async def test_two_phrases_arrive_and_the_last_one_before_the_end(self):
        async def play(feed):   # no silence after the second phrase: only the "end" message can finish it
            await feed(speak(PHRASE_A, 16000) + silence(1.5, 16000) + speak(PHRASE_B, 16000))

        upstream, downstream = await self.run_pipeline(play)
        self.assertEqual([type(f).__name__ for f in downstream.frames], ["TranscriptionFrame", "TranscriptionFrame", "EndFrame"])
        first, second = downstream.frames[:2]
        self.assertIn("डॉक्टर", first.text)
        self.assertIn("अस्पताल", second.text)
        self.assertEqual((first.language, first.result["type"]), (Language.HI, "final"))
        self.assertEqual([f for f in upstream.frames if isinstance(f, ErrorFrame)], [])
        self.assertEqual(len(self.connections), 1)

    async def test_audio_goes_at_the_pipelines_own_rate(self):
        for rate in (8000, 48000):
            with self.subTest(rate=rate):
                async def play(feed):
                    await feed(speak(PHRASE_A, rate) + silence(1.0, rate))

                _, downstream = await self.run_pipeline(play, rate=rate)
                self.assertEqual(len(downstream.texts()), 1, downstream.texts())
                self.assertIn("डॉक्टर", downstream.texts()[0])
                self.assertIn(f"sample_rate={rate}", self.paths[-1])

    async def test_server_options(self):
        async def play(feed):
            await feed(speak(PHRASE_A, 16000) + silence(1.0, 16000))

        _, downstream = await self.run_pipeline(play, options={"numbers": "digits", "keywords": "डाक्टर,अस्पताल"})
        [frame] = [f for f in downstream.frames if isinstance(f, TranscriptionFrame)]
        self.assertRegex(frame.text, r"(^|\s)10(\s|$)")
        self.assertIn("दस", frame.result["spoken_text"])
        self.assertEqual([k["keyword"] for k in frame.result["keywords"]], ["डाक्टर"])

    async def test_refused_options_are_an_error_and_are_not_retried(self):
        async def play(feed):
            await feed(silence(1.0, 16000))

        upstream, downstream = await self.run_pipeline(play, options={"lang": "tamil"})
        errors = [f.error for f in upstream.frames if isinstance(f, ErrorFrame)]
        self.assertTrue(errors and "is not loaded" in errors[0], errors)
        self.assertEqual((len(self.connections), downstream.texts()), (1, []))

    async def test_a_lost_connection_is_opened_again(self):
        async def play(feed):
            await feed(silence(0.5, 16000))
            await self.connections[0].close(1011, "going away for a test")
            for _ in range(100):
                if len(self.connections) > 1:
                    break
                await feed(silence(0.1, 16000))
            await feed(silence(0.5, 16000) + speak(PHRASE_A, 16000) + silence(1.0, 16000))

        _, downstream = await self.run_pipeline(play)
        self.assertEqual(len(self.connections), 2)
        self.assertEqual(len(downstream.texts()), 1, downstream.texts())
        self.assertIn("डॉक्टर", downstream.texts()[0])

    async def test_a_server_that_starts_a_little_late_is_found(self):
        await self.stop()   # nothing is listening when the pipeline starts

        async def play(feed):
            await feed(silence(0.5, 16000))
            self.srv = await serve(self.handle, "127.0.0.1", self.port)
            for _ in range(150):
                if self.connections:
                    break
                await feed(silence(0.1, 16000))
            await feed(silence(0.5, 16000) + speak(PHRASE_A, 16000) + silence(1.0, 16000))

        _, downstream = await self.run_pipeline(play)
        self.assertEqual(len(self.connections), 1)
        self.assertEqual(len(downstream.texts()), 1, downstream.texts())
        self.assertIn("डॉक्टर", downstream.texts()[0])

    async def test_pipecats_turn_detection_gets_the_text(self):
        """As in a voice agent: Pipecat's VAD and its default turn strategies after the service."""
        turns = []
        user = LLMContextAggregatorPair(LLMContext(), user_params=LLMUserAggregatorParams(vad_analyzer=SileroVADAnalyzer())).user()

        @user.event_handler("on_user_turn_stopped")
        async def on_user_turn_stopped(aggregator, strategy, message):
            turns.append(message.content)

        async def play(feed):
            await feed(silence(0.5, 16000) + speak(PHRASE_A, 16000) + silence(3.5, 16000) + speak(PHRASE_B, 16000) + silence(3.5, 16000))

        _, downstream = await self.run_pipeline(play, after_stt=[user, Keep()])
        self.assertEqual(len(turns), 2, turns)
        self.assertIn("डॉक्टर", turns[0])
        self.assertIn("अस्पताल", turns[1])


if __name__ == "__main__":
    unittest.main(verbosity=2)
