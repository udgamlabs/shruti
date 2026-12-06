"""Tests for server.postprocess (numbers as digits, keyword matching) and the option checks. No pytest needed:

    ~/shruti/onnx/server/.venv/bin/python -I test_postprocess.py

REAL data: every HI_* / TE_* string is an unedited Shruti 4-bit ONNX output on a FLEURS test clip (the clip file name is in the
comment). Keywords that are not in the output are the FLEURS reference words for the same clip, or words typed by hand.
NOT real data: the few strings marked "synthetic", which test code paths no clip in the set reaches (hyphen, lone punctuation).
Nothing here reads any file outside this folder.
"""
import os
import sys
import unittest
from urllib.parse import quote

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import phonetic_match as pm  # noqa: E402
import server  # noqa: E402
from indic_norm import normalize  # noqa: E402

T = server.DEFAULT_THRESHOLD   # 0.165

HI_MILKYWAY = "जैसे चाँद पृथ्वी पर एक खींचाओ पैदा कर च्वार पाटे का कारण बनता है वैसे ही मिल की वे भी दोनों आकाश दंगा पर एक बल लगाता है"    # 9144832777583634056.wav
HI_LAKHA = "लखा सिंह ने छप्पन भोग भजन भी प्रस्तुत किया गायक राजू खंडेलवाल उनके साथ थे"                                          # 1599033818694102662.wav (ref: लक्खा सिंह)
HI_HIKING = "स्किंग मार्ग को एक हाइकिंग मतलब लम्बी पैदल यात्रा मार्ग चेजा ही सूची"                                                 # 18194643634199893480.wav (ref: स्कीइंग ... हाईकिंग ... लंबी)
HI_SMOKE = "टेनिविजन रिपोर्टों में प्लांट से निकलने वाला सफ़ेद धुआँ दिखाया गया है"                                                  # 10027305580492162464.wav (ref: सफेद धुआं)
HI_NUKTA = "मध्यपूर्व की गर्म जलवायु में घर उतना जरूरी नहीं था"                                                                  # 15275809492376300280.wav (ref: ज़रूरी)
HI_FIRE = "ग्यारह पैंतीस बजे अग्नि बचाव दल ने अंततः आगगुजा दी थी"                                                                 # 15994398767205546911.wav (ref: 11:35 बजे)
HI_NINETEEN = "राज्यपाल के कार्यालय ने बताया कि घायलों में से उन्नीस पुलिस अधिकारी थे"                                              # 6452456317001922868.wav
HI_TWENTY = "लोना को साथी पहलवानों ने बीस रवधांजलि दी"                                                                          # 14706914212578682198.wav (ref: भी श्रद्धांजलि, NOT a number)
HI_ALL = (HI_MILKYWAY, HI_LAKHA, HI_HIKING, HI_SMOKE, HI_NUKTA, HI_FIRE, HI_NINETEEN, HI_TWENTY)

TE_TREATY = ("ఏది ఏమైనప్పటికీ రాత్రికి రాత్రే పథకాన్ని అమలు చేసి soviet union red ఆర్మీకి చెందిన ఎనిమిది లక్షల మంది సైనికులు రిగాశ్రాంతి ఉప్పందం "
             "soviet police non aggression ఉప్పందం మరియు ఇతర అంతర్జాతీయ ఉప్పందాలు దైపాక్షిక మరియు భౌపాక్షిగా ఉప్పందాలను ఉల్లంఘిస్తూ పోలాన్ యొక్క తూర్పు "
             "ప్రాంతాలపై దాడి చేసిన తరువాత బెలరీషియన్ మరియు ukrainian ఫ్రంట్లు సృష్టించారు")                                              # 15624631696857994539.wav (ref: 800,000; ఒప్పందం)
TE_SHIPS = ("కొన్ని షిప్‍లు బ్రోచర్‍లలో బెడ్‍లైన్ జన్మని చూపించాయి మీరు పైన ఉన్న మ్యాప్‍ను చూసినట్లయితే బెడ్‍లైన్ సముద్రం "
            "సమీపంలో ఎక్కడ లేదు మరియు నగర సందర్శిన శిప్ ధరలో చేర్చబడలేదు")                                                         # 8106565973185555932.wav (ZWJ inside words)
