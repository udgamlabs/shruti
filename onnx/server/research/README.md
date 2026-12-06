# Research notes

Why the numbers and keywords options exist, and why some other old ideas were left out. Each idea from the old Indian
texts on speech was treated as a hypothesis and tested on Shruti's real mistakes: FLEURS test sets (CC-BY-4.0, read
Wikipedia sentences; Hindi 418 clips, Telugu 472), run through the 4-bit ONNX build with `make_pairs.py`. Run on
2026-12-04.

| File | Idea | Verdict |
|---|---|---|
| [varga.md](varga.md) | The consonant grid (varga) and vowel length (matra) of Shiksha and Panini | Confirmed: Shruti's confusions follow the grid (6 to 14 times chance); kept as `phonetic_match.py` |
| [sandhi.md](sandhi.md) | Sandhi, Panini's nasal rule, and spelling conventions | Confirmed: about 13% of word errors are spelling or word-boundary differences; kept as `indic_norm.py` |
| [numbers.md](numbers.md) | Indian place-value number words; Katapayadi | Place value confirmed, kept as `itn.py`; Katapayadi rejected |
| [rasa_svara.md](rasa_svara.md) | Rasa (emotion in voice, Natyashastra); svara (pitch, Punjabi tone) | Unclear: needs labelled calls, or the full Punjabi test set |

`check_code_run.py` (macOS only) tests the check digit on spoken codes through the running server; see
[Codes with a check digit](../README.md#codes-with-a-check-digit).

The reports mention analysis scripts and result files from the research run; those are not in this repository. The
FLEURS pairs can be made again with `make_pairs.py` (for example `python make_pairs.py hi_in hindi test`; it needs
`shruti-onnx`, `soundfile` and about 250 MB of downloads per language).
