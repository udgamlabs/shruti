"""Tests for phonetic_match.py. No pytest needed:  python test_phonetic_match.py
REAL data: every Hindi / Telugu word, sentence and clip name below is an actual FLEURS reference word / Shruti 4-bit ONNX output from the
TEST half of the split used to fit the costs (FLEURS test pairs made by research/make_pairs.py; clip file names are given).
NOT real data (no Shruti output exists in this lab for them): the 7 other Brahmic scripts (a real Hindi pair moved by code-point offset)
and the plain-distance fallback strings (Urdu, Ol Chiki, Meetei Mayek) - those only test the code path."""
import os
import sys
import unicodedata

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import phonetic_match as pm

# real hypotheses (Shruti output, unedited except that the punctuation Shruti never writes is absent)
HI_1 = "इस साल के शुरुआत में तप्पन साल के कुओमो ने अपना शासन कल शुरू किया और पिछले महीने सामान्य इंगेक्ट विभागों का वैद्य बनाने वाले वीर पर हस्ताक्षर किए"  # 3325356868069084751.wav
HI_2 = "जैसे चाँद पृथ्वी पर एक खींचाओ पैदा कर च्वार पाटे का कारण बनता है वैसे ही मिल की वे भी दोनों आकाश दंगा पर एक बल लगाता है"                        # 9144832777583634056.wav
HI_3 = "स्कीम मार्को एक hiking लंबी पैदल यात्रा मार्ग जैसा ही सोचें"                                                                          # 7251883826251297781.wav
TE_1 = ("ఏది ఏమైనప్పటికీ రాత్రికి రాత్రే పథకాన్ని అమలు చేసి soviet union red ఆర్మీకి చెందిన ఎనిమిది లక్షల మంది సైనికులు రిగాశ్రాంతి ఉప్పందం "
        "soviet police non aggression ఉప్పందం మరియు ఇతర అంతర్జాతీయ ఉప్పందాలు")                                                              # 15624631696857994539.wav (first part)
TE_2 = "కొన్ని షిప్‍లు బ్రోచర్‍లలో బెడ్‍లైన్ జన్మని చూపించాయి మీరు పైన ఉన్న మ్యాప్‍ను చూసినట్లయితే బెడ్‍లైన్ సముద్రం"   # 8106565973185555932.wav (contains ZWJ)
TE_3 = "చంద్రుడి భూమిపై ఉన్న సముద్రాలలో ఆటపోర్ట్‌లు కలిగించినట్లు సాగిట్టarius galaxy పైన పాల పొంత ప్రభావం చూపుతుంది"                          # 9463227508001465543.wav


def spans(result):
    return sorted((r["start_word"], r["end_word"]) for r in result)


# (true reference word, what Shruti wrote, the wrong word plain Levenshtein ranks first in the language's vocabulary, clip)
REAL_RANKING = [
    ("द्वीप", "दीप", "दी", "9471934202997676528.wav"),
    ("कार्रवाई", "करवाई", "करवाया", "8784492922097846920.wav"),
    ("जाएगी", "जाए", "जा", "12512559449321338479.wav"),
    ("बातचीत", "बची", "बचत", "11099457867420986000.wav"),
    ("कैट्स", "कैट", "कीट", "6417091804019608693.wav"),
    ("కాళ్ళపై", "కాలపై", "కారుపై", "13931724726266327621.wav"),
    ("సాహెల్", "సాహిళ", "మహిళ", "8865342851253332683.wav"),
    ("జర్మనీని", "జన్మని", "అన్ని", "8106565973185555932.wav"),
    ("మహాసముద్రంలో", "సముద్రంలో", "సముద్రం", "756081290855564466.wav"),
    ("ఫ్లాగ్స్టాఫ్లో", "స్టాఫ్లో", "సెట్లో", "13517516457085833867.wav"),
]


def test_real_pairs_rank_true_word_first():
    for true, heard, wrong, clip in REAL_RANKING:
        assert pm.distance(true, heard, plain=True) > pm.distance(wrong, heard, plain=True), (true, "plain would already be right", clip)
        assert pm.distance(true, heard) < pm.distance(wrong, heard), (true, heard, wrong, clip)
        r = pm.match(heard, [true, wrong], threshold=0.5)
        assert r and r[0]["keyword"] == true, (true, heard, r, clip)          # one heard span goes to the closest keyword only


def test_real_sentences_hindi():
    r = pm.match(HI_1, ["शासनकाल", "अपना", "हस्ताक्षर"], lang="hi")          # 'शासन कल' = recogniser split the real word शासनकाल
    assert {x["keyword"]: (x["start_word"], x["end_word"]) for x in r} == {"अपना": (10, 11), "शासनकाल": (11, 13), "हस्ताक्षर": (27, 28)}, r
    r = pm.match(HI_2, ["मिल्की वे", "आकाशगंगा"])
    assert {x["keyword"]: (x["start_word"], x["end_word"]) for x in r} == {"मिल्की वे": (16, 19), "आकाशगंगा": (21, 23)}, r
    r = pm.match(HI_3, ["पैदल यात्रा", "मार्ग को"])
    assert (5, 7, 0.0) in [(x["start_word"], x["end_word"], x["score"]) for x in r]          # exact two-word keyword
    assert any(x["keyword"] == "मार्ग को" and (x["start_word"], x["end_word"]) == (1, 2) for x in r)   # glued words 'मार्को'
    # English word Shruti wrote in Latin letters: an Indic-script keyword for it cannot match (different scripts -> plain distance ~ 1)
    assert pm.match(HI_3, ["हाईकिंग"]) == []


