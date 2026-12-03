"""Inverse text normalisation (ITN): spoken number words -> digits, for Shruti output (Hindi and Telugu).

    from itn import to_digits
    to_digits("मेरा नंबर नौ आठ सात छह पाँच चार तीन दो एक शून्य है", "hi")   # -> "मेरा नंबर 9876543210 है"
    to_digits("ढाई सौ रुपये", "hi")                                         # -> "250 रुपये"
    to_digits("రెండు వేల రెండులో", "te")                                      # -> "2002లో"

Standard library only.  English number words that Shruti writes in Latin letters inside Hindi/Telugu text
("nineteen sixty seven", "point five") are handled too.

The grammar is the old place-value idea: a unit word (0-99) is multiplied by sau (10^2) and then by the big names
hazaar / laakh / karod / arab / kharab (10^3, 10^5, 10^7, 10^9, 10^11) and everything is added left to right.
Telugu uses vandala / veyyi / laksha / koti the same way, with tens + unit written as two words.

Policies, each switchable by a keyword argument of to_digits() and measured in research/numbers.md:
  bare_one  "context" | "never" | "always"   a lone एक / ఒక is article-like ("एक बार"); "context" converts it only next
                                             to a measure word, a month, बजे, inside a bigger number, a digit run, a decimal.
  bare_two  "context" | "never" | "always"   a lone दो is 2 or the verb "give"; "context" skips verb contexts (मुझे दो, जाने दो).
  digit_run 3                                3+ single-digit words in a row become one digit string (phone numbers, OTPs).
  ordinals  True                             regular ordinals (ग्यारहवीं -> 11वीं); पहला ... छठा are left as words.
"""
import os
import re
import sys
import unicodedata
from collections import namedtuple
from fractions import Fraction

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from hi_lex import (HI_0_99, HI_DATA_VARIANTS, HI_HUNDRED, HI_BIG, HI_FRAC, HI_DECIMAL, HI_PERCENT, HI_REPEAT)  # noqa: E402
import te_lex  # noqa: E402

# kind: U unit  H hundred  B big  F fraction word  D decimal word  P percent word  R repeat (double/triple)
C = namedtuple("C", "kind val ord digit lang tens word brk")


def _c(kind, val=None, ord=None, digit=False, lang="hi", tens=False, word=""):
    return C(kind, val, ord, digit, lang, tens, word, False)


# ----------------------------------------------------------------------------- Hindi keys and tables
def _hkey(w):
    """NFC, drop nukta and joiners, chandrabindu -> anusvara."""
    w = unicodedata.normalize("NFC", w)
    w = re.sub("[‌‍़]", "", w)
    return w.replace("ँ", "ं")


def _loose_hi(w):
    """Tolerant key so spelling variants collapse: पाँच/पांच, अट्ठाईस/अठाईस, तीस/तिस, पन्द्रह/पंद्रह."""
    w = _hkey(w)
    w = re.sub("[नमङञण]्(?=[क-ह])", "ं", w)
    w = w.replace("ं", "")
    w = re.sub("([क-ह])्\\1", r"\1", w)
    w = re.sub("([कगचजटडतदपब])्([खघछझठढथधफभ])", lambda m: m.group(2), w)
    return w.replace("ी", "ि").replace("ू", "ु")


def _tkey(w):
    return re.sub("[‌‍]", "", unicodedata.normalize("NFC", w))


def _build_hi():
    units = {}
    for v, ws in list(HI_0_99.items()) + list(HI_DATA_VARIANTS.items()):
        for w in (ws if isinstance(ws, list) else [ws]):
            k = _loose_hi(w)
            if k in units and units[k] != v:
                raise ValueError("loose key collision %r: %r vs %r" % (w, units[k], v))
            units[k] = v
    return dict(units=units, hundred={_loose_hi(w) for w in HI_HUNDRED},
                big={_loose_hi(w): m for w, m in HI_BIG.items()},
                frac={_loose_hi(w): n for w, n in HI_FRAC.items()},
                dec={_loose_hi(w) for w in HI_DECIMAL}, pct={_loose_hi(w) for w in HI_PERCENT},
                rep={_loose_hi(w): n for w, n in HI_REPEAT.items()}, key=_loose_hi)


