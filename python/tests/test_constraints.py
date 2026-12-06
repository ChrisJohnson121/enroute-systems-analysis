"""Tests that the business rules in database/schema.sql are enforced.

For each rule there are tests showing valid data is accepted and bad data is
rejected with the expected MySQL error. Nothing is saved: conftest.py rolls
back every test.
"""
import pytest
from sqlalchemy import text

from conftest import (BAD_ENUM, CHECK_FAILED, DUPLICATE_KEY, FOREIGN_KEY,
                      NOT_NULL, expect_error, run)


# ---------------------------------------------------------------- setup
def test_mysql_version_enforces_check_constraints(conn):
    """CHECK constraints are only enforced from MySQL 8.0.16 onwards."""
    version = run(conn, "SELECT VERSION()").scalar()
    major, minor, patch = (int(p) for p in version.split("-")[0].split(".")[:3])
    assert (major, minor, patch) >= (8, 0, 16), version


def test_strict_mode_is_on(conn):
    """Without strict mode, bad ENUM values become '' instead of erroring."""
    mode = run(conn, "SELECT @@sql_mode").scalar()
    assert "STRICT_TRANS_TABLES" in mode or "STRICT_ALL_TABLES" in mode


# ------------------------------------------- Rule: no driver, no accepted ride
@pytest.mark.parametrize("status", ["Requested", "Canceled"])
def test_unassigned_status_without_driver_is_allowed(make_ride, status):
    assert make_ride(status, emp=None, vin=None)


@pytest.mark.parametrize("status", ["Accepted", "In Progress", "Completed"])
def test_assigned_status_with_driver_and_vehicle_is_allowed(make_ride, status):
    assert make_ride(status)


@pytest.mark.parametrize("status", ["Accepted", "In Progress", "Completed"])
@pytest.mark.parametrize("emp,vin", [(None, None), ("d1", None), (None, "v1")],
                         ids=["no-driver-no-car", "driver-only", "car-only"])
def test_assigned_status_needs_driver_and_vehicle(conn, make_ride, status, emp, vin):
    with pytest.raises(Exception) as exc:
        make_ride(status, emp=emp, vin=vin)
    assert exc.value.orig.args[0] == CHECK_FAILED


@pytest.mark.parametrize("status", ["Requested", "Canceled"])
def test_unassigned_status_cannot_have_driver(make_ride, status):
    with pytest.raises(Exception) as exc:
        make_ride(status)
    assert exc.value.orig.args[0] == CHECK_FAILED


def test_cannot_update_ride_to_accepted_without_driver(conn, make_ride):
    ride = make_ride("Requested", emp=None, vin=None)
    expect_error(conn, CHECK_FAILED,
                 "UPDATE Ride SET Ride_Status = 'Accepted' WHERE Ride_ID = :r", r=ride)


def test_accepting_a_ride_with_driver_and_vehicle_works(conn, ids, make_ride):
    ride = make_ride("Requested", emp=None, vin=None)
    run(conn, """UPDATE Ride SET Ride_Status = 'Accepted', Emp_Id = :e, Vin_Number = :v
                 WHERE Ride_ID = :r""", e=ids["drivers"][0], v=ids["vins"][0], r=ride)
    assert run(conn, "SELECT Ride_Status FROM Ride WHERE Ride_ID = :r",
               r=ride).scalar() == "Accepted"


# ------------------------------------- Rule: the driver has to own the car
def test_driver_cannot_use_another_drivers_vehicle(ids, make_ride):
    with pytest.raises(Exception) as exc:
        make_ride("Accepted", emp=ids["drivers"][0], vin=ids["vins"][1])
    assert exc.value.orig.args[0] == FOREIGN_KEY


def test_ride_vehicle_must_exist(ids, make_ride):
    with pytest.raises(Exception) as exc:
        make_ride("Accepted", vin="NOSUCHVIN00000000")
    assert exc.value.orig.args[0] == FOREIGN_KEY


def test_ride_customer_must_exist(conn):
    expect_error(conn, FOREIGN_KEY, """
        INSERT INTO Ride (Cust_ID, Fare, Pick_Up_Location, Drop_Off_Location)
        VALUES (-1, 10.00, 'A', 'B')""")


def test_ride_requires_customer(conn):
    expect_error(conn, NOT_NULL, """
        INSERT INTO Ride (Cust_ID, Fare, Pick_Up_Location, Drop_Off_Location)
        VALUES (NULL, 10.00, 'A', 'B')""")