TE_GENERATION = ("ప్రతి జనరేషన్‍తో రెండు సమూహాల మధ్య వేరుపరచడం ఇంకా తిరిగి కలపడం అనేది వైవిధ్యాన్ని ముందుకు వెనుకకు మార్చుతుంది")         # 8235233722143201296.wav
TE_FISH = "ఫలితంగా రెండు చేప జా జారులు అంతరించిపోయాయి మరో రెండు చేప జాతులు హంపప్యాక్ చెబుతో సహా అంతరించిపోతున్నాయి"                 # 5006738910208163750.wav (ref: 2 ... 2, హంప్బ్యాక్)
TE_HAITI = "దళాల రాకకముందు హైదీ పద్దెనిమిది వందల నుండి ఈ వ్యాధికి సంబంధించిన సమస్యలను ఎదుర్కొనలేదు"                                   # 733126877238529036.wav (ref: హైతీ 1800)
TE_DAM = "the uscops of engineers అంచనా ప్రకారం ఆరు అంగుళ వర్షపాతం గతంలోని దెబ్బతినే నదులపై నిర్మించి ఆనకటలను దెబ్బతీస్తుంది"              # 3646648583707739368.wav (ref: 6 అంగుళాల ... అనకట్టలను)
TE_MOON = "చంద్రుడి భూమిపై ఉన్న సముద్రాలలో ఆటపోర్ట్‌లు కలిగించినట్లు సాగిట్టarius galaxy పైన పాల పొంత ప్రభావం చూపుతుంది"                # 9463227508001465543.wav (ref: పాలపుంత)
TE_ALL = (TE_TREATY, TE_SHIPS, TE_GENERATION, TE_FISH, TE_HAITI, TE_DAM, TE_MOON)


def hits(result):
    """[(keyword, heard, score)] from postprocess output"""
    return [(k["keyword"], k["heard"], k["score"]) for k in result["keywords"]]


def fake_server(models=("hi", "te", "ta")):
    """A Server with no models loaded: enough to test Server.options."""
    s = server.Server.__new__(server.Server)
    s.models, s.default = {m: None for m in models}, models[0]
    return s


class Numbers(unittest.TestCase):
    def test_hindi_words_become_digits_and_the_original_is_kept(self):
        r = server.postprocess(HI_FIRE, "hi", "digits", [], T)
        self.assertEqual(r, {"text": "11:35 बजे अग्नि बचाव दल ने अंततः आगगुजा दी थी", "spoken_text": HI_FIRE})   # the reference says 11:35 बजे too
        r = server.postprocess(HI_NINETEEN, "hi", "digits", [], T)
        self.assertEqual(r["text"], "राज्यपाल के कार्यालय ने बताया कि घायलों में से 19 पुलिस अधिकारी थे")
        self.assertEqual(r["spoken_text"], HI_NINETEEN)
        r = server.postprocess(HI_LAKHA, "hi", "digits", [], T)
        self.assertEqual(r["text"], "लखा सिंह ने 56 भोग भजन भी प्रस्तुत किया गायक राजू खंडेलवाल उनके साथ थे")

    def test_telugu_words_become_digits(self):
        self.assertEqual(server.postprocess(TE_HAITI, "te", "digits", [], T)["text"],
                         "దళాల రాకకముందు హైదీ 1800 నుండి ఈ వ్యాధికి సంబంధించిన సమస్యలను ఎదుర్కొనలేదు")
        self.assertEqual(server.postprocess(TE_DAM, "te", "digits", [], T)["text"],
                         "the uscops of engineers అంచనా ప్రకారం 6 అంగుళ వర్షపాతం గతంలోని దెబ్బతినే నదులపై నిర్మించి ఆనకటలను దెబ్బతీస్తుంది")
        t = server.postprocess(TE_FISH, "te", "digits", [], T)["text"]
        self.assertEqual(t.split().count("2"), 2)                       # ref has "2" twice
        self.assertIn("800000", server.postprocess(TE_TREATY, "te", "digits", [], T)["text"])   # ref: 800,000
        # ZWJ and English words in the sentence pass through untouched
        self.assertEqual(server.postprocess(TE_GENERATION, "te", "digits", [], T)["text"], TE_GENERATION.replace("రెండు", "2"))

    def test_a_number_word_that_is_a_misheard_word_is_still_converted(self):
        """Known limit (research/numbers.md): ref is श्रद्धांजलि, Shruti wrote 'बीस ...'. That is a recognition error;
        spoken_text is there so a caller can see what Shruti actually wrote."""
        r = server.postprocess(HI_TWENTY, "hi", "digits", [], T)
        self.assertEqual(r["text"], "लोना को साथी पहलवानों ने 20 रवधांजलि दी")
        self.assertEqual(r["spoken_text"], HI_TWENTY)

    def test_text_with_no_number_comes_back_the_same(self):
        r = server.postprocess(HI_NUKTA, "hi", "digits", [], T)
        self.assertEqual(r, {"text": HI_NUKTA, "spoken_text": HI_NUKTA})

    def test_only_hindi_and_telugu_can_convert(self):
        self.assertEqual(server.NUMBER_LANGS, ("hi", "te"))
        for lang in server.NUMBER_LANGS:
            server.postprocess("एक", lang, "digits", [], T)
        with self.assertRaises(ValueError):                              # itn refuses; the server rejects this at connect time
            server.postprocess("தமிழ்", "ta", "digits", [], T)


