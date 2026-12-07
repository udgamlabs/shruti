"""Tests for server.to_16k, which converts the audio a client sends to 16 kHz. No model, no pytest:

    ~/shruti/onnx/server/.venv/bin/python -I test_resample.py
"""
import os
import sys
import unittest
from unittest import mock

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import server  # noqa: E402


class To16k(unittest.TestCase):
    def test_linear_even_when_soxr_is_installed(self):
        soxr = mock.MagicMock()
        soxr.resample.side_effect = soxr.ResampleStream.side_effect = AssertionError("soxr was used")
        with mock.patch.dict(sys.modules, {"soxr": soxr}):
            y = server.to_16k(np.array([0, 1, 0], np.float32), 8000)
        self.assertEqual(y.dtype, np.float32)
        np.testing.assert_allclose(y, [0, 0.5, 1, 0.5, 0, 0])

    def test_lengths(self):
        for rate, n in ((8000, 160), (16000, 320), (44100, 882), (48000, 960)):
            self.assertEqual(len(server.to_16k(np.zeros(n, np.float32), rate)), 320, rate)

    def test_empty_message(self):
        for rate in (8000, 16000, 48000):
            self.assertEqual(len(server.to_16k(np.zeros(0, np.float32), rate)), 0, rate)


if __name__ == "__main__":
    unittest.main()
