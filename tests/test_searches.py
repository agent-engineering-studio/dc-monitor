"""Registro delle ricerche (issue #126): dice dove si è cercato, e non trasforma «non trovato» in «non esiste»."""
from pathlib import Path

import pytest

from pipeline import searches

FILE = Path(__file__).resolve().parent.parent / "data_reference" / "source_searches.csv"
HEAD = "country,scope,datum,status,url,checked_at,note,note_en\n"
GOOD = "IT,*,list,non_trovato,https://example.org/x,2026-12-25,nota,note\n"


def test_only_the_rows_of_the_country_are_read():
    got = searches.load(HEAD + GOOD + GOOD.replace("IT", "FR", 1), "IT")
    assert got == [{"scope": "*", "datum": "list", "status": "non_trovato", "url": "https://example.org/x",
                    "checked_at": "2026-12-25", "note": "nota", "note_en": "note"}]


@pytest.mark.parametrize(("old", "new"), [
    ("list", "acqua"), ("non_trovato", "assente"), ("https:", "http:"), ("2026-12-25", "ieri"), (",nota,", ",,"),
    (",note\n", ",\n"), (",*,", ",,"),
])
def test_an_invalid_row_stops_the_reading_and_says_where(old, new):
    with pytest.raises(ValueError, match="riga 1"):
        searches.load(HEAD + GOOD.replace(old, new, 1), "IT")


def test_the_repository_file_never_says_that_something_does_not_exist():
    rows = searches.load(FILE.read_text(encoding="utf-8"), "IT")
    assert {"list", "energy", "generators"} <= {r["datum"] for r in rows if r["scope"] == "*"}
    text = " ".join(r["note"] + " " + r["note_en"] for r in rows).lower()
    assert "non esist" not in text and "does not exist" not in text and "do not exist" not in text
