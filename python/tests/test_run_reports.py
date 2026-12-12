"""Checks for python/run_reports.py, the weekly EnRoute report.

The database tests run inside a rolled-back transaction (see conftest.py),
so they never change real data. They use dates in 2029-2031 so the real
rides (June-December 2026) never land in the same week.
"""
import sys
from datetime import date
from pathlib import Path

import pandas as pd
from conftest import run

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import run_reports as rr  # noqa: E402


def add_ride(conn, ids, requested_at, status="Completed", fare=20.00, cust=None):
    """Insert a ride for the test customer (or `cust`) by test driver 1."""
    driver = status in ("Accepted", "In Progress", "Completed")
    return run(conn, """
        INSERT INTO Ride (Cust_ID, Emp_Id, Vin_Number, Fare, Pick_Up_Location,
                          Drop_Off_Location, Ride_Status, Requested_At, Completed_At)
        VALUES (:c, :e, :v, :fare, 'A', 'B', :s, :req, :done)
    """, c=cust or ids["cust"],
        e=ids["drivers"][0] if driver else None,
        v=ids["vins"][0] if driver else None,
        fare=fare, s=status, req=requested_at,
        done=requested_at if status == "Completed" else None).lastrowid


# ---- dates -------------------------------------------------------------

def test_week_bounds():
    assert rr.week_bounds(date(2026, 12, 3)) == (date(2026, 11, 30), date(2026, 12, 7))
    assert rr.week_bounds(date(2026, 11, 30)) == (date(2026, 11, 30), date(2026, 12, 7))
    assert rr.week_bounds(date(2026, 12, 6)) == (date(2026, 11, 30), date(2026, 12, 7))


def test_previous_week_start():
    assert rr.previous_week_start(date(2026, 12, 7)) == date(2026, 11, 30)
    assert rr.previous_week_start(date(2026, 12, 12)) == date(2026, 11, 30)


def test_quarter_start_uses_monday():
    assert rr.quarter_start(date(2026, 9, 28)) == date(2026, 7, 1)
    assert rr.quarter_start(date(2026, 10, 1)) == date(2026, 10, 1)


def test_report_name():
    assert rr.report_name(date(2026, 11, 30)) == "2026-W49_weekly_report.xlsx"
    assert rr.report_name(date(2026, 12, 28)) == "2026-W53_weekly_report.xlsx"


# ---- loading rides -----------------------------------------------------

def test_load_rides_window(conn, ids):
    first = add_ride(conn, ids, "2030-01-07 00:00:00")    # Monday, first second
    last = add_ride(conn, ids, "2030-01-13 23:59:00")     # Sunday night
    add_ride(conn, ids, "2030-01-14 00:00:00")            # next Monday: excluded
    run(conn, """INSERT INTO Payment (Payment_Method_ID, Ride_ID, Amount, Payment_Status, Tip, Processed_At)
                 VALUES (:pm, :r, 20.00, 'Completed', 3.00, '2030-01-07 00:30:00')""",
        pm=ids["pm"], r=first)
    run(conn, "INSERT INTO Rating (Ride_ID, Score) VALUES (:r, 5)", r=first)

    rides = rr.load_rides(conn, date(2030, 1, 7), date(2030, 1, 14))

    assert list(rides["Ride_ID"]) == [first, last]
    row = rides.iloc[0]
    assert row["Tip"] == 3.0
    assert row["Payment_Status"] == "Completed"
    assert row["Amount"] == 20.0
    assert pd.isna(rides.iloc[1]["Payment_Status"])        # no payment row yet
    assert row["Score"] == 5
    assert row["customer"] == "Test Rider"
    assert row["driver"] == "Test Driver"
    assert "Password_Hash" not in rides.columns


# ---- summary metrics ---------------------------------------------------

COLUMNS = ["Ride_ID", "Requested_At", "Ride_Status", "Fare", "Cust_ID", "customer",
           "Emp_Id", "driver", "Tip", "Score", "Payment_Status", "Amount"]


def frame(rows):
    """A rides DataFrame shaped like load_rides() output.
    Each row: (status, fare, tip, score, customer, driver, requested_at[, payment]).
    payment defaults to 'Completed' for completed rides and None otherwise."""
    data = []
    for i, row in enumerate(rows, 1):
        status, fare, tip, score, customer, driver, when = row[:7]
        payment = row[7] if len(row) > 7 else ("Completed" if status == "Completed" else None)
        data.append({"Ride_ID": i, "Requested_At": pd.Timestamp(when), "Ride_Status": status,
                     "Fare": fare, "Cust_ID": hash(customer) % 1000, "customer": customer,
                     "Emp_Id": None if driver is None else hash(driver) % 1000,
                     "driver": driver, "Tip": tip, "Score": score,
                     "Payment_Status": payment, "Amount": fare if payment else None})
    return pd.DataFrame(data, columns=COLUMNS).astype(
        {"Fare": float, "Tip": float, "Amount": float})


