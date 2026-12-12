"""Checks for python/generate_data.py.

These run without a database: they build the data in memory and check it
against the same rules database/schema.sql enforces, plus the realistic
patterns the data is meant to show.
"""
import re
import sys
from collections import Counter
from datetime import datetime
from decimal import Decimal
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import generate_data as gd  # noqa: E402

START = datetime(2026, 6, 1)
END = datetime(2026, 12, 6, 23, 59, 59)
LIVE = ("Requested", "Accepted", "In Progress")

# Unique values already used by sample_data.sql and the pytest fixtures.
SAMPLE_PHONE = re.compile(r"^\d{3}-555-0[12]\d\d$")
PYTEST_PHONE = re.compile(r"^000-555-")


@pytest.fixture(scope="module")
def data():
    return gd.build_dataset()


def test_fare_formula():
    assert gd.fare(5, 15, 1.0) == Decimal("11.75")
    assert gd.fare(0.3, 2, 1.0) == Decimal("7.00")
    assert gd.fare(5, 15, 2.0) == Decimal("23.50")


def test_ids_start_after_sample_data(data):
    assert min(r["Cust_ID"] for r in data["customer"]) == 11
    assert min(r["Emp_Id"] for r in data["employee"]) == 7
    assert min(r["Payment_Method_ID"] for r in data["payment_method"]) == 13
    assert min(r["Ride_ID"] for r in data["ride"]) == 26
    assert min(r["Rating_ID"] for r in data["rating"]) == 16
    assert min(r["Payment_ID"] for r in data["payment"]) == 19


def test_rows_satisfy_schema_rules(data):
    pairs = {(v["Vin_Number"], v["Emp_Id"]) for v in data["vehicle"]}
    emp_ids = {e["Emp_Id"] for e in data["employee"]}
    cust_ids = {c["Cust_ID"] for c in data["customer"]}
    card_owner = {p["Payment_Method_ID"]: p["Cust_ID"] for p in data["payment_method"]}
    rides = {r["Ride_ID"]: r for r in data["ride"]}

    assert all(v["Emp_Id"] in emp_ids and len(v["Vin_Number"]) == 17 for v in data["vehicle"])
    assert all(p["Cust_ID"] in cust_ids for p in data["payment_method"])
    assert all(re.fullmatch(r"[0-9]{4}", p["Last_Four_Digits"]) for p in data["payment_method"])

    for r in data["ride"]:
        assert r["Cust_ID"] in cust_ids
        assert START <= r["Requested_At"] <= END
        if r["Ride_Status"] in ("Requested", "Canceled"):
            assert r["Emp_Id"] is None and r["Vin_Number"] is None
        else:
            assert (r["Vin_Number"], r["Emp_Id"]) in pairs
        if r["Ride_Status"] == "Completed":
            assert r["Requested_At"] < r["Completed_At"] <= END
        else:
            assert r["Completed_At"] is None
        if r["Ride_Status"] in LIVE:
            assert r["Requested_At"] >= datetime(2026, 12, 6, 20, 0)
        assert r["Fare"] >= Decimal("7.00")

    paid = Counter(p["Ride_ID"] for p in data["payment"])
    for p in data["payment"]:
        ride = rides[p["Ride_ID"]]
        assert ride["Ride_Status"] == "Completed"
        assert card_owner[p["Payment_Method_ID"]] == ride["Cust_ID"]
        assert p["Amount"] == ride["Fare"]
        assert ride["Completed_At"] < p["Processed_At"]
        assert p["Payment_Status"] in ("Pending", "Completed", "Refunded", "Failed")
    completed = [r for r in data["ride"] if r["Ride_Status"] == "Completed"]
    assert all(paid[r["Ride_ID"]] == 1 for r in completed)

    rated = Counter(rt["Ride_ID"] for rt in data["rating"])
    assert max(rated.values()) == 1
    for rt in data["rating"]:
        assert rides[rt["Ride_ID"]]["Ride_Status"] == "Completed"
        assert 1 <= rt["Score"] <= 5


def test_unique_values_do_not_collide(data):
    def unique(rows, key):
        values = [r[key] for r in rows]
        assert len(values) == len(set(values)), key
        return values

    emails = unique(data["customer"], "Cust_Email") + unique(data["employee"], "Emp_Email")
    assert len(emails) == len(set(emails))
    assert all(e.endswith("@example.com") for e in emails)
    phones = unique(data["customer"], "Phone_Num") + unique(data["employee"], "Phone_Num")
    assert len(phones) == len(set(phones))
    assert not any(SAMPLE_PHONE.match(p) or PYTEST_PHONE.match(p) for p in phones)
    assert all(lic.startswith("NC-G") for lic in unique(data["employee"], "License_Number"))
    assert all(v.startswith("GEN") for v in unique(data["vehicle"], "Vin_Number"))
    assert all(p.startswith("NC-G") for p in unique(data["vehicle"], "License_Plate"))
    assert all(t.startswith("tok_gen_") for t in unique(data["payment_method"], "Payment_Token"))


def test_volumes_and_patterns(data):
    rides = data["ride"]
    assert 8000 <= len(rides) <= 10000
    status = Counter(r["Ride_Status"] for r in rides)
    assert 0.08 <= status["Canceled"] / len(rides) <= 0.12
    assert 0.60 <= len(data["rating"]) / status["Completed"] <= 0.80

    weekday = [r["Requested_At"] for r in rides if r["Requested_At"].weekday() < 5]
    evening = sum(1 for t in weekday if t.hour in (17, 18))
    overnight = sum(1 for t in weekday if t.hour in (2, 3, 4))
    assert evening > 2 * overnight

    by_month = Counter(r["Requested_At"].month for r in rides)
    assert by_month[11] > by_month[6]


def test_deterministic():
    assert gd.build_dataset(1) == gd.build_dataset(1)


def test_sql_escapes_quotes():
    sql = gd.to_sql({"customer": [{"Cust_ID": 99, "Cust_LName": "O'Brien"}]})
    assert "O''Brien" in sql
    assert "O'Brien" not in sql.replace("O''Brien", "")
