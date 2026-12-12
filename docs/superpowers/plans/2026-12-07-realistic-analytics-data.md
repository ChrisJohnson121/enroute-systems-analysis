# Realistic Analytics Data Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Generate `database/analytics_data.sql`, about 9,000 realistic rides plus the people, cards, ratings and payments behind them, loaded after `sample_data.sql`.

**Architecture:** A standalone Python generator (`python/generate_data.py`, standard library only) builds rows in memory with a fixed seed, checks them against the schema's rules, and writes multi-row INSERT statements to a SQL file. It needs no database connection. The file is then checked by loading it into a freshly built local `enroute` database.

**Tech Stack:** Python 3 (standard library: `random`, `math`, `datetime`), MySQL 8, pytest.

**Spec:** `docs/superpowers/specs/2026-12-07-realistic-analytics-data-design.md`

## Global Constraints
- No changes to `database/schema.sql` or `database/sample_data.sql`.
- Generated IDs start after the sample data: Customer 11+, Employee 7+, Payment_Method 13+, Ride 26+, Rating 16+, Payment 19+.
- Ride dates 2026-06-01 00:00 to 2026-12-06 23:59. Live statuses (Requested/Accepted/In Progress) only on 2026-12-06 after 20:00.
- Fixed seed (`SEED = 20261207`), so the output is the same on every run.
- Unique values never collide with sample or pytest values: emails `first.last.NNNN@example.com`, tokens `tok_gen_NNNNNN`, phones `704/980/828-555-1xxx..9xxx` excluding `000-555-*`, plates `NC-` + 3 letters + 4 digits not in the sample, VINs 17 characters starting `GEN` and not `TESTVIN`.
- Fare: base $2.50 + $1.10/mi + $0.25/min, × surge 1.0–2.5, minimum $7.00. Payment Amount = Fare.

## Review Focus
1. Composite FK: every non-null ride (Emp_Id, Vin_Number) pair must be a vehicle that driver owns. Covered by `test_rows_satisfy_schema_rules`.
2. Payment uses a card belonging to the ride's own customer. Covered by the same test.
3. Time order: Requested_At < Completed_At < Processed_At, and nothing after 2026-12-06 23:59. Same test.
4. Unique columns are unique across sample + generated data. `test_unique_values_do_not_collide`.
5. Apostrophes in names or places (for example O'Brien) must be escaped in the SQL output. `test_sql_escapes_quotes`.

---

### Task 1: Generator and its rule tests

**Files:**
- Create: `python/generate_data.py`
- Create: `python/tests/test_generate_data.py`

**Interfaces:**
- Produces: `fare(distance_mi: float, minutes: float, surge: float) -> Decimal` (rounded to cents, at least 7.00); `build_dataset(seed: int = SEED) -> dict[str, list[dict]]` with keys `customer, employee, vehicle, payment_method, ride, rating, payment` (dict keys = exact column names); `to_sql(data) -> str`; `main()` writes `database/analytics_data.sql`.

- [ ] **Step 1: Write failing tests** in `python/tests/test_generate_data.py` (pure Python, no DB fixture):
  - `test_fare_formula`: `fare(5, 15, 1.0) == Decimal("11.75")`; `fare(0.3, 2, 1.0) == Decimal("7.00")`; `fare(5, 15, 2.0) == Decimal("23.50")` (surge multiplies the whole fare).
  - `test_rows_satisfy_schema_rules`: for every ride, status/driver/Completed_At rules hold; (Emp_Id, Vin_Number) is in the vehicle pairs; each Completed ride has exactly one payment whose card belongs to `Cust_ID`; ratings only on Completed rides, Score 1–5, at most one per ride; times ordered and inside the window; `Last_Four_Digits` matches `^[0-9]{4}$`.
  - `test_unique_values_do_not_collide`: emails, phones, licenses, plates, VINs and tokens are unique and none match the sample/pytest values.
  - `test_volumes_and_patterns`: 8,000 ≤ rides ≤ 10,000; Canceled share 8–12%; rated share of Completed 60–80%; rides in hours 17–18 > 2× rides in hours 2–4 on weekdays; November rides > June rides.
  - `test_deterministic`: `build_dataset(1) == build_dataset(1)`.
  - `test_sql_escapes_quotes`: `to_sql` output contains `O''` for a name with an apostrophe and no unescaped `O'B`.
- [ ] **Step 2: Run** `.venv/Scripts/python -m pytest python/tests/test_generate_data.py -v`. Expected: FAIL (module missing).
- [ ] **Step 3: Implement** `generate_data.py` according to the spec's "Realistic patterns": hourly and weekday weight tables, monthly growth, weighted Charlotte locations with lat/long (haversine × 1.3 road factor), heavy-tailed customer and driver activity weights, driver quality shaping ratings, and payment/tip rules. Write the rows in batches of 500 per INSERT.
- [ ] **Step 4: Run** the tests again. Expected: all PASS. Then run `.venv/Scripts/python python/generate_data.py`, which creates `database/analytics_data.sql`.
- [ ] **Step 5: Commit** (only when Chris asks).

### Task 2: Load-check, pattern check, README

**Files:**
- Create: `database/analytics_data.sql` (generated)
- Modify: `README.md` (Sample data + How to run sections)

- [ ] **Step 1: Load fresh** (with Chris's OK, because this drops `enroute`): `mysql -u root -p < schema.sql`, then `sample_data.sql`, then `analytics_data.sql`. Expected: no errors.
- [ ] **Step 2: Run** `.venv/Scripts/python -m pytest python/tests -v`. Expected: all pass, including the existing constraint tests.
- [ ] **Step 3: Check queries:** row counts per table; rides by hour of day; rides per month; cancellation rate; average rating per driver. Expected: peaks and growth are visible.
- [ ] **Step 4: README:** add `analytics_data.sql` to the file tree, the setup commands and the row-count table, plus one line on regenerating it with `python/generate_data.py`.
- [ ] **Step 5: Commit** (only when Chris asks).
