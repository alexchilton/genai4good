# qwen2.5-3b-trim: qwen2.5:3b under the 3B parameter limit

The starter notebook asserts `parameter_count <= 3_000_000_000` (Ollama's model_info).
qwen2.5:3b reports 3,085,938,688, so it fails by 85.9M.
The token embedding (tied with the output layer) is 2,048 wide, so at least 41,962 tokens must go.

`vocab_trim.py` drops 45,763 tokens by Unicode script: CJK 26,014, Cyrillic 4,122, Arabic 4,017, Hangul 3,564,
Hebrew 3,160, Thai 2,570, kana 1,526 and smaller scripts (`vocab_classify.py`).
The rule is fixed in code; no data chooses the tokens.
Special and control tokens, single-byte symbols, partial UTF-8 pieces and Greek stay.
Merges that use a dropped token go (151,387 -> 105,519); special-token ids are renumbered.
Every tensor except `token_embd` is copied byte for byte, so text made only of kept tokens gives the same logits.

Result: 106,173 tokens, **2,992,216,064 parameters**; the starter notebook's assert passes.

    python3.12 -m venv env && env/bin/pip install gguf numpy
    env/bin/python vocab_trim.py ~/.ollama/models/blobs/sha256-5ee4f07cdb9beadbbb293e85803c569b01bd37ed059d2715faa7bb405f31caa6 qwen25-3b-trim.gguf
    ollama create qwen2.5-3b-trim -f Modelfile        # same template and system prompt as qwen2.5:3b
    MUNICIPAL_QA_MODEL=qwen2.5-3b-trim ...            # the pipeline reads the model name from this variable

The input is Ollama's own qwen2.5:3b blob (Q4_K_M, token_embd Q6_K), so nothing is re-quantised.
Checked 2026-11-09: 5 of 5 prompts (English, German, French, Estonian, JSON schema) give identical text and token counts.

## Same file everywhere

The trim is deterministic. Input and output sha256:

    5ee4f07cdb9beadbbb293e85803c569b01bd37ed059d2715faa7bb405f31caa6  qwen2.5:3b blob (Ollama)
    2f7225ef4ec1b358bb34e94c66d2a8b623929b29229d56192aa0502807fa690a  qwen25-3b-trim.gguf

Check a rebuild with `shasum -a 256 qwen25-3b-trim.gguf`: a different hash is a different model.
