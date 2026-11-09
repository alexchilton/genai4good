"""Classify qwen2.5:3b tokens by Unicode script (byte-level BPE decoded); which ones a script rule would drop."""
import sys, collections as C, unicodedata
from gguf import GGUFReader
def bytes_to_unicode():
    bs = list(range(ord("!"), ord("~")+1)) + list(range(ord("¡"), ord("¬")+1)) + list(range(ord("®"), ord("ÿ")+1))
    cs = bs[:]; n = 0
    for b in range(256):
        if b not in bs: bs.append(b); cs.append(256+n); n += 1
    return dict(zip(bs, map(chr, cs)))
U2B = {v: k for k, v in bytes_to_unicode().items()}
DROP = [(0x4E00,0x9FFF,'cjk'),(0x3400,0x4DBF,'cjk'),(0x20000,0x2FFFF,'cjk'),(0xF900,0xFAFF,'cjk'),(0x3000,0x303F,'cjk_punct'),
        (0x3040,0x30FF,'kana'),(0x31F0,0x31FF,'kana'),(0xAC00,0xD7AF,'hangul'),(0x1100,0x11FF,'hangul'),(0x3130,0x318F,'hangul'),
        (0x0E00,0x0E7F,'thai'),(0x0600,0x06FF,'arabic'),(0x0750,0x077F,'arabic'),(0xFB50,0xFDFF,'arabic'),(0xFE70,0xFEFF,'arabic'),
        (0x0590,0x05FF,'hebrew'),(0x0900,0x0DFF,'indic'),(0x0400,0x04FF,'cyrillic'),(0x0E80,0x0EFF,'lao'),(0x1000,0x109F,'myanmar'),
        (0x1780,0x17FF,'khmer'),(0x10A0,0x10FF,'georgian'),(0x0530,0x058F,'armenian'),(0xFF00,0xFFEF,'fullwidth')]
def script(ch):
    o = ord(ch)
    for a, b, n in DROP:
        if a <= o <= b: return n
    return None
def load(path):
    r = GGUFReader(path)
    f = r.fields['tokenizer.ggml.tokens']; toks = [bytes(f.parts[i]).decode('utf-8') for i in f.data]
    t = r.fields['tokenizer.ggml.token_type']; types = [int(t.parts[i][0]) for i in t.data]
    return r, toks, types
def classify(toks, types):
    drop, why = set(), C.Counter()
    for i, (s, ty) in enumerate(zip(toks, types)):
        if ty != 1 or len(s) == 1: continue          # special/control tokens and single byte symbols always stay
        try: b = bytes(U2B[c] for c in s)
        except KeyError: continue
        try: text = b.decode('utf-8')
        except UnicodeDecodeError: continue          # a partial UTF-8 piece can be shared with Latin punctuation: keep
        sc = {script(c) for c in text} - {None}
        if sc: drop.add(i); why[sorted(sc)[0]] += 1
    return drop, why
if __name__ == "__main__":
    r, toks, types = load(sys.argv[1])
    drop, why = classify(toks, types)
    print('vocab', len(toks), 'types', C.Counter(types))
    print('drop', len(drop), dict(why.most_common()))
    print('keep', len(toks) - len(drop), 'need keep <=', 151936 - 41962)
