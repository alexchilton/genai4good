"""The yes/no lead: a written verdict brought to the front, and a benchmark comparison re-decided from its numbers.
Invented places and values only."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
import verdict


def test_a_written_verdict_late_in_the_answer_leads_it():
    q = "Are all the zero readings confined to the first two hours of the day?"
    a = "For gauge Alpha, there were nine zero readings. Yes, all nine are confined to the first two hours."
    assert verdict.hoist_verdict(q, a) == ("Yes. For gauge Alpha, there were nine zero readings. "
                                           "All nine are confined to the first two hours.")


def test_a_written_no_late_in_the_answer_leads_it():
    q = "Could we rebuild the two separate profiles from the same rows?"
    a = "The label marks the repeated hour. No, you could not rebuild two separate profiles from those rows."
    assert verdict.hoist_verdict(q, a) == ("No. The label marks the repeated hour. "
                                           "You could not rebuild two separate profiles from those rows.")


def test_no_lead_is_hoisted_when_the_question_has_no_yes_no_part():
    q = "How many zero readings are in the first two hours?"
    a = "There were nine zero readings. Yes, they all fall in the first two hours."
    assert verdict.hoist_verdict(q, a) == a


def test_an_answer_that_already_leads_is_untouched():
    q = "Are all the zero readings confined to the first two hours?"
    a = "Yes. All nine zero readings are confined to the first two hours."
    assert verdict.hoist_verdict(q, a) == a


def test_two_written_verdicts_are_not_moved():
    q = "Is the plot complete, and does the second sheet repeat it?"
    a = "The first sheet lists nine rows. Yes, the plot is complete. No, the second sheet does not repeat it."
    assert verdict.hoist_verdict(q, a) == a


def test_a_benchmark_sentence_of_the_wrong_sign_is_corrected_with_its_lead():
    q = "Start from 80,000 and add 12,000 plantings and 500 removals. Would it pass a 90,000 benchmark?"
    a = ("No. The new total would be 80,000 + 12,000 - 500 = 91,500. "
         "It would not pass a 90,000 benchmark.")
    assert verdict.numeric_verdict(q, a) == ("Yes. The new total would be 80,000 + 12,000 - 500 = 91,500. "
                                             "It would pass a 90,000 benchmark.")


def test_a_benchmark_sentence_of_the_right_sign_is_untouched():
    q = "Would the new total pass a 90,000 benchmark?"
    a = "Yes. The new total is 91,500. It would pass a 90,000 benchmark."
    assert verdict.numeric_verdict(q, a) == a


def test_an_age_band_is_not_a_benchmark():
    q = "How many of the casualties were under 16?"
    a = "There were 125 casualties aged zero, and 727 casualties under 16 years old."
    assert verdict.numeric_verdict(q, a) == a


def test_a_distance_threshold_is_not_a_benchmark():
    q = "How many cells reach the minimum difference?"
    a = "There are 974 cells out of 12,985 valid cells where the difference reaches at least 30 feet."
    assert verdict.numeric_verdict(q, a) == a


def test_a_past_tense_verb_is_not_given_a_bare_not():
    q = "Was the charge over the 400 credit cap?"
    a = "The estimate was 310.50 credits. It exceeded the 400 credit cap."
    assert verdict.numeric_verdict(q, a) == a


def test_a_comparison_after_a_bare_noun_verb_is_not_rewritten():
    q = "Does the share fall below the 30 percent threshold?"
    a = "The share is 24.21%. It falls below the 30 percent threshold."
    assert verdict.numeric_verdict(q, a) == a


def test_tidy_lead_reorders_without_touching_numbers():
    q = "Does the CSV contain a full first-year column?"
    a = "The CSV lists 12 months. Yes, it contains a full first-year column with 5,292,351 records."
    out = verdict.tidy_lead(q, a)
    assert out.startswith("Yes. ")
    assert "5,292,351 records" in out
