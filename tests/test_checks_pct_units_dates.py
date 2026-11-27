"""The number guard accepts the same measure written another way (unit conversion, a share as a fraction, a date or a
clock time in another notation) and rejects a percentage that its own denominator disproves. Invented places, files and
values; every relaxation keeps the wrong number failing."""
import os
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
os.environ.setdefault("G4G_RERANK", "0")

import writer


def test_area_and_length_written_in_another_unit():
    f = "F1. Grovedale: Tree cover 4,232.00 ha (23.00%); bank 1,920 ft of frontage"
    assert writer._numbers_ok("Tree cover covers 42.32 km² of Grovedale.", f, "") is None
    assert writer._numbers_ok("Tree cover covers 42,320,000 m² of Grovedale.", f, "") is None
    assert writer._numbers_ok("The frontage is 585.22 metres.", f, "") is None
    assert writer._numbers_ok("Tree cover covers 42.33 km² of Grovedale.", f, "") == "42.33"
    assert writer._numbers_ok("Tree cover covers 42,320 m² of Grovedale.", f, "") == "42320"


def test_a_bare_count_is_no_area_conversion():
    f = "F2. class 2 records: 419,634 (6.58%)"
    assert writer._numbers_ok("The selected cells cover 41.96 ha.", f, "") == "41.96"


def test_a_share_may_be_written_as_its_fraction():
    f = "F2. Driver or rider 54 (4.62%) of the 1,169 linked casualties"
    assert writer._numbers_ok("Drivers and riders were 0.0462 of the 1,169 linked casualties.", f, "") is None
    assert writer._numbers_ok("Drivers and riders were 0.0463 of the 1,169 linked casualties.", f, "") == "0.0463"


def test_a_date_or_clock_time_in_another_notation():
    f = "F1. valid_from 2019-03-27; first label 00:00:00, last label 00:15:00"
    assert writer._numbers_ok("The reading dates from 27 March 2019.", f, "") is None
    assert writer._numbers_ok("The last label is 00:15:00.", f, "") is None
    assert writer._numbers_ok("The reading dates from 26 March 2019.", f, "") == "26"
    assert writer._numbers_ok("The last label is 00:45:00.", f, "") == "45"


def test_percentage_of_a_denominator_must_hold():
    f = ("F2. linked casualties 1,169; Passenger 829 (70.92%); all casualties 1,648; "
         "mean waiting time 50.00 minutes")
    assert writer._numbers_ok("829 were passengers, 70.92% of the 1,169 linked casualties.", f, "") is None
    assert writer._numbers_ok("829 were passengers, which is 50.00% of the 1,648 casualties.", f, "") == "50.00"
    assert writer._numbers_ok("829 were passengers, which is 50.30% of the 1,648 casualties.", f, "") is None


def test_percentage_of_a_denominator_from_a_derivation():
    f = "F4. 1,000 of 1,600 valid cells are negative"
    assert writer._numbers_ok("1,000 of the 1,600 cells are negative, 62.50% of the 1,600.", f, "") is None
    assert writer._numbers_ok("1,000 of the 1,600 cells are negative, 66.00% of the 1,600.", f, "") == "66.00"


def test_a_hypothetical_negation_is_no_contradiction():
    f = "F6. Halden block HAS duplicate reference values: 1"
    assert writer.contradiction("An empty space list for Katus would indicate that the storey has no IfcSpace children, "
                                "but not necessarily that there is no roof.", f) is None
    assert writer.contradiction("Neither Halden block file contains duplicate reference values.", f) is not None
