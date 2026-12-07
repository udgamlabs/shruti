"""Tests for check_digit (the check digit on spoken codes) and for how server.postprocess reports it. No model, no pytest:

    ~/shruti/onnx/server/.venv/bin/python -I test_check_digit.py
"""
import os
import random
import subprocess
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import check_digit  # noqa: E402
import server  # noqa: E402


def codes(n, length=10, seed=1):
    """n random codes of `length` digits (the first 6-9, like an Indian mobile number) with their check digit added."""
    rng = random.Random(seed)
    out = []
    for _ in range(n):
        d = str(rng.randrange(6, 10)) + "".join(str(rng.randrange(10)) for _ in range(length - 1))
        out.append(d + check_digit.check_digit(d))
    return out


class Damm(unittest.TestCase):
    def test_the_example_on_the_algorithm_page(self):
        # https://en.wikipedia.org/wiki/Damm_algorithm: 572 gets the check digit 4
        self.assertEqual(check_digit.check_digit("572"), "4")
        self.assertTrue(check_digit.is_valid("5724"))
        self.assertFalse(check_digit.is_valid("5274"))   # 7 and 2 swapped
        self.assertFalse(check_digit.is_valid("5723"))   # last digit wrong

    def test_a_code_with_its_own_check_digit_is_valid(self):
        for c in codes(300):
            self.assertTrue(check_digit.is_valid(c), c)
            self.assertEqual(len(c), 11)

    def test_every_single_wrong_digit_is_caught(self):
        for c in codes(300):
            for i in range(len(c)):
                for d in "0123456789":
                    if d != c[i]:
                        self.assertFalse(check_digit.is_valid(c[:i] + d + c[i + 1:]), (c, i, d))

    def test_every_swap_of_neighbours_is_caught(self):
        for c in codes(300):
            for i in range(len(c) - 1):
                if c[i] != c[i + 1]:
                    self.assertFalse(check_digit.is_valid(c[:i] + c[i + 1] + c[i] + c[i + 2:]), (c, i))

    def test_the_command_line(self):
        r = subprocess.run([sys.executable, "-I", os.path.join(os.path.dirname(os.path.abspath(__file__)), "check_digit.py"), "572"],
                           capture_output=True, text=True)
        self.assertEqual((r.stdout, r.returncode), ("5724\n", 0))
        for bad in ("", "12a", "१२३"):
            r = subprocess.run([sys.executable, "-I", check_digit.__file__, bad], capture_output=True, text=True)
            self.assertNotEqual(r.returncode, 0, bad)


class FindCodes(unittest.TestCase):
    def test_a_good_code(self):
        c = codes(1)[0]
        self.assertEqual(check_digit.find_codes(f"मेरा नंबर {c} है", 11), [{"digits": c, "valid": True}])

    def test_a_wrong_digit_is_not_valid_and_still_shown(self):
        c = codes(1)[0]
        bad = c[:4] + str((int(c[4]) + 1) % 10) + c[5:]
        self.assertEqual(check_digit.find_codes(bad, 11), [{"digits": bad, "valid": False}])

    def test_a_digit_dropped_or_added_is_not_valid_even_if_the_check_passes(self):
        c = codes(1)[0]
        longer = c + "0"   # the walk ends on 0 again (TABLE[0][0] is 0), so the check passes, but the code is 12 digits
        self.assertTrue(check_digit.is_valid(longer))
        self.assertEqual(check_digit.find_codes(longer, 11), [{"digits": longer, "valid": False}])
        self.assertEqual(check_digit.find_codes(c[1:], 11), [{"digits": c[1:], "valid": False}])   # a digit dropped

    def test_short_numbers_are_not_codes(self):
        self.assertEqual(check_digit.find_codes("500 रुपये, 10 बजे, 123", 11), [])

    def test_more_than_one_run_and_only_ascii_digits(self):
        a, b = codes(2)
        self.assertEqual(check_digit.find_codes(f"{a}। {b}", 11), [{"digits": a, "valid": True}, {"digits": b, "valid": True}])
        self.assertEqual(check_digit.find_codes("९८७६५४३२१०७", 11), [])   # Devanagari digits: itn writes 0-9, so none are expected


class Postprocess(unittest.TestCase):
    SPOKEN = "मेरा कोड नौ आठ सात छह पाँच चार तीन दो एक शून्य तीन है"   # 98765432103: check_digit.py 9876543210 prints it

    def test_codes_are_reported_with_numbers_as_digits(self):
        extra = server.postprocess(self.SPOKEN, "hi", "digits", [], 0.165, code_digits=11)
        self.assertEqual(extra["codes"], [{"digits": "98765432103", "valid": True}])
        self.assertEqual(extra["text"], "मेरा कोड 98765432103 है")
        self.assertEqual(list(extra), ["text", "spoken_text", "codes"])

    def test_a_misheard_digit_is_not_valid(self):
        said = self.SPOKEN.replace("तीन है", "सात है")   # the last digit heard as 7
        self.assertEqual(server.postprocess(said, "hi", "digits", [], 0.165, code_digits=11)["codes"],
                         [{"digits": "98765432107", "valid": False}])

    def test_a_digit_that_was_not_heard_is_not_valid(self):
        said = self.SPOKEN.replace("एक शून्य ", "एक ")   # the 0 was dropped, so the run is 10 digits
        self.assertEqual(server.postprocess(said, "hi", "digits", [], 0.165, code_digits=11)["codes"],
                         [{"digits": "9876543213", "valid": False}])

    def test_no_code_said_gives_an_empty_list(self):
        self.assertEqual(server.postprocess("पाँच सौ रुपये", "hi", "digits", [], 0.165, code_digits=11)["codes"], [])

    def test_without_code_digits_nothing_changes(self):
        self.assertNotIn("codes", server.postprocess(self.SPOKEN, "hi", "digits", [], 0.165))


if __name__ == "__main__":
    unittest.main()
