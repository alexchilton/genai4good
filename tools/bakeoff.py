"""Base-model and looping probe on the agent SFT data: held-out bits per character of the teacher's replies.

    python tools/bakeoff.py --base <hf dir> --data runs/sft_agent/agent_sft.jsonl --out runs/bakeoff/<name>.json
        [--train-n 2000] [--loop 8:28:2] [--lr 1e-4]

Model-agnostic: the score is the summed NLL of the assistant reply over its characters (bits/char), so models with
different tokenizers compare. Rows (not calls) are split: ~5% of row IDs are held out, so no held-out question has
any of its calls in training. Reports zero-shot bits/char, then (train-n > 0) bits/char after a short LoRA run on
train-n examples drawn from the other rows, same examples and order for every model.

--loop a:b:k reruns layers a..b-1 k times in total (weights shared: same modules, no new parameters), for
decoder-only HF models that keep their blocks in model.model.layers (Qwen2/Qwen3/Llama). It is the zero-training
damage test of a looped retrofit, and with train-n > 0 a short repair run (the LoRA is shared across passes too).
"""
import argparse
import hashlib
import json
import math
import os
import random
import time

import torch
import torch.nn.functional as F
from peft import LoraConfig, get_peft_model
from transformers import AutoModelForCausalLM, AutoTokenizer, get_cosine_schedule_with_warmup


def row_of(ex):
    return ex["id"].rsplit("#", 1)[0]


def held(row, frac):
    return int(hashlib.md5(row.encode()).hexdigest()[:8], 16) / 0xFFFFFFFF < frac


def encode(tok, msgs, max_len):
    """-> (ids, n_prefix, reply chars) with the reply = content + the template's end-of-turn text"""
    prefix = tok.apply_chat_template(msgs[:-1], tokenize=False, add_generation_prompt=True)
    full = tok.apply_chat_template(msgs, tokenize=False, add_generation_prompt=False)
    content = msgs[-1]["content"]
    if full.startswith(prefix) and content in full[len(prefix):]:
        tail = full[len(prefix):]
        reply = tail[: tail.index(content) + len(content)]          # thinking-tag scaffolding + content
        end = tail[len(reply):].split("\n")[0]                       # end-of-turn token text
        reply = reply + end
    else:
        reply = content + (tok.eos_token or "")
    p = tok(prefix, add_special_tokens=False)["input_ids"]
    r = tok(reply, add_special_tokens=False)["input_ids"]
    if len(p) + len(r) > max_len:
        return None
    return p + r, len(p), len(content)


def nll(model, ids, n_prefix):
    x = torch.tensor([ids], device="cuda")
    logits = model(input_ids=x).logits[0, n_prefix - 1:-1].float()
    return F.cross_entropy(logits, x[0, n_prefix:], reduction="sum")


def loop_layers(model, spec):
    a, b, k = (int(v) for v in spec.split(":"))
    inner = model.model
    L = list(inner.layers)
    new = L[:a] + L[a:b] * k + L[b:]
    inner.layers = torch.nn.ModuleList(new)            # same module objects repeated: shared weights
    n = len(new)
    model.config.num_hidden_layers = n
    lt = getattr(model.config, "layer_types", None)
    if lt:
        model.config.layer_types = lt[:a] + lt[a:b] * k + lt[b:]
    print(f"looped: layers {a}..{b - 1} x{k} -> {n} layer passes, params unchanged "
          f"{sum(p.numel() for p in model.parameters()):,}", flush=True)


