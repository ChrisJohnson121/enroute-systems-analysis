"""Checks for python/run_reports.py, the daily new-rides / new-customers report.

The database tests run inside a rolled-back transaction (see conftest.py),
so they never change real data.
"""
import sys
from pathlib import Path

from conftest import run

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import run_reports as rr  # noqa: E402


def add_customer(conn, tag):
    run(conn,
        "INSERT INTO Customer (Cust_FName, Cust_LName, Cust_Email, Phone_Num, Password_Hash) "
        "VALUES ('Test', :tag, :email, :phone, 'x')",
        tag=tag, email=f"{tag}@report.test", phone=f"000-555-{tag}")
    return run(conn, "SELECT LAST_INSERT_ID()").scalar()


def add_ride(conn, cust_id):
    run(conn,
        "INSERT INTO Ride (Cust_ID, Fare, Pick_Up_Location, Drop_Off_Location) "
        "VALUES (:c, 12.50, 'A St', 'B St')", c=cust_id)
    return run(conn, "SELECT LAST_INSERT_ID()").scalar()


def current_max(conn):
    return {
        "last_cust_id": run(conn, "SELECT COALESCE(MAX(Cust_ID), 0) FROM Customer").scalar(),
        "last_ride_id": run(conn, "SELECT COALESCE(MAX(Ride_ID), 0) FROM Ride").scalar(),
    }


def test_finds_only_rows_added_since_last_run(conn):
    state = current_max(conn)
    cust_id = add_customer(conn, "9001")
    ride_id = add_ride(conn, cust_id)

    customers, rides = rr.find_new(conn, state)

    assert list(customers["Cust_ID"]) == [cust_id]
    assert list(rides["Ride_ID"]) == [ride_id]
    assert rides.iloc[0]["customer"] == "Test 9001"


def test_nothing_new_returns_empty(conn):
    customers, rides = rr.find_new(conn, current_max(conn))
    assert customers.empty and rides.empty


def test_customer_report_never_includes_password_hash(conn):
    customers, _ = rr.find_new(conn, {"last_cust_id": 0, "last_ride_id": 0})
    assert "Password_Hash" not in customers.columns


def test_next_state_moves_to_highest_id_seen(conn):
    state = current_max(conn)
    cust_id = add_customer(conn, "9002")
    ride_id = add_ride(conn, cust_id)
    customers, rides = rr.find_new(conn, state)

    assert rr.next_state(state, customers, rides) == {
        "last_cust_id": cust_id, "last_ride_id": ride_id}


def test_next_state_unchanged_when_nothing_new(conn):
    state = current_max(conn)
    customers, rides = rr.find_new(conn, state)
    assert rr.next_state(state, customers, rides) == state


def test_write_report_skips_empty_and_appends_same_day(tmp_path):
    import pandas as pd
    path = tmp_path / "today.csv"

    rr.write_report(pd.DataFrame({"Ride_ID": [1, 2]}), path)
    rr.write_report(pd.DataFrame({"Ride_ID": []}), path)      # nothing new: file untouched
    rr.write_report(pd.DataFrame({"Ride_ID": [3]}), path)     # second run: appended

    assert list(pd.read_csv(path)["Ride_ID"]) == [1, 2, 3]


def test_write_report_creates_no_file_when_empty(tmp_path):
    import pandas as pd
    path = tmp_path / "today.csv"
    rr.write_report(pd.DataFrame({"Ride_ID": []}), path)
    assert not path.exists()


def test_state_file_round_trip(tmp_path):
    path = tmp_path / "state.json"
    assert rr.load_state(path) == {"last_cust_id": 0, "last_ride_id": 0}
    rr.save_state(path, {"last_cust_id": 5, "last_ride_id": 7})
    assert rr.load_state(path) == {"last_cust_id": 5, "last_ride_id": 7}