def _build_te():
    units = {}
    for v, ws in te_lex.TE_UNITS.items():
        for w in ws:
            units[_tkey(w)] = v
    return dict(units=units, hundred={_tkey(w) for w in te_lex.TE_HUNDRED},
                big={_tkey(w): m for w, m in te_lex.TE_BIG.items()}, frac={},
                dec={_tkey(w) for w in te_lex.TE_DECIMAL}, pct={_tkey(w) for w in te_lex.TE_PERCENT},
                rep={_tkey(w): n for w, n in te_lex.TE_REPEAT.items()}, key=_tkey)


HI, TE = _build_hi(), _build_te()
TE_PLURAL_ONLY = {_tkey(w) for w in te_lex.TE_PLURAL_ONLY}
_K = HI["key"]
HI_ORD_SUF = ["वाँ", "वां", "वीं", "वें", "वा", "वी", "वे"]
HI_ORD_SUF_K = sorted({_K(s): s for s in HI_ORD_SUF}.items(), key=lambda kv: -len(kv[0]))
HI_MONTHS = {_K(w) for w in "जनवरी फरवरी मार्च अप्रैल मई जून जुलाई अगस्त सितंबर सितम्बर अक्टूबर अक्तूबर नवंबर नवम्बर दिसंबर दिसम्बर".split()}
HI_MEASURE_AFTER_ONE = {_K(w) for w in (
    "बजे बजकर प्रतिशत फीसदी किलो किलोग्राम ग्राम मीटर किलोमीटर सेंटीमीटर मिलीमीटर लीटर मिलीलीटर रुपये रुपया रुपए डॉलर यूरो "
    "पाउंड घंटा घंटे मिनट सेकंड सेकेंड मिलियन बिलियन ट्रिलियन टन फीट इंच मील एकड़ हेक्टेयर डिग्री नंबर नम्बर").split()} | HI_MONTHS
HI_DAT_PRON = {_K(w) for w in (
    "मुझे हमें उसे उन्हें इसे इन्हें तुम्हें तुझे आपको मुझको हमको उसको उनको इसको इनको कर दे बता रख कह ले लिख भेज बोल खोल डाल हटा "
    "लगा सुना दिखा जोड़ दिला बुला करवा").split()}
HI_AFTER_VERB_DO = {_K(w) for w in "ना न ज़रा जरा".split()}
HI_TIME_CUE = {_K(w) for w in "सुबह सवेरे दोपहर शाम रात सायं".split()}
TE_TIME_CUE = {_tkey(w) for w in "ఉదయం ఉదయాన్నే మధ్యాహ్నం సాయంత్రం రాత్రి".split()}

RUPEE_HI = {_K(w) for w in "रुपये रुपया रुपए".split()}
RUPEE_TE = {_tkey(w) for w in "రూపాయలు రూపాయి రూపాయల".split()}
EN_ONES = {w: i for i, w in enumerate("zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen "
                                      "fifteen sixteen seventeen eighteen nineteen".split())}
EN_TENS = {w: 10 * (i + 2) for i, w in enumerate("twenty thirty forty fifty sixty seventy eighty ninety".split())}
EN_BIG = {"thousand": 10**3, "million": 10**6, "billion": 10**9, "lakh": 10**5, "crore": 10**7}


# ----------------------------------------------------------------------------- tokenising
_LEAD = "([{\"'“‘"
_TRAIL = ".,;:!?)]}\"'”’।॥…"
_HY = "-–—"


def _te_split(core):
    """Telugu glued compounds: పదివేల -> పది + వేల, పదిమంది -> పది + మంది.  -> list of pieces."""
    if _tkey(core) in TE["units"] or _tkey(core) in TE["big"] or _tkey(core) in TE["hundred"]:
        return [core]
    k = _tkey(core)
    for w in sorted(TE["units"], key=len, reverse=True):
        if k.startswith(w) and len(k) > len(w) and k[len(w):] in te_lex.TE_GLUE_REMAINDERS:
            return [k[:len(w)], k[len(w):]]
    return [core]


