"""Unit cases for itn.to_digits.  (input, expected, lang, category).  Run: python -I test_itn.py [-v]

Written by hand BEFORE looking at the ITN output (expected values are what a Hindi / Telugu speaker would write),
so the first-run pass rate is recorded separately from the pass rate after fixes (see research/numbers.md).
Sources for fractional / time usage: https://sanskrit-shiksha.com/blog/hindi-numbers-1-to-100 (read live 2026-12-04):
  सवा पाँच बजे 5:15, साढ़े चार बजे 4:30, पौने छह बजे 5:45, डेढ़ बजे 1:30, ढाई बजे 2:30, ढाई सौ 250,
  सवा दो 2.25, साढ़े तीन 3.5, पौने चार 3.75, डेढ़ किलो 1.5 kg.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from itn import to_digits  # noqa: E402

CASES = [
    # ---- cardinals, amounts
    ("ढाई सौ रुपये", "250 रुपये", "hi", "amount"),
    ("पाँच सौ बीस रुपये", "520 रुपये", "hi", "amount"),
    ("एक हज़ार रुपये", "1000 रुपये", "hi", "amount"),
    ("दो हज़ार पाँच सौ", "2500", "hi", "amount"),
    ("तीन लाख पचास हज़ार", "350000", "hi", "amount"),
    ("एक करोड़ बीस लाख", "12000000", "hi", "amount"),
    ("दो करोड़ पाँच लाख तीन हज़ार चार सौ बारह", "20503412", "hi", "amount"),
    ("सौ रुपये", "100 रुपये", "hi", "amount"),
    ("हज़ार रुपये", "1000 रुपये", "hi", "amount"),
    ("एक लाख", "100000", "hi", "amount"),
    ("सवा सौ रुपये", "125 रुपये", "hi", "amount"),
    ("डेढ़ सौ", "150", "hi", "amount"),
    ("डेढ़ हज़ार", "1500", "hi", "amount"),
    ("ढाई लाख", "250000", "hi", "amount"),
    ("साढ़े तीन सौ", "350", "hi", "amount"),
    ("सवा दो सौ", "225", "hi", "amount"),
    ("पौने तीन सौ", "275", "hi", "amount"),
    ("दो हज़ार करोड़", "20000000000", "hi", "amount"),
    ("निन्यानवे", "99", "hi", "amount"),
    ("अट्ठानवे रुपये पचास पैसे", "98 रुपये 50 पैसे", "hi", "amount"),
    ("उनतीस", "29", "hi", "amount"),
    ("इक्यावन रुपये", "51 रुपये", "hi", "amount"),
    # ---- fractions
    ("सवा दो", "2.25", "hi", "fraction"),
    ("साढ़े तीन किलो", "3.5 किलो", "hi", "fraction"),
    ("पौने चार घंटे", "3.75 घंटे", "hi", "fraction"),
    ("डेढ़ किलो चीनी", "1.5 किलो चीनी", "hi", "fraction"),
    ("ढाई घंटे", "2.5 घंटे", "hi", "fraction"),
    # ---- decimals / percent / ordinals
    ("तीन दशमलव एक चार", "3.14", "hi", "decimal"),
    ("दशमलव पाँच", "0.5", "hi", "decimal"),
    ("दो दशमलव पाँच शून्य", "2.50", "hi", "decimal"),
    ("छः point five", "6.5", "hi", "decimal"),
    ("बीस प्रतिशत छूट", "20% छूट", "hi", "percent"),
    ("पचास प्रतिशत", "50%", "hi", "percent"),
    ("ग्यारहवीं और बारहवीं कक्षा", "11वीं और 12वीं कक्षा", "hi", "ordinal"),
    ("इक्कीसवीं सदी", "21वीं सदी", "hi", "ordinal"),
    ("पाँचवाँ दिन", "5वाँ दिन", "hi", "ordinal"),
    # ---- phone numbers, OTPs, digit runs
    ("नौ आठ सात छह पाँच चार तीन दो एक शून्य", "9876543210", "hi", "phone"),
    ("मेरा नंबर नौ आठ सात छह पाँच चार तीन दो एक शून्य है", "मेरा नंबर 9876543210 है", "hi", "phone"),
    ("नौ एक आठ सात शून्य शून्य एक दो तीन चार", "9187001234", "hi", "phone"),
    ("डबल नौ आठ सात", "99987"[:0] + "9987", "hi", "phone"),
    ("ट्रिपल पाँच एक", "5551", "hi", "phone"),
    ("ओटीपी चार सात एक नौ", "ओटीपी 4719", "hi", "phone"),
    ("पिन कोड एक दो शून्य शून्य शून्य एक", "पिन कोड 120001", "hi", "phone"),
    ("नौ आठ सात छह पाँच", "98765", "hi", "phone"),
    ("ज़ीरो आठ शून्य शून्य तीन", "08003", "hi", "phone"),
    ("मेरा नंबर है आठ आठ शून्य एक", "मेरा नंबर है 8801", "hi", "phone"),
    # ---- dates
    ("पंद्रह अगस्त उन्नीस सौ सैंतालीस", "15 अगस्त 1947", "hi", "date"),
    ("छब्बीस जनवरी उन्नीस सौ पचास", "26 जनवरी 1950", "hi", "date"),
    ("दो हज़ार चौबीस", "2024", "hi", "date"),
    ("एक जनवरी दो हज़ार पच्चीस", "1 जनवरी 2025", "hi", "date"),
    ("तीन मार्च", "3 मार्च", "hi", "date"),
    ("दो हज़ार दो में", "2002 में", "hi", "date"),
    ("उन्नीस सौ अस्सी के दशक में", "1980 के दशक में", "hi", "date"),
    ("nineteen sixty seven", "1967", "hi", "date"),
    # ---- times
    ("सवा पाँच बजे", "5:15 बजे", "hi", "time"),
    ("साढ़े चार बजे", "4:30 बजे", "hi", "time"),
    ("पौने छह बजे", "5:45 बजे", "hi", "time"),
    ("डेढ़ बजे", "1:30 बजे", "hi", "time"),
    ("ढाई बजे", "2:30 बजे", "hi", "time"),
    ("तीन बजे", "3 बजे", "hi", "time"),
    ("एक बजे", "1 बजे", "hi", "time"),
    ("ग्यारह बजकर पैंतीस मिनट", "11:35", "hi", "time"),
    ("सुबह छह तीस बजे", "सुबह 6:30 बजे", "hi", "time"),
    ("शाम सात बजकर दस मिनट पर", "शाम 7:10 पर", "hi", "time"),
    # ---- adversarial: must NOT be converted
    ("एक बार आओ", "एक बार आओ", "hi", "adversarial"),
    ("एक आदमी आया", "एक आदमी आया", "hi", "adversarial"),
    ("मुझे दो", "मुझे दो", "hi", "adversarial"),
    ("उसे जाने दो", "उसे जाने दो", "hi", "adversarial"),
    ("मुझे पानी दे दो", "मुझे पानी दे दो", "hi", "adversarial"),
    ("हज़ारों लोग आए", "हज़ारों लोग आए", "hi", "adversarial"),
    ("लाखों रुपये", "लाखों रुपये", "hi", "adversarial"),
    ("सऊदी अरब", "सऊदी अरब", "hi", "adversarial"),
    ("संयुक्त अरब अमीरात", "संयुक्त अरब अमीरात", "hi", "adversarial"),
    ("सैकड़ों साल पहले", "सैकड़ों साल पहले", "hi", "adversarial"),
    ("एकता में बल है", "एकता में बल है", "hi", "adversarial"),
    ("दोनों हाथ", "दोनों हाथ", "hi", "adversarial"),
    ("नौसेना का जहाज", "नौसेना का जहाज", "hi", "adversarial"),
    ("पहला दिन", "पहला दिन", "hi", "adversarial"),
    ("साथ में", "साथ में", "hi", "adversarial"),
    ("वह सात समंदर पार गया", "वह 7 समंदर पार गया", "hi", "adversarial"),  # genuine numeral inside an idiom
    ("दसों दिशाएँ", "दसों दिशाएँ", "hi", "adversarial"),
    ("रात को देर तक", "रात को देर तक", "hi", "adversarial"),
    ("तीसरा कमरा", "तीसरा कमरा", "hi", "adversarial"),
    ("मैं एक सौ बीस रुपये दूँगा", "मैं 120 रुपये दूँगा", "hi", "adversarial"),  # एक inside a number must convert
    ("मुझे दो किलो आलू दो", "मुझे 2 किलो आलू दो", "hi", "adversarial"),     # number दो and verb दो in one sentence
    ("अरब देशों में", "अरब देशों में", "hi", "adversarial"),
    ("दो अरब लोग", "2000000000 लोग", "hi", "adversarial"),
    ("पाँच-छह दिन", "5-6 दिन", "hi", "adversarial"),
    # ---- Telugu
    ("రెండు వేల రెండులో", "2002లో", "te", "te"),
    ("పంతొమ్మిది వందల అరవై మూడులో", "1963లో", "te", "te"),
    ("నూట ఇరవై కిలోమీటర్ల దూరం", "120 కిలోమీటర్ల దూరం", "te", "te"),
    ("ఇరవై ఐదు మంది", "25 మంది", "te", "te"),
    ("మూడు లక్షల ముప్పై వేల మందిలో", "330000 మందిలో", "te", "te"),
    ("పదివేల సంవత్సరాల క్రితం", "10000 సంవత్సరాల క్రితం", "te", "te"),
    ("ఒక కోటి యాభై లక్షలు", "15000000", "te", "te"),
    ("రెండు వందలు", "200", "te", "te"),
    ("తొంభై తొమ్మిది", "99", "te", "te"),
    ("ఇరవై శాతం", "20%", "te", "te"),
    ("పదమూడవ శతాబ్దం", "13వ శతాబ్దం", "te", "te"),
    ("ఒక బాంబు పేలింది", "ఒక బాంబు పేలింది", "te", "te"),
    ("వందల మంది", "వందల మంది", "te", "te"),
    ("తొమ్మిది ఎనిమిది ఏడు ఆరు ఐదు నాలుగు", "987654", "te", "te"),
    ("ఇరవై నాలుగు గంటలు", "24 గంటలు", "te", "te"),
    ("వెయ్యి రూపాయలు", "1000 రూపాయలు", "te", "te"),
    ("రెండు పాయింట్ ఐదు", "2.5", "te", "te"),
]


def run(verbose=False):
    ok = 0
    by = {}
    fails = []
    for src, exp, lang, cat in CASES:
        got = to_digits(src, lang)
        good = got == exp
        ok += good
        a = by.setdefault(cat, [0, 0])
        a[0] += good
        a[1] += 1
        if not good:
            fails.append((src, exp, got, lang, cat))
    print("pass %d / %d (%.1f%%)" % (ok, len(CASES), 100.0 * ok / len(CASES)))
    for k, (a, b) in by.items():
        print("  %-12s %d/%d" % (k, a, b))
    if verbose or fails:
        for f in fails:
            print("FAIL [%s/%s] %r\n   expected %r\n   got      %r" % (f[3], f[4], f[0], f[1], f[2]))
    return ok, len(CASES), fails


if __name__ == "__main__":
    sys.exit(1 if run(verbose="-v" in sys.argv)[2] else 0)
