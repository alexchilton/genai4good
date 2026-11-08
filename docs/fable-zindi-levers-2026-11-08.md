# Zindi GenAI for Good: next levers (Fable review, 2026-11-08, read-only)

Read: worktree `fix` (README, agent.py, writer.py, verdict.py, facts.py, textfacts.py, make_submission.py, llm.py), `logs/test_v23.jsonl` (600 rows), 75 rows of zv22/zv23/zv24.out. Numbers are from those files unless marked HYPOTHESIS. Nothing run or edited.

Budget headroom (test_v23.jsonl): calls per row median 3, max 6 of 15; tokens max 563 of 12,000.

## 3. Systematic losses in the current code

**L1. The guide's refusal sentence is injected as the verdict Reason and the 3B copies it.** verdict.py:58-60 turns `cannot_determine` into No with `reason = <guide reason>`; facts.py:163 prints `F1. Verdict ... Reason: The provided passages do not contain ...`; WRITE_SYS line 15 then orders "the verdict, then the reason from the facts". Measured: 232 cannot_determine rows; 135 reasons refusal-worded; 104 answers copy >=6 consecutive words of the guide reason; 68 carry a refusal phrase. This is the main source of the ~100 refusal answers. Fix: on the cannot_determine path keep only "the supplied data does not establish it". 1 h. Disproof: refusal count stays >= 90 after re-answering the 232 rows.

**L2. The refusal retry is accepted on attempt 1 and often makes the answer worse.** writer.py:360-366 retries only at `attempt == 0`; the second draft is kept whatever it says. 9 of 75 log rows (117d1775, 50c85974, 59c283d8, 5c65005b, 39bbd4e0, 29606bcf, 839480ab, 0044bdd2, 18a9e136): draft 2 keeps the refusal and adds "The FACTS show ..." (45 answers mention FACTS/F-numbers; clean_refs writer.py:82-93 strips citations, not "The FACTS show"). 50c85974 had the right answer in draft 1 ("kWh/year"); the retry destroyed it. Fix: Python selector between drafts (fact numbers copied, content-stem overlap with the question, no REFUSE hit, no "FACTS"); if both refuse while `relevant_fact` hits, drop the refusing sentence and prepend a Python sentence from that fact. 2 h, 0 extra calls.

**L3. The contradiction rewrite returns the fact line verbatim.** writer.py:344 rejects only `contradict|F\d|fact`; "Quoted from X.pdf, page 8: ..." passes. 3 of 25 zv22 rows end as `No. Quoted from <file>, page N` (17a24aeb, 39ebdbbd, 70257725); 38 answers contain a file name. Fix: reject a fix that starts "Quoted from", names a file, or is a substring of the fact. 30 min.

**L4. Evidence order is reversed for text facts.** agent.py:204-222 `evidence.insert(0, ...)` in loop order, while textfacts.sentence_facts returns best-first, so the best quote ends last; order_evidence (agent.py:239-249) repairs this only when the answer has a matching number. Verified on 377d1f5b: evidence[0] is F14's quote, F12 was the relevant one. 87 answers have no digit; 142 first evidence lines share no number with the answer; 12 rows have no evidence (the fallback line scores 0). Fix: append, and for digit-free answers rank by stem overlap with the answer. 1 h; up to 0.2 x correctness on ~140 elements.

**L5. Twin facts and comma years.** ops.py:1065 formats every int `{x:,}`: "annee 2,026" (zv23 29422909, 377d1f5b); 4 answers carry a comma year. records.csv and records.json give identical F-lines and eat the 14-line cap (377d1f5b hit F14). 1 h.

**L6. Contradictory leads.** "No. Yes, ..." 3 rows; 4561842e "No. ... Yes, interchangeable"; bare "No." (9609bdcb); 44e888ea reduced to "No. They moved in opposite directions" after pruning. Python check: no Yes sentence after a No lead; keep one numbered sentence when the question asks for numbers. 1 h.

HYPOTHESIS: the forced No on cannot_determine hurts factual yes/no questions the guide did not cover (377d1f5b "Did GRDF change the reference climate" -> "No, GRDF did not change"). 134 such rows have no premise marker; the 12 I sampled were mostly right because Python facts settled them. Test: read 20 of the 134 against the sources.

## 2. Levers by expected gain per hour

1. L1+L2+L3 (~4 h): 68-104 rows directly. Disproof: labelled 35-row sample < 0.900 or refusals >= 90.
2. L4 (1 h): evidence share on ~140 rows, no model call.
3. Multiple drafts + Python selector (3 h): 3 drafts at temperature 0.3-0.7 (llm.py:35 is 0/seed 0), selector from L2; +2 s x 600 wall time. Disproof: on the 35 labelled rows the selected draft is not better than the temperature-0 one.
4. Python-written answers where the 3B adds nothing (2 h): one quoted fact and no yes/no part, one record lookup, a computed verdict. HYPOTHESIS ~100 rows; v7's 0.1127 came from a different fact pipeline and does not argue against it.
5. L5+L6 (2 h).
6. Non-generative encoder for guide passages and report sentences (1 day, allowed): keyword ranking picked P1 "Only the requested facts are mandatory" on map rows (0f22c57c) and missed the reference-climate page (377d1f5b). Disproof: top-3 passage recall on the 35 labelled rows does not rise.
7. Writer LoRA (2-3 days), after 1-6.

## 1. Writer LoRA

Helps only after L1-L3: today's failures are mechanical (copying an injected refusal, echoing a fact line, inventing arithmetic) and guards fix them in hours. A LoRA adds verdict-first fluency, "what the data does establish" endings, and no "FACTS" wording.

Data that generalises: not the 8 synthetic families' prompts alone. Run the real fact generators (ops.fact_lines, textfacts, factmodules) over non-Test files (Dev Liverpool, synthetic towns, 8 Train, added public open-data files) so fact-line shapes match Test; reference answers written by a strong model from those facts (non-Test, so allowed); ~30% premise-No with a guide-line reason, ~20% genuine value-absent, shuffled F-order. 800-1,500 pairs, rank 8-16, 2-3 epochs; M4 Pro 24 GB about 1-2 h (HYPOTHESIS).

Risks: (a) rules: "one generative model"; a tuned writer beside the base planner may count as two. Use the tuned weights for all three calls or ask the organisers; the JSON-schema planner can regress, so the regression table gates it. (b) Loading: fuse to GGUF, or Ollama `ADAPTER` safetensors (HYPOTHESIS that Qwen2 adapters load). (c) Calibrated refusals: 290 of 600 lead with No; 18/18 and 4/4 labelled premise rows are No; "never refuse" will affirm bad premises. Keep the verdict in Python and premise-No pairs in training. (d) Synthetic overfit: hold out a town and wordings 2-3.

Smallest test: 35 labelled rows + synthetic held-out + Dev no-file, tuned vs base, same facts. Disproof: labelled <= 0.900, held-out <= 0.827, or any labelled No row flips to Yes.
