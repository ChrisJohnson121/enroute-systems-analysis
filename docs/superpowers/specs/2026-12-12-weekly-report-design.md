# Weekly EnRoute Report: Design

Date: 2026-12-12
Status: Approved (weekly chosen over quarterly)

## Intent

Replace the daily "new rows since last run" automation (`python/run_reports.py`)
with a weekly business report that reads like something a BI analyst would hand
a manager. It is mainly a portfolio piece for data/BI job applications.

Why the change: the daily report finds new rows by comparing IDs against
`reports/state.json`. The database is static, so every run since 2026-12-08 has
reported 0 new customers and 0 new rides. A report keyed on dates works on
static data and can re-run any past period.

## Goals

- Every Monday at 8 AM (Windows Task Scheduler), report on the previous
  Monday–Sunday, selecting rides by `Requested_At`.
- One Excel workbook per week: `reports/YYYY-Www_weekly_report.xlsx`
  (ISO week number, e.g. `2026-W49_weekly_report.xlsx`).
- `--week YYYY-MM-DD` (any date in the wanted week) re-runs a past week.
- Keep one line per run in `reports/report_log.txt`; exit code 1 on failure so
  Task Scheduler shows the run as failed.

## Workbook sheets

1. **Summary**: rides requested, completed, canceled, completion rate,
   cancellation rate, revenue (sum of Fare on completed rides), tips,
   average fare, average rating. Columns: this week, last week, % change,
   quarter to date (from the first day of this week's calendar quarter through
   this week's Sunday).
2. **Daily**: one row per day (Mon–Sun): rides, completed, canceled, revenue.
3. **Top Drivers**: drivers with completed rides this week, ranked by
   completed rides then revenue, with average rating. Top 10.
4. **Top Customers**: customers ranked by spend this week (completed fares),
   with rides, tips and average rating given. Top 10. Based on the query
   started in `Enroute Report Automation.py`.
5. **New Customers**: customers whose first-ever ride was requested this week.

## Non-goals

- No charts, email delivery or dashboard in this change.
- No quarterly report file (quarter to date lives in the Summary sheet).

## Constraints

- Keep the file name `python/run_reports.py` so the existing scheduled task's
  path still works; only its trigger changes from daily to weekly Monday 8 AM.
- Use what the project already uses: pandas + SQLAlchemy + PyMySQL, `.env`
  credentials, paths built from the script's location.
- New dependency: `openpyxl` (pandas needs it to write `.xlsx`).
- Data covers 2026-06-01 to 2026-12-06. A week with no rides still produces a
  workbook showing zeros, and the log says so, rather than failing.

## Approaches

- **Weekly, date-based (chosen):** about 27 weeks of data, enough for
  week-over-week trends; quarter to date in the Summary gives the Q view.
- **Quarterly report:** only one full quarter in the data (Q3), so 3 data
  points with one fair comparison. Rejected.
- **Keep daily ID-based CSVs alongside:** adds nothing on static data. Retired.

## Removed

- `reports/state.json` and the ID high-water-mark logic.
- The daily `*_new_customers.csv` / `*_new_rides.csv` output (existing files
  stay on disk; `reports/` is gitignored).
- `python/tests/test_run_reports.py` tests for the old behavior get replaced
  with tests for the new one.

## Left to the builder

- Exact SQL, sheet formatting (column widths, number formats), and how the
  date math is structured.
- Rates where the denominator is zero show as blank, not an error.