class Keywords(unittest.TestCase):
    def test_no_option_no_extra_fields(self):
        for h in HI_ALL:
            self.assertEqual(server.postprocess(h, "hi", None, [], T), {})
        for h in TE_ALL:
            self.assertEqual(server.postprocess(h, "te", None, [], T), {})

    def test_misheard_hindi_keywords_are_found(self):
        r = server.postprocess(HI_MILKYWAY, "hi", None, ["मिल्की वे", "आकाशगंगा"], T)
        self.assertEqual(list(r), ["keywords"])                          # no "text" / "spoken_text" without numbers=digits
        self.assertEqual(hits(r), [("मिल्की वे", "मिल की वे", 0.052), ("आकाशगंगा", "आकाश दंगा", 0.119)])   # split words, ग heard as द
        r = server.postprocess(HI_LAKHA, "hi", None, ["लक्खा सिंह"], T)
        self.assertEqual(hits(r), [("लक्खा सिंह", "लखा सिंह", 0.104)])
        r = server.postprocess(HI_HIKING, "hi", None, ["हाईकिंग", "स्कीइंग"], T)
        self.assertEqual(hits(r), [("स्कीइंग", "स्किंग", 0.161), ("हाईकिंग", "हाइकिंग", 0.08)])

    def test_spelling_variants_cost_nothing(self):
        # nukta: the reference writes ज़रूरी, Shruti wrote जरूरी
        self.assertEqual(hits(server.postprocess(HI_NUKTA, "hi", None, ["ज़रूरी"], T)), [("ज़रूरी", "जरूरी", 0.0)])
        # chandrabindu / nukta: धुआं vs धुआँ, सफेद vs सफ़ेद
        r = server.postprocess(HI_SMOKE, "hi", None, ["धुआं", "सफेद"], T)
        self.assertEqual(hits(r), [("सफेद", "सफ़ेद", 0.0), ("धुआं", "धुआँ", 0.0)])
        # anusvara vs nasal + virama: लंबी vs लम्बी
        self.assertEqual(hits(server.postprocess(HI_HIKING, "hi", None, ["लंबी पैदल यात्रा"], T)), [("लंबी पैदल यात्रा", "लम्बी पैदल यात्रा", 0.0)])
        # phonetic_match alone: two are small but non-zero distances, and धुआं vs धुआँ is not even inside the default threshold
        self.assertGreater(pm.match(HI_NUKTA, ["ज़रूरी"])[0]["score"], 0)
        self.assertGreater(pm.match(HI_HIKING, ["लंबी पैदल यात्रा"])[0]["score"], 0)
        self.assertEqual(pm.match(HI_SMOKE, ["धुआं"]), [])

    def test_spelling_variants_telugu(self):
        # ZWJ inside the word (Shruti writes it, the reference mostly does not)
        self.assertEqual(hits(server.postprocess(TE_GENERATION, "te", None, ["జనరేషన్తో"], T)), [("జనరేషన్తో", "జనరేషన్‍తో", 0.0)])
        r = server.postprocess(TE_SHIPS, "te", None, ["షిప్ లు", "బ్రోచర్ లలో"], T)
        self.assertEqual(hits(r), [("షిప్ లు", "షిప్‍లు", 0.0), ("బ్రోచర్ లలో", "బ్రోచర్‍లలో", 0.0)])

    def test_misheard_telugu_keywords_are_found(self):
        r = server.postprocess(TE_TREATY, "te", None, ["ఒప్పందం", "ఒప్పందాలు"], T)         # ఒ heard as ఉ, three times
        self.assertEqual(hits(r), [("ఒప్పందం", "ఉప్పందం", 0.118), ("ఒప్పందం", "ఉప్పందం", 0.118), ("ఒప్పందాలు", "ఉప్పందాలు", 0.092)])
        self.assertEqual(hits(server.postprocess(TE_FISH, "te", None, ["హంప్బ్యాక్"], T)), [("హంప్బ్యాక్", "హంపప్యాక్", 0.111)])
        self.assertEqual(hits(server.postprocess(TE_MOON, "te", None, ["పాలపుంత"], T)), [("పాలపుంత", "పాల పొంత", 0.118)])
        self.assertEqual(hits(server.postprocess(TE_DAM, "te", None, ["ఆనకట్టలను"], T)), [("ఆనకట్టలను", "ఆనకటలను", 0.104)])

    def test_sentence_without_the_keyword_gives_an_empty_list(self):
        """Keywords that nobody said: the field is there, the list is empty."""
        r = server.postprocess(HI_NUKTA, "hi", None, ["अस्पताल", "डॉक्टर", "रुपये"], T)
        self.assertEqual(r, {"keywords": []})
        for h in HI_ALL:
            self.assertEqual(server.postprocess(h, "hi", None, ["अस्पताल", "डॉक्टर"], T), {"keywords": []}, h)
        for h in TE_ALL:
            self.assertEqual(server.postprocess(h, "te", None, ["ఆసుపత్రి", "డాక్టర్"], T), {"keywords": []}, h)

    def test_telugu_keyword_in_hindi_text_and_the_reverse_never_match(self):
        self.assertEqual(server.postprocess(HI_NUKTA, "hi", None, ["జలవాయు"], T), {"keywords": []})
        self.assertEqual(server.postprocess(TE_MOON, "te", None, ["जलवायु"], T), {"keywords": []})

    def test_keywords_look_at_the_spoken_words_not_the_digits(self):
        r = server.postprocess(HI_LAKHA, "hi", "digits", ["छप्पन भोग", "राजू खंडेलवाल"], T)
        self.assertEqual(r["text"], "लखा सिंह ने 56 भोग भजन भी प्रस्तुत किया गायक राजू खंडेलवाल उनके साथ थे")
        self.assertEqual(r["spoken_text"], HI_LAKHA)
        self.assertEqual(hits(r), [("छप्पन भोग", "छप्पन भोग", 0.0), ("राजू खंडेलवाल", "राजू खंडेलवाल", 0.0)])
        r = server.postprocess(HI_FIRE, "hi", "digits", ["ग्यारह पैंतीस बजे", "अग्नि"], T)
        self.assertIn(("ग्यारह पैंतीस बजे", "ग्यारह पैंतीस बजे", 0.0), hits(r))

    def test_threshold(self):
        loose = server.postprocess(HI_HIKING, "hi", None, ["हाईकिंग", "स्कीइंग"], T)
        self.assertEqual([k["keyword"] for k in loose["keywords"]], ["स्कीइंग", "हाईकिंग"])      # स्किंग is 0.161 away
        tight = server.postprocess(HI_HIKING, "hi", None, ["हाईकिंग", "स्कीइंग"], 0.1)
        self.assertEqual([k["keyword"] for k in tight["keywords"]], ["हाईकिंग"])
        self.assertEqual(server.postprocess(HI_HIKING, "hi", None, ["हाईकिंग", "स्कीइंग"], 0.0), {"keywords": []})
        wide = server.postprocess(TE_TREATY, "te", None, ["ఒప్పందం"], 1.0)                      # 1.0 accepts the closest span of every size
        self.assertTrue(all(0 <= k["score"] <= 1 for k in wide["keywords"]))
        self.assertGreaterEqual(len(wide["keywords"]), 3)

    def test_two_keywords_with_the_same_spelling_are_both_reported(self):
        r = server.postprocess(HI_SMOKE, "hi", None, ["धुआं", "धुआँ"], T)       # same word after normalising
        self.assertEqual(hits(r), [("धुआं", "धुआँ", 0.0), ("धुआँ", "धुआँ", 0.0)])
        r = server.postprocess(HI_SMOKE, "hi", None, ["धुआं", "धुआं"], T)       # the exact same string twice: one entry
        self.assertEqual(hits(r), [("धुआं", "धुआँ", 0.0)])

    def test_scores_are_floats_between_0_and_the_threshold(self):
        for h, kws in ((HI_MILKYWAY, ["मिल्की वे", "आकाशगंगा"]), (HI_HIKING, ["स्कीइंग"])):
            for k in server.postprocess(h, "hi", None, kws, T)["keywords"]:
                self.assertIsInstance(k["score"], float)
                self.assertTrue(0 <= k["score"] <= T)
                self.assertEqual(set(k), {"keyword", "heard", "score"})


