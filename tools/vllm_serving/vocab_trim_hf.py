"""Vocabulary trim by SCRIPT (fixed rule, no data): drop every token that contains a complete character outside the
Latin-script set (CJK, Cyrillic, Arabic, Hangul, Hebrew, Thai, ...), plus the padding rows past the tokenizer.
Kept: all ASCII, Latin letters with diacritics, Greek, punctuation, math/currency symbols, all 256 byte tokens and any
byte-fragment token whose merge parents are kept (closure), special tokens. Text made of kept characters tokenizes exactly
as before (same merges in the same order), and the model's logits over kept tokens are unchanged (same weights).
Outputs <out>/ (safetensors, config, tokenizer files with new ids) and <out>/trim_report.json.
usage: python vocab_trim_script.py --model Qwen/Qwen2.5-3B-Instruct --out models/q25_3b_vt [--check]
"""
import argparse, glob, json, math, os, shutil, unicodedata
from pathlib import Path

ap = argparse.ArgumentParser(); ap.add_argument("--model", required=True); ap.add_argument("--out", required=True)
ap.add_argument("--limit", type=float, default=3.0e9); ap.add_argument("--check", action="store_true")
a = ap.parse_args()
from huggingface_hub import snapshot_download
src = Path(snapshot_download(a.model)); out = Path(a.out); out.mkdir(parents=True, exist_ok=True)
tj = json.load(open(src / "tokenizer.json", encoding="utf-8"))
vocab = tj["model"]["vocab"]; merges = tj["model"]["merges"]
merges = [m.split(" ", 1) if isinstance(m, str) else list(m) for m in merges]
added = {t["content"]: t["id"] for t in tj["added_tokens"]}


def bytes_to_unicode():
    bs = list(range(ord("!"), ord("~") + 1)) + list(range(ord("\xa1"), ord("\xac") + 1)) + list(range(ord("\xae"), ord("\xff") + 1))
    cs = bs[:]; n = 0
    for b in range(256):
        if b not in bs:
            bs.append(b); cs.append(256 + n); n += 1
    return dict(zip(bs, map(chr, cs)))


BD = {v: k for k, v in bytes_to_unicode().items()}
OK_FIRST = {"LATIN", "GREEK", "COMBINING", "MODIFIER"}           # letter scripts we keep


BLACK = {"CJK", "IDEOGRAPHIC", "HIRAGANA", "KATAKANA", "KATAKANA-HIRAGANA", "HANGUL", "FULLWIDTH", "HALFWIDTH", "KANGXI", "ARABIC",
         "HEBREW", "THAI", "CYRILLIC", "DEVANAGARI", "BENGALI", "TIBETAN", "ETHIOPIC", "ARMENIAN", "GEORGIAN", "BOPOMOFO", "YI", "KHMER",
         "LAO", "MYANMAR", "TAMIL", "TELUGU", "KANNADA", "MALAYALAM", "GUJARATI", "GURMUKHI", "SINHALA", "MONGOLIAN", "SYRIAC",
         "THAANA", "CANADIAN", "CHEROKEE", "TAI", "VAI", "JAVANESE", "BALINESE", "ORIYA", "NKO", "SAMARITAN", "MANDAIC"}


def non_latin(tok):
    """True when the token holds a complete character of a script on the explicit non-Latin list (Alex's rule: by script only)."""
    s = bytes(BD[c] for c in tok).decode("utf-8", errors="replace")
    for ch in s:
        if ch.isascii() or ch == "�":
            continue
        try:
            if unicodedata.name(ch).split()[0] in BLACK:
                return True
        except ValueError:
            pass
    return False


drop = {t for t in vocab if non_latin(t)}
for t in vocab:                                     # the 256 single-byte tokens always stay (any text stays encodable)
    if len(t) == 1:
        drop.discard(t)
# merge closure: a kept token built from a dropped parent is dropped too, repeat until stable
parents = {}
for x, y in merges:
    parents.setdefault(x + y, (x, y))
changed = True
while changed:
    changed = False
    for t, (x, y) in parents.items():
        if t in vocab and t not in drop and (x in drop or y in drop):
            drop.add(t); changed = True
keep_tokens = sorted((t for t in vocab if t not in drop), key=lambda t: vocab[t])
old_ids = [vocab[t] for t in keep_tokens] + sorted(added.values())      # new id order: kept vocab, then special tokens
new_of_old = {o: n for n, o in enumerate(old_ids)}
tj["model"]["vocab"] = {t: new_of_old[vocab[t]] for t in keep_tokens}
kept_merges = [[x, y] for x, y in merges if x not in drop and y not in drop and (x + y) not in drop]
tj["model"]["merges"] = kept_merges if not isinstance(json.load(open(src / "tokenizer.json"))["model"]["merges"][0], str) else [f"{x} {y}" for x, y in kept_merges]
for t in tj["added_tokens"]:
    t["id"] = new_of_old[t["id"]]
