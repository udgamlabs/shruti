"""Do the SHA-256 values written in this repository agree with each other, and with the files that are here?

The model files (.cact, .safetensors) are on Hugging Face, not in this repository, and nothing is downloaded: for
those, this only checks that every copy of a hash in the repository says the same thing."""
import ast
import hashlib
import pathlib
import re

ROOT = pathlib.Path(__file__).resolve().parents[1]


def read(path):
    return (ROOT / path).read_text(encoding="utf-8")


def sha256sums():
    """SHA256SUMS as {path: hash}; every line must be "<hash>  <path>" and no path may repeat."""
    lines = read("SHA256SUMS").splitlines()
    found = [re.fullmatch(r"([0-9a-f]{64})  (\S+)", line) for line in lines]
    assert all(found), [line for line, match in zip(lines, found) if not match]
    sums = {match.group(2): match.group(1) for match in found}
    assert len(sums) == len(lines), "a path is listed twice"
    return sums


def test_files_present_match_sha256sums():
    sums = sha256sums()
    not_models = {path for path in sums if not path.endswith((".cact", ".safetensors"))}
    assert not_models == {"examples/browser/needle/needle.js", "examples/browser/needle/needle.wasm"}
    for path, expected in sums.items():
        if path in not_models or (ROOT / path).is_file():  # models are checked only if someone downloaded them
            assert hashlib.sha256((ROOT / path).read_bytes()).hexdigest() == expected, path


def python_models():
    """MODELS in examples/transcribe.py, read without running it: {name: ("repo/file", hash)}."""
    for node in ast.parse(read("examples/transcribe.py")).body:
        if isinstance(node, ast.Assign) and getattr(node.targets[0], "id", None) == "MODELS":
            models = ast.literal_eval(node.value)
            return {name: (f"{repo.split('/')[1]}/{file}", sha) for name, (repo, file, sha, _) in models.items()}
    raise AssertionError("MODELS not found")


def pattern_models(path, pattern):
    found = re.findall(pattern, read(path), re.M)
    models = {name: (f"{repo}/{file}", sha) for name, repo, file, sha in found}
    assert len(models) == len(found), f"a model is listed twice in {path}"
    return models


URL = r"https://huggingface\.co/udgamlabs/([\w-]+)/resolve/main/([\w.-]+)"
SHELL = r'^\s*(\w+)\)\s+MODEL_URL="' + URL + r'"\s+MODEL_SHA256="([0-9a-f]{64})"'
PAGE = r"^\s*(\w+): \['" + URL + r"',\s+'([0-9a-f]{64})'"


def test_every_example_has_the_model_hashes_in_sha256sums():
    expected = {path: sha for path, sha in sha256sums().items() if path.endswith(".cact")}
    python = python_models()
    assert dict(python.values()) == expected
    assert len(python) == len(expected)
    assert pattern_models("examples/transcribe.sh", SHELL) == python
    assert pattern_models("examples/browser/index.html", PAGE) == python


def test_short_hashes_in_docs_are_the_hindi_model():
    full = sha256sums()["Shruti/shruti.cact"]
    short = [s for path in sorted((ROOT / "docs").iterdir()) if path.suffix in (".md", ".json")
             for s in re.findall(r"sha256 ([0-9a-f]{8,})\.\.\.", path.read_text(encoding="utf-8"))]
    assert short, "no short hash found in docs/"
    for prefix in short:
        assert full.startswith(prefix), prefix
