# EnRoute Ride-Service System: Analysis & Design

[![tests](https://github.com/ChrisJohnson121/enroute-systems-analysis/actions/workflows/tests.yml/badge.svg)](https://github.com/ChrisJohnson121/enroute-systems-analysis/actions/workflows/tests.yml)

Systems analysis and database design for **EnRoute**, a made-up ride-service app where customers request rides, drivers pick them up, and every trip ends with a payment and a rating.

- **Database:** a 7-table MySQL schema that enforces business rules with keys and `CHECK` constraints
- **Analysis:** SQL queries over about 9,000 generated rides, plus a one-page Power BI dashboard
- **Automation:** a Python weekly Excel report that Windows Task Scheduler runs every Monday
- **Testing:** 99 pytest tests, all run by GitHub Actions against a MySQL 8.0 container on every push

**Tools:** MySQL, Python (pandas, SQLAlchemy, openpyxl, pytest), Power BI, Microsoft Visio, GitHub Actions, Claude, Claude Code

This started as a class project for INFO 3234 (Systems Analysis & Design) at UNC Charlotte, and I decided to keep building on it.

## Key findings

The ride data is made up, so these aren't real-world results, but they show the kind of questions you can answer with this database. All of the queries are in [`database/analysis_queries.sql`](database/analysis_queries.sql).

- Saturday is the busiest day with 2,294 rides, and 6 PM is the busiest hour with 768.
- Revenue went up every month, from $20,193 in June to $29,270 in November. That's 45% growth.
- 864 rides were canceled, which adds up to $17,129.82 in fares.
- 5 drivers with at least 100 rides have ratings between 3.62 and 3.72. The average for all rides is 4.25.
- The top 10% of paying customers (37 people) bring in about 52% of the revenue.
- Saturdays with a game or concert get about 126 rides, and a normal Saturday gets about 52.

![EnRoute dashboard](dashboard/dashboard.png)

## What I learned

Having a solid blueprint before building the ERD saved me a lot of time. I started with the Level-0 diagram and then condensed it into the context diagram. Around that point, I started learning about password hashing and payment tokens, so I broke the first process, customer registration, out into its own Level-1 diagram to show exactly how that data gets handled.

The data flows gave me many of the attributes for the table design. If data was moving through a process, it had to be stored somewhere, so walking through each flow gave me most of the attributes I needed.

I also came away understanding how much the relationships between tables matter. Cardinality and foreign keys determine how everything connects, and they make the business rules enforceable. For example, a ride can't move to Accepted unless it has a driver and a vehicle that driver actually owns.

I also learned a lot more about Python and external libraries, and this project has made me want to get better at Python and become a better coder. That's what led me to the automation part of the project; I wanted to automate some repetitive querying and reporting. I set up a Python script that runs every Monday at 8 AM and reports on the previous week.

I also learned how to use AI as a tool without relying on it for everything, and the different ways it can be used.

## What I found most interesting

The part that stuck with me most was how a database can do its job without ever storing the sensitive data itself. EnRoute never saves a customer's real password or card number.

Passwords are stored as hashes. When someone signs up, the password runs through a one-way function, and only the result gets saved. At login, whatever they type is hashed the same way and compared to what's stored, so the system can verify them without knowing the actual password. The sample data uses bcrypt-style placeholders to show what that looks like.

Cards work in a similar way with payment tokens. The payment processor holds the real card number, and the database only keeps a token that stands in for it, plus the last 4 digits so customers can tell their cards apart. Even if someone got into this database, they'd walk away without a single usable password or card number.

I also found the idea of automation so cool, so I started to dive deeper into that and how to effectively set up automation using Python.

## How I used AI

I used AI (Claude Opus 5.5) in several ways to work faster. The most important was as a teacher. It explained concepts I wasn't comfortable with or hadn't learned yet, and it helped me implement them when I got stuck. The catch is that you have to check what AI gives you against your own knowledge instead of trusting it blindly.

I also used it to help write the tests that enforce the business rules and to generate data I could query for patterns.

For the SQL analysis, I wrote queries myself. AI helped me refine them. Admittedly, a lot of the Python was made by Claude Code, but it gave me the motivation to get better at Python, and I am currently doing that.

## What's in this repo

```
enroute-systems-analysis/
├── .github/workflows/
│   └── tests.yml           # CI: runs all tests against MySQL on every push
├── database/
│   ├── schema.sql          # MySQL schema: 7 tables, keys and business-rule constraints
│   ├── sample_data.sql     # Fictional test data to load after the schema
│   ├── analytics_data.sql  # ~9,000 realistic rides for analytics (generated)
│   └── analysis_queries.sql  # SQL queries behind the key findings
├── python/
│   ├── generate_data.py    # Rebuilds analytics_data.sql (optional)
│   ├── run_reports.py      # Weekly Excel report (runs every Monday)
│   ├── export_dashboard_data.py  # Exports the CSV files for the dashboard
│   ├── connect_test.py     # Quick check that Python can reach the database
│   └── tests/              # pytest suite: database rules, data generator, report
├── dashboard/
│   ├── EnRoute.pbip        # Power BI dashboard (open this one)
│   ├── EnRoute.Report/     # Report page and charts
│   ├── EnRoute.SemanticModel/  # Tables, relationships and measures
│   ├── data/               # CSV files the dashboard reads
│   └── dashboard.png       # Screenshot
├── reports/
│   └── 2026-W49_weekly_report.xlsx   # Example weekly report
├── diagrams/
│   ├── enroute-erd.png
│   ├── enroute-context-diagram.png
│   ├── enroute-dfd-level-0.png
│   └── enroute-dfd-level-1-register-customer.png
├── source/
│   └── enroute-system-diagrams.vsdx   # Editable Visio source for all diagrams
├── requirements.txt        # Python packages
└── .env.example            # Database settings template (copy to .env)
```

## Process modeling (DFDs)

These diagrams show how data moves through EnRoute. I made all of the diagrams in Microsoft Visio.

- **Context diagram:** the whole system as one process, plus the 3 sources/sinks that send data into it and get data back.
- **Level-0 DFD:** breaks that process into the 6 main processes (customer registration, driver registration, login, ride requests, ride assignment and payments) and the 4 data stores they read from and write to.
- **Level-1 DFD (Register Customer):** zooms in on customer registration and walks through it step by step.

![Level-0 DFD](diagrams/enroute-dfd-level-0.png)

## Data model (ERD)

The ERD has 7 entities. Each one has a primary key, and foreign keys connect them, with cardinality rules for how many of one thing can link to another.

- **Customer:** the riders. One customer can have many rides and many saved payment methods (both one-to-many), and email and phone number are unique so the same person can't sign up twice.
- **Employee:** the drivers. Each one has a unique license number, and one driver can register one or more vehicles (one-to-many).
- **Vehicle:** keyed by its 17-character VIN, with a foreign key back to the driver who owns it and a unique license plate.
- **Ride:** the core transaction table. Every ride requires a customer, but the driver and vehicle foreign keys stay null until the ride is accepted. Its status (`Requested`, `Accepted`, `In Progress`, `Completed`, `Canceled`) controls which fields are allowed to be filled in.
- **Rating:** an optional one-to-one with Ride. A ride can have zero or one rating, and the score is limited to 1–5.
- **Payment_Method:** a customer's saved cards, stored as a payment token plus the last 4 digits. The full card number never touches the database.
- **Payment:** a one-to-one with Ride that records the amount, the tip and the payment status (`Pending`, `Completed`, `Refunded`, `Failed`), linked to the payment method that was charged.

![ERD](diagrams/enroute-erd.png)

## Business rules built into the database

The data model was implemented as a 7-table MySQL schema. A lot of the rules live in the schema itself, so bad data gets rejected by the database instead of relying on the app to catch it:

- **No driver, no accepted ride.** A ride that's `Requested` or `Canceled` can't have a driver or vehicle. Once it's `Accepted`, `In Progress` or `Completed`, it has to have both (`chk_ride_driver`).
- **The driver has to actually own the car.** A composite foreign key on `Vin_Number` and `Emp_ID` makes sure every ride uses a real driver and vehicle pair.
- **Only finished rides get a finish time.** `Completed_At` has to be filled in for completed rides and left empty for everything else (`chk_ride_completed_at`).
- **Ratings stay between 1 and 5**, and each ride can only be rated once.
- **One payment per ride.** Its status can only be `Pending`, `Completed`, `Refunded` or `Failed`.
- **No duplicate accounts.** Emails, phone numbers, license numbers, license plates and payment tokens all have to be unique.
- **No raw passwords or card numbers.** Only password hashes, payment tokens and the last 4 digits get stored.
- **The last 4 digits have to be numbers.** `Last_Four_Digits` must be exactly 4 digits from 0 to 9, so values like `abcd` or `12a4` are rejected (`chk_last_four_digits`).

## Sample data

The sample data was generated with Claude (AI), and all of it is fake.

| Table | Rows |
|---|---|
| Customer | 10 |
| Employee (drivers) | 6 |
| Vehicle | 7 |
| Payment_Method | 12 |
| Ride | 25 |
| Rating | 15 |
| Payment | 18 |

It covers rides in every status and a couple of payments that didn't go through. This is to see if all the constraints are working properly.

## Analytics data

The sample data was too small to analyze, so `analytics_data.sql` adds about 9,000 more rides that act like a real ride-sharing app. It only adds rows and doesn't change the schema.

| Table | Rows added |
|---|---|
| Customer | 400 |
| Employee (drivers) | 45 |
| Vehicle | 55 |
| Payment_Method | 572 |
| Ride | 9,086 (June 1 – December 6, 2026) |
| Rating | 5,775 |
| Payment | 8,223 |

Some of the patterns in the data:
- Weekday rush hours (7–9am, 5–7pm), busy Friday and Saturday nights, and early-morning airport trips
- Steady growth (about 8% more rides each month), plus spikes on game and concert days at Bank of America Stadium, Spectrum Center and Truist Field
- A few customers who ride a lot and many who ride now and then, plus full-time and part-time drivers, a few of them rated lower
- Fares based on the distance between real Charlotte locations, higher at busy times
- About 9–10% of rides canceled, about 70% of finished rides rated, and about 45% tipped
- A few payments that failed or were refunded (refunds are more likely after a bad rating)

All of the people, cards and vehicles are fake. If you want to change the data, edit `python/generate_data.py` and run it again. The random seed is fixed, so you get the same file every time:

```bash
python python/generate_data.py
```

## Dashboard

The Power BI dashboard shows the key findings on one page, with a filter for the month. It reads three CSV files that `python/export_dashboard_data.py` pulls from MySQL. Emails, phone numbers, password hashes and payment tokens aren't exported.

To open it:

1. Open `dashboard/EnRoute.pbip` in Power BI Desktop.
2. Go to **Transform data → Edit parameters** and set `DataFolder` to the full path of your `dashboard/data` folder. Keep the `\` at the end.
3. Click **Refresh**.

If the ride data changes, run the export again and refresh:

```bash
python python/export_dashboard_data.py
```

## Weekly report

`python/run_reports.py` makes a weekly Excel report like one a manager might get on Monday morning. Windows Task Scheduler runs it every Monday at 8 AM, and it covers the week before, Monday through Sunday. Rides are counted in the week they were requested.

Each run makes one workbook named after the week number, like `reports/2026-W49_weekly_report.xlsx`. Every sheet is an Excel table you can filter:

| Sheet | What it shows |
|---|---|
| Summary | Rides, completed, canceled, completion and cancellation rates, revenue, tips, average fare and average rating, with this week, last week, % change and quarter to date |
| Daily | Rides, completions, cancellations and revenue for each day |
| Top Drivers | The 10 drivers with the most completed rides, with revenue and average rating |
| Top Customers | The 10 customers who spent the most, with tips and the ratings they gave |
| New Customers | Everyone whose first ride was that week |

For the week of November 30, 2026: 398 rides, 90% completed, $6,371.05 in revenue and 15 new customers.

```bash
python python/run_reports.py                     # last week
python python/run_reports.py --week 2026-11-30   # the week containing any date
```

Each run also adds a line to `reports/report_log.txt`. If something goes wrong, the error gets logged and Task Scheduler shows the run as failed. The ride data stops on December 6, 2026, so any week after that still gets a report, but it's all zeros.

I first built this as a daily report that picked up new rows by ID. Because the data doesn't change, every run came back empty. Switching to dates fixed that and made it possible to re-run any past week.

## Tests

The `python/tests/` folder has a pytest suite (99 tests):

- **Database rules:** these try to insert bad data, like a completed ride with no driver, a rating of 6 or a duplicate email, and make sure MySQL rejects it.
- **Data generator:** these make sure the generated data follows the schema rules and that patterns like rush hours and monthly growth actually show up.
- **Weekly report:** these check the dates, the numbers, empty weeks and the Excel file itself.

The database tests run inside a transaction that gets rolled back, so they never change your data.

On every push, GitHub Actions starts a MySQL 8.0 container, loads the three SQL files and runs all 99 tests. The workflow is in [`.github/workflows/tests.yml`](.github/workflows/tests.yml).

```bash
pytest python/tests
```

## How to run it

You'll need MySQL 8.0.16 or newer. Older versions don't enforce `CHECK` constraints.

Load the three files in this order:

```bash
mysql -u <user> -p < database/schema.sql
mysql -u <user> -p < database/sample_data.sql
mysql -u <user> -p < database/analytics_data.sql
```

In MySQL Workbench, open each file (**File → Open SQL Script**) and run it (lightning bolt icon), in the same order. You can skip `analytics_data.sql` if you only want the small sample data.

`analytics_data.sql` loads in a single transaction. If anything fails, nothing gets added. Running it a second time fails on duplicate IDs instead of loading the data twice.

Heads up: `schema.sql` drops and recreates the `enroute` database, so run it on a test server.

### Python setup

The report, the tests and the data generator need Python 3 and the packages in `requirements.txt`:

```bash
python -m venv .venv
.venv\Scripts\activate          # Windows (macOS/Linux: source .venv/bin/activate)
pip install -r requirements.txt
```

Copy `.env.example` to `.env` and fill in your MySQL details. `.env` is gitignored, so your password stays off GitHub. To check that Python can reach the database:

```bash
python python/connect_test.py
```

To check that everything loaded, this pulls every completed ride with its customer, driver, fare and rating:

```sql
USE enroute;

SELECT r.Ride_ID,
       CONCAT(c.Cust_FName, ' ', c.Cust_LName) AS customer,
       CONCAT(e.Emp_FName, ' ', e.Emp_LName)   AS driver,
       r.Fare,
       rt.Score
FROM Ride r
JOIN Customer c      ON c.Cust_ID = r.Cust_ID
JOIN Employee e      ON e.Emp_ID  = r.Emp_ID
LEFT JOIN Rating rt  ON rt.Ride_ID = r.Ride_ID
WHERE r.Ride_Status = 'Completed'
ORDER BY r.Ride_ID;
```

## Tools

MySQL · Power BI · Microsoft Visio · ERD and DFD modeling · Python · pandas · SQLAlchemy · openpyxl · pytest · Windows Task Scheduler · Claude (AI)
