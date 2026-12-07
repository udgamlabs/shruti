# Varga (sound grid) and matra (vowel length) on Shruti's real errors (FLEURS test, 2026-12-04)
Written by the main session from the Sonnet helper's hand-back (its write was blocked). Raw: results/*.txt, module_*.json.
Held-out test half, split by sentence. Hindi 643 misheard words, Telugu 709.

## A. Do the old sound classes describe the errors? CONFIRMED, strongly
Observed vs chance (quasi-independence null, bootstrap CI over sentences):
| Pair type | Hindi | Telugu |
|---|---|---|
| Same place, breath differs (ब/भ) | 40 vs 3.4 = 11.6x [8.0, 14.3] | 37 vs 4.2 = 8.8x [5.9, 11.3] |
| Same place, voice differs (क/ग) | 32 vs 5.2 = 6.2x | 71 vs 8.8 = 8.1x [6.4, 9.5] |
| Sibilants श/ष/स | 34 vs 4.7 = 7.3x [5.5, 9.8] | 14 vs 1.0 = 14x |
| Dental vs retroflex (त/ट) | 9 vs 1.7 = 5.4x | 14 vs 5.6 = 2.5x |
| Short/long vowel signs | 63 vs 20.5 = 3.1x [2.3, 4.0] | 85 vs 36.2 = 2.4x [1.9, 2.8] |
| Same row nasal/other, same manner other place | ~1x (not above chance) | ~1x |
Main session independent check (crude position-wise count, Hindi): 70 of 96 consonant swaps (73%) stay in the same varga row.

## B. Does a matcher built on them recover misheard words? PARTLY
Full vocabulary ranking (Hindi 2,109 words, Telugu 2,671), test half:
| | Hindi top-1 | Hindi top-5 | Telugu top-1 | Telugu top-5 |
|---|---|---|---|---|
| Plain edit distance | 33.6 | 60.3 | 46.6 | 70.9 |
| Plain, length-normalised | 37.9 | 67.3 | 50.2 | 77.0 |
| Hand-set varga+matra costs | 36.6 | 63.1 | 48.0 | 71.4 |
| Costs learned on train, per varga class | 42.5 | 70.7 | 53.2 | 79.8 |
- vs the stronger plain baseline: Hindi +4.7 [+3.0, +6.6] top-1; Telugu +1.8 [-0.1, +3.9] top-1, +2.8 [+1.4, +4.3] top-5.
- Learned class costs agree across Hindi and Telugu: the grid is a portable prior for the 7 other scripts with no data.
- Yes/no detection with one threshold: mixed (Telugu better, Hindi worse at 1% and 5% false matches). Use it to RANK, not to decide alone.

## Built
phonetic_match.py: `match(text, keywords, lang=None, threshold=0.165)`, `distance(a, b, plain=False)`. 9 Brahmic scripts use
learned class costs; Urdu/Ol Chiki/Meetei Mayek/Latin fall back to plain. 6 tests pass. Known weakness: a 2-word keyword
can match a lone word ("मार्ग को" -> "मार्ग", score 0.146).

## Not tested
Other languages' real output, real agent vocabularies, English brand names in Latin vs Indic keywords (needs transliteration),
deleted words (Hindi 105, Telugu 263). Prior art: Indic NLP Library phonetic_sim uses the same offset idea.
Sources: Unicode core spec ch. 12 (live 2026-12-04); https://en.wikipedia.org/wiki/Shiksha (live 2026-12-04).
