# Weekly EnRoute Report Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Turn `python/run_reports.py` from a daily new-rows CSV dump into a weekly Excel business report keyed on ride dates.

**Architecture:** One SQL query pulls every ride requested in a date range (with customer, driver, tip and rating joined in). All metrics are pandas functions over that DataFrame, so they test without a database. A second small query finds customers whose first-ever ride falls in the week. `main()` builds five sheets and writes them with `openpyxl`.

**Tech Stack:** Python, pandas, SQLAlchemy + PyMySQL, openpyxl, pytest.

**Spec:** `docs/superpowers/specs/2026-12-12-weekly-report-design.md`

## Global Constraints

- File stays `python/run_reports.py` (Task Scheduler points at it).
- Output: `reports/YYYY-Www_weekly_report.xlsx`, ISO week of the reported Monday (e.g. `2026-W49_weekly_report.xlsx`).
- Default week = the Monday–Sunday before today; `--week YYYY-MM-DD` picks the week containing that date.
- Rides are selected by `Requested_At` in `[monday, next_monday)`.
- Revenue = sum of `Fare` on `Completed` rides. Tips from `Payment.Tip`. Rating from `Rating.Score`.
- Quarter to date = first day of the Monday's calendar quarter through the reported Sunday.
- Rates with a zero denominator are blank (NaN/None), never an error.
- Log one line per run to `reports/report_log.txt`; exit 1 on failure.
- Never select `Password_Hash`.
- `state.json` logic and the daily CSV output are removed.

## Review Focus

- A week with no rides at all: workbook still written, all counts 0, rates/averages blank, log says 0 rides. (Task 2 `test_metrics_empty_week`, Task 4 `test_empty_week_writes_workbook`)
- Last week has zero of a metric: % change is blank, not inf. (Task 2 `test_summary_pct_change_blank_when_last_week_zero`)
- A week that straddles a quarter boundary (e.g. Mon 2026-09-28): QTD starts at 2026-07-01, the Monday's quarter. (Task 1 `test_quarter_start_uses_monday`)
- Canceled/unassigned rides have no driver: they must not show up as a `None` driver in Top Drivers. (Task 3 `test_top_drivers_only_completed`)
- A customer with rides before this week is not "new" even if they rode again this week. (Task 3 `test_new_customers_first_ride_only`)

---

### Task 1: Date math and ride loader

**Files:**
- Modify: `python/run_reports.py` (remove `EMPTY_STATE`, `STATE_FILE`, `NEW_CUSTOMERS_SQL`, `NEW_RIDES_SQL`, `load_state`, `save_state`, `find_new`, `next_state`, `write_report`; keep `make_engine`, `log`, paths)
- Replace: `python/tests/test_run_reports.py` (old tests deleted)

**Interfaces:**
- Produces:
  - `week_bounds(any_day: date) -> tuple[date, date]` → (Monday, next Monday)
  - `previous_week_start(today: date) -> date` → Monday of the week before `today`'s week
  - `quarter_start(day: date) -> date`
  - `report_name(monday: date) -> str` → `"2026-W49_weekly_report.xlsx"`
  - `load_rides(conn, start: date, end: date) -> pd.DataFrame` with columns `Ride_ID, Requested_At, Ride_Status, Fare, Cust_ID, customer, Emp_Id, driver, Tip, Score`

- [ ] **Step 1: Write failing tests**
  - `test_week_bounds`: `week_bounds(date(2026,12,3)) == (date(2026,11,30), date(2026,12,7))`; a Monday maps to itself; a Sunday `date(2026,12,6)` maps to Monday 2026-11-30.
  - `test_previous_week_start`: `previous_week_start(date(2026,12,7)) == date(2026,11,30)`; `previous_week_start(date(2026,12,12)) == date(2026,11,30)`.
  - `test_quarter_start_uses_monday`: `quarter_start(date(2026,9,28)) == date(2026,7,1)`; `quarter_start(date(2026,10,1)) == date(2026,10,1)`.
  - `test_report_name`: `report_name(date(2026,11,30)) == "2026-W49_weekly_report.xlsx"`; `report_name(date(2026,12,28)) == "2026-W53_weekly_report.xlsx"`.
  - `test_load_rides_window` (DB, uses `ids` fixture, rides in 2030 so real data never overlaps): insert a Completed ride at `2030-01-07 00:00:00` (Mon), one at `2030-01-13 23:59:00` (Sun), one at `2030-01-14 00:00:00` (next Mon). `load_rides(conn, date(2030,1,7), date(2030,1,14))` returns exactly the first two; add a Payment with Tip 3.00 and a Rating Score 5 on the first and assert those columns; `"Password_Hash" not in df.columns`.
- [ ] **Step 2:** Run `.venv/Scripts/python.exe -m pytest python/tests/test_run_reports.py -v` → FAIL (names undefined).
- [ ] **Step 3:** Implement the five functions. `load_rides`: Ride join Customer, left join Employee, Payment, Rating; `Requested_At >= :start AND Requested_At < :end`; cast `Fare`, `Tip` to float.
- [ ] **Step 4:** Re-run → PASS.
- [ ] **Step 5:** Commit (user commits; give command).

### Task 2: Summary metrics

**Files:** Modify `python/run_reports.py`, `python/tests/test_run_reports.py`

