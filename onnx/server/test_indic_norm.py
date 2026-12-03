"""Tests for indic_norm.py using REAL (ref, hyp) text from the FLEURS test sets run through Shruti.

Run (from this folder):  python -I test_indic_norm.py     or     python -I -m unittest -v test_indic_norm
Standard library only. Reads no file: the few real clips the word-error test needs are written out below, with their clip names.
(The research version of this file also read all the FLEURS pairs made by research/make_pairs.py; its totals, 2081 -> 1895
Hindi and 2875 -> 2840 Telugu word errors, came from that data. Every pair in EQUAL and DIFFERENT was checked against it.)
"""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import indic_norm as n  # noqa: E402

# (lang, text in reference, text in Shruti output). Every pair below occurs in the FLEURS test data (hi_in_test, te_in_test).
EQUAL = [
    # anusvara vs homorganic nasal + virama (Panini 8.4.58)
    ("hi", "लंबी", "लम्बी"),                       # clip 1839: the example that started this test
    ("hi", "ट्रंप", "ट्रम्प"),
    ("hi", "ब्रह्मांड", "ब्रह्माण्ड"),
    ("hi", "संबंधित", "सम्बन्धित"),
    ("hi", "तुरंत", "तुरन्त"),
    # chandrabindu vs anusvara (convention)
    ("hi", "यहां", "यहाँ"),
    ("hi", "जहां", "जहाँ"),
    ("hi", "पहुंच", "पहुँच"),
    # nukta (convention)
    ("hi", "ज़रूरी", "जरूरी"),
    ("hi", "अफ़्रीका", "अफ्रीका"),
    ("hi", "तेज़", "तेज"),
    ("hi", "काफी", "काफ़ी"),
    # ZWJ / ZWNJ
    ("te", "ఈవెంట్కు", "ఈవెంట్‌కు"),
    ("te", "జనరేషన్తో", "జనరేషన్‍తో"),
    ("te", "ఫ్రంట్లు", "ఫ్రంట్‌లు"),
    # word boundary only: merges and splits
    ("te", "అదే విధంగా", "అదేవిధంగా"),            # clip 1911
    ("te", "ఈ రోజు", "ఈరోజు"),
    ("te", "చాలా మంది", "చాలామంది"),
    ("te", "ఉపరితలం పై", "ఉపరితలంపై"),
    ("te", "పైభాగంలో", "పై భాగంలో"),
    ("te", "ఉన్నసముద్రాలలో", "ఉన్న సముద్రాలలో"),
    ("hi", "आस-पास", "आसपास"),                     # the reference writes a hyphen, Shruti joins
    ("hi", "आम तौर", "आमतौर"),
    ("hi", "परिणामस्वरूप", "परिणाम स्वरूप"),
    ("hi", "दुर्घटनास्थल", "दुर्घटना स्थल"),
    # boundary and spelling together
    ("te", "థియేటర్ లో", "థియేటర్‍లో"),
    ("hi", "फ़्री फ़्रेंच", "फ्रीफ्रेंच"),
]

# Real mishearings and real distinct words from the same clips: these must NOT become equal.
DIFFERENT = [
    ("hi", "स्कीइंग", "स्कीम"),                    # clip 1839, hyp mishears the word
    ("hi", "मार्ग को", "मार्को"),                  # clip 1839, a dropped sound, not just a missing space
    ("hi", "सोचें", "सूची"),
    ("hi", "तब", "जब"),
    ("te", "పథకాన్ని", "పథకాను"),                    # dropped letter, not a spelling variant
    ("te", "ఒప్పందం", "ఉప్పందం"),                  # clip with the Poland treaty sentence
    ("te", "షెంగెన్ వీసా", "శంకిన్ విష"),           # clip 1911
]

# Rule examples that are NOT from the data (documented limits of the rules).
LIMITS = [
    ("hi", "सम्मान", "संमान", False),     # doubled nasal is not collapsed (Hindi spells it सम्मान)
    ("hi", "अन्य", "अंय", False),         # nasal before a non-stop is not collapsed
    ("hi", "हँस", "हंस", True),           # KNOWN false equality: laugh vs swan, caused by the chandrabindu rule
]


# Real clips where the spelling rules remove word errors. (lang, clip, reference, Shruti output, word errors with only the
# punctuation clean-up, word errors after the rules). The reference is the FLEURS text as cleaned in the lab (no punctuation).
CLIPS = [
    ("hi", "15275809492376300280.wav",                       # nukta: ज़रूरी / जरूरी
     "मध्यपूर्व की गर्म जलवायु में घर उतना ज़रूरी नहीं था",
     "मध्यपूर्व की गर्म जलवायु में घर उतना जरूरी नहीं था", 1, 0),
    ("hi", "10027305580492162464.wav",                       # nukta सफेद / सफ़ेद and chandrabindu धुआं / धुआँ; टेनिविजन is a real mishearing
     "टेलीविजन रिपोर्टों में प्लांट से निकलने वाला सफेद धुआं दिखाया गया है",
     "टेनिविजन रिपोर्टों में प्लांट से निकलने वाला सफ़ेद धुआँ दिखाया गया है", 3, 1),
    ("te", "15594945045875003265.wav",                       # ZWNJ inside ఈవెంట్‌కు and ఛాంపియన్షిప్‌లో; the name carpanedo stays an error
     "బుధవారం జరిగిన ఈవెంట్కు ముందు carpanedo ఛాంపియన్షిప్లో రెండు వ్యక్తిగత రేసులలో పాల్గొన్నారు",
     "బుధవారం జరిగిన ఈవెంట్\u200cకు ముందు కార్పనీడో ఛాంపియన్షిప్\u200cలో రెండు వ్యక్తిగత రేసులలో పాల్గొన్నారు", 3, 1),
    ("te", "11744822484959253541.wav",                       # ZWNJ inside స్క్రీన్‌లలో; the other 7 errors are real mishearings
     "ప్రజలు ఇప్పుడు కంప్యూటర్ స్క్రీన్లలో మెసేజ్లు రాస్తునారు ఎప్పుడూ కూడా పదునుపెట్టే షార్ప్నర్ దగ్గరికి రాలేదు",
     "ప్రజలు ఇప్పుడు computer స్క్రీన్\u200cలలో మెసేజ్\u200cలో రాస్తున్నారు ఎప్పుడూ కూడా పదురు పెట్టే శాపునార్ దగ్గరకి రాలేదు", 8, 7),
]