class WordCount(unittest.TestCase):
    """postprocess maps a match back to the words of the text by word index. That is only safe if indic_norm keeps the words."""

    def test_normalise_keeps_the_word_count_on_every_real_output_here(self):
        # also checked on all 418 Hindi and 472 Telugu FLEURS-test outputs (2026-12-04): 890 of 890 keep their word count
        for lang, texts in (("hi", HI_ALL), ("te", TE_ALL)):
            for h in texts:
                self.assertEqual(len(normalize(h, lang).split()), len(h.split()), h)

    def test_it_does_not_always_keep_it_so_postprocess_maps_word_by_word(self):
        """Synthetic: no real output has these tokens, but a hyphen, a lone punctuation mark or a lone joiner changes the count."""
        self.assertEqual(len(normalize("आस-पास", "hi").split()), 2)               # hyphen -> two words
        self.assertEqual(len(normalize("लंबी । पैदल", "hi").split()), 2)           # lone punctuation -> gone
        self.assertEqual(len(normalize("लंबी ‍ पैदल", "hi").split()), 2)      # lone joiner -> gone
        r = server.postprocess("आस-पास का इलाका", "hi", None, ["आस पास"], T)
        self.assertEqual(hits(r), [("आस पास", "आस-पास", 0.0)])                    # heard = the word as written, hyphen and all
        r = server.postprocess("मैं । लंबी । पैदल यात्रा", "hi", None, ["पैदल यात्रा"], T)
        self.assertEqual(hits(r), [("पैदल यात्रा", "पैदल यात्रा", 0.0)])           # still the right words after a dropped token
        r = server.postprocess("मैं । लंबी । पैदल यात्रा", "hi", None, ["लंबी पैदल"], T)
        self.assertEqual(hits(r), [("लंबी पैदल", "लंबी । पैदल", 0.0)])             # a span reaching over a dropped token keeps it
        r = server.postprocess("मैं ‍ ‌ लंबी पैदल यात्रा", "ta", None, ["लंबी"], T)   # a language with no script rules
        self.assertEqual(hits(r), [("लंबी", "लंबी", 0.0)])