json.dump(tj, open(out / "tokenizer.json", "w", encoding="utf-8"), ensure_ascii=False)
json.dump(tj["model"]["vocab"], open(out / "vocab.json", "w", encoding="utf-8"), ensure_ascii=False)
with open(out / "merges.txt", "w", encoding="utf-8") as f:
    f.write("#version: 0.2\n" + "".join(f"{x} {y}\n" for x, y in kept_merges))
tc = json.load(open(src / "tokenizer_config.json", encoding="utf-8"))
tc["added_tokens_decoder"] = {str(new_of_old[int(k)]): v for k, v in tc.get("added_tokens_decoder", {}).items()}
json.dump(tc, open(out / "tokenizer_config.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)

import torch
from safetensors.torch import load_file, save_file
sd = {}
for f in sorted(glob.glob(str(src / "*.safetensors"))):
    sd.update(load_file(f))
idx = torch.tensor(old_ids)
sd["model.embed_tokens.weight"] = sd["model.embed_tokens.weight"][idx].contiguous()
if "lm_head.weight" in sd:
    sd["lm_head.weight"] = sd["lm_head.weight"][idx].contiguous()
cfg = json.load(open(src / "config.json"))
cfg["vocab_size"] = len(old_ids)
for k in ("bos_token_id", "eos_token_id", "pad_token_id"):
    if isinstance(cfg.get(k), int):
        cfg[k] = new_of_old[cfg[k]]
json.dump(cfg, open(out / "config.json", "w"), indent=1)
gc = json.load(open(src / "generation_config.json"))
for k in ("bos_token_id", "eos_token_id", "pad_token_id"):
    v = gc.get(k)
    if isinstance(v, int):
        gc[k] = new_of_old[v]
    elif isinstance(v, list):
        gc[k] = [new_of_old[x] for x in v]
json.dump(gc, open(out / "generation_config.json", "w"), indent=1)
import tempfile
tmpd = tempfile.mkdtemp(dir=os.environ.get("TMPDIR", "/tmp"))   # /scratch (Lustre) gave "Bad address" on a 6 GB direct write
save_file(sd, os.path.join(tmpd, "model.safetensors"), metadata={"format": "pt"})
shutil.copyfile(os.path.join(tmpd, "model.safetensors"), out / "model.safetensors"); shutil.rmtree(tmpd)
n = sum(math.prod(v.shape) for v in sd.values())
for extra in ("LICENSE",):
    if (src / extra).exists():
        shutil.copy(src / extra, out / extra)
rep = dict(source=a.model, rule="drop tokens containing a complete non-Latin-script character; merge closure; padding rows dropped",
           vocab_before=len(vocab) + len(added), rows_before=int(json.load(open(src / "config.json"))["vocab_size"]), vocab_after=len(old_ids),
           dropped=len(drop), merges_before=len(merges), merges_after=len(kept_merges), params=n, under_limit=n <= a.limit)
print(json.dumps(rep, indent=1))
assert n <= a.limit, n
if a.check:   # same tokens for Latin text, same next-token logits over kept ids
    from transformers import AutoTokenizer, AutoModelForCausalLM
    t0, t1 = AutoTokenizer.from_pretrained(src), AutoTokenizer.from_pretrained(out)
    texts = [open("alex/README.md", encoding="utf-8").read()[:6000], "Größe: 12,5 m² – Straße №3; Δt = 4.2 µs; café, Jyväskylä, naïve 3½ ≥ 2 ± 0.1 °C € £",
             t0.apply_chat_template([{"role": "user", "content": "Is 6 minutes enough for the 8-minute connection rule?"}], tokenize=False, add_generation_prompt=True)]
    bad = [(t0.convert_ids_to_tokens(i), i) for x in texts for i in t0(x).input_ids if i not in new_of_old]
    print('CHECK dropped tokens produced by test texts:', bad[:10])
    tok_ok = not bad and all([new_of_old[i] for i in t0(x).input_ids] == t1(x).input_ids for x in texts)
    m0 = AutoModelForCausalLM.from_pretrained(src, dtype=torch.float32); m1 = AutoModelForCausalLM.from_pretrained(out, dtype=torch.float32)
    diffs = []
    with torch.no_grad():
        for x in texts:
            i0 = t0(x, return_tensors="pt").input_ids[:, :512]; i1 = torch.tensor([[new_of_old[int(v)] for v in i0[0]]])
            l0 = m0(i0).logits[0, :, idx]; l1 = m1(i1).logits[0]
            diffs.append(float((l0 - l1).abs().max())); diffs.append(int((l0.argmax(-1) != l1.argmax(-1)).sum()))
    rep.update(check_tokenization_identical=tok_ok, check_max_logit_diff_and_argmax_mismatches=diffs)
    print("CHECK tokenization identical:", tok_ok, "| max |logit diff|, argmax mismatches per text:", diffs)
json.dump(rep, open(out / "trim_report.json", "w"), indent=1)
