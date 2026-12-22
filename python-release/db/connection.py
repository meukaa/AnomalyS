import psycopg
from psycopg.rows import dict_row


CONNECT_TIMEOUT_SECONDS = 5


def connection_identity(settings):
    return settings["host"], settings["port"], settings["dbname"], settings["user"]


def connect(*, host, port, dbname, user, password):
    return psycopg.connect(
        host=host,
        port=port,
        dbname=dbname,
        user=user,
        password=password,
        connect_timeout=CONNECT_TIMEOUT_SECONDS,
        options="-c default_transaction_read_only=on",
        row_factory=dict_row,
    )