**Interfaces:**
- Consumes: DataFrame shape from `load_rides`.
- Produces:
  - `METRICS: list[str]` = `["Rides requested", "Completed", "Canceled", "Completion rate", "Cancellation rate", "Revenue", "Tips", "Average fare", "Average rating"]`
  - `metrics(rides: pd.DataFrame) -> dict[str, float | None]` keyed by `METRICS`. Average fare = mean Fare of completed rides; rates are fractions 0–1.
  - `summary_table(this_week, last_week, qtd: pd.DataFrame) -> pd.DataFrame` columns `Metric, This week, Last week, % change, Quarter to date`. % change = (this − last) / last, blank when last is 0 or blank.

- [ ] **Step 1: Failing tests** (build DataFrames by hand with the `load_rides` columns)
  - `test_metrics_counts_and_rates`: 4 rides — 2 Completed (Fare 10, 20; Tip 2, None; Score 5, 3), 1 Canceled, 1 Requested → requested 4, completed 2, canceled 1, completion 0.5, cancellation 0.25, revenue 30.0, tips 2.0, avg fare 15.0, avg rating 4.0.
  - `test_metrics_empty_week`: empty frame → counts 0, revenue 0, tips 0, rates/averages `None`.
  - `test_summary_pct_change`: this week revenue 30, last week 20 → % change 0.5.
  - `test_summary_pct_change_blank_when_last_week_zero`: last week empty → % change for Rides requested is blank (`pd.isna`).
- [ ] **Step 2:** Run → FAIL. **Step 3:** Implement. **Step 4:** Run → PASS. **Step 5:** Commit.

### Task 3: Detail sheets

**Files:** Modify `python/run_reports.py`, `python/tests/test_run_reports.py`

**Interfaces:**
- Produces:
  - `daily_breakdown(rides, monday: date) -> pd.DataFrame` — exactly 7 rows Mon–Sun, columns `Date, Day, Rides, Completed, Canceled, Revenue`; days with no rides are zeros.
  - `top_drivers(rides, n=10) -> pd.DataFrame` — completed rides only; columns `Driver, Completed rides, Revenue, Average rating`; sorted by completed rides then revenue, descending.
  - `top_customers(rides, n=10) -> pd.DataFrame` — columns `Customer, Rides, Completed, Spent, Tips, Average rating given`; sorted by Spent descending.
  - `new_customers(conn, start: date, end: date) -> pd.DataFrame` — customers whose `MIN(Requested_At)` is in `[start, end)`; columns `Cust_ID, Customer, Email, First ride`.

- [ ] **Step 1: Failing tests**
  - `test_daily_breakdown_fills_missing_days`: rides only on Tuesday → 7 rows, Tuesday has counts, others 0, `Day` column starts `"Monday"`.
  - `test_top_drivers_only_completed`: driver A 2 completed, driver B 1 completed + 1 canceled-with-no-driver row → 2 rows, A first, no null driver.
  - `test_top_customers_sorted_by_spend`.
  - `test_new_customers_first_ride_only` (DB, 2030 dates): new customer whose only ride is 2030-01-08 is listed; the `ids` customer with a ride on 2029-12-01 and another on 2030-01-09 is not.
- [ ] **Step 2:** Run → FAIL. **Step 3:** Implement. **Step 4:** Run → PASS. **Step 5:** Commit.

### Task 4: Workbook, CLI and wiring

**Files:** Modify `python/run_reports.py`, `python/tests/test_run_reports.py`, `requirements.txt` (add `openpyxl` pinned to installed version); update module docstring.

**Interfaces:**
- Produces:
  - `build_report(conn, monday: date) -> dict[str, pd.DataFrame]` with keys in order `"Summary", "Daily", "Top Drivers", "Top Customers", "New Customers"`.
  - `write_workbook(sheets: dict[str, pd.DataFrame], path: Path) -> None` — overwrites; percent format on rate/% change cells, `$` format on money, column widths fitted.
  - `parse_args(argv: list[str]) -> date` → Monday to report (`--week`), default `previous_week_start(date.today())`.
  - `main(argv=None)` → logs `OK  2026-W49: 312 rides, $5,432.10 revenue -> 2026-W49_weekly_report.xlsx`.

- [ ] **Step 1:** `pip install openpyxl`, add to `requirements.txt`.
- [ ] **Step 2: Failing tests**
  - `test_parse_args_week`: `parse_args(["--week", "2026-12-03"]) == date(2026,11,30)`.
  - `test_write_workbook_round_trip(tmp_path)`: write two sheets, read back with `pd.read_excel(sheet_name=None)`, same sheet names and values.
  - `test_empty_week_writes_workbook` (DB): `build_report(conn, date(2031,1,6))` returns all 5 sheets; Summary "Rides requested" this week is 0; Daily has 7 rows.
- [ ] **Step 3:** Run → FAIL. **Step 4:** Implement. **Step 5:** Run whole suite `.venv/Scripts/python.exe -m pytest python/tests -v` → all PASS.
- [ ] **Step 6:** Real run: `.venv/Scripts/python.exe python/run_reports.py --week 2026-11-30` → workbook `reports/2026-W49_weekly_report.xlsx` exists, log line OK; open it with pandas and eyeball Summary.
- [ ] **Step 7:** Commit (user commits; give command). Tell user to change the Task Scheduler trigger to weekly, Monday 8:00 AM.
