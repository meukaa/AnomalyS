import os
from pathlib import Path

from dotenv import dotenv_values

from db.catalog import read_table
from db.connection import connect, connection_identity

SCHEMA = "public"
TABLE = "network_metrics"
TIME = "timestamp"
GROUP_COLUMNS = ("router", "network_target")
COMPOSE_ENV = Path(__file__).resolve().parents[2] / "database" / ".env"


def training_connection_settings():
    host = os.environ.get("ANOMALYS_TRAINING_HOST", "127.0.0.1")
    port = os.environ.get("ANOMALYS_TRAINING_PORT", "5433")
    dbname = os.environ.get("ANOMALYS_TRAINING_DB", "kyrsach")
    user = os.environ.get("ANOMALYS_TRAINING_USER", "vlad")
    password = os.environ.get("ANOMALYS_TRAINING_PASSWORD")
    if password is None:
        password = dotenv_values(COMPOSE_ENV, interpolate=False).get("POSTGRES_PASSWORD")
    return {"host": host, "port": port, "dbname": dbname, "user": user, "password": password}


def load_training_catalog():
    settings = training_connection_settings()
    with connect(**settings) as connection:
        table = read_table(connection, SCHEMA, TABLE, preferred_time=TIME)

    table["groupColumns"] = []
    table["fixedGroupColumns"] = list(GROUP_COLUMNS)
    catalog = [{"name": SCHEMA, "tables": [table]}]
    return connection_identity(settings), catalog