@torch.no_grad()
def evaluate(model, ev):
    model.eval()
    tot, chars = 0.0, 0
    for ids, npre, nch in ev:
        tot += nll(model, ids, npre).item(); chars += nch
    return tot / math.log(2) / chars


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", required=True)
    ap.add_argument("--data", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--train-n", type=int, default=2000)
    ap.add_argument("--eval-n", type=int, default=400)
    ap.add_argument("--held", type=float, default=0.05)
    ap.add_argument("--max-len", type=int, default=12288)
    ap.add_argument("--lr", type=float, default=1e-4)
    ap.add_argument("--rank", type=int, default=64)
    ap.add_argument("--accum", type=int, default=16)
    ap.add_argument("--loop", default="")
    a = ap.parse_args()
    t0 = time.time()
    random.seed(0); torch.manual_seed(0)

    exs = [json.loads(l) for l in open(a.data, encoding="utf-8")]
    ev_raw = [e for e in exs if held(row_of(e), a.held)]
    tr_raw = [e for e in exs if not held(row_of(e), a.held)]
    random.Random(1).shuffle(ev_raw); random.Random(2).shuffle(tr_raw)

    tok = AutoTokenizer.from_pretrained(a.base, trust_remote_code=True)
    model = AutoModelForCausalLM.from_pretrained(a.base, dtype=torch.bfloat16, device_map="cuda", trust_remote_code=True)
    model.config.use_cache = False
    if a.loop:
        loop_layers(model, a.loop)

    def enc(raw, n):
        out = []
        for e in raw:
            x = encode(tok, e["messages"], a.max_len)
            if x:
                out.append(x)
            if len(out) >= n:
                break
        return out
    ev = enc(ev_raw, a.eval_n)
    res = {"base": a.base, "loop": a.loop, "eval_examples": len(ev),
           "params": sum(p.numel() for p in model.parameters())}
    res["bpc_zero_shot"] = evaluate(model, ev)
    print(f"zero-shot bits/char {res['bpc_zero_shot']:.4f} on {len(ev)} held-out replies ({(time.time()-t0)/60:.1f}m)", flush=True)

    if a.train_n > 0:
        tr = enc(tr_raw, a.train_n)
        model.gradient_checkpointing_enable()
        model.enable_input_require_grads()
        names = {n.split(".")[-1] for n, m in model.named_modules() if isinstance(m, torch.nn.Linear)}
        targets = [t for t in ("q_proj", "k_proj", "v_proj", "o_proj", "gate_proj", "up_proj", "down_proj") if t in names]
        model = get_peft_model(model, LoraConfig(r=a.rank, lora_alpha=2 * a.rank, lora_dropout=0.05, bias="none",
                                                 task_type="CAUSAL_LM", target_modules=targets))
        steps = math.ceil(len(tr) / a.accum)
        opt = torch.optim.AdamW([p for p in model.parameters() if p.requires_grad], lr=a.lr, weight_decay=0.01)
        sch = get_cosine_schedule_with_warmup(opt, max(1, int(0.08 * steps)), steps)
        model.train(); run, skipped = 0.0, 0
        for i, (ids, npre, nch) in enumerate(tr):
            loss = nll(model, ids, npre) / max(1, len(ids) - npre) / a.accum
            if torch.isfinite(loss):
                loss.backward(); run += loss.item()
            if (i + 1) % a.accum == 0 or i + 1 == len(tr):
                gn = torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
                if torch.isfinite(gn):
                    opt.step()
                else:
                    skipped += 1
                sch.step(); opt.zero_grad()
                s = (i + 1) // a.accum
                if s % 10 == 0:
                    print(f"step {s}/{steps} loss/token {run / 10:.4f} ({(time.time()-t0)/60:.1f}m)", flush=True)
                    run = 0.0
        res.update(train_examples=len(tr), skipped_steps=skipped, lr=a.lr)
        res["bpc_trained"] = evaluate(model, ev)
        print(f"trained bits/char {res['bpc_trained']:.4f}", flush=True)
    res["minutes"] = round((time.time() - t0) / 60, 1)
    os.makedirs(os.path.dirname(a.out), exist_ok=True)
    json.dump(res, open(a.out, "w"), indent=1)
    print("BAKEOFF", json.dumps(res), flush=True)


if __name__ == "__main__":
    main()
