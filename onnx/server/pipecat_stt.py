"""Shruti as a Pipecat speech-to-text service: a client of server.py. An example, for Pipecat 1.18.

    python server.py --lang hindi                 # in one terminal, with the server's own packages
    pip install -r requirements-pipecat.txt       # in the voice agent's environment
    python pipecat_stt.py clip.wav                # a minimal pipeline: a WAV file -> Shruti -> printed text

In a voice agent, put ShrutiSTTService() where any speech-to-text service goes: after transport.input() and before the
user context aggregator. Each phrase arrives as one TranscriptionFrame after a pause (there are no interim results), and
frame.result is the server's whole message (with "spoken_text" and "keywords" when those options are on). Turn taking and
interruptions stay with Pipecat's own VAD; the server's "speech_started" is not used.

Audio is sent at the pipeline's input rate and the server converts it. For phone calls set audio_in_sample_rate=8000:
phone audio upsampled to 16 kHz before it reaches the server is recognised worse.
"""
import asyncio
import json
import sys
import wave
from urllib.parse import urlencode

from loguru import logger
from pipecat.frames.frames import EndFrame, Frame, InputAudioRawFrame, TranscriptionFrame
from pipecat.pipeline.pipeline import Pipeline
from pipecat.pipeline.worker import PipelineParams, PipelineWorker
from pipecat.processors.frame_processor import FrameDirection, FrameProcessor
from pipecat.services.settings import STTSettings
from pipecat.services.stt_service import WebsocketSTTService
from pipecat.transcriptions.language import Language
from pipecat.utils.time import time_now_iso8601
from pipecat.workers.runner import WorkerRunner
from websockets.exceptions import ConnectionClosed
from websockets.protocol import State


class ShrutiSTTService(WebsocketSTTService):
    """options: the server's URL options as a dict, for example {"numbers": "digits", "keywords": "डॉक्टर,टिकट"}."""

    def __init__(self, *, url="ws://127.0.0.1:8765/", options=None, **kwargs):
        options = options or {}
        # How long after speech ends the text is here: the pause the server waits for, then the transcription. Pipecat's
        # turn detection uses this. Measure your own machine and pass ttfs_p99_latency if it is slower.
        kwargs.setdefault("ttfs_p99_latency", int(options.get("silence_ms", 500)) / 1000 + 0.5)
        super().__init__(settings=STTSettings(model=None, language=None), **kwargs)
        self._url, self._options = url, options
        self._receive_task = None
        self._done = asyncio.Event()

    def can_generate_metrics(self):
        return True

    async def setup(self, setup):
        await super().setup(setup)
        await self._connect()

    async def stop(self, frame: EndFrame):
        """Ask for what the server still holds and wait for it, so the last phrase comes before the end of the pipeline."""
        if self._websocket and self._websocket.state is State.OPEN:
            self._disconnecting = True   # the server closes after "done": not a connection to open again
            try:
                await self._websocket.send(json.dumps({"type": "end"}))
                await asyncio.wait_for(self._done.wait(), 15)
            except (ConnectionClosed, TimeoutError) as e:
                logger.warning(f"{self}: the last text may be missing: {e!r}")
        await super().stop(frame)   # disconnects

    async def run_stt(self, audio: bytes):
        if self._websocket and self._websocket.state is State.OPEN:
            try:
                await self._websocket.send(audio)
            except ConnectionClosed:
                pass   # the receive loop sees it too, and connects again
        yield None     # text arrives in _receive_messages

    async def _connect(self):
        await super()._connect()
        await self._connect_websocket()
        # Also when the server is down: the receive loop then tries again. Not when it refused the options.
        if not self._receive_task and self.is_usable:
            self._receive_task = self.create_task(self._receive_task_handler(self._report_error))

    async def _disconnect(self):
        await super()._disconnect()
        if self._receive_task:
            await self.cancel_task(self._receive_task)
            self._receive_task = None
        await self._disconnect_websocket()

    async def _connect_websocket(self):
        try:
            query = urlencode({**self._options, "sample_rate": self.send_sample_rate})   # known only after setup()
            ws = await self._websocket_connect(f"{self._url}?{query}")
            first = json.loads(await ws.recv())
            if first["type"] != "ready":   # the server refused the options: trying again cannot help
                await self.push_error(f"{self}: the Shruti server says: {first.get('message')}", force_treat_as_permanent=True)
                await ws.close()
                return
            self._websocket = ws
            await self._call_event_handler("on_connected")
        except Exception as e:
            await self.push_error(f"{self}: cannot connect to the Shruti server: {e}", exception=e)

    async def _disconnect_websocket(self):
        if self._websocket:
            await self._websocket.close()
            self._websocket = None
            await self._call_event_handler("on_disconnected")

    async def _receive_messages(self):
        if not self._websocket:
            raise ConnectionError("not connected")
        async for message in self._websocket:
            m = json.loads(message)
            if m["type"] == "final":
                await self.push_frame(TranscriptionFrame(m["text"], self._user_id, time_now_iso8601(),
                                                         language=Language(m["language"]), result=m))
            elif m["type"] == "done":
                self._done.set()
            elif m["type"] == "error":
                await self.push_error(f"{self}: the Shruti server says: {m['message']}")


class Print(FrameProcessor):
    async def process_frame(self, frame: Frame, direction: FrameDirection):
        await super().process_frame(frame, direction)
        if isinstance(frame, TranscriptionFrame):
            print(f"[{frame.language}] {frame.text}", flush=True)
        await self.push_frame(frame, direction)


async def main(path):
    with wave.open(path, "rb") as w:
        if (w.getnchannels(), w.getsampwidth()) != (1, 2):
            sys.exit("a 16-bit mono WAV file, please")
        rate, pcm = w.getframerate(), w.readframes(w.getnframes())
    worker = PipelineWorker(Pipeline([ShrutiSTTService(), Print()]), params=PipelineParams(audio_in_sample_rate=rate),
                            enable_rtvi=False)

    async def play():   # like a microphone: 20 ms of audio every 20 ms
        step = rate // 50 * 2
        for i in range(0, len(pcm), step):
            await worker.queue_frame(InputAudioRawFrame(audio=pcm[i:i + step], sample_rate=rate, num_channels=1))
            await asyncio.sleep(0.02)
        await worker.queue_frame(EndFrame())

    runner = WorkerRunner()
    await runner.add_workers(worker)
    await asyncio.gather(runner.run(), play())


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("usage: python pipecat_stt.py clip.wav")
    asyncio.run(main(sys.argv[1]))