class CheckKeywords(unittest.TestCase):
    def test_good_lists(self):
        self.assertEqual(server.check_keywords([]), [])
        self.assertEqual(server.check_keywords([" डॉक्टर ", "अ"]), ["डॉक्टर", "अ"])        # stripped; one character is enough
        self.assertEqual(len(server.check_keywords(["क"] * 100)), 100)
        self.assertEqual(len(server.check_keywords(["क" * 40])[0]), 40)
        self.assertEqual(server.check_keywords(["मिल्की वे"]), ["मिल्की वे"])            # several words in one keyword
        self.assertEqual(len(server.check_keywords(["क ख ग"] * 50)), 50)                 # 3 words each, 150 in all

    def test_bad_lists(self):
        for bad in (None, "डॉक्टर", {"a": 1}, 5, ["क"] * 101, [""], ["   "], ["क" * 41], [" " + "क" * 41], ["क", 3], [None], [["क"]],
                    ["क ख ग घ"], ["क ख ग"] * 50 + ["क"], ["!!!"], ["😀"], ["\u200d"]):
            with self.assertRaises(ValueError, msg=repr(bad)[:40]):
                server.check_keywords(bad)

    def test_a_bad_list_names_the_problem(self):
        for bad, word in (("x", "list"), (["क"] * 101, "100"), (["क" * 41], "40"), ([""], "1 to 40"), ([3], "string"),
                          (["क ख ग घ"], "3 words"), (["क ख ग"] * 50 + ["क"], "150"), (["!!!"], "no letters")):
            with self.assertRaises(ValueError) as cm:
                server.check_keywords(bad)
            self.assertIn(word, str(cm.exception))