def _tokenise(text, lang):
    """-> list of {pre, core, post, sp}; sp = a space came before the token."""
    toks = []
    for raw in text.split():
        pre = ""
        while raw and raw[0] in _LEAD:
            pre, raw = pre + raw[0], raw[1:]
        post = ""
        while raw and raw[-1] in _TRAIL:
            post, raw = raw[-1] + post, raw[:-1]
        parts = re.split("([" + _HY + "])", raw)
        if len(parts) > 1 and all(parts[::2]):
            pieces = [(c, parts[1::2][n] if n < len(parts[1::2]) else post) for n, c in enumerate(parts[::2])]
        else:
            pieces = [(raw, post)]
        first = True
        for core, ppost in pieces:
            subs = _te_split(core) if lang == "te" else [core]
            for n, s in enumerate(subs):
                toks.append({"pre": pre if first and n == 0 else "", "core": s,
                             "post": ppost if n == len(subs) - 1 else "", "sp": first and n == 0})
            first = False
    return toks


# ----------------------------------------------------------------------------- classification
def _written_suffix(core):
    m = re.search("(" + "|".join(re.escape(s) for s in HI_ORD_SUF) + ")$", unicodedata.normalize("NFC", core))
    return m.group(1) if m else ""


def _classify(core, lang, english=True):
    """core -> (C or None, glued case ending)."""
    low = core.lower()
    if low.isascii() and low.isalpha():
        if not english:
            return None, ""
        if low in EN_ONES:
            return _c("U", EN_ONES[low], None, EN_ONES[low] <= 9, "en", False, low), ""
        if low in EN_TENS:
            return _c("U", EN_TENS[low], None, False, "en", True, low), ""
        if low == "hundred":
            return _c("H", 100, None, False, "en", False, low), ""
        if low in EN_BIG:
            return _c("B", EN_BIG[low], None, False, "en", False, low), ""
        if low == "point":
            return _c("D", None, None, False, "en", False, low), ""
        if low == "percent":
            return _c("P", None, None, False, "en", False, low), ""
        if low in ("double", "triple"):
            return _c("R", 2 if low == "double" else 3, None, False, "en", False, low), ""
        return None, ""
    L = HI if lang == "hi" else TE
    k = L["key"](core)
    if not k:
        return None, ""
    if k in L["units"]:
        v = L["units"][k]
        return _c("U", v, None, v <= 9, lang, lang == "te" and 20 <= v < 100 and v % 10 == 0, k), ""
    if k in L["hundred"]:
        return _c("H", 100, None, False, lang, False, k), ""
    if k in L["big"]:
        return _c("B", L["big"][k], None, False, lang, False, k), ""
    if k in L["frac"]:
        return _c("F", L["frac"][k], None, False, lang, False, k), ""
    if k in L["dec"]:
        return _c("D", None, None, False, lang, False, k), ""
    if k in L["pct"]:
        return _c("P", None, None, False, lang, False, k), ""
    if k in L["rep"]:
        return _c("R", L["rep"][k], None, False, lang, False, k), ""
    if lang == "hi":
        for suf_k, _suf in HI_ORD_SUF_K:
            if k.endswith(suf_k) and len(k) > len(suf_k):
                stem = k[:-len(suf_k)]
                if stem in HI["units"] and HI["units"][stem] >= 2:
                    return _c("U", HI["units"][stem], _written_suffix(core), False, "hi", False, stem), ""
                if stem in HI["hundred"]:
                    return _c("H", 100, _written_suffix(core), False, "hi", False, stem), ""
    else:
        r = te_lex.te_ordinal(core, TE["units"], _tkey) or te_lex.te_ordinal_o(core, TE["units"], _tkey)
        if r is not None:
            return _c("U", r[0], r[1], False, "te", False, k), ""
        for suf in te_lex.TE_CASE_SUFFIXES:           # రెండులో = రెండు + లో
            if k.endswith(suf) and len(k) > len(suf):
                stem = k[:-len(suf)]
                if stem in TE["units"]:
                    v = TE["units"][stem]
                    return _c("U", v, None, v <= 9, "te", 20 <= v < 100 and v % 10 == 0, stem), suf
                if stem in TE["big"]:
                    return _c("B", TE["big"][stem], None, False, "te", False, stem), suf
                if stem in TE["hundred"]:
                    return _c("H", 100, None, False, "te", False, stem), suf
    return None, ""