def test_vehicle_driver_must_exist(conn):
    expect_error(conn, FOREIGN_KEY, """
        INSERT INTO Vehicle (Vin_Number, Emp_Id, Make, Model, License_Plate)
        VALUES ('TESTVIN0000000099', -1, 'X', 'Y', 'TEST-PLT-99')""")


# ------------------------------- Rule: only finished rides get a finish time
def test_completed_ride_needs_completed_at(make_ride):
    with pytest.raises(Exception) as exc:
        make_ride("Completed", completed_at=None)
    assert exc.value.orig.args[0] == CHECK_FAILED


@pytest.mark.parametrize("status,emp,vin", [
    ("Requested", None, None), ("Canceled", None, None),
    ("Accepted", "d1", "v1"), ("In Progress", "d1", "v1"),
])
def test_unfinished_ride_cannot_have_completed_at(make_ride, status, emp, vin):
    with pytest.raises(Exception) as exc:
        make_ride(status, emp=emp, vin=vin, completed_at="2026-11-01 10:30:00")
    assert exc.value.orig.args[0] == CHECK_FAILED


def test_ride_status_must_be_valid(make_ride):
    with pytest.raises(Exception) as exc:
        make_ride("Lost", emp=None, vin=None)
    assert exc.value.orig.args[0] == BAD_ENUM


# ------------------------------------------- Rule: ratings 1-5, once per ride
@pytest.mark.parametrize("score", [1, 3, 5])
def test_valid_rating_score_is_allowed(conn, make_ride, score):
    ride = make_ride()
    run(conn, "INSERT INTO Rating (Ride_ID, Score) VALUES (:r, :s)", r=ride, s=score)


@pytest.mark.parametrize("score", [0, 6, -1])
def test_rating_score_out_of_range_is_rejected(conn, make_ride, score):
    ride = make_ride()
    expect_error(conn, CHECK_FAILED,
                 "INSERT INTO Rating (Ride_ID, Score) VALUES (:r, :s)", r=ride, s=score)


def test_ride_can_only_be_rated_once(conn, make_ride):
    ride = make_ride()
    run(conn, "INSERT INTO Rating (Ride_ID, Score) VALUES (:r, 4)", r=ride)
    expect_error(conn, DUPLICATE_KEY,
                 "INSERT INTO Rating (Ride_ID, Score) VALUES (:r, 5)", r=ride)


def test_rating_ride_must_exist(conn):
    expect_error(conn, FOREIGN_KEY, "INSERT INTO Rating (Ride_ID, Score) VALUES (-1, 5)")


# ------------------------------------------------ Rule: one payment per ride
PAYMENT_SQL = """
    INSERT INTO Payment (Payment_Method_ID, Ride_ID, Amount, Payment_Status, Tip, Processed_At)
    VALUES (:pm, :r, 20.00, :s, 2.00, '2026-11-01 10:21:00')"""


@pytest.mark.parametrize("status", ["Pending", "Completed", "Refunded", "Failed"])
def test_valid_payment_status_is_allowed(conn, ids, make_ride, status):
    run(conn, PAYMENT_SQL, pm=ids["pm"], r=make_ride(), s=status)


def test_payment_status_must_be_valid(conn, ids, make_ride):
    expect_error(conn, BAD_ENUM, PAYMENT_SQL, pm=ids["pm"], r=make_ride(), s="Disputed")


def test_ride_can_only_have_one_payment(conn, ids, make_ride):
    ride = make_ride()
    run(conn, PAYMENT_SQL, pm=ids["pm"], r=ride, s="Completed")
    expect_error(conn, DUPLICATE_KEY, PAYMENT_SQL, pm=ids["pm"], r=ride, s="Completed")


def test_payment_method_must_exist(conn, make_ride):
    expect_error(conn, FOREIGN_KEY, PAYMENT_SQL, pm=-1, r=make_ride(), s="Pending")


def test_payment_ride_must_exist(conn, ids):
    expect_error(conn, FOREIGN_KEY, PAYMENT_SQL, pm=ids["pm"], r=-1, s="Pending")


def test_payment_method_customer_must_exist(conn):
    expect_error(conn, FOREIGN_KEY, """
        INSERT INTO Payment_Method (Cust_ID, Card_Type, Last_Four_Digits, Payment_Token)
        VALUES (-1, 'Visa', '9999', 'tok_pytest_orphan')""")


# --------------------------------------- Rule: last four digits are numbers only
LAST_FOUR_SQL = """
    INSERT INTO Payment_Method (Cust_ID, Card_Type, Last_Four_Digits, Payment_Token)
    VALUES (:c, 'Visa', :d, 'tok_pytest_last4')"""


