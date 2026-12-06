"""Shared pytest fixtures for testing the EnRoute database rules.

Every test runs inside a transaction that is rolled back afterwards, so the
tests never change the data in the database.
"""
import os
from pathlib import Path

import pytest
from dotenv import load_dotenv
from sqlalchemy import URL, create_engine, text
from sqlalchemy.exc import DBAPIError

# .env lives in the project root, two folders up from this file.
load_dotenv(Path(__file__).resolve().parents[2] / ".env")

# MySQL error codes the business rules should produce.
DUPLICATE_KEY = 1062        # UNIQUE / PRIMARY KEY violated
NOT_NULL = 1048             # NOT NULL column given NULL
FOREIGN_KEY = 1452          # foreign key points at a row that doesn't exist
BAD_ENUM = 1265             # value not in the ENUM list (strict mode)
CHECK_FAILED = 3819         # CHECK constraint violated


@pytest.fixture(scope="session")
def engine():
    url = URL.create(
        "mysql+pymysql",
        username=os.environ["ENROUTE_DB_USER"],
        password=os.environ["ENROUTE_DB_PASSWORD"],
        host=os.environ["ENROUTE_DB_HOST"],
        port=int(os.environ["ENROUTE_DB_PORT"]),
        database=os.environ["ENROUTE_DB_NAME"],
    )
    eng = create_engine(url)
    yield eng
    eng.dispose()


@pytest.fixture
def conn(engine):
    """A connection whose changes are always rolled back."""
    with engine.connect() as connection:
        trans = connection.begin()
        try:
            yield connection
        finally:
            trans.rollback()


def run(conn, sql, **params):
    """Execute one SQL statement with named parameters."""
    return conn.execute(text(sql), params)


def expect_error(conn, code, sql, **params):
    """Assert that a statement is rejected with the given MySQL error code."""
    with pytest.raises(DBAPIError) as exc:
        run(conn, sql, **params)
    actual = exc.value.orig.args[0]
    assert actual == code, f"expected MySQL error {code}, got {actual}: {exc.value.orig}"


@pytest.fixture
def ids(conn):
    """Insert a fresh customer, two drivers with one vehicle each, and a
    payment method, so tests don't depend on the sample data."""
    cust = run(conn, """
        INSERT INTO Customer (Cust_FName, Cust_LName, Cust_Email, Phone_Num, Password_Hash)
        VALUES ('Test', 'Rider', 'test.rider@example.test', '000-555-9001', 'hash')
    """).lastrowid

    drivers, vins = [], []
    for n in (1, 2):
        emp = run(conn, """
            INSERT INTO Employee (Emp_FName, Emp_LName, Emp_Email, Phone_Num, Password_Hash, License_Number)
            VALUES ('Test', 'Driver', :email, :phone, 'hash', :lic)
        """, email=f"test.driver{n}@example.test", phone=f"000-555-910{n}",
            lic=f"TEST-LIC-{n}").lastrowid
        vin = f"TESTVIN000000000{n}"  # 17 characters
        run(conn, """
            INSERT INTO Vehicle (Vin_Number, Emp_Id, Make, Model, License_Plate)
            VALUES (:vin, :emp, 'Test', 'Car', :plate)
        """, vin=vin, emp=emp, plate=f"TEST-PLT-{n}")
        drivers.append(emp)
        vins.append(vin)

    pm = run(conn, """
        INSERT INTO Payment_Method (Cust_ID, Card_Type, Last_Four_Digits, Payment_Token)
        VALUES (:c, 'Visa', '1234', 'tok_pytest_0001')
    """, c=cust).lastrowid

    return {"cust": cust, "drivers": drivers, "vins": vins, "pm": pm}


@pytest.fixture
def make_ride(conn, ids):
    """Insert a ride; defaults to a valid Completed ride by driver 1."""
    def _make(status="Completed", emp="d1", vin="v1", completed_at="default"):
        emp = ids["drivers"][0] if emp == "d1" else emp
        vin = ids["vins"][0] if vin == "v1" else vin
        if completed_at == "default":
            completed_at = "2026-11-01 10:20:00" if status == "Completed" else None
        return run(conn, """
            INSERT INTO Ride (Cust_ID, Emp_Id, Vin_Number, Fare, Pick_Up_Location,
                              Drop_Off_Location, Ride_Status, Requested_At, Completed_At)
            VALUES (:c, :e, :v, 20.00, 'A', 'B', :s, '2026-11-01 10:00:00', :done)
        """, c=ids["cust"], e=emp, v=vin, s=status, done=completed_at).lastrowid
    return _make
