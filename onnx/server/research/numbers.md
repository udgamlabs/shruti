# Shruti numbers: place-value ITN (H1) and Katapayadi (H2)

Run date 2026-12-04 (IST). Folder: the research folder. Nothing outside this folder was edited; nothing pushed or posted.
Data: FLEURS Hindi (418 clips, 265 sentences) and Telugu (472 clips, 302 sentences) with Shruti output already in `pairs.jsonl`.
Split: dev = sentence id even, test = sentence id odd (both speakers of one sentence stay together). Policies were picked on dev only; "held-out" below means the test half. CIs are 95% percentile bootstrap, clustered by sentence id (2000 resamples). "ITN" = inverse text normalisation = spoken words to digits.

## 0. Verdicts

**H1 (old place-value structure gives a compact, correct grammar for number words to digits): CONFIRMED for the grammar. Limited by speech recognition, not by grammar.**
- Grammar core `_parse_cardinal` is 75 lines; word lists are 51 lines (Hindi) and 69 lines (Telugu); whole `itn.py` is 606 lines including decimals, fractions, times, ordinals, English words, Telugu glue.
- Correctness of the grammar: 121/121 Hindi lexicon words read back right; 227/244 rows of three web word-lists (the 17 misses are page-layout artefacts, not lexicon errors: rows where the page prints 41 next to the 40 row, rows for big units and fraction words such as सवा/पौने/डेढ़/ढाई, and non-numbers such as गिनती and रुपए); Telugu 2500/2500 numbers spelled by the independent library num2words and read back exactly; Hindi round trip 6000/6000 (this one only tests the parser, since the words come from my lexicon).
- Unit tests: 105 hand-written cases, 104/105 on first run (99.0%), 105/105 after one heuristic fix. The fix was made after seeing the failure, so the honest independent figure is the first-run 99.0%.
- FLEURS, number strings recovered, held-out half: Hindi 52/61 = 85.2% (CI 72.3-95.6), precision 52/60 = 86.7% (76.5-95.3); Telugu 75/90 = 83.3% (74.0-91.2), precision 75/88 = 85.2% (75.2-93.5). Baseline raw Shruti output: 0/61 and 0/90, because Shruti never writes a digit (0 of 418 Hindi and 0 of 472 Telugu clips contain one).
- WER (word error rate) on held-out clips that have a reference number: Hindi 29.0% to 22.3% (drop 6.7 points, CI 4.4 to 9.5); Telugu 54.2% to 45.5% (drop 8.7, CI 5.4 to 12.6). All held-out clips: Hindi 19.1% to 18.3% (drop 0.8, CI 0.2 to 1.4); Telugu 39.4% to 37.6% (drop 1.8, CI 0.8 to 3.0).
- Limit: after ITN, number tokens are still 3.5x (Hindi, CI 2.6-4.3) and 1.8x (Telugu, CI 1.6-2.1) as error-prone as other tokens. Most remaining misses are Shruti mishearing the number (Hindi 7 of 9 held-out misses, Telugu 8 of 15; example: "उन्नाषीय" for 89), which no grammar can repair; the rest are reference conventions (digit "1", time ranges) and one parser gap, listed in section 4.

**H2 (Katapayadi, or another old letter-number code, has practical use as checksum, mnemonic, read-out or confirmation, error detection): NOT useful for Shruti.** Two tests, both negative:
- Test 1, real confusions: when Shruti substitutes one consonant for another (1457 substitutions in 40,460 aligned consonants), the Katapayadi digit stays the same in 6.5% of cases (CI 5.2-7.7); random digit classes of the same sizes give 7.6% (permutation p = 0.70). Katapayadi's classes do not match Shruti's confusion pairs, so it does not absorb them. Picking the least-confused letter per digit on the dev half changes the held-out digit error rate from 5.5% (canonical letters) to 5.4%, with random letters at 6.4% (range 4.9-7.7): no usable gain.
- Test 2, speak and re-recognise (macOS Hindi voice Lekha to Shruti, 85 random 11-digit numbers, each in six conditions): the whole number is recovered exactly 44.7% (CI 34.1-55.3) as plain digit words but only 10.6% (4.7-17.6) as Katapayadi syllables; paired difference 34.1 points (CI 22.4-45.9). Katapayadi with letters chosen from Shruti's confusions: 8.2% (2.4-14.1). Katapayadi is not a checksum (every letter string decodes to some number, so it has no redundancy). The error detection that did work was a Damm check digit (a 1-digit check that catches every single-digit error and every adjacent swap; verified 0 of 29,700 and 0 of 2,688 missed), and it works the same with plain digit words: of 47 wrong digit-word numbers, 46 were rejected, 1 accepted (accepted wrong 1 of 39 = 2.6%, versus 55.3% wrong without a check).
- Not tested: human memory (mnemonic value for people), Telugu TTS, real callers.