# ----------------------------------------------------------------------------- grammar
def _parse_cardinal(cls, i, allow_bare_big=True):
    """Place-value reader -> (Fraction value, j, ordinal suffix) or None.

    unit(0-99) [sau] [big] ...; bigs fall left to right (lakh before hazaar); a bigger big after a smaller one
    multiplies everything so far ("दो हज़ार करोड़" = 2000 crore).  Telugu and English allow tens + unit
    ("ఇరవై ఐదు", "twenty five").
    """
    n = len(cls)
    total = group = Fraction(0)
    have_u = have_h = last_tens = False
    last_big = None
    j = i
    consumed = False
    ordsuf = None
    while j < n:
        c = cls[j]
        if c is None:
            break
        k = c.kind
        if k == "U":
            if have_u:
                if not (last_tens and c.lang in ("te", "en") and c.val < 10 and not c.tens):
                    break
            group += c.val
            have_u, last_tens, consumed = True, c.tens, True
            j += 1
            if c.ord:
                ordsuf = c.ord
                break
        elif k == "H":
            if have_u and not have_h and group < 100:
                group *= 100
            elif group == 0 and not have_u and not have_h:
                if c.word in TE_PLURAL_ONLY and not consumed:
                    break
                group = Fraction(100)
            else:
                break
            have_h, have_u, last_tens, consumed = True, False, False, True
            j += 1
            if c.ord:
                ordsuf = c.ord
                break
        elif k == "B":
            m = c.val
            bare = group == 0 and total == 0 and not consumed
            if bare and (not allow_bare_big or c.word in (_K("अरब"), _K("खरब")) or c.word in TE_PLURAL_ONLY):
                break
            if bare:
                total = Fraction(m)
            elif group == 0:
                if last_big is not None and m > last_big:
                    total = total * m
                else:
                    break
            elif last_big is not None and m > last_big:
                total = (total + group) * m
            elif last_big is None or m < last_big:
                total += group * m
            else:
                break
            last_big = m
            group = Fraction(0)
            have_u = have_h = last_tens = False
            consumed = True
            j += 1
        else:
            break
        if c.brk:
            break
    if not consumed:
        return None
    return total + group, j, ordsuf


def _fmt(v):
    v = Fraction(v)
    if v.denominator == 1:
        return str(v.numerator)
    ip, rem = divmod(v.numerator, v.denominator)
    s = str(ip) + "."
    for _ in range(12):
        rem *= 10
        d, rem = divmod(rem, v.denominator)
        s += str(d)
        if rem == 0:
            break
    return s


def _digit_run(cls, j, minlen):
    """Run of single-digit words, with डबल / ट्रिपल repeaters.  -> (digits, j_end) or None."""
    n = len(cls)
    out, k, ends = [], j, []
    while k < n:
        c = cls[k]
        if c is not None and c.kind == "U" and c.digit and not c.ord:
            out.append(str(c.val))
            k += 1
        elif c is not None and c.kind == "R" and k + 1 < n and cls[k + 1] is not None and cls[k + 1].kind == "U" \
                and cls[k + 1].digit and not cls[k + 1].ord and not c.brk:
            out.append(str(cls[k + 1].val) * c.val)
            k += 2
        else:
            break
        ends.append((k, len(out)))
        if cls[k - 1].brk:
            break
    if k < n and cls[k] is not None and cls[k].kind in ("H", "B") and ends:   # the last digit belongs to "sau"/"hazaar"
        ends.pop()
        if ends:
            k, cnt = ends[-1]
            out = out[:cnt]
    if not ends or len("".join(out)) < minlen:
        return None
    return "".join(out), k


