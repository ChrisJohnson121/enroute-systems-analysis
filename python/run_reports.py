"""Weekly EnRoute report.

Windows Task Scheduler runs this every Monday at 8 AM. Each run reports on the
previous Monday-Sunday (pass --week YYYY-MM-DD to report the week containing
any other date) and adds one line to reports/report_log.txt.

Rides belong to the week they were requested in (Ride.Requested_At).
Revenue, tips and customer spend count only payments that went through
(Payment_Status = 'Completed'); refunded, failed and pending payments are left out.
"""
import argparse
import os
import sys
from datetime import date, datetime, timedelta
from pathlib import Path

import pandas as pd
from dotenv import load_dotenv
from openpyxl.worksheet.table import Table, TableStyleInfo
from sqlalchemy import URL, create_engine, text

# Build every path from this file's location, because Task Scheduler does not
# start the script inside the project folder.
PROJECT_DIR = Path(__file__).resolve().parents[1]
REPORTS_DIR = PROJECT_DIR / "reports"
LOG_FILE = REPORTS_DIR / "report_log.txt"

RIDES_SQL = text("""
    SELECT r.Ride_ID,
           r.Requested_At,
           r.Ride_Status,
           r.Fare,
           r.Cust_ID,
           CONCAT(c.Cust_FName, ' ', c.Cust_LName) AS customer,
           r.Emp_ID,
           CONCAT(e.Emp_FName, ' ', e.Emp_LName)   AS driver,
           p.Tip,
           p.Payment_Status,
           p.Amount,
           rt.Score
    FROM Ride AS r
    JOIN Customer AS c      ON c.Cust_ID = r.Cust_ID
    LEFT JOIN Employee AS e ON e.Emp_ID  = r.Emp_ID
    LEFT JOIN Payment AS p  ON p.Ride_ID = r.Ride_ID
    LEFT JOIN Rating AS rt  ON rt.Ride_ID = r.Ride_ID
    WHERE r.Requested_At >= :start AND r.Requested_At < :end
    ORDER BY r.Ride_ID
""")


# ---- dates -------------------------------------------------------------

def week_bounds(any_day):
    """(Monday, next Monday) for the week containing any_day."""
    monday = any_day - timedelta(days=any_day.weekday())
    return monday, monday + timedelta(days=7)


def previous_week_start(today):
    """Monday of the week before today's week: the week a Monday run reports."""
    return week_bounds(today)[0] - timedelta(days=7)