## 1. Step 1: how much of the data is numbers

| | Hindi | Telugu |
|---|---|---|
| clips / sentences | 418 / 265 | 472 / 302 |
| clips with an ASCII digit in `raw_ref` | 65 (43 sentences) | 100 (68 sentences) |
| `ref` equal to `raw_ref` as far as numbers go | 64 of 65 | 99 of 100 |
| clips with a digit in Shruti's `hyp` | 0 | 0 |
| reference number strings (digits in raw_ref) | 92 | 150 |
| clips with a ref digit or unambiguous number word | 83 | 139 |
| number tokens as share of reference words | 1.3% (129/10,257) | 2.8% (223/7,860) |
| share of Shruti's word errors that touch a number, raw | 8.8% (CI 6.4-11.5), 174/1970 | 10.8% (8.0-13.9), 334/3084 |
| same share after ITN | 5.8% (4.2-7.6), 110/1904 | 6.6% (5.0-8.3), 193/2948 |
| error rate of number tokens, raw to after ITN | 83.7% to 53.5% | 79.4% to 60.5% |
| error rate of all other tokens | 15.2% | 32.9% |

Notes. `raw_ref` and `ref` agree on numbers (the only differences are comma and punctuation), so the references keep FLEURS's own digits. 5 Telugu clips contain the Telugu zero sign "౦" inside a word, which is a typo for an anusvara; my digit regex only takes ASCII 0-9 so they do not count as numbers (an earlier version counted them and produced bogus misses; fixed and re-run). The word "एक"/"ఒక" is 112 of 156 Hindi and 88+ of 155 Telugu reference number words and is mostly the article "a/one": that is the main false-conversion risk. Error share counts an error as number-involved when the reference or hypothesis word of that error is a digit or number word; "ambiguous" एक/दो/ఒక/ఒకటి counted in the headline figures, excluded they are 8.3% and 10.5% (little change).

Hindi 1-99 irregular words (the "no pattern" part): all 100 words are in `hi_lex.py` with the main spelling from https://sanskrit-shiksha.com/blog/hindi-numbers-1-to-100 (read live 2026-12-04), romanisation cross-check https://en.wikipedia.org/wiki/Hindi_numerals (read live 2026-12-04), and two more word lists used for an automatic diff: https://englishtohindi.net/hindi-numbers.html and https://hindivarnamla.com/hindi-numbers-1-to-100 (downloaded 2026-12-04; copies in `_pages/`). Spelling variants are only kept when sourced (पांच/पाँच, छह/छः, पन्द्रह, चवालीस/चौवालीस, इक्यावन/इकावन, तिरपन/तिरेपन ...) plus one that appeared only in the dev data ("त्रिपन" 53, dev clip 1722). Fraction words: सवा (+1/4), साढ़े (+1/2), पौने (-1/4), डेढ़ (1.5), ढाई (2.5), with optional multiplier ("साढ़े तीन सौ" = 350) and clock reading with बजे ("पौने छह बजे" = 5:45; "सवा पाँच बजे" = 5:15); definitions as on sanskrit-shiksha.com. Big units: https://en.wikipedia.org/wiki/Indian_numbering_system (read live 2026-12-04): lakh 10^5, crore 10^7, arab 10^9, kharab 10^11.

