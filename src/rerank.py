"""Cross-encoder relevance scores for (question, sentence) pairs: a non-generative ONNX model run on the CPU by fastembed.

The word-overlap ranker in textfacts.sentence_facts keeps a report sentence only when it shares two words with the question
(or quotes its number or name), so an answer sentence that paraphrases the question never reaches the writer: on the board
file 18 distinctive label elements sat in such a sentence (docs/queue.md G3). A cross-encoder scores meaning, not shared words.

The model only scores relevance; it writes no text (organisers' forum 2026-11-10: models are allowed for embeddings or
relevance scores, never to generate text). Model: Xenova/ms-marco-MiniLM-L-12-v2 (Apache-2.0, 33M parameters, ONNX).
Off (returns None) when fastembed or the model files are missing, or G4G_RERANK=0, so the pipeline runs as before.
"""
import os

MODEL = os.environ.get("G4G_RERANK_MODEL", "Xenova/ms-marco-MiniLM-L-12-v2")
_enc = None
_failed = False


def _encoder():
    global _enc, _failed
    if _enc is not None or _failed:
        return _enc
    if os.environ.get("G4G_RERANK", "1") == "0":
        _failed = True
        return None
    try:
        from fastembed.rerank.cross_encoder import TextCrossEncoder
        cache = os.environ.get("FASTEMBED_CACHE_PATH") or os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "cache", "fastembed")
        # one thread: ONNX gives the same floats run to run, so the same sentences are picked (the deterministic build)
        _enc = TextCrossEncoder(model_name=MODEL, cache_dir=cache, threads=int(os.environ.get("G4G_RERANK_THREADS", "1")))
    except Exception:
        _failed = True
        _enc = None
    return _enc


def scores(query, docs, batch_size=64):
    """-> list of float logits, one per doc (higher = more relevant), or None when the reranker is off."""
    enc = _encoder()
    if enc is None or not docs:
        return None
    try:
        return [float(x) for x in enc.rerank(query, list(docs), batch_size=batch_size)]
    except Exception:
        return None