def _decimal(cls, i):
    """[integer] दशमलव / point  digit words -> (text, j) or None."""
    n = len(cls)
    c = cls[i]
    if c is not None and c.kind == "D":
        ip, j = Fraction(0), i
    else:
        r = _parse_cardinal(cls, i)
        if r is None or r[2] is not None:
            return None
        ip, j, _ = r
        if j >= n or cls[j] is None or cls[j].kind != "D" or cls[j - 1].brk:
            return None
    dc = cls[j]
    # loanword "पॉइंट" / "point" needs an integer part; "दशमलव" does not
    if j == i and dc.word not in (_K("दशमलव"), _tkey("దశాంశం")):
        return None
    k = j + 1
    digs = []
    while k < n and cls[k] is not None and cls[k].kind == "U" and not cls[k].ord and cls[k].val < 100 \
            and (cls[k].digit or cls[k].val >= 10):
        digs.append(str(cls[k].val) if cls[k].val < 10 else "%02d" % cls[k].val)
        k += 1
        if cls[k - 1].brk:
            break
    if not digs:
        return None
    return "%s.%s" % (_fmt(ip), "".join(digs)), k


def _frac(cls, i):
    """सवा / साढ़े / पौने / डेढ़ / ढाई [unit] [sau|hazaar|lakh|karod] -> (Fraction, j, name, unit) or None."""
    n = len(cls)
    c = cls[i]
    if c is None or c.kind != "F":
        return None
    name = c.val
    j = i + 1

    def mult_at(j):
        if j < n and cls[j] is not None and cls[j].kind in ("H", "B") and not cls[j].ord and not cls[j - 1].brk \
                and cls[j].word not in (_K("अरब"), _K("खरब")):
            return cls[j].val, j + 1
        return None, j

    if name in ("dedh", "dhai", "paun"):
        m, j = mult_at(j)
        return {"dedh": Fraction(3, 2), "dhai": Fraction(5, 2), "paun": Fraction(3, 4)}[name] * (m or 1), j, name, None
    off = {"sava": Fraction(1, 4), "sadhe": Fraction(1, 2), "paune": Fraction(-1, 4)}[name]
    u = None
    if j < n and cls[j] is not None and cls[j].kind == "U" and not cls[j].ord and 1 <= cls[j].val <= 99 \
            and cls[j].lang == "hi" and not c.brk:
        u = cls[j].val
        j += 1
    m, j2 = mult_at(j)
    if u is None and m is None:
        return None
    base = (u if u is not None else 1) + off
    if m is not None:
        return base * m, j2, name, None
    return base, j, name, u


def _en_year(cls, toks, i):
    """nineteen sixty seven -> 1967 ; twenty twenty -> 2020 ; nineteen oh five -> 1905."""
    n = len(cls)
    c = cls[i]
    if c is None or c.lang != "en" or c.kind != "U" or c.val not in (19, 20) or c.brk:
        return None
    j = i + 1
    if j >= n:
        return None
    if toks[j]["core"].lower() == "oh" and j + 1 < n and cls[j + 1] is not None and cls[j + 1].lang == "en" \
            and cls[j + 1].digit and cls[j + 1].val >= 1:
        return "%d0%d" % (c.val, cls[j + 1].val), j + 2
    d = cls[j]
    if d is None or d.lang != "en" or d.kind != "U" or d.digit or d.val < 10:
        return None
    if d.tens:
        yy = d.val
        k = j + 1
        if not d.brk and k < n and cls[k] is not None and cls[k].lang == "en" and cls[k].digit and 1 <= cls[k].val <= 9:
            yy += cls[k].val
            k += 1
        return "%d%02d" % (c.val, yy), k
    return "%d%02d" % (c.val, d.val), j + 1


def _bare_one_ok(toks, j, policy):
    if policy != "context":
        return policy == "always"
    nxt = _K(toks[j]["core"]) if j < len(toks) else ""
    return nxt in HI_MEASURE_AFTER_ONE


HI_NUM_PREV = {_K(w) for w in "या और से व सिर्फ केवल कुल लगभग करीब तकरीबन सिर्फ़".split()}