Telugu sources (search-index copies, not live): en.wikibooks.org/wiki/Telugu/Numbers (crawl 2026-08-24), languagesandnumbers.com/how-to-count-in-telugu (2026-11-19), thetelugucalendar.com/te/telugu-numbers (2026-11-14, plural/linking forms వందల/వేల/లక్షల/కోట్ల and నూట for 101-199), num2words 0.5.14 (installed under `_deps/`, only used by the checker).

## 2. Step 2: the converter (`itn.py`)

Plain-English recipe (n8n analogy: a pipeline of small nodes). Node 1 splits text into tokens. Node 2 labels each token (unit 0-99, hundred, big unit, fraction word, decimal word, percent, repeat word like "डबल", or none). Node 3 reads the labelled run with the old place-value rule: unit, optionally times सौ, then a big unit; a bigger big unit after a smaller one multiplies everything so far ("दो हज़ार करोड़" = 2000 crore = 20,000,000,000). Node 4 decides whether to convert.

Handled: cardinals to arab/kharab; digit-by-digit phone numbers, PINs, OTPs, with डबल/ट्रिपल; decimals with दशमलव/पॉइंट; percent; Hindi and Telugu ordinals (ग्यारहवीं to 11वीं, పదమూడవ to 13వ); clock times; fractions and half-quarter words; English number words in Latin letters (Shruti writes spoken English numbers that way) including "nineteen sixty seven" to 1967; Telugu: tens plus unit as two words, నూట, plural forms, glued suffixes ("రెండులో" to 2002లో with the preceding thousand), compounds (పదివేల), loose spelling matching (nukta, chandrabindu, nasal conjuncts). Left alone: everything that is not a number.

False-conversion policy (the "एక बार" problem), chosen on dev (576 policy combinations, Hindi dev F1 on number strings): lone एक converted only in context (measure word, month, बजे, inside a bigger number, decimal, digit run); lone दो via a verb-context rule; "अरब" alone never (Saudi Arab, UAE); plural-oblique forms (हज़ारों, लाखों, सैकड़ों, వందల) never. Measured on dev: bare एक never = F1 0.832, context = 0.857, always = 0.682 (precision falls 0.952 to 0.598 because hypothesis conversions go 63 to 102). Telugu dev: 0.807 / 0.818 / 0.691. The dev-best combination (Hindi: lone दो always and digit_run 0, F1 0.865 on dev; Telugu: lone two never, F1 0.818) gives identical held-out counts to the default (Hindi 52/61 and 52/60, Telugu 75/90 and 75/88), so the default was kept and the held-out numbers above come from it; no re-tuning on test. Because all 14 Hindi reference "दो" on the dev half are numerals, FLEURS cannot test the verb "दो" (give); only the unit tests cover it.

Strict versus value-level scoring. Strict counts only numbers that the reference writes as digits: held-out precision falls to 58.3% (Hindi) and 65.9% (Telugu) because the reference left some numbers as words and my converter correctly turns them into digits. Value-level (the headline figures) also converts the reference's own number words before comparing. Both are in `eval_out.txt` and `results_eval.json`.

Also: `udgam_textnorm.py` is a shim exposing `denormalize(text, lang, style="digits")`, the hook that `Shruti.transcribe(numbers="digits")` looks for; with this folder on PYTHONPATH, `denormalize('ढाई सौ रुपये','hi')` returns '₹250'. Not installed anywhere else.

## 3. Step 3: unit tests (`test_itn.py`, 105 cases)

Categories and result after the fix: amounts 22/22, fractions 5/5, decimals 4/4, percent 2/2, ordinals 3/3, phone numbers 10/10, dates 8/8, times 10/10, adversarial 24/24, Telugu 17/17 = 105/105. First run: 104/105; the failure was 'मुझे दो किलो आलू दो' (first दो is a number, last दो is the verb give) and it was fixed by a measure-word lookahead and a final-position rule. Expected outputs were written by hand before looking at the converter's output. Run record: `first_run_unit_tests.txt`.

## 4. Held-out misses and false positives, by cause (`list_errors.py`, full list in `list_errors_out.txt`)

