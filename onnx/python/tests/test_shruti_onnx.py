"""Tests for shruti-onnx that need no model files. The ONNX graphs are not run: the search is checked against a
lookup table standing in for the decoder."""
import pathlib
import re
import sys
import wave

import numpy as np
import pytest

import shruti_onnx
from shruti_onnx import LANGUAGES, Shruti, language_code, read_audio

SECOND = np.full(16000, 0.1, np.float32)  # any non-silent second of audio

# The stand-in decoder: token ids, and the next-token probabilities after each prefix. Any other prefix ends.
EOS, A, B, C, D, E, F = range(7)
HI, EN, BOS = 7, 8, 9
NEXT = {(): {A: 0.6, B: 0.4}, (A,): {EOS: 0.7, C: 0.15, D: 0.15}, (B,): {E: 1.0}, (B, E): {F: 1.0}}


class TableShruti(Shruti):
    def __init__(self, spoken=HI):
        self.text, self.eos, self.bos, self.spoken = 7, EOS, BOS, spoken
        self.tags, self.languages = {"hi": HI, "en": EN}, ("hi", "en")
        self.cfg = {"max_tokens": 320}
        self.vocab = ["</s>", "▁a", "▁b", "▁c", "▁d", "▁e", "▁f"]

    def encode(self, wav):
        return None

    def init_state(self, batch):
        return {"history": np.zeros((batch, 0), np.int64)}

    def step(self, tokens, cross, state):
        history = np.concatenate([state["history"], tokens], axis=1)
        probs = np.full((len(history), 9), 1e-6)
        for row, seen in enumerate(history.tolist()):
            after = {self.spoken: 1.0} if seen == [BOS] else NEXT.get(tuple(seen[2:]), {EOS: 1.0})
            for token, p in after.items():
                probs[row, token] = p
        return np.log(probs), {"history": history}


@pytest.fixture
def standard_library_audio(monkeypatch):
    """Make `import soundfile` and `import soxr` fail, as after a plain `pip install shruti-onnx`."""
    monkeypatch.setitem(sys.modules, "soundfile", None)
    monkeypatch.setitem(sys.modules, "soxr", None)


def write_wav(path, raw, width=2, channels=1, rate=16000):
    with wave.open(str(path), "wb") as w:
        w.setnchannels(channels)
        w.setsampwidth(width)
        w.setframerate(rate)
        w.writeframes(raw)
    return str(path)


def pcm(values, width):
    """Floats in [-1, 1) as little-endian PCM bytes; 8-bit WAV is unsigned."""
    ints = [int(v * 2 ** (8 * width - 1)) + (128 if width == 1 else 0) for v in values]
    return b"".join(i.to_bytes(width, "little", signed=width > 1) for i in ints)


def test_version_matches_pyproject():
    toml = (pathlib.Path(__file__).parents[1] / "pyproject.toml").read_text(encoding="utf-8")
    assert re.search(r'^version = "(.+)"$', toml, re.M).group(1) == shruti_onnx.__version__


def test_every_language_is_found_by_code_and_by_word():
    for code, word in LANGUAGES.items():
        assert language_code(code) == code
        assert language_code(word) == code
        assert language_code(f" {word.upper()} ") == code


@pytest.mark.parametrize("alias, code", [("bangla", "bn"), ("oriya", "or"), ("meitei", "mni"), ("meetei", "mni"),
                                         ("panjabi", "pa")])
def test_aliases(alias, code):
    assert language_code(alias) == code


def test_unknown_language_lists_the_choices():
    with pytest.raises(ValueError, match="unknown language 'french'.*Urdu \\(ur\\)"):
        language_code("french")


@pytest.mark.parametrize("width", [1, 2, 3, 4])
def test_read_pcm_wav(tmp_path, standard_library_audio, width):
    values = [-1.0, -0.5, 0.0, 0.5]
    x = read_audio(write_wav(tmp_path / "a.wav", pcm(values, width), width=width))
    assert x.dtype == np.float32
    assert x.tolist() == values


def test_read_stereo_wav_averages_the_channels(tmp_path, standard_library_audio):
    left_right = [0.5, 0.0, -0.5, -0.25]  # two frames
    assert read_audio(write_wav(tmp_path / "a.wav", pcm(left_right, 2), channels=2)).tolist() == [0.25, -0.375]


def test_read_wav_resamples_to_16_khz(tmp_path, standard_library_audio):
    x = read_audio(write_wav(tmp_path / "a.wav", pcm([0.0, 0.5], 2), rate=8000))
    assert x.tolist() == [0.0, 0.25, 0.5, 0.5]


