"""Generate realistic ride-sharing data for analytics: database/analytics_data.sql

The output loads AFTER database/schema.sql and database/sample_data.sql and
only adds rows; it never changes the schema. All people, cards and vehicles
are fictional. Locations are real Charlotte places with approximate
coordinates, used to work out trip distances and fares.

Run it from the project root:
    .venv/Scripts/python python/generate_data.py

The random seed is fixed, so every run writes exactly the same file.
"""
import math
import random
from datetime import date, datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

SEED = 20261207
OUTPUT = Path(__file__).resolve().parents[1] / "database" / "analytics_data.sql"

FIRST_DAY = date(2026, 6, 1)
LAST_DAY = date(2026, 12, 6)
NOW = datetime(2026, 12, 6, 23, 30)   # the "snapshot" moment: rides still running are live

# First IDs after the rows in sample_data.sql.
FIRST_ID = {"customer": 11, "employee": 7, "payment_method": 13,
            "ride": 26, "rating": 16, "payment": 19}

N_CUSTOMERS = 400
N_DRIVERS = 45
N_SECOND_CARS = 10
TARGET_RIDES = 7600          # before event-day extras (~1,500 more)
MONTHLY_GROWTH = 0.06

# Pricing (spec): base + per mile + per minute, times surge, with a minimum.
BASE_FARE, PER_MILE, PER_MINUTE, MIN_FARE = 2.50, 1.10, 0.25, Decimal("7.00")

# --- Places: (name and address, latitude, longitude, popularity, kind) ---------
PLACES = [
    ("Charlotte Douglas International Airport, 5501 Josh Birmingham Pkwy", 35.2140, -80.9431, 10, "airport"),
    ("UNC Charlotte Student Union, 9201 University City Blvd", 35.3087, -80.7337, 8, "campus"),
    ("Charlotte Transit Center, 310 E Trade St", 35.2263, -80.8401, 5, "uptown"),
    ("Epicentre, 210 E Trade St", 35.2268, -80.8430, 4, "nightlife"),
    ("Spectrum Center, 333 E Trade St", 35.2251, -80.8392, 3, "venue"),
    ("Bank of America Stadium, 800 S Mint St", 35.2258, -80.8528, 2, "venue"),
    ("Truist Field, 324 S Mint St", 35.2283, -80.8488, 1, "venue"),
    ("Romare Bearden Park, 300 S Church St", 35.2268, -80.8475, 2, "uptown"),
    ("Atherton Mill, 2000 South Blvd", 35.2105, -80.8592, 4, "nightlife"),
    ("NoDa Brewing Company, 2921 N Tryon St", 35.2512, -80.8111, 4, "nightlife"),
    ("Optimist Hall, 1115 N Brevard St", 35.2346, -80.8285, 4, "nightlife"),
    ("Plaza Midwood, 1517 Central Ave", 35.2208, -80.8124, 3, "nightlife"),
    ("Camp North End, 1824 Statesville Ave", 35.2484, -80.8350, 2, "leisure"),
    ("Freedom Park, 1900 East Blvd", 35.1951, -80.8429, 2, "leisure"),
    ("SouthPark Mall, 4400 Sharon Rd", 35.1530, -80.8326, 4, "shopping"),
    ("Northlake Mall, 6801 Northlake Mall Dr", 35.3530, -80.8540, 2, "shopping"),
    ("Concord Mills, 8111 Concord Mills Blvd", 35.3664, -80.7240, 2, "shopping"),
    ("Ballantyne Village, 14825 Ballantyne Village Way", 35.0527, -80.8494, 2, "shopping"),
    ("University Place, 8910 JW Clay Blvd", 35.3108, -80.7427, 3, "campus"),
    ("Central Piedmont Community College, 1201 Elizabeth Ave", 35.2176, -80.8295, 2, "campus"),
    ("Queens University of Charlotte, 1900 Selwyn Ave", 35.1890, -80.8345, 2, "campus"),
    ("Atrium Health Carolinas Medical Center, 1000 Blythe Blvd", 35.2051, -80.8390, 4, "medical"),
    ("Novant Health Presbyterian Medical Center, 200 Hawthorne Ln", 35.2161, -80.8288, 2, "medical"),
    ("Charlotte Amtrak Station, 1914 N Tryon St", 35.2410, -80.8230, 1, "transit"),
    ("Carowinds, 14523 Carowinds Blvd", 35.1046, -80.9418, 1, "leisure"),
]
VENUE = {p[0].split(",")[0]: p for p in PLACES}

