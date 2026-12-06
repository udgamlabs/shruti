"""Telugu number lexicon.

Sources (search-index copies, crawl dates in brackets; not fetched live):
  https://en.wikibooks.org/wiki/Telugu%2FNumbers  (2026-08-24)           units, tens, vanda/nuru, veyyi
  https://languagesandnumbers.com/how-to-count-in-telugu/en/tel (2026-11-19)  lakshala, koti
  https://speakfluentli.com/telugu/blog/telugu-numbers-1-to-100 (2026-10-02)  padhnalugu, padihenu, paddenimidi, pantommidi, oka
  https://kids.codingmarble.com/numbers-in-telugu (2026-09-26)           padnaalugu
  https://thetelugucalendar.com/te/telugu-numbers (2026-11-14)           vandalu->vandala, velu->vela, lakshalu->lakshala,
                                                                         kotlu->kotla before another number; nuta for 101-199
  num2words 0.5.14 lang_TE.py: second list for 11-99 (used by check_lexicon.py)
Variants that appeared only in the Shruti output (dev half) are in TE_DATA_VARIANTS.
"""
TE_UNITS = {
    0: ["సున్న", "సున్నా"],
    1: ["ఒకటి", "ఒక"], 2: ["రెండు"], 3: ["మూడు"], 4: ["నాలుగు"], 5: ["ఐదు", "అయిదు"], 6: ["ఆరు"], 7: ["ఏడు"],
    8: ["ఎనిమిది"], 9: ["తొమ్మిది"], 10: ["పది"],
    11: ["పదకొండు"], 12: ["పన్నెండు"], 13: ["పదమూడు"], 14: ["పధ్నాలుగు", "పద్నాలుగు"],
    15: ["పదిహేను", "పదునయిదు"], 16: ["పదహారు"], 17: ["పదిహేడు"], 18: ["పద్దెనిమిది", "పధ్ధెనిమిది"],
    19: ["పందొమ్మిది", "పంతొమ్మిది"],
    20: ["ఇరవై"], 30: ["ముప్పై"], 40: ["నలభై"], 50: ["యాభై"], 60: ["అరవై"], 70: ["డెబ్బై"], 80: ["ఎనభై"], 90: ["తొంభై"],
}
# spelling variants seen in Shruti's Telugu output on the dev half (filled by dev_variants.py)
TE_DATA_VARIANTS = {}
for _v, _ws in TE_DATA_VARIANTS.items():
    TE_UNITS.setdefault(_v, []).extend(_ws)

# hundred: వంద / నూరు; నూట before another number (101-199); plural forms before another number
TE_HUNDRED = ["వంద", "నూరు", "నూట", "వందల", "వందలు"]
TE_BIG = {"వెయ్యి": 10**3, "వేయి": 10**3, "వేల": 10**3, "వేలు": 10**3, "వేయిల": 10**3,   # వేయిల: form produced by num2words 0.5.14
          
          "లక్ష": 10**5, "లక్షల": 10**5, "లక్షలు": 10**5,
          "కోటి": 10**7, "కోట్ల": 10**7, "కోట్లు": 10**7}
# plural / linking forms: "వందల మంది" = hundreds of people, so alone they are not converted (singular వంద, వెయ్యి, లక్ష, కోటి, నూట are)
TE_PLURAL_ONLY = ["వందల", "వందలు", "వేల", "వేలు", "వేయిల", "లక్షల", "లక్షలు", "కోట్ల", "కోట్లు"]
TE_DECIMAL = ["దశాంశం", "పాయింట్", "పాయింటు", "బిందువు"]
TE_PERCENT = ["శాతం"]
TE_REPEAT = {"డబుల్": 2, "ట్రిపుల్": 3}
TE_CASE_SUFFIXES = ["లోని", "నుండి", "వరకు", "లో", "కి", "కు", "ను", "ని", "తో", "గా", "పై", "ల"]
TE_GLUE_REMAINDERS = ["వేల", "వేలు", "వందల", "వందలు", "లక్షల", "లక్షలు", "కోట్ల", "కోట్లు", "మంది", "శాతం"]
TE_MEASURE_AFTER_ONE = set("కిలో కిలోమీటర్ కిలోమీటర్లు మీటర్ మీటర్లు లీటర్ లీటరు రూపాయి రూపాయలు డాలర్ నిమిషం నిమిషాలు గంట గంటలు సెకను శాతం వేల వందల లక్ష కోటి".split())


def te_ordinal(core, units, key):
    """Regular Telugu ordinal: number word without its final vowel sign + వ  (రెండు -> రెండవ, పదమూడు -> పదమూడవ).
    -> (value, 'వ') or None."""
    k = key(core)
    if not k.endswith("వ") or len(k) < 3:
        return None
    stem = k[:-1]
    for w, v in units.items():
        if v < 2 or v > 19:
            continue
        if w[:-1] == stem and w[-1] in "ుి":      # final u / i vowel sign dropped
            return v, "వ"
        if w == stem:                                          # nalugu -> nalugava keeps the sign
            return v, "వ"
    return None


def te_ordinal_o(core, units, key):
    """Spoken ordinal ending -ో (రెండో, ఆరో, పదమూడో) -> (value, 'వ') written as 13వ like the FLEURS references."""
    k = key(core)
    if not k.endswith("ో") or len(k) < 3:
        return None
    stem = k[:-1]
    for w, v in units.items():
        if 2 <= v <= 19 and w[:-1] == stem and w[-1] in "\u0c41\u0c3f":
            return v, "వ"
    return None
