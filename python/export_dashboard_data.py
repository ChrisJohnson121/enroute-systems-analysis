"""Export the ride data to CSV files for the Power BI dashboard.

Writes rides.csv, drivers.csv and calendar.csv to dashboard/data/.
No emails, phone numbers, password hashes or payment tokens are exported.
"""
from pathlib import Path

import pandas as pd
from sqlalchemy import text

from generate_data import EVENTS
from run_reports import make_engine

OUT = Path(__file__).resolve().parents[1] / "dashboard" / "data"

RIDES_SQL = """
SELECT r.Ride_ID, r.Cust_ID, r.Emp_Id, r.Requested_At, r.Ride_Status, r.Fare,
       CASE WHEN p.Payment_Status = 'Completed' THEN p.Amount END AS Paid_Amount,
       rt.Score
FROM Ride AS r
LEFT JOIN Payment AS p ON p.Ride_ID = r.Ride_ID
LEFT JOIN Rating AS rt ON rt.Ride_ID = r.Ride_ID
ORDER BY r.Ride_ID
"""

DRIVERS_SQL = """
SELECT Emp_Id, CONCAT(Emp_FName, ' ', Emp_LName) AS Driver
FROM Employee
ORDER BY Emp_Id
"""


def hour_label(hour):
    """0 -> '12 am', 18 -> '6 pm'"""
    return f"{hour % 12 or 12} {'am' if hour < 12 else 'pm'}"


def build_calendar(first, last):
    """One row per day, with event days marked."""
    days = pd.DataFrame({"Date": pd.date_range(first, last)})
    event_days = {event[0] for event in EVENTS}
    days["Day_Name"] = days["Date"].dt.strftime("%a")
    days["Day_Num"] = days["Date"].dt.day_of_week + 1
    days["Month_Name"] = days["Date"].dt.strftime("%b")
    days["Month_Num"] = days["Date"].dt.month
    days["Day_Type"] = ["Event" if d in event_days else "Normal" for d in days["Date"].dt.date]
    days["Date"] = days["Date"].dt.strftime("%Y-%m-%d")
    return days


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    engine = make_engine()
    with engine.connect() as conn:
        rides = pd.read_sql(text(RIDES_SQL), conn)
        drivers = pd.read_sql(text(DRIVERS_SQL), conn)

    requested = pd.to_datetime(rides.pop("Requested_At"))
    rides["Emp_Id"] = rides["Emp_Id"].astype("Int64")
    rides["Score"] = rides["Score"].astype("Int64")
    rides["Ride_Date"] = requested.dt.strftime("%Y-%m-%d")
    rides["Hour_Num"] = requested.dt.hour
    rides["Hour"] = requested.dt.hour.map(hour_label)

    calendar = build_calendar(requested.min().date(), requested.max().date())
    for name, table in (("rides", rides), ("drivers", drivers), ("calendar", calendar)):
        table.to_csv(OUT / f"{name}.csv", index=False)
        print(f"{name}.csv: {len(table):,} rows")


if __name__ == "__main__":
    main()
