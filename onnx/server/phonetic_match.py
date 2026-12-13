"""phonetic_match: find keywords in speech-recogniser text when the recogniser misheard them.

Works on the 9 ISCII-derived Unicode blocks (Devanagari, Bengali, Gurmukhi, Gujarati, Oriya, Tamil, Telugu, Kannada, Malayalam).
In these blocks the 25 varga consonants sit at offsets 0x15-0x2E (0x29 is outside the grid) and vowels/signs at parallel offsets,
so ONE set of sound classes serves every script (Unicode Standard ch. 12). Any other script (Urdu, Ol Chiki, Meetei Mayek, Latin ...)
falls back to plain edit distance.

The costs below were LEARNED on the train half of real Shruti output (FLEURS Hindi + Telugu, see research/varga.md), not hand-picked:
cost = log(match rate / rate of that sound class being swapped). Same-row aspiration/voicing, sibilants, dental/retroflex,
short/long vowels and dropped nasal/nukta/virama are cheap; unrelated swaps and inserted characters are expensive.
Measured limits (research/varga.md): ranking candidate keywords is better than plain Levenshtein (Hindi test top-1 +5 points, Telugu +2,
paired 95% intervals above zero for Hindi); deciding "was this keyword said?" with a threshold is NOT reliably better (Telugu yes,
Hindi equal or worse at some false-match rates) - calibrate `threshold` on your own audio. English words that Shruti writes in Latin letters
never match an Indic-script keyword (different scripts -> plain distance ~1).
No dependencies. Python 3.8+.

    match("... heard text ...", ["keyword", "two word keyword"], lang="hi")
    -> [{"keyword", "heard", "score", "start_word", "end_word"}]   score 0 = identical, bigger = further; end_word is exclusive.
"""
import unicodedata
from functools import lru_cache

_BASES = (0x900, 0x980, 0xA00, 0xA80, 0xB00, 0xB80, 0xC00, 0xC80, 0xD00)
_PLAIN_LANGS = {"ur", "sat", "mni", "en", "ar", "fa", "sd", "ks"}          # scripts without the ISCII layout -> plain distance
_UNIT = 8.0       # cost (nats) of swapping two unrelated consonants; scores are divided by this so ~1.0 means "everything differs"
DEFAULT_THRESHOLD = 0.165   # chosen on TRAIN: <= 2% false matches on correctly heard words (module_threshold.py); test: hi 2.4%, te 1.9%

# ---- learned costs (nats), average of Hindi and Telugu train halves; see fit_module_costs.py ----
_SUB = {"ASP": 5.5, "VOI": 5.6, "SIB": 5.1, "COL_DENT_RETRO": 6.1, "COL_OTHER_PLACE": 7.6, "ROW_OTHER": 7.8, "GRID_OTHER": 8.9,
        "LA_LLA": 3.9, "CC_OTHER": 8.0, "SL": 4.5, "VOWEL_OTHER": 6.6, "NASAL_NASAL": 5.9, "NASAL_VIRAMA": 5.1, "VIRAMA_NASAL": 7.0}
_SUB_CROSS, _SUB_FOREIGN = 8.5, 9.0                                         # other kind-to-kind swaps; swaps across scripts
_DEL = {"cons": 4.2, "nasal": 3.7, "nukta": 0.9, "sign": 4.0, "sign_aa": 3.9, "virama": 3.3, "vowel": 4.5}   # heard word lacks a keyword char
_INS = {"cons": 8.5, "nasal": 8.3, "nukta": 7.9, "sign": 8.2, "sign_aa": 7.0, "virama": 6.5, "vowel": 10.0}  # heard word has an extra char
_SL = {(0x05, 0x06), (0x07, 0x08), (0x09, 0x0A), (0x0E, 0x0F), (0x12, 0x13), (0x3F, 0x40), (0x41, 0x42), (0x46, 0x47), (0x4A, 0x4B)}


def _info(ch):
    cp = ord(ch)
    for b in _BASES:
        if b <= cp < b + 0x80:
            return b, cp - b
    return None


def _kind(off):
    if 0x15 <= off <= 0x39: return "cons"
    if 0x05 <= off <= 0x14: return "vowel"
    if 0x3E <= off <= 0x4C or off in (0x62, 0x63): return "sign"
    return {0x4D: "virama", 0x3C: "nukta", 0x01: "nasal", 0x02: "nasal", 0x03: "nasal"}.get(off, "other")


def _cell(off):
    """(row = place 0-4, col = manner 0-4: k kh g gh nasal) for the 25 varga consonants, else None."""
    if 0x15 <= off <= 0x2E and off != 0x29:
        return divmod(off - 0x15 - (off > 0x29), 5)
    return None


@lru_cache(maxsize=None)
def _sub_cost(a, b):
    """Learned cost of hearing b where the keyword has a (a != b); both code points."""
    ia, ib = _info(a), _info(b)
    if ia is None or ib is None or ia[0] != ib[0]:
        return _SUB_FOREIGN
    oa, ob = ia[1], ib[1]
    ka, kb = _kind(oa), _kind(ob)
    if ka == "cons" and kb == "cons":
        ca, cb = _cell(oa), _cell(ob)
        if ca and cb:
            if ca[0] == cb[0]:
                s = {ca[1], cb[1]}
                return _SUB["ASP"] if s in ({0, 1}, {2, 3}) else _SUB["VOI"] if s in ({0, 2}, {1, 3}) else _SUB["ROW_OTHER"]
            if ca[1] == cb[1]:
                return _SUB["COL_DENT_RETRO"] if {ca[0], cb[0]} == {2, 3} else _SUB["COL_OTHER_PLACE"]
            return _SUB["GRID_OTHER"]
        if oa in (0x36, 0x37, 0x38) and ob in (0x36, 0x37, 0x38): return _SUB["SIB"]
        if {oa, ob} == {0x32, 0x33}: return _SUB["LA_LLA"]
        return _SUB["CC_OTHER"]
    if ka == kb and ka in ("sign", "vowel"):
        return _SUB["SL"] if tuple(sorted((oa, ob))) in _SL else _SUB["VOWEL_OTHER"]
    if ka == kb == "nasal": return _SUB["NASAL_NASAL"]
    if ka == "nasal" and kb == "virama": return _SUB["NASAL_VIRAMA"]
    if ka == "virama" and kb == "nasal": return _SUB["VIRAMA_NASAL"]
    return _SUB_CROSS


