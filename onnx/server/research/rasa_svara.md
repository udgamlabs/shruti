# Rasa (emotion) and svara (pitch) (2026-12-04)
Written by the main session from the Sonnet helper's hand-back (its write was blocked). Outputs: *.txt, h1/.

## H1 rasa / Natyashastra voice: UNCLEAR. Rasa as a label set: NOT useful
- Natyashastra ch. XIX gives only tempo per rasa concretely (pathetic slow; heroic, furious, terrible quick), and describes
  stage recitation of the audience's feeling, not a caller's state. Source: wisdomlib.org Natyashastra translation (live 2026-12-04).
  The same fast/slow arousal axis is in modern meta-analysis (Juslin & Laukka 2003); nothing extra from the old text.
- No speech dataset with rasa labels found. Open Indian emotion speech is acted, none has frustrated/confused/urgent.
- Measured on 418 Hindi clips: speaking rate from Shruti's own text matches reference rate (r = 0.959), so tempo is free.
  But two neutral readers of the same sentence differ by >=1.25x in rate 34% of the time: fixed thresholds would
  false-alarm. A per-caller baseline would be needed.
- To settle: >=300 real calls labelled by 3 raters, text-only vs text+prosody, speaker-disjoint split.

## H2 Punjabi tone / svara: UNCLEAR, leaning NOT useful
- Our brief's premise was wrong: Punjabi ONNX "failed" by making FEWER errors than the engine (repo languages.md, checked).
- Tone from voiced aspirates is real (Wikipedia Punjabi language, live; Nara 2023 thesis, live).
- 150 Punjabi clips (all female readers): words with tone letters err +2.6 pts [-0.8, +6.2] more after frequency control: not significant.
- Pitch-flattening test: hurts Punjabi +3.4 and Hindi (not tonal) +4.3 alike, so the effect is not tone-specific.
- Exploratory only: word-initial voiced aspirates OR 4.33 [2.20, 7.64] (70 letters, chosen after seeing data).
- To settle: full pa_in test (574 clips, 357 MB) including male readers.