# Event days: (date, venue, start hour, end hour). Fictional schedule.
EVENTS = [
    (date(2026, 6, 13), "Truist Field", 19, 22), (date(2026, 6, 20), "Spectrum Center", 20, 23),
    (date(2026, 7, 4), "Truist Field", 19, 22), (date(2026, 7, 18), "Spectrum Center", 20, 23),
    (date(2026, 8, 8), "Spectrum Center", 20, 23), (date(2026, 8, 22), "Truist Field", 19, 22),
    (date(2026, 9, 13), "Bank of America Stadium", 13, 16), (date(2026, 9, 19), "Spectrum Center", 20, 23),
    (date(2026, 9, 27), "Bank of America Stadium", 13, 16), (date(2026, 10, 11), "Bank of America Stadium", 13, 16),
    (date(2026, 10, 24), "Spectrum Center", 19, 22), (date(2026, 10, 25), "Bank of America Stadium", 13, 16),
    (date(2026, 10, 30), "Spectrum Center", 19, 22), (date(2026, 11, 7), "Spectrum Center", 19, 22),
    (date(2026, 11, 14), "Spectrum Center", 19, 22), (date(2026, 11, 15), "Bank of America Stadium", 13, 16),
    (date(2026, 11, 21), "Spectrum Center", 19, 22), (date(2026, 11, 29), "Bank of America Stadium", 20, 23),
    (date(2026, 12, 5), "Spectrum Center", 19, 22),
]

# --- Demand shape ----------------------------------------------------------------
#                0    1    2    3    4    5    6    7    8    9   10   11   12   13   14   15   16   17   18   19   20   21   22   23
WEEKDAY_HOURS = [.40, .25, .15, .10, .15, .50, 1.2, 2.2, 2.4, 1.4, 1.0, 1.1, 1.3, 1.1, 1.0, 1.2, 1.7, 2.4, 2.3, 1.6, 1.3, 1.2, 1.0, .70]
WEEKEND_HOURS = [1.6, 1.5, 1.3, .60, .25, .30, .40, .60, .80, 1.0, 1.2, 1.4, 1.5, 1.4, 1.3, 1.3, 1.4, 1.6, 1.8, 1.9, 1.9, 2.0, 2.1, 1.9]
DAY_FACTOR = [0.85, 0.85, 0.90, 1.00, 1.30, 1.35, 0.95]   # Mon..Sun

FIRST_NAMES = [
    "James", "Olivia", "Noah", "Emma", "Liam", "Ava", "Elijah", "Sophia", "Mateo", "Isabella", "Lucas", "Mia",
    "Mason", "Amelia", "Ethan", "Harper", "Aiden", "Evelyn", "Jackson", "Abigail", "Sebastian", "Emily", "Caleb",
    "Ella", "Isaiah", "Chloe", "Jayden", "Madison", "Andre", "Layla", "Darius", "Nia", "Malik", "Imani", "Jamal",
    "Keisha", "Carlos", "Valentina", "Diego", "Camila", "Jose", "Lucia", "Wei", "Mei", "Arjun", "Ananya", "Raj",
    "Divya", "Minh", "Linh", "Omar", "Fatima", "Yusuf", "Leila", "Connor", "Brianna", "Tristan", "Savannah",
    "Wyatt", "Kayla", "DeShawn", "Tiana", "Hunter", "Morgan", "Jordan", "Taylor", "Riley", "Avery",
]
LAST_NAMES = [
    "Smith", "Johnson", "Williams", "Brown", "Jones", "Garcia", "Miller", "Davis", "Rodriguez", "Martinez",
    "Hernandez", "Lopez", "Gonzalez", "Wilson", "Anderson", "Thomas", "Taylor", "Moore", "Jackson", "Martin",
    "Lee", "Perez", "Harris", "Clark", "Lewis", "Robinson", "Walker", "Young", "Allen", "King", "Wright",
    "Scott", "Green", "Baker", "Adams", "Nelson", "Hill", "Campbell", "Mitchell", "Carter", "Roberts", "Turner",
    "Phillips", "Evans", "Collins", "Stewart", "Morris", "Murphy", "Cook", "Rogers", "Price", "Bennett",
    "Patel", "Shah", "Nguyen", "Tran", "Chen", "Wang", "Kim", "Park", "Ali", "Hassan", "O'Neal", "O'Connor",
    "McDaniel", "Simmons", "Foster", "Bryant", "Hayes", "Graham",
]
CARS = [  # (make, model, popularity)
    ("Toyota", "Camry", 12), ("Toyota", "Corolla", 8), ("Toyota", "RAV4", 8), ("Toyota", "Prius", 6),
    ("Honda", "Accord", 9), ("Honda", "Civic", 7), ("Honda", "CR-V", 7), ("Nissan", "Altima", 7),
    ("Nissan", "Sentra", 5), ("Nissan", "Rogue", 5), ("Hyundai", "Elantra", 5), ("Hyundai", "Sonata", 5),
    ("Hyundai", "Tucson", 4), ("Kia", "K5", 4), ("Kia", "Sorento", 3), ("Tesla", "Model 3", 4),
    ("Tesla", "Model Y", 4), ("Ford", "Escape", 3), ("Chevrolet", "Malibu", 3), ("Chevrolet", "Equinox", 3),
]
CARD_TYPES = [("Visa", 50), ("Mastercard", 28), ("American Express", 12), ("Discover", 10)]
VIN_CHARS = "ABCDEFGHJKLMNPRSTUVWXYZ0123456789"   # VINs never use I, O or Q
LETTERS = "ABCDEFGHJKLMNPRSTUVWXYZ"


