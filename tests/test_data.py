import hashlib

import pytest

from src.data import InvalidData, canonical_hash, merge_history, read_csv, validate


def bar(day, close=2):
    return dict(date=day, open=2, high=3, low=1, close=close, volume=0)


@pytest.mark.parametrize("changes", [{"close": None}, {"volume": -1}, {"volume": 1.0}, {"volume": True},
                                     {"high": 1}, {"open": float("inf")}, {"date": "20250306"}])
def test_bad_values(changes):
    with pytest.raises(InvalidData):
        validate([bar("2025-03-06") | changes])


def test_authoritative_window():
    first, middle, last = map(bar, ("2025-03-06", "2025-03-07", "2025-03-10"))
    repaired = middle | {"close": 3}
    assert merge_history([first, middle], [repaired, last]) == [first, repaired, last]
    assert validate([first, middle, last], "2025-03-10")
    with pytest.raises(InvalidData):
        validate([first, middle, middle])
    with pytest.raises(InvalidData):
        validate([first, middle], "2025-03-10")


def test_digest_retains_wire_number_types_and_duplicates():
    original = bar("2025-03-06")
    corrected = original | {"close": 2.0}
    expected = (b'[{"close":2,"date":"2025-03-06","high":3,"low":1,"open":2,"volume":0},'
                b'{"close":2.0,"date":"2025-03-06","high":3,"low":1,"open":2,"volume":0}]')
    assert canonical_hash([original, corrected]) == hashlib.sha256(expected).hexdigest()


def test_filter_before_validation(tmp_path):
    path = tmp_path / "source.csv"
    path.write_text("date,open,high,low,close,volume,Name\n"
                    "2018-02-07,,,,,,OTHER\n2018-02-07,2,3,1,2,0,NVDA\n")
    assert read_csv(path) == [bar("2018-02-07")]


def test_exchange_calendar_rejects_holiday_and_accepts_early_close():
    with pytest.raises(InvalidData, match="not an XNYS session"):
        validate([bar("2017-12-25")])
    with pytest.raises(InvalidData, match="not an XNYS session"):
        validate([bar("2017-12-24")])
    assert len(validate([bar("2017-11-24"), bar("2017-12-22"), bar("2017-12-26")])) == 3
