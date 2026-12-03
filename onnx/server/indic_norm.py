"""indic_norm: spelling-equivalence and word-boundary-free comparison for Hindi (Devanagari) and Telugu.

Standard library only. Built from the sandhi test in ~/shruti-lab/sandhi/REPORT.md, where each rule's effect on Shruti's
real FLEURS errors was measured. What each rule is, and where it comes from:

  zw            delete ZWJ U+200D / ZWNJ U+200C / ZWSP U+200B. They only control how a script is drawn (Unicode Standard,
                ch.12); they never change the sound. Telugu: Shruti writes them, FLEURS references mostly do not.
  anusvara      nasal + virama + a stop of the SAME class  ==  anusvara + that stop (लम्बी == लंबी, अङ्क == अंक).
                Panini 8.4.58 anusvarasya yayi parasavarnah (and the Pratishakhya rule that a nasal before a stop is the
                nasal of that stop's class). Not applied when the nasal is doubled (सम्मान) or before a non-stop.
  chandrabindu  U+0901 / U+0C01 -> anusvara (यहाँ == यहां). A Hindi spelling convention, NOT a Panini rule.
                Costs real distinctions: हँस (laugh) vs हंस (swan) collapse.
  nukta         Devanagari nukta deleted (ज़्यादा == ज्यादा). A convention for Perso-Arabic loan sounds, NOT in Panini.
                Costs real distinctions, but none were found in the FLEURS vocabulary (see REPORT.md, step 2).

Word boundaries: boundary_free_equal() compares two strings after deleting spaces, so splits and merges such as
అదే విధంగా / అదేవిధంగా (Telugu, from the FLEURS test set) count as equal.
Use keyword_in() to find a keyword in a transcript; it matches whole words only, never a substring that starts or ends in
the middle of a word.

Only 'hi' (and other Devanagari text) and 'te' were tested. Any other lang gets only the generic clean-up.
"""
import re
import unicodedata

__all__ = ["normalize", "boundary_free_equal", "keyword_in", "RULES"]

RULES = ("zw", "anusvara", "chandrabindu", "nukta")

_ZW = "​‌‍"
_DASHES = set("-‐‑‒–—―/~")
_NUKTA = "़"
_VIRAMA = 0x4D
# (first of the 4 stops, class nasal) as offsets inside a Brahmic block, for the five classes ka ca Ta ta pa
_VARGAS = [(0x15, 0x19), (0x1A, 0x1E), (0x1F, 0x23), (0x24, 0x28), (0x2A, 0x2E)]
_BASE = {"deva": 0x0900, "telu": 0x0C00}


def _nasal_regex(base):
    parts = []
    for first, nasal in _VARGAS:
        stops = "".join(chr(base + o) for o in range(first, first + 4))
        parts.append("%s%s(?=[%s])" % (chr(base + nasal), chr(base + _VIRAMA), stops))
    return re.compile("|".join(parts))


_NASAL_RE = {k: _nasal_regex(b) for k, b in _BASE.items()}
_ANUSVARA = {k: chr(b + 0x02) for k, b in _BASE.items()}
_CANDRA = {k: chr(b + 0x01) for k, b in _BASE.items()}
_INDIC_LANGS = {None, "hi", "te", "mr", "ne", "sa"}      # langs that get the script rules


def _clean(text):
    """NFC, lowercase, punctuation and symbols removed (dashes and slash become spaces), spaces collapsed."""
    out = []
    for ch in unicodedata.normalize("NFC", text).lower():
        if ch in _DASHES or ch.isspace():
            out.append(" ")
        elif unicodedata.category(ch)[0] in "PS":
            continue
        else:
            out.append(ch)
    return " ".join("".join(out).split())


def normalize(text, lang=None, rules=RULES):
    """Return text in a canonical spelling: cleaned, then the chosen equivalence rules applied.
    lang: 'hi', 'te', ... or None (rules are chosen by the script of each character). rules: subset of RULES."""
    t = _clean(text)
    if lang not in _INDIC_LANGS:
        return t
    if "zw" in rules:
        t = "".join(c for c in t if c not in _ZW)
    if "nukta" in rules:
        t = t.replace(_NUKTA, "")
    if "chandrabindu" in rules:
        for k in _BASE:
            t = t.replace(_CANDRA[k], _ANUSVARA[k])
    if "anusvara" in rules:
        for k in _BASE:
            t = _NASAL_RE[k].sub(_ANUSVARA[k], t)
    return t


def boundary_free_equal(a, b, lang=None, rules=RULES):
    """True if a and b are the same text once spelling is canonicalised and ALL spaces are removed."""
    return normalize(a, lang, rules).replace(" ", "") == normalize(b, lang, rules).replace(" ", "")


def keyword_in(transcript, keyword, lang=None, rules=RULES, max_run=6):
    """True if the keyword (one or more words) equals a run of 1..max_run whole transcript words, ignoring spaces
    and spelling variants. A keyword that is a single word also matches when the transcript split it into several."""
    words = normalize(transcript, lang, rules).split()
    target = normalize(keyword, lang, rules).replace(" ", "")
    if not target:
        return False
    for i in range(len(words)):
        acc = ""
        for j in range(i, min(i + max_run, len(words))):
            acc += words[j]
            if acc == target:
                return True
            if len(acc) >= len(target):
                break
    return False