class ConnectOptions(unittest.TestCase):
    """Server.options is what decides at connect time; a ValueError there becomes the error message plus close code 1008."""

    def opts(self, query, models=("hi", "te", "ta")):
        return fake_server(models).options("/?" + query)

    def test_defaults_are_the_old_behaviour(self):
        code, rate, language, silence_ms, numbers, keywords, threshold, code_digits = self.opts("")
        self.assertEqual((code, rate, language, silence_ms, numbers, keywords, threshold, code_digits),
                         ("hi", 16000, None, 500, None, [], 0.165, None))

    def test_numbers(self):
        self.assertEqual(self.opts("numbers=digits")[4], "digits")
        self.assertEqual(self.opts("lang=telugu&numbers=digits")[4], "digits")
        for q in ("lang=tamil&numbers=digits", "numbers=words", "numbers=yes", "numbers=DIGITS"):
            with self.assertRaises(ValueError, msg=q):
                self.opts(q)
        with self.assertRaises(ValueError) as cm:
            self.opts("lang=tamil&numbers=digits")
        self.assertIn("hi and te", str(cm.exception))

    def test_code_digits(self):
        for n in (4, 11, 30):
            self.assertEqual(self.opts(f"numbers=digits&code_digits={n}")[7], n)
        for q in ("code_digits=11", "numbers=digits&code_digits=3", "numbers=digits&code_digits=31", "numbers=digits&code_digits=abc",
                  "numbers=digits&code_digits=11.5", "numbers=digits&code_digits=-11"):
            with self.assertRaises(ValueError, msg=q):
                self.opts(q)
        with self.assertRaises(ValueError) as cm:
            self.opts("code_digits=11")
        self.assertIn("numbers=digits", str(cm.exception))
        self.assertIsNone(self.opts("numbers=digits&code_digits=")[7])   # blank value = not given, as for keywords

    def test_keywords_in_the_url(self):
        q = "keywords=" + quote("डॉक्टर, अस्पताल ,मिल्की वे")
        self.assertEqual(self.opts(q)[5], ["डॉक्टर", "अस्पताल", "मिल्की वे"])
        self.assertEqual(self.opts("keywords=" + quote("a&b,c=d,e+f"))[5], ["a&b", "c=d", "e+f"])
        self.assertEqual(self.opts("keywords=")[5], [])                                    # blank value = not given
        self.assertEqual(len(self.opts("keywords=" + ",".join(["क"] * 100))[5]), 100)

    def test_bad_keywords_in_the_url(self):
        for q in ("keywords=" + ",".join(["क"] * 101), "keywords=a,,b", "keywords=a,", "keywords=," , "keywords=" + quote("क" * 41),
                  "keywords=" + quote("a, ,b")):
            with self.assertRaises(ValueError, msg=q[:30]):
                self.opts(q)

    def test_keyword_threshold(self):
        self.assertEqual(self.opts("keyword_threshold=0.3")[6], 0.3)
        self.assertEqual(self.opts("keyword_threshold=0")[6], 0.0)
        self.assertEqual(self.opts("keyword_threshold=0.5")[6], 0.5)
        for q in ("keyword_threshold=-0.01", "keyword_threshold=0.51", "keyword_threshold=1", "keyword_threshold=abc", "keyword_threshold=nan",
                  "keyword_threshold=inf", "keyword_threshold=%20"):
            with self.assertRaises(ValueError, msg=q):
                self.opts(q)

    def test_old_options_still_checked(self):
        for q in ("sample_rate=7000", "silence_ms=50", "language=fr", "lang=tamil&language=hi"):
            with self.assertRaises(ValueError, msg=q):
                self.opts(q)
        with self.assertRaises(ValueError):
            self.opts("lang=bengali")                                                      # not loaded


if __name__ == "__main__":
    unittest.main(verbosity=2)