Hindi, 9 misses (ref number not found after ITN): 7 are recognition errors (1889 heard "अठारह सौ उन्नाषीय", two numbers; सात heard as साथ; दसवाँ heard "दश्वास"; 330,000 heard "कुलती लाख तीस हजार"; 2009 heard "दो हज़ार न"; the range "10-60" not transcribed at all); 2 are format only (reference "10:00-11:00", Shruti said "दस से ग्यारह बजे", ITN gives "10 से 11").
Hindi, 8 extras (ITN number not in reference): 3 are Shruti writing a number word where the reference has an ordinary word (श्रद्धांजलि heard as "बीस ...", साथ as साठ, फ़िलिस्तीन heard as "फिर इस तीन"); 3 are partial readings of a garbled number (1800, 2000, 130000); 2 are the same "10 से 11" format case.
Telugu, 15 misses: 8 recognition (9 heard as 99, 2017 garbled twice, 2009 heard as 2019, 800 heard "వందల మంది", 2006 not transcribed, 500 garbled, 31 heard ముప్పై); 4 policy (the reference writes the digit "1" where the speaker said ఒక/ఒకటి, e.g. "1 బాంబు", "పర్వతాలలో 1 దానిపై": my policy keeps a lone "one" as a word unless context says otherwise); 2 format ("పది పదకొండు" for 10:00-11:00); 1 real ITN miss ("ఆరో point ఐదు" read as "6వ point 5", the ordinal reading of ఆరో blocked the decimal).
Telugu, 13 extras: 6 are Shruti writing a number word for an ordinary word or mishearing a number (అరువు as అరవై = 60, 99 for 9, 10 for పరికల్పనలను, 100 for ఖండన, 2019 for 2009, 30 for 31); 3 are partial readings of "రెండు వేల పదహైడు" (2000, 2000, 17); 2 are the 10/11 format case; 2 are the "6వ point 5" ITN miss counted twice (6 and 5).
So Hindi: 7 of 9 misses and 6 of 8 extras are recognition, not conversion. Telugu: 8 of 15 misses and 9 of 13 extras are recognition (counting partial readings of garbled numbers); the rest are reference conventions I did not tune to (digit "1", time ranges) and one real parser gap. I did not change the converter after seeing these test errors.
Clip-level: held-out clips with at least one reference number whose numbers were all recovered after ITN: Hindi 44/50 = 88.0%, Telugu 52/66 = 78.8%; before ITN 0.

## 5. Step 4: H2 in detail

