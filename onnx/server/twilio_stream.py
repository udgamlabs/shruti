"""Phone calls from Twilio Media Streams: makes one stream look like a client of the server's own protocol.

Twilio's <Stream url="wss://your.host/twilio"> sends JSON text messages: "connected", "start", then "media" holding base64
8 kHz mu-law audio, then "stop". Call turns them into what Server.handle already reads (16-bit PCM frames, then
{"type": "end"}). The options come from "start".customParameters, because a <Stream> URL cannot carry a query string.
Nothing is sent back to Twilio, which does not accept our messages: they are printed instead, one JSON line each.
Format: https://www.twilio.com/docs/voice/media-streams/websocket-messages
"""
import base64
import json
from types import SimpleNamespace
from urllib.parse import urlencode

import numpy as np
from websockets.exceptions import ConnectionClosed

PATH = "/twilio"
RATE = 8000   # Twilio Media Streams audio is always 8 kHz mono mu-law


def _ulaw_table():
    """G.711 mu-law byte -> 16-bit sample. (The standard library's audioop is gone from Python 3.13.)"""
    u = ~np.arange(256) & 0xFF
    magnitude = ((((u & 0x0F) << 3) + 0x84) << ((u >> 4) & 7)) - 0x84
    return np.where(u & 0x80, -magnitude, magnitude).astype("<i2")


ULAW = _ulaw_table()


class Call:
    """One Media Stream. Has the parts of a websockets connection that Server.handle uses."""

    def __init__(self, ws, start):
        self.ws = ws
        self.ids = {"callSid": start["start"]["callSid"], "streamSid": start["streamSid"]}
        params = {**start["start"].get("customParameters", {}), "sample_rate": RATE}
        self.request = SimpleNamespace(path="/?" + urlencode(params))

    async def __aiter__(self):
        try:
            async for msg in self.ws:
                data = json.loads(msg)
                if data["event"] == "stop":
                    break
                # only the caller's side: with track="both_tracks", mixing the two would garble both
                if data["event"] == "media" and data["media"]["track"] == "inbound":
                    yield ULAW[np.frombuffer(base64.b64decode(data["media"]["payload"]), np.uint8)].tobytes()
        except ConnectionClosed:
            pass
        yield '{"type": "end"}'   # also when the connection drops without "stop", so the last phrase is not lost

    async def send(self, text):
        print(json.dumps({**self.ids, **json.loads(text)}, ensure_ascii=False), flush=True)

    async def close(self, *args):
        await self.ws.close(*args)


async def accept(ws):
    """Wait for Twilio's "start" message -> a Call, or None if the connection ends first."""
    async for msg in ws:
        data = json.loads(msg)
        if data["event"] == "start":
            return Call(ws, data)
    return None
