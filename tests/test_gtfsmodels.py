"""Which routing model a pathway question asks for. Each test names the wrong answer it prevents."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
import gtfsroute

CTX = "The step-free model permits modes 1, 5, 6 and 7; the unrestricted model permits all modes. Use the step-free model unless stated otherwise."


def test_context_default_is_step_free():
    # The return over the stairs (36 s) was given where the step-free return is 162 s (Test f0432119).
    assert gtfsroute._models("Can I use the same route time going out and coming back?", CTX) == [{1, 5, 6, 7}]


def test_both_models_in_the_question_order():
    # 'first without mode restrictions and then using our model without stairs' got only the step-free 330 s, not 90 s.
    q = "What is the minimum time, first without mode restrictions and then using our model without stairs?"
    assert gtfsroute._models(q, CTX) == [None, {1, 5, 6, 7}]


def test_no_default_without_the_context_rule():
    # A Context that sets no default keeps the unrestricted model; forcing step-free would invent a restriction.
    assert gtfsroute._models("How long from the entrance to platform 1?", "The step-free model permits modes 1, 5, 6 and 7.") == [None]


def test_excluding_lifts_drops_mode_5():
    assert gtfsroute._models("From our model without stairs, what if we also exclude all lift links?", CTX) == [{1, 6, 7}]


def test_nearest_entrance_not_given_when_the_question_rejects_it():
    # 'fastest ... rather than the closest entrance on a map': a nearest-entrance line would pull the writer to sEN4 (a7b050e8).
    assert gtfsroute.spatial_facts("the fastest route rather than the closest entrance on a map?", "platform 9, stop 1", {}) == []