### 5.1 Katapayadi (`katapayadi.py`, 52 lines; `test_katapayadi.py`)
Rule (https://en.wikipedia.org/wiki/Katapayadi_system, read live 2026-12-04; verse from Sankaravarman's Sadratnamala): ka-ta-pa-ya = 1, kha-tha-pha-ra = 2, ga-da-ba-la = 3, gha-dha-bha-va = 4, nga-nna(retroflex)-ma-sha = 5, ca-ta-ssa(retroflex sha) = 6, cha-tha-sa = 7, ja-da-ha = 8, jha-dha-la = 9, nya, na and vowels = 0; the last consonant of a conjunct counts; a consonant with a halant counts for nothing; digits read right to left. Implementation uses the Devanagari-Telugu offset (same trick as `varga_proto.py`). Verified against the examples on that page: आयुरारोग्यसौख्यम् to 1712210; the pi verse to 314159265358979324 (Devanagari) and to 31415926535897932384626433832792 (both Devanagari and Telugu spellings of the second verse); जय to 18; encode/decode round trip 14,286/14,286.

Related old systems (not tested): Aryabhata numeration (https://en.wikipedia.org/wiki/Aryabhata_numeration, read live 2026-12-04) gives every consonant-vowel syllable a value up to 10^18 (ka=1, ... ha=100), vowels carry 10^0, 10^2, 10^4 ...; Bhutasamkhya (https://en.wikipedia.org/wiki/Bhutasamkhya_system, read live 2026-12-04) writes numbers as nouns (moon = 1, eye = 2, arrow = 5). Both are many-to-one mnemonics for verse; neither has any redundancy, so neither detects errors. Documented real uses of Katapayadi (same Wikipedia page): remembering pi and sine tables in Kerala astronomy, dates as day counts, and Carnatic melakarta raga names (the first two syllables give the raga number, for example Dheerasankarabharanam = 29). All of these are memory aids for people, not machine channels.

### 5.2 Test 1: do Katapayadi classes match Shruti's confusions? (`h2_confusions.py`, `results_h2_confusions.json`)
Method: align reference and hypothesis words (exact or substituted, both in-script), then align their consonant sequences; 40,460 reference consonants (Hindi plus Telugu). Substituted 1,457 (3.6%), deleted 1,175 (2.9%), inserted 1,087.
- P(substituted consonant keeps its Katapayadi digit) = 0.065 (bootstrap CI 0.052-0.077; 94 of 1457) versus 0.076 mean for 20,000 random assignments of the same class sizes (95% range 0.043-0.121); p(random >= observed) = 0.70. Katapayadi is no better than chance.
- Where the confusion mass is: 60.4% involves semivowels/sibilants/ह (ल/ळ, स/श, न/म, य/र, ...), 19.4% stays inside a consonant row (voicing, aspiration, nasal; ग/क, ध/द, ब/प), 11.7% crosses row and position, 8.4% same position across rows. Katapayadi gives adjacent members of a row different digits (क 1, ख 2, ग 3, घ 4), so the most common confusion type always flips the digit. Dental/retroflex swaps (त/ट etc.): 2.3% of substitutions, 0 of 34 keep the digit.
- Choosing letters: from each digit's letter class pick the least-confused letter on the dev half (smoothed); on the test half the per-digit error rate is 5.4% (dev-best), 5.5% (canonical letters क ख ग घ म च छ ज झ न), 7.5% (dev-worst); random letters 6.4% (95% range 4.9-7.7). Global consonant error on the test half 6.5%.

### 5.3 Test 2: speak the number, run Shruti (`tts_exp.py`, `h2_analyze.py`, `h2_extra.py`)
Design: 85 random numbers, 10 digits (first digit 6-9 as in Indian mobiles) plus one Damm check digit = 11 units. Spoken by macOS `say -v Lekha` (Hindi, the only Hindi voice present) at 140, 175 and 210 words per minute in rotation, converted to 16 kHz WAV, sent to the Hindi Shruti model. Conditions: D = digit words ("नौ आठ सात ..."), decoded by `itn.to_digits`; Kc = Katapayadi syllables with one easy letter per digit (क ख ग घ म च छ ज झ न + "ा", two syllables per spoken word), decoded by `kp_decode`; Kb = Katapayadi syllables with the letters chosen in Test 1 on the dev half; each clean and "phone line" (300-3400 Hz band plus white noise at 10 dB SNR; crude, my own design, not a real telephone channel). Intended 120 numbers; stopped at 85 numbers complete in all six conditions because the machine load average was 100 to 160 and the run was slow. Only numbers finished in all six conditions are used (paired).

| condition | exact 11 digits | CI | digit error (edit distance / 11) | accepted and wrong |
|---|---|---|---|---|
| D clean | 44.7% (38/85) | 34.1-55.3 | 9.2% | 1 of 39 accepted |
| Kc clean | 10.6% (9/85) | 4.7-17.6 | 29.7% | 1 of 10 |
| Kb clean | 8.2% (7/85) | 2.4-14.1 | 32.5% | 0 of 7 |
| D phone | 8.2% (7/85) | 2.4-15.3 | 33.3% | 1 of 8 |
| Kc phone | 0% (0/85) | 0-0 | 89.7% | 1 of 1 |
| Kb phone | 0% (0/85) | 0-0 | 64.6% | 0 of 0 |

Paired differences in exact match (same numbers): D clean minus Kc clean 34.1 points (CI 22.4 to 45.9; D right and K wrong 34 times, K right and D wrong 5); D clean minus Kb clean 36.5 (24.7 to 48.2); Kc minus Kb 2.4 (-5.9 to 10.6), i.e. confusion-picked letters did not help; D phone minus Kc phone 8.2 (2.4 to 15.3).

Why Katapayadi loses: Shruti has a language model, so syllables that are not words are "corrected" into real words or merged and split ("माछा जाखा" heard as "मार्ग छह जाखा"). Test 1's 6.5% per-consonant error came from real words and so is far too optimistic for nonsense syllables (11 units at 6.5% would predict about 48% exact; measured 10.6%). Digit words are in the vocabulary. The dev-chosen letters did worse in speech because the least-confused letters in running speech (ह, र, ल, भ) turn into real words when spoken as syllables (हारा, लाझा).

Check digit (Damm) with digit words, clean: 38 correct and accepted, 1 wrong and accepted, 46 wrong and rejected (ask again), 0 correct and rejected; so 46 of 47 wrong numbers (97.9%) were caught, and acceptance error fell from 55.3% (no check) to 2.6%. Of the 47 wrong digit-word numbers 42 were too short (a digit dropped or misheard as a non-number word, for example "साथ" for सात), 5 had a substituted digit, 0 too long. The check digit is independent of Katapayadi and works equally with plain digit words; so the usable idea is "spoken check digit", not "letter code".

By speaking rate (D clean, exact): 140 wpm 16/29, 175 wpm 17/28, 210 wpm 5/28.

Side result for H1: the same run is an end-to-end phone-number test of the ITN. With digit words and plain Shruti output, 38/85 numbers came out as exactly the right 11 digits through `to_digits` (the plain "context" mode and the "slot" mode, where every number word is a digit, scored the same on exact match; slot mode had a lower digit error 8.4% vs 9.2%).

## 6. What could not be tested / limits
- Human memory: whether Katapayadi helps people remember or read back numbers. No human subjects.
- Telugu H2: Geeta (te_IN) voice exists but I did not run it; Telugu ITN is tested on FLEURS and against num2words only.
- One synthetic Hindi voice, 85 numbers, crude phone-line degradation. Real callers, other speakers, real telephony codecs untested. Absolute exact-match rates (44.7%) depend on that voice and the fast rates (210 wpm gave 5/28).
- The 105 unit tests were written by me; 105/105 is not independent evidence after the one fix.
- Hindi lexicon words come from web pages (three lists plus Wikipedia); no native speaker reviewed them. The Hindi round trip is a parser check only.
- Only the Hindi Shruti model has the `numbers="digits"` hook in shruti_onnx; the Telugu model would need a per-language hook, not tested.
- Telugu word-list sources are search-index copies (dates above), not live reads.
- FLEURS read speech has few numbers (92 Hindi and 150 Telugu reference number strings); CIs are wide (about +/- 10 points).

## 7. Files and how to run (Python 3, `python -I`)
- `itn.py` : `from itn import to_digits; to_digits("ढाई सौ रुपये", "hi")`; CLI `python -I itn.py "text" hi`. Policy flags: bare_one, bare_two (context|never|always), digit_run, percent, times, ordinals, english, bare_big, rupee.
- `hi_lex.py`, `te_lex.py` word lists. `udgam_textnorm.py` shim for Shruti's `numbers="digits"` hook.
- `test_itn.py` (105 cases), `check_lexicon.py` (web lists, round trips, num2words; uses `_pages/` and `_deps/`), `test_katapayadi.py`.
- `step1_counts.py` to `results_step1.json`; `list_errors.py` to `list_errors_out.txt`; `eval_itn.py` to `results_eval.json`, `eval_out.txt`; `extra_stats.py`, `wer_delta.py` (held-out WER and token ratios).
- `katapayadi.py`; `h2_confusions.py` to `results_h2_confusions.json`; `tts_exp.py N WORKERS` (needs macOS `say` and `afconvert`; writes `tts/results.jsonl`, resumable); `h2_analyze.py` to `results_h2_tts.json`, `h2_tts_out.txt`; `h2_extra.py` to `h2_extra_out.txt`.
- Scripts that import Shruti use `.venv/bin/python -I`; the rest run on system python3.