def _lev(a, b):
    prev = list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        cur = [i]
        for j, y in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (x != y)))
        prev = cur
    return prev[-1]


class RealPairs(unittest.TestCase):
    def test_equal_pairs(self):
        for lang, ref, hyp in EQUAL:
            with self.subTest(lang=lang, ref=ref, hyp=hyp):
                self.assertTrue(n.boundary_free_equal(ref, hyp, lang))
                self.assertEqual(n.normalize(ref, lang).replace(" ", ""), n.normalize(hyp, lang).replace(" ", ""))

    def test_different_pairs(self):
        for lang, ref, hyp in DIFFERENT:
            with self.subTest(lang=lang, ref=ref, hyp=hyp):
                self.assertFalse(n.boundary_free_equal(ref, hyp, lang))

    def test_limits(self):
        for lang, a, b, expected in LIMITS:
            with self.subTest(a=a, b=b):
                self.assertEqual(n.boundary_free_equal(a, b, lang), expected)

    def test_rules_can_be_switched_off(self):
        self.assertFalse(n.boundary_free_equal("हँस", "हंस", "hi", rules=("zw", "anusvara", "nukta")))
        self.assertFalse(n.boundary_free_equal("तेज़", "तेज", "hi", rules=("zw", "anusvara", "chandrabindu")))
        self.assertFalse(n.boundary_free_equal("లంబి", "లన్బి", "te", rules=()))

    def test_space_only_pairs_need_no_rule(self):
        self.assertTrue(n.boundary_free_equal("అదే విధంగా", "అదేవిధంగా", "te", rules=()))

    def test_punctuation_and_case(self):
        self.assertEqual(n.normalize("(लंबी पैदल यात्रा) मार्ग।", "hi"), "लंबी पैदल यात्रा मार्ग")
        self.assertEqual(n.normalize("Hiking-Trail", "hi"), "hiking trail")
        self.assertEqual(n.normalize("అదే విధంగా, షెంగెన్‌లో", "te"), "అదే విధంగా షెంగెన్లో")   # clip 1911 raw reference

    def test_keyword_in(self):
        hyp = "सोवियत की union रेड army के आठ लाख से ज़्यादा सैनिकों ने"
        self.assertTrue(n.keyword_in(hyp, "ज्यादा", "hi"))                # nukta variant
        self.assertTrue(n.keyword_in("आसपास के इलाके", "आस पास", "hi"))   # merged by the recogniser
        self.assertTrue(n.keyword_in("అదేవిధంగా షెంగెన్ వీసా", "అదే విధంగా", "te"))
        self.assertTrue(n.keyword_in("आमतौर पर", "आम तौर", "hi"))
        self.assertFalse(n.keyword_in("आमतौरपर", "आमतौर", "hi"))          # substring inside a longer word: no match
        self.assertFalse(n.keyword_in("सैनिकों ने", "सैनिक", "hi"))
        self.assertFalse(n.keyword_in("", "आम", "hi"))
        self.assertFalse(n.keyword_in("आम", "", "hi"))

    def test_other_lang_gets_only_cleanup(self):
        self.assertEqual(n.normalize("Hello,  World!", "en"), "hello world")
        self.assertEqual(n.normalize("లంబి", "en"), "లంబి")


class RealClips(unittest.TestCase):
    def _word_errors(self, lang, ref, hyp, norm):
        rules = n.RULES if norm else ()
        return _lev(n.normalize(ref, lang, rules=rules).split(), n.normalize(hyp, lang, rules=rules).split())

    def test_word_errors_drop_by_the_measured_amount(self):
        for lang, clip, ref, hyp, before, after in CLIPS:
            with self.subTest(clip=clip):
                self.assertEqual(self._word_errors(lang, ref, hyp, False), before)
                self.assertEqual(self._word_errors(lang, ref, hyp, True), after)

    def test_the_rules_keep_the_number_of_words(self):
        """What server.postprocess relies on, on real text: normalising a Shruti output does not change its word count."""
        for lang, clip, ref, hyp, before, after in CLIPS:
            with self.subTest(clip=clip):
                self.assertEqual(len(n.normalize(hyp, lang).split()), len(hyp.split()))
                self.assertEqual(len(n.normalize(ref, lang).split()), len(ref.split()))


if __name__ == "__main__":
    unittest.main(verbosity=2)
