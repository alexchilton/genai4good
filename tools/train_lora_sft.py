"""Fast, clean LoRA SFT for q25_3b_vt (2.99B) on H200, merging back to a standalone <=3B HF checkpoint.
Computes loss ONLY on the final assistant turn, using the exact Qwen2.5 chat template.
"""
import argparse
import json
import math
import os
import random
import time

import torch
from peft import LoraConfig, get_peft_model
from transformers import AutoModelForCausalLM, AutoTokenizer, get_cosine_schedule_with_warmup


def load_examples(paths, tok, max_len):
    raw = []
    for p in paths:
        for line in open(p, encoding="utf-8"):
            if line.strip():
                raw.append(json.loads(line))
    out = []
    for item in raw:
        msgs = item["messages"]
        assert msgs[-1]["role"] == "assistant"
        # enable_thinking=False: Qwen3 / MiniCPM5 templates then put the empty think block into the prompt, as the shim
        # serves them (SHIM_THINK=0); without it the labels taught the model to emit "<think>\n\n</think>" itself
        prefix = tok.apply_chat_template(msgs[:-1], tokenize=False, add_generation_prompt=True, enable_thinking=False)
        full = tok.apply_chat_template(msgs, tokenize=False, add_generation_prompt=False, enable_thinking=False)
        if not full.startswith(prefix):
            full = prefix + msgs[-1]["content"] + (tok.eos_token or "")
        p_ids = tok(prefix, add_special_tokens=False)["input_ids"]
        f_ids = p_ids + tok(full[len(prefix):], add_special_tokens=False)["input_ids"]
        if len(f_ids) > max_len or len(f_ids) <= len(p_ids):
            continue
        labels = [-100] * len(p_ids) + f_ids[len(p_ids):]
        out.append((f_ids, labels))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", required=True)
    ap.add_argument("--data", nargs="+", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--rank", type=int, default=32)
    ap.add_argument("--alpha", type=int, default=64)
    ap.add_argument("--lr", type=float, default=1e-4)
    ap.add_argument("--epochs", type=int, default=2)
    ap.add_argument("--batch-size", type=int, default=4)
    ap.add_argument("--accum", type=int, default=4)
    ap.add_argument("--max-len", type=int, default=2048)
    ap.add_argument("--seed", type=int, default=42)
    a = ap.parse_args()

    random.seed(a.seed)
    torch.manual_seed(a.seed)
    t0 = time.time()

    tok = AutoTokenizer.from_pretrained(a.base, trust_remote_code=True)
    if tok.pad_token_id is None:
        tok.pad_token_id = tok.eos_token_id

    data = load_examples(a.data, tok, a.max_len)
    random.shuffle(data)
    print(f"Loaded {len(data)} tokenized SFT examples (max_len={a.max_len})", flush=True)
    if not data:
        raise SystemExit("No training examples!")

    model = AutoModelForCausalLM.from_pretrained(
        a.base, torch_dtype=torch.bfloat16, device_map="cuda", trust_remote_code=True
    )
    model.config.use_cache = False
    model.gradient_checkpointing_enable()

    lcfg = LoraConfig(
        r=a.rank,
        lora_alpha=a.alpha,
        lora_dropout=0.05,
        bias="none",
        task_type="CAUSAL_LM",
        target_modules=["q_proj", "k_proj", "v_proj", "o_proj", "gate_proj", "up_proj", "down_proj"],
    )
    model = get_peft_model(model, lcfg)
    model.print_trainable_parameters()

    steps_per_epoch = math.ceil(len(data) / (a.batch_size * a.accum))
    total_steps = max(1, steps_per_epoch * a.epochs)
    opt = torch.optim.AdamW(model.parameters(), lr=a.lr, weight_decay=0.01)
    sched = get_cosine_schedule_with_warmup(opt, num_warmup_steps=max(1, int(0.08 * total_steps)), num_training_steps=total_steps)

    model.train()
    step = 0
    for ep in range(a.epochs):
        random.shuffle(data)
        opt.zero_grad()
        running_loss = 0.0
        n_micro = 0
        for i in range(0, len(data), a.batch_size):
            batch = data[i : i + a.batch_size]
            mlen = max(len(x[0]) for x in batch)
            inp = torch.full((len(batch), mlen), tok.pad_token_id, dtype=torch.long, device="cuda")
            att = torch.zeros((len(batch), mlen), dtype=torch.long, device="cuda")
            lab = torch.full((len(batch), mlen), -100, dtype=torch.long, device="cuda")
            for j, (ids, l) in enumerate(batch):
                inp[j, : len(ids)] = torch.tensor(ids, dtype=torch.long)
                att[j, : len(ids)] = 1
                lab[j, : len(l)] = torch.tensor(l, dtype=torch.long)
            loss = model(input_ids=inp, attention_mask=att, labels=lab).loss / a.accum
            if not torch.isfinite(loss):
                print(f"  WARNING: non-finite loss at ep {ep+1} i={i}, skipping microbatch", flush=True)
                opt.zero_grad()
                continue
            loss.backward()
            running_loss += loss.item() * a.accum
            n_micro += 1
            if n_micro % a.accum == 0 or i + a.batch_size >= len(data):
                gn = torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
                if not torch.isfinite(gn):
                    print(f"  WARNING: non-finite grad_norm at step {step+1}, skipping step", flush=True)
                    opt.zero_grad()
                    continue
                opt.step()
                sched.step()
                opt.zero_grad()
                step += 1
                if step % 10 == 0 or step == total_steps:
                    print(f"ep {ep+1}/{a.epochs} step {step}/{total_steps} loss={running_loss/max(1,n_micro):.4f} lr={sched.get_last_lr()[0]:.2e} ({(time.time()-t0)/60:.1f}m)", flush=True)
                    running_loss = 0.0
                    n_micro = 0

    print("Merging LoRA into standalone <=3B checkpoint...", flush=True)
    merged = model.merge_and_unload()
    n_params = sum(p.numel() for p in merged.parameters())
    print(f"Merged parameter count: {n_params:,} ({n_params/1e9:.4f}B)", flush=True)
    assert n_params <= 3_000_000_000, f"Parameter count {n_params} exceeds 3B cap!"
    assert all(torch.isfinite(p).all() for p in merged.parameters()), "NaN/Inf detected in merged weights!"
    os.makedirs(a.out, exist_ok=True)
    merged.save_pretrained(a.out)
    tok.save_pretrained(a.out)
    print(f"SAVED {a.out} in {(time.time()-t0)/60:.1f} min", flush=True)


if __name__ == "__main__":
    main()
