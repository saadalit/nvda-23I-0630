"""Normalize development input and validate authoritative replay bars."""

import argparse
import csv
import hashlib
import json
import math
from datetime import date, timedelta
from functools import lru_cache
from pathlib import Path

import exchange_calendars as calendars

FIELDS = ("date", "open", "high", "low", "close", "volume")
PRICES = FIELDS[1:5]


class InvalidData(ValueError):
    """A market snapshot cannot safely be used."""


def compact(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def canonical_hash(bars):
    if not isinstance(bars, list):
        raise InvalidData("bars must be an array")
    def date_key(row):
        value = row.get("date") if isinstance(row, dict) else None
        return value if isinstance(value, str) else ""
    return digest(compact(sorted(bars, key=date_key)).encode("utf-8"))


def iso_date(value):
    if not isinstance(value, str):
        raise InvalidData("expected ISO session date")
    try:
        parsed = date.fromisoformat(value)
    except ValueError as error:
        raise InvalidData("invalid session date") from error
    if parsed.isoformat() != value:
        raise InvalidData("expected YYYY-MM-DD")
    return parsed


@lru_cache(maxsize=16)
def exchange_calendar(first_year, last_year):
    try:
        return calendars.get_calendar("XNYS", start=date(first_year, 1, 1) - timedelta(days=14),
                                      end=date(last_year, 12, 31) + timedelta(days=14))
    except (ValueError, OverflowError) as error:
        raise InvalidData("session date outside supported exchange calendar") from error


def calendar_for(first, last):
    return exchange_calendar(iso_date(first).year, iso_date(last).year)


def session_date(value, calendar=None):
    day = iso_date(value)
    calendar = calendar if calendar is not None else exchange_calendar(day.year, day.year)
    if not calendar.is_session(value):
        raise InvalidData(f"{value}: not an XNYS session")
    return value


def validate(bars, as_of=None, *, contiguous=False):
    if not isinstance(bars, list) or not bars:
        raise InvalidData("empty or missing bars")
    previous = ""
    for position, row in enumerate(bars):
        if not isinstance(row, dict) or not all(field in row for field in FIELDS):
            raise InvalidData(f"bar {position}: missing fields")
        day = session_date(row["date"])
        if day <= previous:
            raise InvalidData(f"{day}: duplicate or unordered date")
        previous = day
        if any(type(row[key]) not in (int, float) or not 0 < row[key] < math.inf for key in PRICES):
            raise InvalidData(f"{day}: nonpositive or nonfinite price")
        if not (row["low"] <= min(row["open"], row["close"]) <= max(row["open"], row["close"]) <= row["high"]):
            raise InvalidData(f"{day}: inconsistent OHLC")
        if type(row["volume"]) is not int or row["volume"] < 0:
            raise InvalidData(f"{day}: volume must be a nonnegative integer")
    if as_of is not None and previous != as_of:
        raise InvalidData("last bar does not match as_of")
    if contiguous:
        first = bars[0]["date"]
        sessions = calendar_for(first, previous).sessions_in_range(first, previous)
        if len(sessions) != len(bars):
            raise InvalidData("snapshot is missing a trading session inside its date range")
    return bars


def read_csv(path):
    with Path(path).open(encoding="utf-8-sig", newline="") as source:
        reader = csv.DictReader(source)
        names = set(reader.fieldnames or [])
        if names not in (set(FIELDS), {*FIELDS, "Name"}):
            raise InvalidData("unexpected CSV columns")
        try:
            bars = [
                {"date": row["date"], **{k: float(row[k]) for k in PRICES}, "volume": int(row["volume"])}
                for row in reader if row.get("Name", "NVDA") == "NVDA"
            ]
        except (TypeError, ValueError) as error:
            raise InvalidData("invalid numeric CSV field") from error
    return validate(bars)


def merge_history(previous, snapshot):
    """Replace the covered interval, retaining only earlier known history."""
    return [row for row in previous if row["date"] < snapshot[0]["date"]] + snapshot


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--prefix", type=int)
    args = parser.parse_args()
    bars = read_csv(args.source)
    if args.prefix is not None:
        bars = bars[:args.prefix]
    validate(bars)
    with args.output.open("w", encoding="utf-8", newline="") as output:
        writer = csv.DictWriter(output, fieldnames=FIELDS, lineterminator="\n")
        writer.writeheader()
        writer.writerows(bars)
    print(compact({"source_sha256": digest(args.source.read_bytes()), "file_sha256": digest(args.output.read_bytes()),
                   "first": bars[0]["date"], "last": bars[-1]["date"], "rows": len(bars)}))


if __name__ == "__main__":
    main()
