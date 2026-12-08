"""Daily EnRoute report: new customers and new rides since the last run.

Windows Task Scheduler runs this every morning at 8 AM. Each run:
  1. reads reports/state.json to see the highest Cust_ID / Ride_ID it reported last time
  2. pulls every customer and ride with a higher ID (those are the new ones)
  3. writes them to reports/YYYY-MM-DD_new_customers.csv and ..._new_rides.csv
     (no file on a day with nothing new; a second run the same day adds to the file)
  4. saves the new highest IDs so tomorrow only picks up what came after
  5. adds one line to reports/report_log.txt saying what happened

The very first run has no state.json, so it reports everything already in the database.
"""
import json
import os
import sys
from datetime import date, datetime
from pathlib import Path

import pandas as pd
from dotenv import load_dotenv
from sqlalchemy import URL, create_engine, text

# Build every path from this file's location, because Task Scheduler does not
# start the script inside the project folder.
PROJECT_DIR = Path(__file__).resolve().parents[1]
REPORTS_DIR = PROJECT_DIR / "reports"
STATE_FILE = REPORTS_DIR / "state.json"
LOG_FILE = REPORTS_DIR / "report_log.txt"

EMPTY_STATE = {"last_cust_id": 0, "last_ride_id": 0}

NEW_CUSTOMERS_SQL = text("""
    select Cust_ID, Cust_FName, Cust_LName, Cust_Email, Phone_Num
    from Customer
    where Cust_ID > :last_cust_id
    order BY Cust_ID
""")

NEW_RIDES_SQL = text("""
    select r.Ride_ID,
           r.Requested_At,
           CONCAT(c.Cust_FName, ' ', c.Cust_LName) AS customer,
           CONCAT(e.Emp_FName, ' ', e.Emp_LName)   AS driver,
           r.Pick_Up_Location,
           r.Drop_Off_Location,
           r.Ride_Status,
           r.Fare,
           r.Completed_At
    from Ride AS r
    join Customer AS c      ON c.Cust_ID = r.Cust_ID
    left JOIN Employee AS e ON e.Emp_Id  = r.Emp_Id
    where r.Ride_ID > :last_ride_id
    order BY r.Ride_ID
""")


def load_state(path):
    """The highest IDs reported last time, or zeros if this is the first run."""
    if not path.exists():
        return dict(EMPTY_STATE)
    return json.loads(path.read_text())


def save_state(path, state):
    path.write_text(json.dumps(state, indent=2))


def find_new(conn, state):
    """Customers and rides added since the IDs in state."""
    customers = pd.read_sql(NEW_CUSTOMERS_SQL, conn, params=state)
    rides = pd.read_sql(NEW_RIDES_SQL, conn, params=state)
    return customers, rides


def next_state(state, customers, rides):
    """Move the high-water marks up to the newest IDs just reported."""
    return {
        "last_cust_id": int(customers["Cust_ID"].max()) if not customers.empty else state["last_cust_id"],
        "last_ride_id": int(rides["Ride_ID"].max()) if not rides.empty else state["last_ride_id"],
    }


def write_report(df, path):
    """Save new rows. Skip if there are none; add to the end if today's file exists."""
    if df.empty:
        return
    df.to_csv(path, mode="a", header=not path.exists(), index=False)


def make_engine():
    load_dotenv(PROJECT_DIR / ".env")
    return create_engine(URL.create(
        "mysql+pymysql",
        username=os.environ["ENROUTE_DB_USER"],
        password=os.environ["ENROUTE_DB_PASSWORD"],
        host=os.environ["ENROUTE_DB_HOST"],
        port=int(os.environ["ENROUTE_DB_PORT"]),
        database=os.environ["ENROUTE_DB_NAME"],
    ))


def log(message):
    line = f"{datetime.now():%Y-%m-%d %H:%M:%S}  {message}"
    print(line)
    with LOG_FILE.open("a") as f:
        f.write(line + "\n")


def main():
    REPORTS_DIR.mkdir(exist_ok=True)
    try:
        state = load_state(STATE_FILE)
        with make_engine().connect() as conn:
            customers, rides = find_new(conn, state)

        today = date.today().isoformat()
        write_report(customers, REPORTS_DIR / f"{today}_new_customers.csv")
        write_report(rides, REPORTS_DIR / f"{today}_new_rides.csv")

        # Only save the new state after both files are written, so a failed
        # run gets retried with the same rows tomorrow.
        save_state(STATE_FILE, next_state(state, customers, rides))
        log(f"OK  {len(customers)} new customers, {len(rides)} new rides")
    except Exception as exc:
        log(f"FAILED  {type(exc).__name__}: {exc}")
        sys.exit(1)   # makes Task Scheduler show the run as failed


if __name__ == "__main__":
    main()