def test_real_sentences_telugu():
    r = pm.match(TE_1, ["ఒప్పందం", "ఒప్పందాలు"])                               # ఒ heard as ఉ (o -> u)
    assert [(x["keyword"], x["start_word"]) for x in r] == [("ఒప్పందం", 17), ("ఒప్పందం", 22), ("ఒప్పందాలు", 26)], r
    r = pm.match(TE_1, ["రిగా శాంతి"], threshold=0.2)                           # two words heard as one: రిగాశ్రాంతి (score 0.17)
    assert spans(r) == [(16, 17)], r
    assert pm.match(TE_1, ["రిగా శాంతి"]) == []                                   # default threshold is stricter than 0.17
    r = pm.match(TE_2, ["షిప్ లు", "మ్యాప్ ని"])                                  # zero-width joiner removed, words glued
    assert {x["keyword"]: (x["start_word"], x["end_word"]) for x in r} == {"షిప్ లు": (1, 2), "మ్యాప్ ని": (9, 10)}, r
    r = pm.match(TE_3, ["పాలపుంత", "ఉన్నసముద్రాలలో"])                           # split by the recogniser
    assert {x["keyword"]: (x["start_word"], x["end_word"]) for x in r} == {"పాలపుంత": (9, 11), "ఉన్నసముద్రాలలో": (2, 4)}, r


def test_nine_scripts():
    """Real Hindi pair (clip 8964796570309917802.wav): reference अरस्तू, Shruti wrote अरस्तु (long u -> short u). Same offsets in all 9 blocks."""
    ref, hyp = "अरस्तू", "अरस्तु"
    base = pm.distance(ref, hyp)
    assert base < pm.distance(ref, hyp, plain=True) - 0.05, base                  # cheaper than plain Levenshtein (1/6)
    done = []
    for name, b in (("Devanagari", 0x900), ("Bengali", 0x980), ("Gurmukhi", 0xA00), ("Gujarati", 0xA80), ("Oriya", 0xB00),
                    ("Tamil", 0xB80), ("Telugu", 0xC00), ("Kannada", 0xC80), ("Malayalam", 0xD00)):
        sh = lambda w: "".join(chr(ord(c) - 0x900 + b) if 0x900 <= ord(c) < 0x980 else c for c in w)
        for c in sh(ref + hyp):
            unicodedata.name(c)                                                   # raises if the letter does not exist in that script
        assert abs(pm.distance(sh(ref), sh(hyp)) - base) < 1e-9, name
        r = pm.match(sh("यह " + hyp + " है"), [sh(ref)], threshold=0.15)
        assert spans(r) == [(1, 2)], (name, r)
        done.append(name)
    assert len(done) == 9
    # a Devanagari keyword never gets a phonetic discount against another script
    assert pm.distance("अरस्तू", "అరస్తు") >= 0.9


def test_fallback_scripts():
    """Plain Levenshtein / longer length. Synthetic strings: Urdu, Ol Chiki and Meetei Mayek are outside the ISCII layout."""
    assert abs(pm.distance("abc", "abd", plain=True) - 1 / 3) < 1e-9
    assert pm.match("یہ ایک ٹیسٹ ہے", ["ٹیسٹ"], lang="ur")[0]["score"] == 0.0
    assert pm.match("یہ ایک ٹیسٹ ہے", ["ٹیسٹ"])[0]["start_word"] == 2             # lang=None also works
    assert pm.match("ᱱᱟᱣᱟ ᱥᱟᱱᱛᱟᱲᱤ ᱯᱟᱹᱛᱤᱭᱟᱹᱨ", ["ᱥᱟᱱᱛᱟᱲᱤ"], lang="sat")[0]["start_word"] == 1
    assert pm.match("ꯃꯅꯤꯄꯨꯔ ꯃꯥꯌꯦꯛ ꯂꯣꯟ", ["ꯃꯥꯌꯦꯛ"], lang="mni")[0]["start_word"] == 1
    assert abs(pm.distance("ٹیسٹ", "ٹیسط") - 0.25) < 1e-9                         # one edit = 1/4, no phonetic discount outside the 9 blocks
    assert pm.match("hiking route", ["Hiking"], threshold=0.0)[0]["start_word"] == 0   # Latin: case-folded plain distance


def test_api_shape():
    r = pm.match("यह एक परीक्षा है", ["परीक्षा"], lang="hi")
    assert r == [{"keyword": "परीक्षा", "heard": "परीक्षा", "score": 0.0, "start_word": 2, "end_word": 3}], r
    assert pm.match("", ["परीक्षा"]) == [] and pm.match("यह है", []) == [] and pm.match("यह है", [""]) == []
    r = pm.match("a b c", ["b"], threshold=0.1)
    assert spans(r) == [(1, 2)]                                                   # end_word is exclusive
    r = pm.match("परीक्षा यह परीक्षा", ["परीक्षा"])
    assert spans(r) == [(0, 1), (2, 3)]                                           # same keyword twice, sorted by position


if __name__ == "__main__":
    for name, fn in sorted(globals().items()):
        if name.startswith("test_") and callable(fn):
            fn()
            print("ok", name)
    print("all tests passed")
