"""A delimited file's encoding and decimal mark. Each test names the wrong answer it prevents."""
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
import techfacts


def test_windows_1252_bytes_are_named_not_called_utf8():
    # 42b16149: the Outremont CSV fails UTF-8 at an accented byte; the answer must say which encoding reads it.
    line = techfacts.encoding_line("Côte-des-Neiges".encode("cp1252"))
    assert line.startswith("not valid UTF-8") and "Windows-1252" in line and "'ô'" in line


def test_decimal_comma_is_read_as_a_decimal_not_thousands():
    # '11,00' read as 1,100 was the failure the question warns about (42b16149).
    d = pd.DataFrame({"DHP": ["11,00", "23,50", "8,00", "40,25", "12,00"], "Rue": ["A", "B", "C", "D", "E"]})
    assert techfacts.decimal_marks(d) == [("DHP", "comma", "11,00", "11.00")]
