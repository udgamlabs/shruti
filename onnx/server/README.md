# Shruti over a WebSocket

A small server for live audio: a phone call, a voice agent or a microphone streams audio in, and the text of each phrase
comes back after the speaker pauses. It runs the `shruti-onnx` package on your own machine, with no key and no cloud.

```bash
pip install shruti-onnx websockets
python server.py --lang hindi            # several: --lang hindi,tamil
python client.py clip.wav                # streams a WAV file as if it were live, prints what comes back
```

The first run downloads the model (32 MB) from Hugging Face and `silero_vad.onnx` (the voice-activity detector the C++
sample uses), and checks the detector's SHA-256.

## Protocol

Connect to `ws://127.0.0.1:8765/?lang=hindi&sample_rate=16000`.

| Option | Meaning | Default |
|---|---|---|
| `lang` | which loaded model | the first `--lang` |
| `sample_rate` | rate of the audio you send, 8000 to 48000 | 16000 |
| `language` | `en` for speech that is all English; leave it out to detect | detect |
| `silence_ms` | how long a pause ends a phrase, 100 to 5000 | 500 |

Send binary frames of 16-bit little-endian PCM, mono, of any size. Send the text `{"type": "end"}` when the audio ends:
the server transcribes what is left, replies `done` and closes.

You receive JSON:

```json
{"type": "ready", "lang": "hi", "sample_rate": 16000}
{"type": "speech_started", "start": 0.31}
{"type": "final", "text": "मुझे कल सुबह दस बजे अपॉन्टमेंट चाहिए", "language": "hi", "start": 3.1, "end": 6.28, "latency_ms": 171}
{"type": "done"}
{"type": "error", "message": "..."}
```

`start` and `end` are seconds of audio since the connection opened. `latency_ms` is the time from the end of the pause to
the text. `speech_started` comes as soon as speech is heard, before any text, so an agent can stop talking when the caller
does.

## How it works

Each connection runs the audio through Silero VAD in 32 ms steps. A phrase starts when speech is heard and ends after
`silence_ms` of quiet, or at 28 s, under the model's 30 s window. The phrase, with 0.2 s of audio kept on each side, goes
to Shruti, and its text is sent back. Phrases under 0.25 s are dropped. Transcription runs in a thread pool
(`--workers`, default 2) shared by all connections, so the server keeps reading audio meanwhile.

## Tested

On a Mac (Apple silicon), Hindi 4-bit build, with clips made by the macOS Hindi voice:

- Text arrives about 0.6 s after the speaker stops: the 500 ms pause, then 0.1 to 0.2 s to transcribe.
- 8 kHz audio gives the same text as 16 kHz on the test clips.
- 5 s of digital silence and 5 s of faint hiss give no text.
- 31 s of speech with no pause is cut at 28.0 s, and the second phrase starts at 28.0 s.
- Four connections at once, real time: all correct; with 2 workers, two of them waited 0.27 to 0.44 s for their text.

## Limits

- **Text after the pause, not word by word.** There are no partial results while someone is speaking.
- **One phrase at a time per connection.** Fine for live audio; a client that sends a long file at once waits for each
  phrase in turn.
- **No authentication or TLS.** It listens on 127.0.0.1 by default. Put it behind a proxy with TLS before exposing it.
- **Not tested:** real phone calls, real microphones, noise, other languages, Linux and Windows, and more than four
  connections.
- The model's own limits apply: see [../docs/limits.md](../docs/limits.md).
