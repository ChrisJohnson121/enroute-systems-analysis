# Realistic analytics data for EnRoute — design

## Why
The `enroute` database holds 25 rides from about two months, spread out evenly, so there are no patterns worth analyzing.
Chris wants enough data, shaped like a real ride-sharing app's, to practice data analytics (pandas, SQL, charts).

## Goals
- Data large enough and realistic enough that analysis turns up real patterns.
- Every row passes the existing constraints in `database/schema.sql`.
- Rerunnable: the same seed always produces the same data.

## Non-goals / anti-goals
- **No schema changes** (Chris's decision). No new tables or columns. The ERD, README rules and tests stay accurate.
- Don't touch the hand-written rows in `sample_data.sql`. The generated data is added after them.
- No real people's data. Everything is fictional, like the existing sample data.

## Approaches considered
- **A. Add rows only, keep the schema (chosen).** Fastest, and nothing in the docs goes stale. Limit: causes such as surge pricing or cancellation reasons only show up indirectly, through fares and timestamps.
- B. Add analytics columns (distance, surge, cancellation reason, sign-up dates). Richer analysis, but it changes the schema. Rejected by Chris.
- C. B plus new tables (promos, shifts). Too much redesign for this project.

## Design
**Deliverable (revised per Chris):** a separate SQL file, `database/analytics_data.sql`, so `schema.sql` and `sample_data.sql` stay short.
`python/generate_data.py` writes that file (no database connection needed). Setup becomes:
`schema.sql` → `sample_data.sql` → `analytics_data.sql`. Generated IDs start after the sample data's IDs.
The file is checked by actually loading it into a fresh local `enroute` database and running `pytest`.

**Volumes (my call):** about 400 customers, 45 drivers, 55 vehicles (some drivers have 2), about 550 payment methods
(1–3 per customer) and about 9,000 rides from 2026-06-01 to 2026-12-06, plus matching ratings and payments.

**Realistic patterns, implied through existing columns:**
- *Demand by time:* weekday peaks at 7–9am and 4–7pm, Friday/Saturday late-night peaks, early-morning airport trips,
  and month-over-month growth of roughly 5–8%. Small spikes on football/event days at Bank of America Stadium and Spectrum Center.
- *Customers:* a heavy-tailed mix. Most ride occasionally, and about 10% account for a large share of rides. Customers join over time,
  so new customers' first rides start later in the period.
- *Drivers:* full-time and part-time mix (ride counts vary about 10×). Each driver has a "quality" level that shapes their ratings.
  A few drivers are clearly weaker.
- *Locations:* about 25 real Charlotte places with coordinates. The airport, Uptown and UNC Charlotte are weighted heaviest.
- *Fare:* computed from straight-line distance × road factor: base $2.50 + $1.10/mi + $0.25/min, × surge (1.0–2.5 at
  peaks and bad hours), minimum $7.00. Only the final fare is stored. Trip time (`Completed_At − Requested_At`) includes
  pickup wait and drive time scaled by traffic for the hour.
- *Status:* about 88% Completed and about 10% Canceled (more at peak and late night). The last few hours of 2026-12-06 hold
  Requested/Accepted/In Progress rides, like a live snapshot.
- *Ratings:* about 70% of completed rides get rated, mostly 5s and 4s, with lower scores linked to weaker drivers and long trips.
- *Payments:* one per completed ride, using one of that customer's own cards. About 95% Completed, 2% Failed, 2% Refunded,
  and Pending only for the most recent rides. Amount = Fare. About 45% tip (often 15–20%, more at night and to the airport).
  `Processed_At` is 1–2 minutes after completion.
- *Card mix:* Visa > Mastercard > Amex > Discover.

**Avoiding collisions:** generated values use their own patterns (`@example.com` emails, `tok_gen_*` tokens, fake VINs,
phone numbers that don't overlap the 555-01xx/02xx sample numbers or the pytest numbers), so the existing tests still pass.

**Verification:** load fresh, run the script, run `pytest`, and run a few check queries (rides by hour, by month, cancellation rate,
average rating per driver) to confirm the patterns show up.

**Docs:** add a short README section on generating the analytics data.

## Left to the builder
Exact weights and parameter values, the name generator (a fixed name list in the script, so no new dependency) and VIN formatting.