# Three completed rides whose payment did not go through, plus one that did.
UNPAID = frame([
    ("Completed", 10.0, 2.0, 5, "Ann Lee", "Dan Cole", "2030-01-08 09:00"),
    ("Completed", 20.0, 4.0, 3, "Ann Lee", "Dan Cole", "2030-01-08 10:00", "Refunded"),
    ("Completed", 30.0, None, None, "Ann Lee", "Dan Cole", "2030-01-08 11:00", "Failed"),
    ("Completed", 40.0, None, None, "Ann Lee", "Dan Cole", "2030-01-08 12:00", "Pending"),
])


SAMPLE = frame([
    ("Completed", 10.0, 2.0, 5, "Ann Lee", "Dan Cole", "2030-01-08 09:00"),
    ("Completed", 20.0, None, 3, "Bob Ray", "Dan Cole", "2030-01-08 10:00"),
    ("Canceled", 15.0, None, None, "Ann Lee", None, "2030-01-09 11:00"),
    ("Requested", 12.0, None, None, "Bob Ray", None, "2030-01-10 12:00"),
])


def test_metrics_counts_and_rates():
    m = rr.metrics(SAMPLE)
    assert list(m) == rr.METRICS
    assert m["Rides requested"] == 4
    assert m["Completed"] == 2
    assert m["Canceled"] == 1
    assert m["Completion rate"] == 0.5
    assert m["Cancellation rate"] == 0.25
    assert m["Revenue"] == 30.0
    assert m["Tips"] == 2.0
    assert m["Average fare"] == 15.0
    assert m["Average rating"] == 4.0


def test_metrics_empty_week():
    m = rr.metrics(frame([]))
    assert m["Rides requested"] == 0 and m["Completed"] == 0 and m["Canceled"] == 0
    assert m["Revenue"] == 0 and m["Tips"] == 0
    for key in ("Completion rate", "Cancellation rate", "Average fare", "Average rating"):
        assert m[key] is None, key


def test_summary_pct_change():
    last = frame([("Completed", 20.0, None, None, "Ann Lee", "Dan Cole", "2030-01-01 09:00")])
    table = rr.summary_table(SAMPLE, last, SAMPLE).set_index("Metric")
    assert list(table.columns) == ["This week", "Last week", "% change", "Quarter to date"]
    assert table.loc["Revenue", "% change"] == 0.5
    assert table.loc["Rides requested", "Quarter to date"] == 4


def test_summary_pct_change_blank_when_last_week_zero():
    table = rr.summary_table(SAMPLE, frame([]), SAMPLE).set_index("Metric")
    assert pd.isna(table.loc["Rides requested", "% change"])
    assert pd.isna(table.loc["Average rating", "% change"])


# ---- detail sheets -----------------------------------------------------

def test_daily_breakdown_fills_missing_days():
    tuesday_only = frame([
        ("Completed", 10.0, None, None, "Ann Lee", "Dan Cole", "2030-01-08 09:00"),
        ("Canceled", 15.0, None, None, "Ann Lee", None, "2030-01-08 11:00"),
    ])
    daily = rr.daily_breakdown(tuesday_only, date(2030, 1, 7))
    assert list(daily.columns) == ["Date", "Day", "Rides", "Completed", "Canceled", "Revenue"]
    assert len(daily) == 7
    assert list(daily["Day"])[:2] == ["Monday", "Tuesday"]
    tue = daily.iloc[1]
    assert (tue["Rides"], tue["Completed"], tue["Canceled"], tue["Revenue"]) == (2, 1, 1, 10.0)
    assert daily["Rides"].sum() == 2


def test_top_drivers_only_completed():
    rides = frame([
        ("Completed", 10.0, None, 5, "Ann Lee", "Amy Fox", "2030-01-08 09:00"),
        ("Completed", 10.0, None, 3, "Ann Lee", "Amy Fox", "2030-01-08 10:00"),
        ("Completed", 50.0, None, 4, "Bob Ray", "Ben Hart", "2030-01-08 11:00"),
        ("Canceled", 15.0, None, None, "Bob Ray", None, "2030-01-09 11:00"),
    ])
    top = rr.top_drivers(rides)
    assert list(top.columns) == ["Driver", "Completed rides", "Revenue", "Average rating"]
    assert list(top["Driver"]) == ["Amy Fox", "Ben Hart"]
    assert list(top["Completed rides"]) == [2, 1]
    assert top.iloc[0]["Average rating"] == 4.0


def test_top_customers_sorted_by_spend():
    rides = frame([
        ("Completed", 10.0, 1.0, 5, "Ann Lee", "Amy Fox", "2030-01-08 09:00"),
        ("Canceled", 15.0, None, None, "Ann Lee", None, "2030-01-09 11:00"),
        ("Completed", 50.0, None, 2, "Bob Ray", "Ben Hart", "2030-01-08 11:00"),
    ])
    top = rr.top_customers(rides)
    assert list(top.columns) == ["Customer", "Rides", "Completed", "Spent", "Tips",
                                 "Average rating given"]
    assert list(top["Customer"]) == ["Bob Ray", "Ann Lee"]
    ann = top.iloc[1]
    assert (ann["Rides"], ann["Completed"], ann["Spent"], ann["Tips"]) == (2, 1, 10.0, 1.0)


