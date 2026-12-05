import os

import pandas as pd
from dotenv import load_dotenv
from sqlalchemy import URL, create_engine, text

load_dotenv()   # loads the settings from .env

url = URL.create(
    "mysql+pymysql",
    username=os.environ["ENROUTE_DB_USER"],
    password=os.environ["ENROUTE_DB_PASSWORD"],
    host=os.environ["ENROUTE_DB_HOST"],
    port=int(os.environ["ENROUTE_DB_PORT"]),
    database=os.environ["ENROUTE_DB_NAME"],
)
engine = create_engine(url)

with engine.connect() as conn:
    version = conn.execute(text("SELECT VERSION()")).scalar()
    print("Connected to MySQL", version)

rides = pd.read_sql(
    "SELECT Ride_Status, COUNT(*) AS rides FROM Ride GROUP BY Ride_Status",
    engine,
)
print(rides)