@pytest.mark.parametrize("digits", ["0000", "4242", "9999"])
def test_numeric_last_four_digits_are_allowed(conn, ids, digits):
    run(conn, LAST_FOUR_SQL, c=ids["cust"], d=digits)


@pytest.mark.parametrize("digits", ["abcd", "12a4", "12 4", "-123", "123", "12.4"])
def test_non_numeric_last_four_digits_are_rejected(conn, ids, digits):
    expect_error(conn, CHECK_FAILED, LAST_FOUR_SQL, c=ids["cust"], d=digits)


# ------------------------------------------------- Rule: no duplicate accounts
@pytest.mark.parametrize("column", ["Cust_Email", "Phone_Num"])
def test_customer_email_and_phone_are_unique(conn, ids, column):
    email, phone = "dupe.check@example.test", "000-555-9999"
    existing = run(conn, f"SELECT {column} FROM Customer WHERE Cust_ID = :c",
                   c=ids["cust"]).scalar()
    if column == "Cust_Email":
        email = existing
    else:
        phone = existing
    expect_error(conn, DUPLICATE_KEY, """
        INSERT INTO Customer (Cust_FName, Cust_LName, Cust_Email, Phone_Num, Password_Hash)
        VALUES ('Dup', 'Licate', :e, :p, 'hash')""", e=email, p=phone)


@pytest.mark.parametrize("column", ["Emp_Email", "Phone_Num", "License_Number"])
def test_employee_email_phone_license_are_unique(conn, ids, column):
    values = {"Emp_Email": "dupe.driver@example.test",
              "Phone_Num": "000-555-9998", "License_Number": "TEST-LIC-DUP"}
    values[column] = run(conn, f"SELECT {column} FROM Employee WHERE Emp_Id = :e",
                         e=ids["drivers"][0]).scalar()
    expect_error(conn, DUPLICATE_KEY, """
        INSERT INTO Employee (Emp_FName, Emp_LName, Emp_Email, Phone_Num, Password_Hash, License_Number)
        VALUES ('Dup', 'Licate', :Emp_Email, :Phone_Num, 'hash', :License_Number)""", **values)


def test_license_plate_is_unique(conn, ids):
    expect_error(conn, DUPLICATE_KEY, """
        INSERT INTO Vehicle (Vin_Number, Emp_Id, Make, Model, License_Plate)
        VALUES ('TESTVIN0000000098', :e, 'X', 'Y', 'TEST-PLT-1')""", e=ids["drivers"][0])


def test_vin_is_unique(conn, ids):
    expect_error(conn, DUPLICATE_KEY, """
        INSERT INTO Vehicle (Vin_Number, Emp_Id, Make, Model, License_Plate)
        VALUES (:v, :e, 'X', 'Y', 'TEST-PLT-NEW')""", v=ids["vins"][0], e=ids["drivers"][1])


def test_payment_token_is_unique(conn, ids):
    expect_error(conn, DUPLICATE_KEY, """
        INSERT INTO Payment_Method (Cust_ID, Card_Type, Last_Four_Digits, Payment_Token)
        VALUES (:c, 'Visa', '5555', 'tok_pytest_0001')""", c=ids["cust"])


# --------------------------------------------- Existing sample data is clean
def test_sample_data_follows_ride_rules(conn):
    bad = run(conn, """
        SELECT Ride_ID FROM Ride
        WHERE (Ride_Status IN ('Requested','Canceled') AND (Emp_Id IS NOT NULL OR Vin_Number IS NOT NULL))
           OR (Ride_Status IN ('Accepted','In Progress','Completed') AND (Emp_Id IS NULL OR Vin_Number IS NULL))
           OR (Ride_Status = 'Completed') <> (Completed_At IS NOT NULL)
    """).scalars().all()
    assert bad == []


def test_sample_rides_use_vehicles_their_driver_owns(conn):
    bad = run(conn, """
        SELECT r.Ride_ID FROM Ride r
        LEFT JOIN Vehicle v ON v.Vin_Number = r.Vin_Number AND v.Emp_Id = r.Emp_Id
        WHERE r.Vin_Number IS NOT NULL AND v.Vin_Number IS NULL
    """).scalars().all()
    assert bad == []


def test_sample_payment_methods_store_only_last_four_digits(conn):
    bad = run(conn, """
        SELECT Payment_Method_ID FROM Payment_Method
        WHERE Last_Four_Digits NOT REGEXP '^[0-9]{4}$'
    """).scalars().all()
    assert bad == []