def test_detok_joins_byte_pieces_and_drops_special_pieces():
    asr = TableShruti()
    ka = [f"<0x{b:02X}>" for b in "क".encode()]
    asr.vocab = ["▁मेरा", "▁order", "<hi>", "▁", *ka]
    assert asr.detok([2, 0, 1, 3, 4, 5, 6]) == "मेरा order क"
    assert asr.detok([0, 4]) == "मेरा"  # an unfinished character is dropped


@pytest.mark.parametrize("ids, kept", [
    ([1, 2, 3, 3, 3, 4], [1, 2, 3]),
    ([9, 1, 2, 1, 2, 1, 2, 7], [9, 1, 2]),
    ([1, 2, 1, 2], [1, 2, 1, 2]),  # two copies are not a loop
    ([], []),
])
def test_cut_loops(ids, kept):
    assert Shruti.cut_loops(ids) == kept


def test_greedy_and_beam_search():
    # "a" has probability 0.6 x 0.7 = 0.42 and "b e f" 0.4. Greedy takes the likelier first token and stops at "a".
    # The beam prefers "b e f" per token, not in total, and finds it only if each beam keeps its own decoder state
    # when the beams change order.
    asr = TableShruti()
    assert asr.transcribe(SECOND, language="hi", beams=1)["tokens"] == [A]
    assert asr.transcribe(SECOND, language="hi", length_norm=False)["tokens"] == [A]
    assert asr.transcribe(SECOND, language="hi") == {"text": "b e f", "language": "hi", "tokens": [B, E, F]}


@pytest.mark.parametrize("spoken, language", [(HI, "hi"), (EN, "en")])
def test_language_is_detected_when_not_given(spoken, language):
    assert TableShruti(spoken).transcribe(SECOND)["language"] == language


def test_digital_silence_gives_no_text():
    assert TableShruti().transcribe(np.zeros(16000)) == {"text": "", "language": None, "tokens": []}


@pytest.mark.parametrize("seconds, windows", [(30, 1), (31, 2), (65, 3)])
def test_long_audio_is_cut_into_equal_windows_of_at_most_30_s(seconds, windows):
    asr, lengths = TableShruti(), []

    def one_window(wav, *args):
        lengths.append(len(wav))
        return {"text": f"part{len(lengths)}", "language": "hi", "tokens": [len(lengths)]}

    asr._transcribe = one_window
    out = asr.transcribe(np.full(seconds * 16000, 0.1, np.float32))
    assert len(lengths) == windows and sum(lengths) == seconds * 16000
    assert max(lengths) <= 30 * 16000 and max(lengths) - min(lengths) <= 1
    assert out["text"] == " ".join(f"part{i}" for i in range(1, windows + 1))
    assert out["tokens"] == list(range(1, windows + 1))


@pytest.mark.parametrize("arguments, message", [
    ({"language": "tamil"}, "language must be 'hi', 'en' or None"),
    ({"loops": "remove"}, 'loops must be "off" or "cut"'),
    ({"numbers": "roman"}, 'numbers must be "words" or "digits"'),
])
def test_transcribe_rejects_bad_arguments(arguments, message):
    with pytest.raises(ValueError, match=message):
        TableShruti().transcribe(SECOND, **arguments)


def test_digits_are_refused_for_models_other_than_hindi():
    asr = TableShruti()
    asr.languages = ("ta", "en")
    with pytest.raises(ValueError, match="Hindi model only"):
        asr.transcribe(SECOND, numbers="digits")


def test_load_rejects_an_unknown_variant_before_downloading():
    with pytest.raises(ValueError, match="variant must be one of"):
        Shruti.load("urdu", variant="int4")


def test_load_reports_a_folder_without_the_language(tmp_path):
    with pytest.raises(FileNotFoundError, match="no ur/onnx folder"):
        Shruti.load("urdu", model=str(tmp_path))


def test_command_line_prints_one_line_per_file(monkeypatch, capsys):
    loaded = []

    class Fake:
        def transcribe(self, path, **options):
            return {"language": "ur", "text": f"text of {path}"}

    monkeypatch.setattr(Shruti, "load", lambda *args: loaded.append(args) or Fake())
    shruti_onnx.main(["a.wav", "b.wav", "--lang", "urdu", "--int8"])
    assert loaded == [("urdu", "int8", "udgamlabs/Shruti-ONNX", 2)]
    assert capsys.readouterr().out == "a.wav\tur\ttext of a.wav\nb.wav\tur\ttext of b.wav\n"