def _bare_two_ok(toks, i, j, policy):
    """Lone 'दो': the number 2 or the verb 'give'.  Heuristic, see research/numbers.md.
    numeral if a measure word follows; verb after a pronoun / verb stem / '...ने', before ना/ज़रा, or as the last word
    of a longer utterance unless the word before it is a conjunction or approximator (एक या दो, सिर्फ दो)."""
    if policy != "context":
        return policy == "always"
    prev = _K(toks[i - 1]["core"]) if i > 0 else ""
    nxt = _K(toks[j]["core"]) if j < len(toks) else ""
    if nxt in HI_MEASURE_AFTER_ONE:
        return True
    if prev in HI_DAT_PRON or (i > 0 and prev.endswith(_K("ने"))) or nxt in HI_AFTER_VERB_DO:
        return False
    final = j >= len(toks) or bool(toks[j - 1]["post"])
    if final and len(toks) > 1 and prev not in HI_NUM_PREV:
        return False
    return True


def _te_one_ok(toks, j, policy):
    if policy != "context":
        return policy == "always"
    nxt = _tkey(toks[j]["core"]) if j < len(toks) else ""
    return nxt in {_tkey(w) for w in te_lex.TE_MEASURE_AFTER_ONE}


def _hhmm_pair(cls, toks, i, lang, cue_before):
    """'छह तीस' read as a clock time: hour 1-12 followed by minutes 1-59, only with a cue (बजे after it, a time-of-day
    word before it, or a previous clock time joined by और/से/तक)."""
    n = len(cls)
    if i + 1 >= n or cls[i] is None or cls[i + 1] is None or cls[i].brk:
        return None
    a, b = cls[i], cls[i + 1]
    if a.kind != "U" or b.kind != "U" or a.ord or b.ord or a.lang == "en" or not (1 <= a.val <= 12) \
            or not (5 <= b.val <= 59) or b.val % 5 != 0 and b.val not in (1, 59):
        return None
    if a.digit is False and a.val > 12:
        return None
    after = _K(toks[i + 2]["core"]) if i + 2 < n else ""
    if cue_before or after == _K("बजे"):
        return i + 2, "%d:%02d" % (a.val, b.val)
    return None


# ----------------------------------------------------------------------------- main entry point
def find_numbers(text, lang="hi", digit_run=3, bare_one="context", bare_two="context", bare_big=True, percent=True,
                 english=True, times=True, ordinals=True, rupee=False):
    """-> (tokens, spans) with spans = [(i, j, out_text, kind)] over token indices, j exclusive."""
    if lang not in ("hi", "te"):
        raise ValueError("lang must be 'hi' or 'te'")
    toks = _tokenise(text, lang)
    cls, glued = [], []
    for t in toks:
        c, suf = _classify(t["core"], lang, english)
        if c is not None and c.ord and not ordinals:
            c, suf = None, ""
        if c is not None:
            c = c._replace(brk=bool(suf) or (bool(t["post"])))
        cls.append(c)
        glued.append(suf)
    n = len(toks)
    spans = []
    i = 0
    last_time_end = -1                             # token index just after the previous clock-time span
    connectors = {_K("और"), _K("से"), _K("तक"), _tkey("మరియు"), _tkey("నుండి")}
    while i < n:
        cue = i > 0 and (_K(toks[i - 1]["core"]) in HI_TIME_CUE or _tkey(toks[i - 1]["core"]) in TE_TIME_CUE
                         or (last_time_end == i - 1 and _K(toks[i - 1]["core"]) in connectors)
                         or (last_time_end == i - 1 and _tkey(toks[i - 1]["core"]) in connectors))
        res = None if cls[i] is None else _try_at(toks, cls, glued, i, lang, digit_run, bare_one, bare_two, bare_big,
                                                  percent, times, cue, rupee)
        if res is None:
            i += 1
            continue
        j, out, kind = res
        spans.append((i, j, out, kind))
        if kind == "time":
            last_time_end = j
        i = j
    return toks, spans, glued


