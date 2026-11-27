"""Code agent harness (audit 2026-11-26): FINAL parsing, executed-value checks, local repair of malformed replies,
error hints, context trimming, the sandboxed notebook (isolation, timeout, frozen date, seeds) and the agent loop on a
scripted model. Invented data only; no model server."""
import sys
import types
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
sys.modules.setdefault("llm", types.SimpleNamespace(chat=None, CAN_THINK=False))
import codeagent as ca


class B:
    def __init__(self):
        self.calls = self.tokens = 0


def _row():
    return {"Question": "How many trips run on route R3 on Saturdays?", "Context": "Use the 2024 timetable."}


def test_final_lines_parse_with_and_without_ref():
    got = ca._final("FINAL:\ntrips on R3 = 23 [trips.csv, route_id=R3]\ncost = not available [budget.pdf, no table]", [])
    assert got[0][3] == "trips on R3 = 23" and got[0][2] == "trips.csv, route_id=R3"
    assert "not available" in got[1][0]


def test_final_marker_variants():
    assert ca._final_body("**FINAL:**\nx = 3") is not None
    assert ca._final_body("Final:\nx = 3") is not None
    assert ca._final_body("Done. FINAL: x = 3") is not None          # mid-line, outside code
    assert ca._final_body('```python\nprint("FINAL: x")\n```') is None


def test_backed_numbers():
    seen = ca._nums("trips 23\nshare 0.13286\narea_m2 15500.0\n1,234 rows")
    assert ca.backed("23 trips", seen)
    assert ca.backed("13.3%", seen)                                  # a share printed, a percentage written
    assert ca.backed("1.55 ha", seen)                                # m2 printed, ha written
    assert ca.backed("1,234", seen)
    assert not ca.backed("32 trips", seen)                           # typed, never printed
    assert not ca.backed("91 permits", seen)


def test_ids_are_not_numbers():
    assert ca._nums("Station AQ-003 on S03, the 3rd") == []
    assert [v for v, _ in ca._nums("change -5.2% in 2024")] == [-5.2, 2024.0]


def test_split_keeps_not_available_and_drops_typed():
    got = ca._final("FINAL:\na = 23 [f]\nb = 32 [f]\nc = not available [f, none]", [])
    keep, bad = ca.split_backed(got, "23")
    assert [c for *_, c in keep][0] == "a = 23" and len(keep) == 2 and [c for *_, c in bad] == ["b = 32"]


def test_dropped_line_keeps_its_verdict_only():
    got = ca._final("FINAL:\nNew net total = 126,151 [f]\nPasses 125,000 benchmark = Yes (126,151 >= 125,000) [f]\n"
                    "Above 130,000 = No [f]\nAbove 999 = Yes [f]", [])
    _, bad = ca.split_backed(got, "benchmark 125,000; 130,000")
    kept = [c for *_, c in ca.verdict_only(bad, "benchmark 125,000; 130,000")]
    assert kept == ["Passes 125,000 benchmark = Yes"]          # no number kept; 'Above 999' has an unbacked claim


def test_salvage_unterminated_fence_and_bare_code():
    assert ca.salvage_code("```python\nprint(1)\n```").strip() == "print(1)"
    assert ca.salvage_code("```python\nx = 2\nprint(x)").strip() == "x = 2\nprint(x)"
    assert ca.salvage_code("df = table(F['a.csv'])\nprint(len(df))").startswith("df =")
    assert ca.salvage_code("I will now look at the file.") is None
    assert ca.salvage_code("FINAL:\nx = 3") is None


def test_keyerror_hint_names_close_columns():
    import pandas as pd
    g = {"df": pd.DataFrame({"route_id": [1], "service_day": [2]})}
    out = ca._run("df['route']", g)
    assert "HINT" in out and "route_id" in out


def test_nameerror_hint_lists_defined_names():
    g = {"trips": 3}
    assert "trips" in ca._run("print(trps)", g)


def test_final_function_records_values_as_computed():
    g = ca._namespace([])
    out, recs = ca._exec("final('trips on R3', 23.0, 'trips', 'trips.csv', 'route_id=R3')\nfinal('share', 0.125)", g)
    got = ca._from_finals(recs, [])
    assert got[0][3] == "trips on R3 = 23 trips" and got[1][3] == "share = 0.125"


def test_trim_only_when_over_the_context():
    msgs = [{"role": "system", "content": "s"}, {"role": "user", "content": "q"},
            {"role": "user", "content": "Output:\n" + "x" * 5000}, {"role": "user", "content": "Output:\n" + "y" * 5000}]
    small = [dict(m) for m in msgs]
    assert ca.trim_context(small, 900) and small == msgs             # fits: untouched
    tight = [dict(m) for m in msgs]
    assert ca.trim_context(tight, 900, num_ctx=3000)
    assert len(tight[2]["content"]) < 500 and len(tight[3]["content"]) > 5000   # the newest output is kept


