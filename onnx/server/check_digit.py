"""A check digit for spoken codes, so a number Shruti heard wrongly is caught instead of used.

    python check_digit.py 9876543210      # prints the code with its check digit added: 98765432107

The check digit is Damm's (https://en.wikipedia.org/wiki/Damm_algorithm). Start at 0; for each digit d of the code, step to
TABLE[state][d]; a code is good when it ends at 0. The last digit of a code is chosen to make it end there. This catches every
single wrong digit and every swap of two neighbouring digits. It is no help when two or more digits are wrong in other ways.
"""
import re
import sys

TABLE = ((0, 3, 1, 7, 5, 9, 8, 6, 4, 2), (7, 0, 9, 2, 1, 5, 4, 8, 6, 3), (4, 2, 0, 6, 8, 7, 1, 3, 5, 9),
         (1, 7, 5, 0, 9, 8, 3, 4, 2, 6), (6, 1, 2, 3, 0, 4, 5, 9, 7, 8), (3, 6, 7, 4, 2, 0, 9, 5, 8, 1),
         (5, 8, 6, 9, 7, 2, 0, 1, 3, 4), (8, 9, 4, 5, 3, 6, 2, 0, 1, 7), (9, 4, 3, 8, 6, 1, 7, 2, 0, 5),
         (2, 5, 8, 1, 4, 3, 6, 7, 9, 0))
MIN_CODE_DIGITS = 4      # find_codes ignores shorter runs of digits: a price or a house number is not a code


def _end(digits):
    state = 0
    for d in digits:
        state = TABLE[state][int(d)]
    return state


def check_digit(digits):
    """The digit to add to the end of `digits` (a string of 0-9)."""
    return str(_end(digits))   # the table has 0 on its diagonal, so adding this digit ends the walk at 0


def is_valid(code):
    """True when `code` (a string of 0-9) ends on its own check digit."""
    return _end(code) == 0


def find_codes(text, code_digits):
    """[{"digits", "valid"}] for each run of MIN_CODE_DIGITS or more digits (0-9) in `text`, in order. A run is valid only when it
    is exactly `code_digits` long and ends on its check digit: a code with a digit dropped or added is not valid."""
    return [{"digits": run, "valid": len(run) == code_digits and is_valid(run)} for run in re.findall(r"[0-9]{%d,}" % MIN_CODE_DIGITS, text)]


if __name__ == "__main__":
    if len(sys.argv) != 2 or not re.fullmatch(r"[0-9]+", sys.argv[1]):
        sys.exit("usage: python check_digit.py DIGITS    (digits 0-9 only)")
    print(sys.argv[1] + check_digit(sys.argv[1]))
