# Sandhi and spelling rules on Shruti's real errors (FLEURS test, 2026-12-04)

Written by the main session from the Sonnet helper's hand-back (its own write was blocked). Raw numbers: results/*.json.
Bar set before measuring (PREREG.txt): at least 1.0 WER point or 5% of errors, interval above 0, held-out half and full set.

## Verdict: CONFIRMED useful, mainly through spelling conventions and word joins, not the Paninian nasal rule

| | Hindi (418 clips) | Telugu (455 clips detected as Telugu) |
|---|---|---|
| WER | 20.19 [18.83, 21.68] | 37.59 [35.67, 39.51] |
| After normaliser + boundary-aware alignment | 17.40 | 32.58 |
| Explained | 2.79 pts [2.39, 3.20], 13.8% of errors | 5.01 pts [4.21, 5.80], 13.3% of errors |
| Held-out half | 2.54 pts, 12.9% | 5.32 pts, 14.3% |
| Word joins/splits only | 0.97 pts (22 merges, 27 splits) | 3.70 pts (72 merges, 71 splits) |
| Spelling only | 1.80 pts (nukta 1.17, chandrabindu 0.49) | 0.46 pts (ZWJ/ZWNJ) |
| Panini 8.4.58 anusvara rule alone | 0.14 pts (14 tokens), fails the bar | 0 |
| True vowel sandhi (sound change at the join) | 0 of 161 regions | 8 errors, 0.105 pts |

Main session re-check with its own WER code: spelling-only drop Hindi 1.79, Telugu 0.48. Matches.

Bigger than all of this: 27.7% of Hindi and 47.3% of Telugu errors sit in regions with a reference digit or a Latin
word in Shruti's output (upper bound; script mismatch and numbers, not sandhi).

## Risks
- Real collisions: हँस (laugh) vs हंस (swan) merge under the chandrabindu rule; nukta can merge real pairs. None found
  in the data after reading all 172 Hindi groups; a Hindi speaker should confirm (results/step2.json). Rules are
  switchable: `rules=("zw", "anusvara")`.
- Keyword false hits rise by at most 0.01 points (CI upper 0.03).
- FLEURS references sometimes drop spaces themselves, so some "boundary errors" are reference noise.

## Built
- indic_norm.py: `normalize(text, lang, rules)`, `boundary_free_equal(a, b, lang)`, `keyword_in(transcript, keyword, lang)`.
  Keyword recall: Hindi words 75.32% -> 78.77% (+3.45 [2.81, 4.16]), Telugu words +1.76, phrases +3.4 to +3.9.
- test_indic_norm.py: 11 tests, real pairs from the data. `python3 test_indic_norm.py`.

## Sources (from the helper)
- Panini 8.4.58: https://bhagavadgita.org.in/panini/8/4/58 (live, 2026-12-04)
- Anusvara / Candrabindu / Nukta: en.wikipedia.org (live, 2026-12-04)
- Unicode 18 core spec ch. 12 (ZWJ live, ZWNJ cached 2026-11-11)
- Cardona 2013 on Rgveda-pratisakhya vs Panini nasal rules (cached 2026-11-19)

## Not tested
Live or phone speech, other 20 languages, Marathi/Nepali/Sanskrit (accepted by the code), decoder-side normalisation.