def test_top_lists_limited_to_n():
    rides = frame([("Completed", float(i), None, None, f"C {i}", f"D {i}", "2030-01-08 09:00")
                   for i in range(15)])
    assert len(rr.top_drivers(rides)) == 10
    assert len(rr.top_customers(rides, n=3)) == 3


def test_new_customers_first_ride_only(conn, ids):
    add_ride(conn, ids, "2029-12-01 09:00:00")            # existing customer's earlier ride
    add_ride(conn, ids, "2030-01-09 09:00:00")            # ...and they ride again this week
    new_cust = run(conn, """
        INSERT INTO Customer (Cust_FName, Cust_LName, Cust_Email, Phone_Num, Password_Hash)
        VALUES ('New', 'Person', 'new.person@example.test', '000-555-9200', 'hash')
    """).lastrowid
    add_ride(conn, ids, "2030-01-08 09:00:00", cust=new_cust)

    new = rr.new_customers(conn, date(2030, 1, 7), date(2030, 1, 14))

    assert list(new.columns) == ["Cust_ID", "Customer", "Email", "First ride"]
    assert list(new["Cust_ID"]) == [new_cust]
    assert new.iloc[0]["Customer"] == "New Person"


# ---- workbook and command line -----------------------------------------

def test_parse_args_week():
    assert rr.parse_args(["--week", "2026-12-03"]) == date(2026, 11, 30)


def test_parse_args_defaults_to_last_week():
    assert rr.parse_args([]) == rr.previous_week_start(date.today())


def test_write_workbook_round_trip(tmp_path):
    path = tmp_path / "report.xlsx"
    sheets = {"Summary": pd.DataFrame({"Metric": ["Revenue"], "This week": [30.0]}),
              "Daily": pd.DataFrame({"Day": ["Monday"], "Rides": [3]})}
    rr.write_workbook(sheets, path)

    back = pd.read_excel(path, sheet_name=None)
    assert list(back) == ["Summary", "Daily"]
    assert back["Summary"].iloc[0]["This week"] == 30.0
    assert back["Daily"].iloc[0]["Rides"] == 3


def test_empty_week_writes_workbook(conn, tmp_path):
    sheets = rr.build_report(conn, date(2031, 1, 6))
    assert list(sheets) == ["Summary", "Daily", "Top Drivers", "Top Customers", "New Customers"]
    summary = sheets["Summary"].set_index("Metric")
    assert summary.loc["Rides requested", "This week"] == 0
    assert len(sheets["Daily"]) == 7

    path = tmp_path / "empty.xlsx"
    rr.write_workbook(sheets, path)
    assert path.exists()


def test_build_report_quarter_to_date(conn, ids):
    add_ride(conn, ids, "2030-07-02 09:00:00")   # earlier in Q3
    add_ride(conn, ids, "2030-07-09 09:00:00")   # the reported week (Mon 2030-07-08)
    add_ride(conn, ids, "2030-06-30 09:00:00")   # Q2: not in quarter to date
    summary = rr.build_report(conn, date(2030, 7, 8))["Summary"].set_index("Metric")
    assert summary.loc["Rides requested", "This week"] == 1
    assert summary.loc["Rides requested", "Last week"] == 1   # Mon 2030-07-01 week
    assert summary.loc["Rides requested", "Quarter to date"] == 2


def test_each_sheet_is_an_excel_table(tmp_path):
    from openpyxl import load_workbook
    path = tmp_path / "report.xlsx"
    sheets = {"Top Drivers": pd.DataFrame({"Driver": ["A", "B"], "Revenue": [1.0, 2.0]}),
              "New Customers": pd.DataFrame(columns=["Cust_ID", "Customer"])}   # empty week
    rr.write_workbook(sheets, path)

    wb = load_workbook(path)
    drivers = wb["Top Drivers"].tables
    assert list(drivers) == ["TopDrivers"]
    assert drivers["TopDrivers"].ref == "A1:B3"
    assert wb["New Customers"].tables["NewCustomers"].ref == "A1:B2"   # header + blank row


# ---- revenue counts only payments that went through --------------------

def test_revenue_and_tips_count_only_completed_payments():
    m = rr.metrics(UNPAID)
    assert m["Completed"] == 4            # all four rides still happened
    assert m["Revenue"] == 10.0           # but only one payment was collected
    assert m["Tips"] == 2.0               # the refunded ride's tip is not income


def test_daily_revenue_counts_only_completed_payments():
    daily = rr.daily_breakdown(UNPAID, date(2030, 1, 7))
    assert daily.iloc[1]["Revenue"] == 10.0


def test_top_drivers_revenue_counts_only_completed_payments():
    top = rr.top_drivers(UNPAID)
    assert top.iloc[0]["Completed rides"] == 4
    assert top.iloc[0]["Revenue"] == 10.0


def test_top_customers_spent_counts_only_completed_payments():
    top = rr.top_customers(UNPAID)
    assert top.iloc[0]["Spent"] == 10.0
    assert top.iloc[0]["Tips"] == 2.0