def _try_at(toks, cls, glued, i, lang, digit_run, bare_one, bare_two, bare_big, percent, times, cue, rupee=False):
    n = len(toks)

    def finish(j, out, kind):
        if rupee and j < n and not toks[j - 1]["post"] and (_K(toks[j]["core"]) in RUPEE_HI or _tkey(toks[j]["core"]) in RUPEE_TE):
            return j + 1, "\u20b9" + out, kind
        if percent and j < n and cls[j] is not None and cls[j].kind == "P" and not cls[j - 1].brk:
            out += "%"
            j += 1
        if glued[j - 1]:
            out += glued[j - 1]
        return j, out, kind

    r = _decimal(cls, i)
    if r is not None:
        return finish(r[1], r[0], "decimal")
    r = _frac(cls, i)
    if r is not None:
        val, j, name, u = r
        if times and j < n and _K(toks[j]["core"]) == _K("बजे") and not cls[j - 1].brk:
            hh = {"dedh": 1, "dhai": 2}.get(name, u)
            mm = {"sava": 15, "sadhe": 30, "paune": 45, "dedh": 30, "dhai": 30}.get(name)
            if hh is not None and mm is not None:
                if name == "paune":
                    hh = 12 if hh == 1 else hh - 1
                return j, "%d:%02d" % (hh, mm), "time"
        return finish(j, _fmt(val), "fraction")
    if digit_run:
        r = _digit_run(cls, i, digit_run)
        if r is not None:
            return r[1], r[0], "digits"
    r = _en_year(cls, toks, i)
    if r is not None:
        return r[1], r[0], "year"
    if times and cls[i].kind == "U" and cls[i].lang == "hi" and not cls[i].ord and 1 <= cls[i].val <= 12 and i + 3 < n \
            and _K(toks[i + 1]["core"]) == _K("बजकर") and cls[i + 2] is not None and cls[i + 2].kind == "U" \
            and 0 <= cls[i + 2].val <= 59 and _K(toks[i + 3]["core"]) == _K("मिनट"):
        return i + 4, "%d:%02d" % (cls[i].val, cls[i + 2].val), "time"
    if times:
        r = _hhmm_pair(cls, toks, i, lang, cue)
        if r is not None:
            return r[0], r[1], "time"
    r = _parse_cardinal(cls, i, allow_bare_big=bare_big)
    if r is None:
        return None
    val, j, ordsuf = r
    c0 = cls[i]
    if j == i + 1 and ordsuf is None and c0.kind == "U" and c0.lang == "hi":
        if c0.val == 1 and c0.word == _K("एक") and not _bare_one_ok(toks, j, bare_one):
            return None
        if c0.val == 2 and c0.word == _K("दो") and not _bare_two_ok(toks, i, j, bare_two):
            return None
    if j == i + 1 and ordsuf is None and c0.kind == "U" and c0.lang == "te" and c0.val == 1 and not _te_one_ok(toks, j, bare_one):
        return None
    if ordsuf:
        return j, _fmt(val) + ordsuf, "ordinal"
    return finish(j, _fmt(val), "cardinal")


def to_digits(text, lang="hi", **policy):
    """Replace spoken numbers in `text` with digits; every other word is returned untouched."""
    toks, spans, _ = find_numbers(text, lang, **policy)
    starts = {s[0]: s for s in spans}
    res, i = "", 0
    while i < len(toks):
        if i in starts:
            _, j, o, _k = starts[i]
            piece, nxt, sp = toks[i]["pre"] + o + toks[j - 1]["post"], j, toks[i]["sp"]
        else:
            t = toks[i]
            piece, nxt, sp = t["pre"] + t["core"] + t["post"], i + 1, t["sp"]
        res += (" " if (sp and res) else "") + piece
        i = nxt
    return res


if __name__ == "__main__":
    lang = sys.argv[2] if len(sys.argv) > 2 else "hi"
    if len(sys.argv) >= 2:
        print(to_digits(sys.argv[1], lang))
    else:
        for line in sys.stdin:
            print(to_digits(line.rstrip("\n"), lang))