@lru_cache(maxsize=None)
def _del_cost(ch):
    return _indel(_DEL, ch)


@lru_cache(maxsize=None)
def _ins_cost(ch):
    return _indel(_INS, ch)


_MIN_INS = min(min(_INS.values()), 8.0) / _UNIT   # cheapest possible inserted character (plain distance costs 1.0, never less)


def _lower_bound(a, b):
    """A floor under distance(a, b) from the lengths alone (spaces removed), never above the true distance in either
    mode: a longer heard text needs that many insertions, a shorter one that many deletions of the keyword's cheapest
    characters. Lets match() skip windows that cannot reach the threshold without changing any result."""
    a, b = a.casefold(), b.casefold()   # plain distance compares casefolded text (identity for the Indic blocks)
    la, lb = len(a), len(b)
    if not la or not lb: return 1.0 if (la or lb) else 0.0
    if lb >= la:
        need = (lb - la) * _MIN_INS
    else:
        need = sum(sorted(_del_cost(x) / _UNIT for x in a)[:la - lb])
    return need / max(la, lb)


def _indel(table, ch):
    i = _info(ch)
    if i is None: return 8.0
    k = _kind(i[1])
    if k == "sign" and i[1] == 0x3E: k = "sign_aa"
    return table.get(k, 8.0)


def _one_script(s):
    bases = {(_info(c) or (None,))[0] for c in s}
    return len(bases) == 1 and None not in bases


def distance(keyword, heard, plain=False):
    """Normalised weighted edit distance between a keyword and heard text (spaces removed). 0 = identical.
    Both in the same Brahmic script: learned sound-class costs. Anything else (or plain=True): Levenshtein / longer length."""
    a, b = keyword.replace(" ", ""), heard.replace(" ", "")
    if not a or not b: return 1.0 if (a or b) else 0.0
    brahmic = not plain and _one_script(a) and _one_script(b) and _info(a[0])[0] == _info(b[0])[0]
    if brahmic:
        sub = lambda x, y: 0.0 if x == y else _sub_cost(x, y) / _UNIT
        dele = lambda x: _del_cost(x) / _UNIT
        ins = lambda y: _ins_cost(y) / _UNIT
    else:
        a, b = a.casefold(), b.casefold()
        sub = lambda x, y: 0.0 if x == y else 1.0
        dele = ins = lambda x: 1.0
    prev = [0.0]
    for x in a: prev.append(prev[-1] + dele(x))                    # keyword chars the heard text lacks
    for y in b:
        cur = [prev[0] + ins(y)]
        for j, x in enumerate(a, 1):
            cur.append(min(prev[j] + ins(y), cur[j - 1] + dele(x), prev[j - 1] + sub(x, y)))
        prev = cur
    return prev[-1] / max(len(a), len(b))


def _words(text):
    t = unicodedata.normalize("NFC", text).replace("‌", "").replace("‍", "")
    return "".join(" " if (unicodedata.category(c)[0] in "PSZ" or c in "-‐‑–—") else c for c in t).split()


def match(text, keywords, lang=None, threshold=DEFAULT_THRESHOLD):
    """Find where each keyword (one or more words) was probably said in `text`, even if misspelled by the recogniser.
    Tries windows of n-1, n and n+1 words (n = words in the keyword) so words the recogniser split or glued still match.
    A heard span is given to one keyword only (the closest). lang: ISO code hint, only used to force plain distance for
    scripts without the ISCII layout (ur, sat, mni, ...); None = decide per word pair from the characters.
    Returns a list sorted by position: {keyword, heard, score, start_word, end_word (exclusive)}."""
    words = _words(text)
    plain = lang in _PLAIN_LANGS
    cands, windows = [], {}
    for kw in keywords:
        kws = _words(kw)
        if not kws: continue
        key = " ".join(kws)
        bare = key.replace(" ", "")
        for size in sorted({max(1, len(kws) - 1), len(kws), len(kws) + 1}):
            if size not in windows:
                windows[size] = [(i, " ".join(words[i:i + size])) for i in range(len(words) - size + 1)]
            for i, heard in windows[size]:
                if _lower_bound(bare, heard.replace(" ", "")) > threshold: continue
                d = distance(key, heard, plain)
                if d <= threshold:
                    cands.append((d, i, i + size, kw, heard))
    cands.sort(key=lambda c: (c[0], c[2] - c[1]))
    taken, out = [], []
    for d, i, j, kw, heard in cands:
        if any(i < tj and ti < j for ti, tj in taken): continue
        taken.append((i, j)); out.append({"keyword": kw, "heard": heard, "score": round(d, 3), "start_word": i, "end_word": j})
    return sorted(out, key=lambda r: r["start_word"])