def quarter_start(day):
    """First day of day's calendar quarter."""
    return date(day.year, 3 * ((day.month - 1) // 3) + 1, 1)


def report_name(monday):
    year, week, _ = monday.isocalendar()
    return f"{year}-W{week:02d}_weekly_report.xlsx"


# ---- loading -----------------------------------------------------------

def load_rides(conn, start, end):
    """Every ride requested in [start, end), with customer, driver, tip and rating."""
    rides = pd.read_sql(RIDES_SQL, conn, params={"start": start, "end": end})
    # An empty week comes back with untyped columns, so set the types here.
    rides["Requested_At"] = pd.to_datetime(rides["Requested_At"])
    rides["Score"] = rides["Score"].astype(float)
    rides["Fare"] = rides["Fare"].astype(float)
    rides["Tip"] = rides["Tip"].astype(float)
    rides["Amount"] = rides["Amount"].astype(float)
    return rides


def paid(rides, column):
    """column where the ride's payment went through, 0 everywhere else.
    Refunded, failed and pending payments are not money the business kept."""
    return rides[column].where(rides["Payment_Status"] == "Completed", 0.0).fillna(0.0)


# ---- summary -----------------------------------------------------------

METRICS = ["Rides requested", "Completed", "Canceled", "Completion rate",
           "Cancellation rate", "Revenue", "Tips", "Average fare", "Average rating"]


def _ratio(part, whole):
    return part / whole if whole else None


def _mean(series):
    return None if series.dropna().empty else float(series.mean())


def metrics(rides):
    """The headline numbers for one set of rides. Rates are 0-1; blank (None)
    when there is nothing to divide by."""
    total = len(rides)
    completed = rides[rides["Ride_Status"] == "Completed"]
    canceled = int((rides["Ride_Status"] == "Canceled").sum())
    return {
        "Rides requested": total,
        "Completed": len(completed),
        "Canceled": canceled,
        "Completion rate": _ratio(len(completed), total),
        "Cancellation rate": _ratio(canceled, total),
        "Revenue": round(float(paid(rides, "Amount").sum()), 2),
        "Tips": round(float(paid(rides, "Tip").sum()), 2),
        "Average fare": _mean(completed["Fare"]),
        "Average rating": _mean(rides["Score"]),
    }


def summary_table(this_week, last_week, quarter_to_date):
    """One row per metric: this week, last week, % change, quarter to date."""
    now, before, qtd = metrics(this_week), metrics(last_week), metrics(quarter_to_date)
    rows = []
    for name in METRICS:
        change = None
        if now[name] is not None and before[name]:
            change = (now[name] - before[name]) / before[name]
        rows.append({"Metric": name, "This week": now[name], "Last week": before[name],
                     "% change": change, "Quarter to date": qtd[name]})
    return pd.DataFrame(rows)


# ---- detail sheets -----------------------------------------------------

NEW_CUSTOMERS_SQL = text("""
    SELECT c.Cust_ID,
           CONCAT(c.Cust_FName, ' ', c.Cust_LName) AS Customer,
           c.Cust_Email                           AS Email,
           MIN(r.Requested_At)                    AS `First ride`
    FROM Customer AS c
    JOIN Ride AS r ON r.Cust_ID = c.Cust_ID
    GROUP BY c.Cust_ID, Customer, Email
    HAVING `First ride` >= :start AND `First ride` < :end
    ORDER BY `First ride`
""")


def daily_breakdown(rides, monday):
    """Seven rows, Monday to Sunday; days with no rides show zeros."""
    days = pd.date_range(monday, periods=7, freq="D")
    day = rides["Requested_At"].dt.normalize()
    completed = rides["Ride_Status"] == "Completed"
    by_day = pd.DataFrame({
        "Rides": rides.groupby(day).size(),
        "Completed": completed.groupby(day).sum(),
        "Canceled": (rides["Ride_Status"] == "Canceled").groupby(day).sum(),
        "Revenue": paid(rides, "Amount").groupby(day).sum(),
    }).reindex(days, fill_value=0)
    by_day = by_day.astype({"Rides": int, "Completed": int, "Canceled": int,
                            "Revenue": float})
    by_day.insert(0, "Day", days.day_name())
    by_day.insert(0, "Date", days.date)
    return by_day.reset_index(drop=True)


def top_drivers(rides, n=10):
    """Drivers ranked by completed rides, then revenue."""
    done = rides[rides["Ride_Status"] == "Completed"]
    top = (done.assign(_paid=paid(done, "Amount"))
               .groupby(["Emp_ID", "driver"])
               .agg(**{"Completed rides": ("Ride_ID", "size"),
                       "Revenue": ("_paid", "sum"),
                       "Average rating": ("Score", "mean")})
               .reset_index()
               .rename(columns={"driver": "Driver"})
               .sort_values(["Completed rides", "Revenue"], ascending=False))
    return top.drop(columns="Emp_ID").head(n).reset_index(drop=True)


def top_customers(rides, n=10):
    """Customers ranked by what they actually paid (completed payments only)."""
    top = (rides.assign(_done=rides["Ride_Status"] == "Completed",
                        _spent=paid(rides, "Amount"), _tips=paid(rides, "Tip"))
                .groupby(["Cust_ID", "customer"])
                .agg(**{"Rides": ("Ride_ID", "size"),
                        "Completed": ("_done", "sum"),
                        "Spent": ("_spent", "sum"),
                        "Tips": ("_tips", "sum"),
                        "Average rating given": ("Score", "mean")})
                .reset_index()
                .rename(columns={"customer": "Customer"})
                .sort_values("Spent", ascending=False))
    return top.drop(columns="Cust_ID").head(n).reset_index(drop=True)


def new_customers(conn, start, end):
    """Customers whose first-ever ride was requested in [start, end)."""
    return pd.read_sql(NEW_CUSTOMERS_SQL, conn, params={"start": start, "end": end})


# ---- the workbook ------------------------------------------------------

MONEY = '"$"#,##0.00'
PERCENT = "0.0%"
DECIMAL = "0.00"
MONEY_COLUMNS = {"Revenue", "Spent", "Tips"}
DECIMAL_COLUMNS = {"Average rating", "Average rating given"}
# In the Summary sheet the format depends on the row, not the column.
MONEY_ROWS = {"Revenue", "Tips", "Average fare"}
PERCENT_ROWS = {"Completion rate", "Cancellation rate"}
TABLE_STYLE = "TableStyleMedium2"   # blue header, banded rows


def build_report(conn, monday):
    """All five sheets for the week starting monday, in workbook order."""
    start, end = week_bounds(monday)
    this_week = load_rides(conn, start, end)
    last_week = load_rides(conn, start - timedelta(days=7), start)
    quarter = load_rides(conn, quarter_start(start), end)
    return {
        "Summary": summary_table(this_week, last_week, quarter),
        "Daily": daily_breakdown(this_week, start),
        "Top Drivers": top_drivers(this_week),
        "Top Customers": top_customers(this_week),
        "New Customers": new_customers(conn, start, end),
    }


def _format_summary(ws):
    for row in ws.iter_rows(min_row=2):
        metric = row[0].value
        for cell in row[1:]:
            header = ws.cell(row=1, column=cell.column).value
            if header == "% change" or metric in PERCENT_ROWS:
                cell.number_format = PERCENT
            elif metric in MONEY_ROWS:
                cell.number_format = MONEY
            elif metric == "Average rating":
                cell.number_format = DECIMAL


def _format_columns(ws):
    for column in ws.iter_cols(min_row=1):
        header = column[0].value
        fmt = MONEY if header in MONEY_COLUMNS else DECIMAL if header in DECIMAL_COLUMNS else None
        if fmt:
            for cell in column[1:]:
                cell.number_format = fmt


def _make_table(ws, name):
    """Turn the sheet's data into a styled Excel table with filter buttons.
    An empty sheet keeps one blank row, because a table needs a body."""
    last_row = max(ws.max_row, 2)
    ref = f"A1:{ws.cell(row=1, column=ws.max_column).column_letter}{last_row}"
    table = Table(displayName=name.replace(" ", ""), ref=ref)
    table.tableStyleInfo = TableStyleInfo(name=TABLE_STYLE, showRowStripes=True)
    ws.add_table(table)
    ws.freeze_panes = "A2"   # header stays visible while scrolling


def write_workbook(sheets, path):
    """Each DataFrame on its own sheet as a styled table, with number formats
    and fitted column widths."""
    with pd.ExcelWriter(path, engine="openpyxl") as writer:
        for name, df in sheets.items():
            df.to_excel(writer, sheet_name=name, index=False)
            ws = writer.sheets[name]
            _format_summary(ws) if name == "Summary" else _format_columns(ws)
            _make_table(ws, name)
            for column in ws.columns:
                width = max(len(str(c.value)) for c in column if c.value is not None)
                ws.column_dimensions[column[0].column_letter].width = width + 6


# ---- running -----------------------------------------------------------

def parse_args(argv):
    """The Monday of the week to report: --week picks the week containing that
    date; otherwise last week."""
    parser = argparse.ArgumentParser(description="Write the weekly EnRoute report.")
    parser.add_argument("--week", type=date.fromisoformat,
                        help="any date (YYYY-MM-DD) in the week to report; default: last week")
    args = parser.parse_args(argv)
    return week_bounds(args.week)[0] if args.week else previous_week_start(date.today())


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


def main(argv=None):
    REPORTS_DIR.mkdir(exist_ok=True)
    try:
        monday = parse_args(argv)
        with make_engine().connect() as conn:
            sheets = build_report(conn, monday)
        name = report_name(monday)
        write_workbook(sheets, REPORTS_DIR / name)

        summary = sheets["Summary"].set_index("Metric")["This week"]
        log(f"OK  {name[:8]}: {int(summary['Rides requested'])} rides, "
            f"${summary['Revenue']:,.2f} revenue -> {name}")
    except Exception as exc:
        log(f"FAILED  {type(exc).__name__}: {exc}")
        sys.exit(1)   # makes Task Scheduler show the run as failed


if __name__ == "__main__":
    main()