def fare(distance_mi: float, minutes: float, surge: float) -> Decimal:
    """Fare in dollars: (base + per mile + per minute) x surge, never below the minimum."""
    raw = (BASE_FARE + PER_MILE * distance_mi + PER_MINUTE * minutes) * surge
    amount = Decimal(f"{raw:.6f}").quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    return max(amount, MIN_FARE)


def road_miles(a, b) -> float:
    """Straight-line distance between two places, times 1.3 for real roads."""
    lat1, lon1, lat2, lon2 = map(math.radians, (a[1], a[2], b[1], b[2]))
    h = math.sin((lat2 - lat1) / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin((lon2 - lon1) / 2) ** 2
    return 3958.8 * 2 * math.asin(math.sqrt(h)) * 1.3


def money(x: float) -> Decimal:
    return Decimal(f"{x:.6f}").quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def password_hash(kind: str, n: int) -> str:
    return f"$2b$12$genhash{kind}{n:05d}placeholder".ljust(60, "x")


class _Unique:
    """Hands out random values, never the same one twice."""

    def __init__(self, rng, make):
        self.rng, self.make, self.used = rng, make, set()

    def __call__(self):
        while True:
            value = self.make(self.rng)
            if value not in self.used:
                self.used.add(value)
                return value


def _hour_weights(day: date):
    dow = day.weekday()
    if dow == 4:                                   # Friday: workday, then a night out
        return WEEKDAY_HOURS[:17] + WEEKEND_HOURS[17:]
    if dow >= 5:
        return WEEKEND_HOURS
    return WEEKDAY_HOURS


def _people(rng, count, first_id, kind):
    phone = _Unique(rng, lambda r: f"{r.choice(['704', '980'])}-555-{r.randint(1000, 9999)}")
    rows = []
    for i in range(count):
        n = first_id + i
        first, last = rng.choice(FIRST_NAMES), rng.choice(LAST_NAMES)
        email = f"{first}.{last}{n}@example.com".lower().replace("'", "")
        rows.append((n, first, last, email, phone(), password_hash(kind, n)))
    return rows


def build_dataset(seed: int = SEED) -> dict:
    rng = random.Random(seed)
    days = [FIRST_DAY + timedelta(d) for d in range((LAST_DAY - FIRST_DAY).days + 1)]

    # --- Customers: some already signed up, the rest join over time (growth). ---
    customers, cust_info = [], []
    for n, first, last, email, phone, pw in _people(rng, N_CUSTOMERS, FIRST_ID["customer"], "cust"):
        customers.append({"Cust_ID": n, "Cust_FName": first, "Cust_LName": last,
                          "Cust_Email": email, "Phone_Num": phone, "Password_Hash": pw})
        joined = FIRST_DAY if rng.random() < 0.35 else days[int(len(days) * rng.random() ** 0.8)]
        cust_info.append({"id": n, "joined": joined, "weight": rng.lognormvariate(0, 1.1)})

    # --- Payment methods: 1-3 cards each; the first card is the usual one. ---
    payment_methods, cards_of = [], {}
    pm_id = FIRST_ID["payment_method"]
    types, type_w = zip(*CARD_TYPES)
    for c in cust_info:
        cards_of[c["id"]] = []
        for _ in range(rng.choices([1, 2, 3], [60, 30, 10])[0]):
            payment_methods.append({"Payment_Method_ID": pm_id, "Cust_ID": c["id"],
                                    "Card_Type": rng.choices(types, type_w)[0],
                                    "Last_Four_Digits": f"{rng.randint(0, 9999):04d}",
                                    "Payment_Token": f"tok_gen_{pm_id:06d}"})
            cards_of[c["id"]].append(pm_id)
            pm_id += 1

    # --- Drivers: full-time and part-time, each with a steady quality level. ---
    licence = _Unique(rng, lambda r: f"NC-G{r.randint(1000000, 9999999)}")
    employees, drivers = [], []
    for n, first, last, email, phone, pw in _people(rng, N_DRIVERS, FIRST_ID["employee"], "emp"):
        employees.append({"Emp_Id": n, "Emp_FName": first, "Emp_LName": last, "Emp_Email": email,
                          "Phone_Num": phone, "Password_Hash": pw, "License_Number": licence()})
        full_time = rng.random() < 0.4
        quality = 3.8 if rng.random() < 0.1 else min(4.95, rng.gauss(4.65, 0.15))
        drivers.append({"id": n, "full_time": full_time, "quality": quality, "cars": [],
                        "weight": rng.uniform(3, 5) if full_time else rng.uniform(0.5, 1.5),
                        "joined": FIRST_DAY if rng.random() < 0.75 else rng.choice(days[:150])})

    # --- Vehicles: one per driver, a few drivers have a second car. ---
    vin = _Unique(rng, lambda r: "GEN" + "".join(r.choice(VIN_CHARS) for _ in range(14)))
    plate = _Unique(rng, lambda r: "NC-G" + "".join(r.choice(LETTERS) for _ in range(2)) + f"{r.randint(0, 9999):04d}")
    makes, car_w = [(m, mo) for m, mo, _ in CARS], [w for *_, w in CARS]
    vehicles = []
    for d in drivers + rng.sample(drivers, N_SECOND_CARS):
        make, model = rng.choices(makes, car_w)[0]
        v = vin()
        vehicles.append({"Vin_Number": v, "Emp_Id": d["id"], "Make": make, "Model": model,
                         "License_Plate": plate()})
        d["cars"].append(v)

    # --- How many rides each day: weekday pattern, monthly growth, noise. ---
    raw = [DAY_FACTOR[d.weekday()] * (1 + MONTHLY_GROWTH) ** ((d - FIRST_DAY).days / 30.4) for d in days]
    scale = TARGET_RIDES / sum(raw)
    events = {e[0]: e for e in EVENTS}

    requests = []   # (requested_at, pickup, dropoff, event_surge)
    place_w = [p[3] for p in PLACES]
    for day, r in zip(days, raw):
        lam = r * scale
        hours = _hour_weights(day)
        for _ in range(max(0, round(rng.gauss(lam, math.sqrt(lam))))):
            hour = rng.choices(range(24), hours)[0]
            when = datetime(day.year, day.month, day.day, hour, rng.randrange(60))
            pick = _pick_place(rng, hour, place_w)
            drop = _pick_place(rng, hour, place_w, exclude=pick, dropoff=True)
            requests.append((when, pick, drop, 0.0))
        if day in events:                          # extra rides to and from the event
            _, name, start, end = events[day]
            venue = VENUE[name]
            for _ in range(rng.randint(25, 45)):
                when = datetime(day.year, day.month, day.day, start - rng.choice([1, 2]), rng.randrange(60))
                requests.append((when, _pick_place(rng, when.hour, place_w, exclude=venue), venue, 0.0))
            for _ in range(rng.randint(30, 55)):
                when = datetime(day.year, day.month, day.day, end) + timedelta(minutes=rng.randrange(75))
                requests.append((when, venue, _pick_place(rng, when.hour, place_w, exclude=venue),
                                 rng.uniform(0.5, 1.2)))

    requests = [r for r in requests if r[0] <= NOW]
    requests.sort(key=lambda r: r[0])

    # Customers who have joined by each day, with cumulative weights for fast picks.
    by_day = {}
    for day in days:
        pool = [c for c in cust_info if c["joined"] <= day]
        total, cum = 0.0, []
        for c in pool:
            total += c["weight"]
            cum.append(total)
        by_day[day] = (pool, cum)

    rides, ratings, payments = [], [], []
    ride_id, rating_id, pay_id = FIRST_ID["ride"], FIRST_ID["rating"], FIRST_ID["payment"]
    for when, pick, drop, event_surge in requests:
        pool, cum = by_day[when.date()]
        cust = rng.choices(pool, cum_weights=cum)[0]
        hour, weekend = when.hour, when.weekday() >= 5
        rush = not weekend and hour in (7, 8, 17, 18)
        late = hour in (22, 23, 0, 1, 2) and when.weekday() in (4, 5, 6) or (weekend and hour < 3)

        miles = max(0.6, road_miles(pick, drop) * rng.uniform(0.95, 1.15))
        mph = 17 if rush else 31 if hour < 6 or hour >= 22 else 24
        drive_min = miles / mph * 60 + rng.uniform(1, 4)

        surge = 1.0
        if rush and rng.random() < 0.55:
            surge = rng.uniform(1.1, 1.6)
        elif late and rng.random() < 0.6:
            surge = rng.uniform(1.2, 2.0)
        surge = min(2.5, surge + event_surge)
        price = fare(miles, drive_min, surge)

        cancel_p = 0.075 + (0.03 if rush else 0) + (0.05 if late else 0) + (0.04 if surge >= 1.5 else 0)
        match_min = rng.uniform(0.5, 4 if rush or late else 2.5)
        pickup_min = rng.uniform(3, 12 if rush or event_surge else 8)
        accepted_at = when + timedelta(minutes=match_min)
        picked_up_at = accepted_at + timedelta(minutes=pickup_min)
        done_at = (picked_up_at + timedelta(minutes=drive_min)).replace(second=0, microsecond=0)
        if done_at <= when:
            done_at = when + timedelta(minutes=1)

        ride = {"Ride_ID": ride_id, "Cust_ID": cust["id"], "Emp_Id": None, "Vin_Number": None,
                "Fare": price, "Pick_Up_Location": pick[0], "Drop_Off_Location": drop[0],
                "Ride_Status": "Completed", "Requested_At": when, "Completed_At": None}

        if rng.random() < cancel_p:
            ride["Ride_Status"] = "Canceled"
        elif NOW < accepted_at:
            ride["Ride_Status"] = "Requested"
        else:
            driver = _pick_driver(rng, drivers, when)
            ride["Emp_Id"] = driver["id"]
            ride["Vin_Number"] = driver["cars"][0] if rng.random() < 0.8 else rng.choice(driver["cars"])
            if NOW < picked_up_at:
                ride["Ride_Status"] = "Accepted"
            elif NOW < done_at:
                ride["Ride_Status"] = "In Progress"
            else:
                ride["Completed_At"] = done_at
                score = _rate(rng, driver, drive_min)
                if score is not None:
                    ratings.append({"Rating_ID": rating_id, "Ride_ID": ride_id, "Score": score})
                    rating_id += 1
                payments.append(_payment(rng, pay_id, ride, cards_of[cust["id"]], score, late, drop))
                pay_id += 1
        rides.append(ride)
        ride_id += 1

    return {"customer": customers, "employee": employees, "vehicle": vehicles,
            "payment_method": payment_methods, "ride": rides, "rating": ratings, "payment": payments}


def _pick_place(rng, hour, weights, exclude=None, dropoff=False):
    """A pickup or drop-off spot; the airport is busier early, nightlife late."""
    adjusted = []
    for place, w in zip(PLACES, weights):
        if place is exclude:
            w = 0
        elif place[4] == "airport" and (4 <= hour <= 7 if not dropoff else 15 <= hour <= 20):
            w *= 2.5
        elif place[4] == "nightlife" and (hour >= 21 or hour <= 2):
            w *= 3 if not dropoff else 1.5
        elif place[4] in ("campus", "medical") and 7 <= hour <= 9:
            w *= 2 if dropoff else 1
        adjusted.append(w)
    return rng.choices(PLACES, adjusted)[0]


def _pick_driver(rng, drivers, when):
    """Full-timers drive the most; part-timers favour evenings and weekends."""
    evening_or_weekend = when.hour >= 17 or when.weekday() >= 5
    weights = []
    for d in drivers:
        if d["joined"] > when.date():
            weights.append(0)
        elif d["full_time"]:
            weights.append(d["weight"])
        else:
            weights.append(d["weight"] * (1.6 if evening_or_weekend else 0.5))
    return rng.choices(drivers, weights)[0]


def _rate(rng, driver, drive_min):
    """About 70% of finished rides get rated; long trips rate a bit lower."""
    if rng.random() > 0.70:
        return None
    if rng.random() < 0.025:                       # the occasional bad experience
        return rng.choice([1, 1, 2])
    mean = driver["quality"] - (0.3 if drive_min > 35 else 0)
    return max(1, min(5, round(rng.gauss(mean, 0.55))))


def _payment(rng, pay_id, ride, cards, score, late, drop):
    card = cards[0] if rng.random() < 0.8 or len(cards) == 1 else rng.choice(cards[1:])
    processed = ride["Completed_At"] + timedelta(seconds=rng.randint(30, 120))
    if NOW - ride["Completed_At"] < timedelta(minutes=10):
        status = "Pending"
    else:
        refund_p = 0.20 if score is not None and score <= 2 else 0.015
        roll = rng.random()
        status = "Refunded" if roll < refund_p else "Failed" if roll < refund_p + 0.02 else "Completed"

    tip = None
    if status in ("Completed", "Pending"):
        tip_p = {None: 0.40, 5: 0.60, 4: 0.40, 3: 0.12}.get(score, 0.04)
        tip_p += 0.10 if late or drop[4] == "airport" else 0
        if rng.random() < tip_p:
            fare_f = float(ride["Fare"])
            tip = money(fare_f * rng.choice([0.10, 0.15, 0.15, 0.18, 0.20, 0.20, 0.25])
                        if rng.random() < 0.7 else rng.choice([1, 2, 2, 3, 5]))
    return {"Payment_ID": pay_id, "Payment_Method_ID": card, "Ride_ID": ride["Ride_ID"],
            "Amount": ride["Fare"], "Payment_Status": status, "Tip": tip, "Processed_At": processed}


# --- SQL output -------------------------------------------------------------------
TABLES = [("customer", "Customer"), ("employee", "Employee"), ("vehicle", "Vehicle"),
          ("payment_method", "Payment_Method"), ("ride", "Ride"), ("rating", "Rating"),
          ("payment", "Payment")]
BATCH = 500


def _sql_value(v) -> str:
    if v is None:
        return "NULL"
    if isinstance(v, datetime):
        return f"'{v:%Y-%m-%d %H:%M:%S}'"
    if isinstance(v, (int, Decimal)):
        return str(v)
    return "'" + str(v).replace("\\", "\\\\").replace("'", "''") + "'"


def to_sql(data: dict) -> str:
    out = [
        "-- EnRoute analytics data (generated by python/generate_data.py; do not edit by hand)",
        "-- Load AFTER database/schema.sql and database/sample_data.sql.",
        "-- All people, emails, phone numbers, license numbers, VINs, plates, card digits",
        "-- and tokens are fictional. Locations are real Charlotte places.",
        "-- Everything loads in one transaction: if any row fails, nothing is added.",
        "",
        "USE enroute;",
        "START TRANSACTION;",
        "",
    ]
    for key, table in TABLES:
        rows = data.get(key)
        if not rows:
            continue
        cols = list(rows[0])
        for i in range(0, len(rows), BATCH):
            out.append(f"INSERT INTO {table} ({', '.join(cols)}) VALUES")
            chunk = rows[i:i + BATCH]
            out.append(",\n".join("  (" + ", ".join(_sql_value(r[c]) for c in cols) + ")" for r in chunk) + ";")
            out.append("")
    out.append("COMMIT;")
    return "\n".join(out) + "\n"


def main():
    data = build_dataset()
    OUTPUT.write_text(to_sql(data), encoding="utf-8", newline="\n")
    print(f"Wrote {OUTPUT}")
    for key, table in TABLES:
        print(f"  {table:<15} {len(data[key]):>6} rows")


if __name__ == "__main__":
    main()