def test_sandbox_isolates_timeouts_and_freezes():
    nb = ca.Notebook([], sandbox=True, timeout=5)
    if not nb.sandbox:                                               # no forkserver here (Windows): nothing to test
        return
    try:
        out, _ = nb.run("import datetime, numpy as np\nprint(datetime.date.today(), np.random.rand() < 2)")
        assert out.startswith("2026-01-01 True"), out
        nb.run("x = 41")
        assert nb.run("print(x + 1)")[0] == "42"                     # the namespace persists between turns
        nb.run("import tools\ntools.SENTINEL_FOR_TEST = 1")
        import tools
        assert not hasattr(tools, "SENTINEL_FOR_TEST")               # a module change dies with the worker
        out, _ = nb.run("while True: pass")
        assert "stopped" in out and "restarted" in out
        assert "NameError" in nb.run("print(x)")[0]                  # restarted: empty namespace
    finally:
        nb.close()


def test_sandbox_reruns_print_the_same():
    a = ca.Notebook([], sandbox=True, timeout=10)
    if not a.sandbox:
        return
    b = ca.Notebook([], sandbox=True, timeout=10)
    code = "import numpy as np, random\nprint(np.random.rand(), random.random(), sorted({'b','a'}), list({'x','y','z'}))"
    try:
        assert a.run(code)[0] == b.run(code)[0]
    finally:
        a.close(); b.close()


def _scripted(replies, monkeypatch):
    it = iter(replies)

    def chat(msgs, budget, max_new=0, **k):
        budget.calls += 1; budget.tokens += 50
        chat.seen.append([dict(m) for m in msgs])
        return next(it)
    chat.seen = []
    monkeypatch.setattr(ca, "chat", chat)
    monkeypatch.setattr(ca, "_cards", lambda sids, m: "(cards)")
    monkeypatch.setattr(ca, "SANDBOX", False)
    return chat


def test_loop_retries_a_typed_value_then_keeps_the_computed_one(monkeypatch):
    chat = _scripted(["```python\nprint(23)\n```", "FINAL:\ntrips on R3 = 32 [trips.csv]",
                      "```python\nprint(23)\n```", "FINAL:\ntrips on R3 = 23 [trips.csv]"], monkeypatch)
    got = ca.run(_row(), [], [], B(), m=object(), log=lambda *_: None)
    assert [c for *_, c in got] == ["trips on R3 = 23"]
    assert "not printed by your code" in chat.seen[2][-1]["content"]


def test_loop_drops_a_value_still_typed_after_the_retry(monkeypatch):
    _scripted(["FINAL:\nx = 32 [f]\ny = not available [f, none]", "FINAL:\nx = 32 [f]\ny = not available [f, none]"],
              monkeypatch)
    got = ca.run(_row(), [], [], B(), m=object(), log=lambda *_: None)
    assert [c for *_, c in got] == ["y: not available from the files (f, none)"]


def test_loop_accepts_numbers_from_the_pipeline_facts(monkeypatch):
    _scripted(["FINAL:\ntrips on R3 = 23 [trips.csv]"], monkeypatch)
    got = ca.run(_row(), [], ["F1. Trips on R3 on Saturdays: 23"], B(), m=object(), log=lambda *_: None)
    assert [c for *_, c in got] == ["trips on R3 = 23"]


def test_loop_repairs_an_unterminated_fence_without_a_call(monkeypatch):
    chat = _scripted(["```python\nprint(7 * 3)", "FINAL:\nn = 21 [f]"], monkeypatch)
    got = ca.run(_row(), [], [], B(), m=object(), log=lambda *_: None)
    assert [c for *_, c in got] == ["n = 21"] and len(chat.seen) == 2
    assert chat.seen[1][-1]["content"] == "Output:\n21"


def test_loop_takes_final_function_values(monkeypatch):
    _scripted(["```python\nfinal('n', 6 * 7, 'trips', 'trips.csv', 'route_id=R3')\n```"], monkeypatch)
    got = ca.run(_row(), [], [], B(), m=object(), log=lambda *_: None)
    assert [c for *_, c in got] == ["n = 42 trips"]


def test_profile_frame_reports_sentinels_values_and_keys():
    import pandas as pd
    import catalog
    d = pd.DataFrame({"id": ["a", "b", "c", "d"], "status": ["open", "open", "closed", ""],
                      "depth_mm": [120, -1, 80, -999], "date": ["2024-01-02", "2024-03-05", "2024-02-01", "2024-01-09"]})
    p = catalog.profile_frame(d)
    assert "suspicious -999 x1, -1 x1" in p
    assert "open (2)" in p and "1 blank" in p
    assert "unique key column(s): ['id'" in p
