# Shruti over a WebSocket

**This is an example, not a production service: it has no authentication and no TLS.** It listens on `127.0.0.1` by
default. Do not open it to a network without putting your own protection in front of it.

A small server for live audio: a phone call, a voice agent or a microphone streams audio in, and the text of each phrase
comes back after the speaker pauses. It runs the `shruti-onnx` package on your own machine, with no key and no cloud.

```bash
pip install shruti-onnx websockets
python server.py --lang hindi            # several: --lang hindi,tamil
python client.py clip.wav                # streams a WAV file as if it were live, prints what comes back
```

The first run downloads the model (32 MB) from Hugging Face and the voice-activity detector
([Silero VAD](https://github.com/snakers4/silero-vad) v6.3, 1.3 MB, MIT licence), and checks the detector's SHA-256.

## Protocol

Connect to `ws://127.0.0.1:8765/?lang=hindi&sample_rate=16000`.

| Option | Meaning | Default |
|---|---|---|
| `lang` | which loaded model | the first `--lang` |
| `sample_rate` | rate of the audio you send, 8000 to 48000 | 16000 |
| `language` | `en` for speech that is all English; leave it out to detect | detect |
| `silence_ms` | how long a pause ends a phrase, 100 to 5000 | 500 |
| `numbers` | `digits`: spoken numbers come back as digits. Hindi and Telugu models only | off (words) |
| `code_digits` | with `numbers=digits`: 4 to 30, how many digits a code has, its last digit being a check digit. Each `final` then has `codes` (see [Codes with a check digit](#codes-with-a-check-digit)) | off |
| `keywords` | words to look for, comma-separated and URL-encoded: at most 100, each 1 to 40 characters and 1 to 3 words, 150 words in all | none |
| `keyword_threshold` | how far a heard word may be from a keyword, 0 to 0.5; lower is stricter | 0.165 |

Send binary frames of 16-bit little-endian PCM, mono, of any size. Send the text `{"type": "end"}` when the audio ends:
the server transcribes what is left, replies `done` and closes. Send `{"type": "keywords", "keywords": ["a", "b"]}` at any
time to replace the keyword list (see [Keywords](#keywords)). Any other text message is an error.

Send audio at the rate it was recorded (phone audio as `sample_rate=8000`); the server converts it to 16 kHz by linear
interpolation.

You receive JSON:

```json
{"type": "ready", "lang": "hi", "sample_rate": 16000}
{"type": "speech_started", "start": 0.31}
{"type": "final", "text": "मुझे कल सुबह दस बजे अपॉन्टमेंट चाहिए", "language": "hi", "start": 3.1, "end": 6.28, "latency_ms": 171}
{"type": "keywords_set", "count": 3}
{"type": "done"}
{"type": "error", "message": "..."}
```

`start` and `end` are seconds of audio since the connection opened. `latency_ms` is the time from the end of the pause to
the text. `speech_started` comes as soon as speech is heard, before any text, so an agent can stop talking when the caller
does.

## How it works

Each connection runs the audio through Silero VAD v6.3 in 32 ms steps. A phrase starts when speech is heard and ends after
`silence_ms` of quiet, or at 28 s, under the model's 30 s window. The phrase, with 0.2 s of audio kept on each side, goes
to Shruti, and its text is sent back. Phrases under 0.25 s are dropped. Each connection queues its phrases (up to 16)
for a task of its own, so the server keeps reading that connection's audio, and its replies to keepalive pings, while a
phrase is transcribed. Transcription runs in a thread pool (`--workers`, default 2) shared by all connections; numbers and
keywords run in a separate one-thread pool, so they never hold up transcription.

## Numbers as digits

`numbers=digits` turns spoken numbers into digits. Shruti writes numbers as words; this is the step that makes them digits.

```json
{"type": "final", "text": "मुझे कल सुबह 10 बजे डॉक्टर से मिलना है", "language": "hi", "start": 0.0, "end": 2.93, "latency_ms": 173,
 "spoken_text": "मुझे कल सुबह दस बजे डॉक्टर से मिलना है"}
```

`text` has the digits. `spoken_text` is exactly what Shruti wrote. Everything that is not a number is left alone.

- It works for the Hindi and Telugu models. On any other model, `numbers=digits` is refused when you connect, like any
  other bad option: an `error` message, then the connection closes with code 1008.
- The grammar is the Indian place-value one: `पाँच सौ बीस` is 520, `ढाई लाख` is 250000, `ग्यारह पैंतीस बजे` is 11:35,
  and three or more digit words in a row (`नौ आठ सात ...`) are one number, for phone numbers and codes.
- A lone `एक` or `ఒక` becomes a digit only next to a measure word, a month, `बजे`, or inside a bigger number (`एक बार`
  stays). A lone `दो` stays a word when it looks like the verb "give" (`मुझे दो`).
- It converts what Shruti wrote. If Shruti mishears an ordinary word as a number word, the digit is wrong too: in a real
  clip it wrote `बीस` where the speaker said `श्रद्धांजलि`. Compare with `spoken_text` when it matters.
- Shruti sometimes writes digits itself (we saw `7000` and `5 बजे` on test clips). Those stay as they are.

## Codes with a check digit

Shruti sometimes hears a digit wrong or loses one. For an order number or a phone number that is worse than no answer: the
agent carries on with a wrong number. A check digit lets the server say whether a code was heard right, so the agent can ask
again.

`code_digits=11` (together with `numbers=digits`) says that your codes have 11 digits and the last one is a check digit.
Every `final` then has `codes`:

```json
{"type": "final", "text": "मेरा कोड 98765432103 है", "language": "hi", "start": 0.0, "end": 4.2, "latency_ms": 160,
 "spoken_text": "मेरा कोड नौ आठ सात छह पाँच चार तीन दो एक शून्य तीन है",
 "codes": [{"digits": "98765432103", "valid": true}]}
```

`codes` has one entry for each run of 4 or more digits in `text`, in order, and is `[]` when there is none. `valid` is true
only when the run has exactly `code_digits` digits and ends on its check digit. When it is false, `digits` is what was
heard, so the agent can say what it caught ("I heard 3915284608, one digit short") and ask again.

Make your codes with `check_digit.py`: `python check_digit.py 9876543210` prints `98765432103`, the code with its check digit
added. It is Damm's check digit ([Wikipedia](https://en.wikipedia.org/wiki/Damm_algorithm)): it catches every single wrong
digit and every swap of two neighbouring digits, and it needs no letters or other tables. Random mistakes of two or more
digits get through about 1 time in 10 (11% for two wrong digits, 10% for three, in 100,000 simulated each).

- **A code must be read as digits.** `numbers=digits` joins digit words with only spaces between them into one run. If Shruti
  writes a comma or a full stop between two digit words, the run is split in two and neither half is valid: the safe
  direction, but the caller is asked again.
- **A long pause inside the code splits it.** A pause longer than `silence_ms` ends the phrase, and each phrase is checked on
  its own. Raise `silence_ms` for callers who read a code in groups.
- **Any run of 4 or more digits is in `codes`**, a price or `दस लाख` (1000000) too, with `valid` false. Read `codes` only when
  you asked the caller for a code.
- **Valid is not proof.** It means the length is right and the check digit fits.
- It works on digits whatever the language; it was only tried with Hindi speech.

## Keywords

Give the server a list of words you care about (a product, a name, a drug). Each `final` then says which of them were
said, even if Shruti spelled the word a little differently.

```
ws://127.0.0.1:8765/?lang=hindi&keywords=%E0%A4%A1%E0%A4%BE%E0%A4%95%E0%A5%8D%E0%A4%9F%E0%A4%B0
```
```json
{"type": "final", "text": "मुझे कल सुबह दस बजे डॉक्टर से मिलना है", "language": "hi", "start": 0.0, "end": 2.93, "latency_ms": 173,
 "keywords": [{"keyword": "डाक्टर", "heard": "डॉक्टर", "score": 0.137}]}
```

| Field | Meaning |
|---|---|
| `keyword` | the keyword as you gave it (spaces at the ends removed) |
| `heard` | the word or words in the phrase, as Shruti wrote them |
| `score` | how far `heard` is from `keyword`: 0 is the same word, bigger is further. Lower is closer |

The list is empty (`"keywords": []`) when nothing matched, and the field is missing when no keywords are set. A keyword
can have several words (`मिल्की वे`), and matches even when Shruti split or joined them (`मिल की वे`).

How a match is made, in plain steps: spelling is made the same on both sides (nukta, chandrabindu and anusvara, and the
invisible joiners ZWJ and ZWNJ never count as a difference); then each keyword is compared with every run of words in the
phrase by a distance in which swapping sounds that sit close in the old consonant grid (ब/भ, क/ग, श/ष/स, short and long
vowels) costs little; the closest keyword gets each stretch of words. The comparison uses `spoken_text`, so with
`numbers=digits` a keyword like `छप्पन भोग` is still found.

To change the list while the audio is running, send `{"type": "keywords", "keywords": ["...", "..."]}`. The server
answers `{"type": "keywords_set", "count": 2}`. The new list replaces the old one and applies to every phrase that ends
after that reply (a phrase already waiting keeps the list it ended with); an empty list switches matching off.

- At most 100 keywords, each 1 to 40 characters (after spaces at the ends are removed) and 1 to 3 words, 150 words in
  all; a keyword with no letters (`!!!`, an emoji) is refused. Anything else is an `error` message. In the URL that
  closes the connection (1008); a bad `keywords` message does not close it and keeps the old list.
- `keyword_threshold` (0 to 0.5, default 0.165) decides which matches are shown. Whether a given score means "said" or
  "not said" is your call: in our test a single threshold helped for Telugu but was equal or worse than plain edit distance for
  Hindi at some false-match rates. Start at 0.165, and tune it on your own audio.
- The URL holds about 8 KiB in all (the `websockets` library stops a request line there), which is about 900 Hindi letters
  of keywords. Longer lists go in a `keywords` message. A keyword with a comma in it can only go in the message too.
- A keyword does not match text in another script (that costs about 1.0, above the 0.5 limit). Shruti writes many English words in Latin letters (`appointment`); a
  Devanagari keyword will not match them. Look at the output and give the keyword the way Shruti writes it.
- Speed: the limits are set so that the worst case stays near 1 s. Measured on Apple silicon against a 73-word phrase
  (about 28 s of fast speech), with keywords as long as the limits allow: 100 one-word keywords 0.11 s, 50 three-word
  keywords 0.62 s at the default threshold, 1.1 s at 0.5. Its time is part of `latency_ms`. For a short list it is a few
  milliseconds.

## Where these come from

Both features are old ideas, kept only where a test on Shruti's real mistakes showed they help. The tests used FLEURS test
sentences read aloud (Hindi 418 clips, Telugu 472), run through the same 4-bit model. Numbers are as of 2026-12-04.

| Feature | The old idea | Measured result |
|---|---|---|
| Keyword matching (`phonetic_match.py`) | The consonant grid (varga) of the Shiksha and Panini tradition: 5 places by 5 manners, so a mishearing tends to keep the place of the sound (ब/भ and क/ग are made at the same spot) or stay among श/ष/स | Such confusions are 6 to 14 times more common than chance. Picking the right keyword for a misheard Hindi word: +4.7 points top-1 against plain edit distance (95% interval +3.0 to +6.6); Telugu +1.8 (-0.1 to +3.9), not clearly better |
| Spelling (`indic_norm.py`) | Panini's rule that a nasal before a stop takes that stop's class (`लम्बी` is `लंबी`), plus the orthographic conventions: nukta, chandrabindu, ZWJ and ZWNJ | The rules together explain 2.79 of Hindi's 20.19 WER points and 5.01 of Telugu's 37.59 (about 13% of word errors in each; Telugu's is mostly word joins and splits, 3.70 points). Hindi keyword recall by exact match 75.3% to 78.8% (+3.45, interval +2.8 to +4.2). Most of it is the conventions: Panini's nasal rule alone is 0.14 point |
| Numbers (`itn.py`, `hi_lex.py`, `te_lex.py`) | Indian place-value number words: a word for 0 to 99, times सौ, then हज़ार, लाख, करोड़ added left to right | Number strings recovered on the held-out half: Hindi 52 of 61 (85.2%), Telugu 75 of 90 (83.3%), precision 87% and 85%; Shruti's own text gave 0 of 61 and 0 of 90 there. Most of the misses are Shruti mishearing the number (7 of 9 in Hindi, 8 of 15 in Telugu) |

Tested and rejected: the Katapayadi letter code for numbers. In a speak-and-recognise test (85 random 11-digit numbers, macOS
Hindi voice), the whole number came back right 44.7% of the time as plain digit words and 10.6% as Katapayadi syllables.

What these numbers do not tell you:

- **Read speech, two languages.** FLEURS is read sentences, not phone calls, and only Hindi and Telugu were measured. Other
  Indian scripts use the same grid with no data of their own; Urdu and scripts outside the grid fall back to plain edit distance.
- **The threshold is mixed.** Ranking keywords is better than plain edit distance; saying "this keyword was said" with one
  cut-off is better in Telugu and not in Hindi. That is why every match carries its score.
- **The pieces were measured one by one.** The spelling step and the keyword matcher were not measured together, and the
  keyword matcher was not measured on real agent vocabularies.
- **Few numbers.** FLEURS has 92 Hindi and 150 Telugu reference number strings, so the intervals are about 10 points wide.
  The 105 number unit tests were written by the same person as the code.
- **Hindi speaker review is pending.** The spelling rules merge a few real word pairs, for example `हँस` (laugh) and `हंस`
  (swan); none were found in the test data, but a Hindi speaker has not yet reviewed the merge list. The Hindi number word
  list comes from web pages and was not reviewed either.

The reports from those research runs are kept out of this repository, in
[research/ on a branch of the author's fork](https://github.com/abhisheksharma001/shruti/tree/server-research/onnx/server/research);
comments in the code that name `research/...` mean that folder.

The five modules come from the research runs and use only the standard library; each
of the three groups has a test file. One change since, apart from comments: `phonetic_match.py` now caches its costs and skips stretches of words whose length alone puts them
over the threshold, which is about 4.6 times faster and gave identical output on 900 FLEURS sentence and keyword-list cases.

## Tested

On a Mac (Apple silicon), Hindi 4-bit build, with clips made by the macOS Hindi voice:

- Text arrives about 0.6 to 0.9 s after the speaker stops: the 500 ms pause, then mostly 0.1 to 0.2 s to transcribe (up to
  0.35 s on one clip).
- 150 FLEURS Hindi test clips (read speech), streamed in 20 ms messages (2026-12-06): 22.4% of words wrong at 16 kHz;
  reduced to 8 kHz on a computer (not a phone line), 25.1% when sent as 8 kHz and 24.2% when the client upsampled them to
  16 kHz with soxr first. With Silero VAD v4, the detector used here before, the same three came to 22.1%, 25.0% and
  29.1%.
- 5 s of digital silence and 5 s of faint hiss give no text.
- 31 s of speech with no pause is cut at 28.0 s, and the second phrase starts at 28.0 s.
- Four connections at once, real time, 2 workers: one phrase each, transcribed in 0.11 to 0.17 s.
- Codes with a check digit ([`research/check_code_run.py`](https://github.com/abhisheksharma001/shruti/blob/server-research/onnx/server/research/check_code_run.py), 2026-12-06): 60 random codes of 10 digits and a check digit, said
  as digit words by the macOS Hindi voice and sent through the server with `numbers=digits&code_digits=11`. Clean: 27 of 60
  were heard exactly right. Taking any 11-digit run let 28 through, 1 of them wrong; with the check digit as well, 27 went
  through, none wrong, and 33 were asked again. On a crude phone line (300 to 3400 Hz and white noise 10 dB under the voice,
  my own design) 2 of 60 were heard right: an 11-digit run alone let 6 through, 4 wrong; with the check digit 3 went through,
  1 wrong. An earlier run, on other codes and without the server ([research/numbers.md](https://github.com/abhisheksharma001/shruti/blob/server-research/onnx/server/research/numbers.md), 85 codes),
  gave the same picture: clean, 5 wrong of 43 accepted by length and 1 of 39 with the check digit; crude phone line, 13 of 20
  and 1 of 8. The counts are small and the voice is one synthetic voice. The check digit turns most wrong numbers into
  "ask again"; it does not help Shruti hear digits (45% of the clean codes were heard exactly right).

Why v6.3 and not v4: the same speech model after each detector, 150 clips per test, 16-bit audio, run in one process
rather than over the WebSocket. Figures are v4, then v6.3 (2026-12-06).

| Test | v4 | v6.3 |
|---|---|---|
| Hindi, upsampled by the client with soxr: words wrong | 29.2% | 24.1% |
| Telugu, the same: words wrong | 50.2% | 42.7% |
| Telugu at 16 kHz / sent as 8 kHz: words wrong | 38.3% / 41.6% | 38.1% / 41.1% |
| Quiet Hindi, loudest sample about 42 dB under full scale: words wrong | 26.7% | 24.7% |
| Quiet Hindi, about 51 dB under: words wrong | 36.6% | 32.2% |
| Hindi with background sound 10 dB under the voice, at 16 kHz / sent as 8 kHz: words wrong | 27.7% / 32.0% | 27.9% / 32.4% |
| The same, upsampled by the client: words wrong | 43.9% | 31.5% |
| 600 s of sounds with nobody talking: share of the audio handed to Shruti | 16.4% | 3.1% |

Background and no-talking sounds are from the ESC-50 collection, mixed in on a computer. One CPU step of the detector
(32 ms of audio) costs the same with both, under 0.1 ms on the Mac.
- Numbers and keywords: `test_postprocess.py` runs real Shruti outputs from FLEURS test clips (misheard keywords, spelling
  variants, numbers, a sentence with no keyword, Telugu, bad options). `test_server_e2e.py` speaks Hindi with the macOS
  voice, streams it at 16 kHz and 8 kHz, and checks digits, keyword matches, a keywords message in the middle of a stream,
  rejected options, spoken codes that are valid, have a wrong digit and are a digit short, that a connection with none of the
  new options gets exactly the old messages, and that audio is still read while an earlier phrase is being processed.
  `test_check_digit.py` checks the check digit itself: the example on its Wikipedia page, and that every wrong digit and
  every swap of neighbours is caught on 300 random codes.

Run all the tests (the end-to-end one is skipped when macOS `say` is missing):

```bash
for t in test_*.py; do .venv/bin/python -I $t; done
```

## Limits

- **Text after the pause, not word by word.** There are no partial results while someone is speaking.
- **Phrases are transcribed in order, one at a time per connection.** Fine for live audio. A client that sends a long file
  at once gets its text phrase by phrase; past 16 waiting phrases the server stops reading its audio until it catches up.
- **A long stretch of fast speech with no pause can lose its end.** In a test, 8 s of the macOS Hindi voice reading three
  sentences with almost no pauses came back without the third sentence, also when the model was run on the clip directly,
  so it is the model's behaviour. With `silence_ms=200` the three sentences were cut apart and all came back (checked with
  the earlier detector, v4). On real read speech it is rare: 1 of 418 Hindi and 0 of 472 Telugu FLEURS test clips lost 3
  or more words at the end.
- **Sounds that are not speech can still print words.** Of 120 ESC-50 clips with nobody talking, 26 printed some text (37
  with v4); of 30 clips of coughs, laughs and the like, 18 did (18 with v4). Do not treat every `final` as something a
  person said.
- **No anti-aliasing filter above 16 kHz.** Audio sent at 22.05 to 48 kHz is converted by linear interpolation; this was
  not measured on real microphone audio.
- **No authentication or TLS.** It listens on 127.0.0.1 by default. Put it behind a proxy with TLS before exposing it.
- **Check digit: not tested with people.** Codes were said by one synthetic voice, as digit words in a row. A real caller
  who stops between groups of digits, or Shruti writing punctuation between them, splits the code (see
  [Codes with a check digit](#codes-with-a-check-digit)); how often is not known.
- **Not tested:** real phone calls, real microphones, noise recorded together with the speech (it was only mixed in on a
  computer), other languages (numbers and keywords: any language but Hindi and Telugu), Linux and Windows, and more than
  four connections.
- The model's own limits apply: see [../docs/limits.md](../docs/limits.md).
