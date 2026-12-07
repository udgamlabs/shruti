"""Run Shruti on a FLEURS test set -> pairs.jsonl: {id, ref, raw_ref, hyp, lang, seconds}."""
import csv, json, os, sys, tarfile, time
from huggingface_hub import hf_hub_download
from shruti_onnx import Shruti, read_audio
fleurs, lang, split = sys.argv[1], sys.argv[2], sys.argv[3]      # e.g. hi_in hindi test
out = f"data/{fleurs}_{split}"
os.makedirs(out, exist_ok=True)
tsv = hf_hub_download("google/fleurs", f"data/{fleurs}/{split}.tsv", repo_type="dataset")
tgz = hf_hub_download("google/fleurs", f"data/{fleurs}/audio/{split}.tar.gz", repo_type="dataset")
if not os.path.isdir(f"{out}/audio"):
    with tarfile.open(tgz) as t:
        t.extractall(f"{out}/audio", filter="data")
wavs = {os.path.basename(p): os.path.join(r, p) for r, _, fs in os.walk(f"{out}/audio") for p in fs}
asr = Shruti.load(lang)
rows = list(csv.reader(open(tsv, encoding="utf-8"), delimiter="\t", quoting=csv.QUOTE_NONE))
t0 = time.time()
with open(f"{out}/pairs.jsonl", "w", encoding="utf-8") as f:
    for i, r in enumerate(rows):
        x = read_audio(wavs[r[1]])
        h = asr.transcribe(x)
        f.write(json.dumps({"id": r[0], "file": r[1], "raw_ref": r[2], "ref": r[3], "hyp": h["text"], "lang": h["language"],
                            "seconds": round(len(x) / 16000, 2)}, ensure_ascii=False) + "\n")
        if i % 50 == 0: print(i, len(rows), round(time.time() - t0), "s", flush=True)
print("done", len(rows), round(time.time() - t0), "s")
