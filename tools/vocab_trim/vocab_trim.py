"""Trim qwen2.5:3b's vocabulary by Unicode script so the GGUF's total parameters are <= 3,000,000,000 (the starter
notebook's assert). Every tensor but token_embd (tied with the output) is copied byte for byte; token_embd keeps the
kept tokens' rows in order; tokens, token types and merges are filtered; special-token ids are renumbered.
    python vocab_trim.py IN.gguf OUT.gguf"""
import sys, numpy as np, gguf
from gguf import GGUFReader, GGUFWriter, GGUFValueType as VT
sys.path.insert(0, __file__.rsplit('/', 1)[0]); from vocab_classify import load, classify
src, dst = sys.argv[1:3]
r, toks, types = load(src)
drop, why = classify(toks, types)
keep = [i for i in range(len(toks)) if i not in drop]
new_id = {old: new for new, old in enumerate(keep)}
kept = set(toks[i] for i in keep)
mf = r.fields['tokenizer.ggml.merges']; merges = [bytes(mf.parts[i]).decode('utf-8') for i in mf.data]
mkeep = [m for m in merges if (lambda a, b: a in kept and b in kept and a + b in kept)(*m.split(' ', 1))]
print(f"tokens {len(toks)} -> {len(keep)}; merges {len(merges)} -> {len(mkeep)}", flush=True)
w = GGUFWriter(dst, arch=r.fields['general.architecture'].contents(), endianess=r.endianess)
ids = {'tokenizer.ggml.eos_token_id', 'tokenizer.ggml.padding_token_id', 'tokenizer.ggml.bos_token_id'}
for f in r.fields.values():
    if f.name == 'general.architecture' or f.name.startswith('GGUF.'):
        continue
    vt = f.types[0]; st = f.types[-1] if vt == VT.ARRAY else None
    if f.name == 'tokenizer.ggml.tokens': val = [toks[i] for i in keep]
    elif f.name == 'tokenizer.ggml.token_type': val = [types[i] for i in keep]
    elif f.name == 'tokenizer.ggml.merges': val = mkeep
    elif f.name in ids: val = new_id[f.contents()]; print(f.name, f.contents(), '->', val)
    else: val = f.contents()
    w.add_key_value(f.name, val, vt, sub_type=st)
data = {}
for t in r.tensors:
    d = t.data
    if t.name == 'token_embd.weight':
        assert d.shape[0] == len(toks), d.shape
        d = np.ascontiguousarray(d[keep])
    data[t.name] = d
    w.add_tensor_info(t.name, d.shape, d.dtype, d.nbytes, t.tensor_type)
w.write_header_to_file(); w.write_kv_data_to_file(); w.write_ti_data_to_file()
for t in r.tensors:
    w.write_tensor_data(data[t.name], tensor_endianess=r.endianess)
w.close()
n = sum(int(t.n_elements) for t in GGUFReader(dst).tensors)
print(f"wrote {dst}: total parameters {n:,} ({'<=' if n <= 3_000_000_000 else '>'} 3,000,000,000)")
