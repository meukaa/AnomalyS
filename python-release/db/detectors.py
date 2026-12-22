from pathlib import Path

import pandas as pd
from psycopg import sql

from config.analysis_options import FORECAST_METHODS
from detectors.engine import calculate
from db.catalog import CatalogError, source_counts
from db.connection import connect


SQL_DIR = Path(__file__).with_name("sql")
DETECTOR_SQL = {
    "rolling_samples": SQL_DIR / "rolling_zscore.sql",
    "ewma_samples": SQL_DIR / "ewma.sql",
}


def measurement_key(columns):
    if len(columns) == 1:
        return sql.Identifier(columns[0])

    # Объединяем поля составного ключа в один идентификатор замера.
    keys = []
    for name in columns:
        keys.append(sql.Identifier(name))
    fields = sql.SQL(", ").join(keys)
    return sql.SQL("jsonb_build_array({})::text").format(fields)


def measurement_query(mapping, metric):
    groups = []
    for name in mapping["group_columns"]:
        column = sql.Identifier(name)
        groups.append(sql.SQL("{}::text").format(column))

    time = sql.Identifier(mapping["time"])
    timestamp = time
    if mapping.get("time_is_date"):
        timestamp = sql.SQL("{}::timestamp").format(time)

    return sql.SQL("""
        select {key} as source_row_id, {timestamp} as "timestamp",
            array[{groups}]::text[] as series,
            {metric}::numeric as value
        from {table}
        where {time} is not null
    """).format(
        key=measurement_key(mapping["key_columns"]),
        time=time,
        timestamp=timestamp,
        groups=sql.SQL(", ").join(groups),
        metric=sql.Identifier(metric),
        table=sql.Identifier(mapping["schema"], mapping["table"]),
    )


def load_mapped_points(settings, mapping, metric, method, parameters):
    source = measurement_query(mapping, metric)
    is_forecast = method in FORECAST_METHODS
    with connect(**settings) as connection:
        connection.execute("set transaction isolation level repeatable read")
        if mapping.get("source_mode") != "training":
            source_counts(connection, mapping["schema"], mapping["table"], mapping["time"])

        if is_forecast:
            query = source + sql.SQL(" order by series, timestamp, source_row_id")
            points = read_points(connection.execute(query))
        else:
            points = query_points(connection, source, metric, method, parameters)

    # В таблице без первичного ключа после настройки могли появиться повторы.
    if mapping.get("derived_key") and not points["source_row_id"].is_unique:
        raise CatalogError("Ключ замера повторяется. Открой настройку данных заново.")

    if is_forecast:
        points = calculate((points, {metric: "value"}), metric, method, parameters)
    if mapping.get("derived_key") or len(mapping["key_columns"]) > 1:
        points["technical_key"] = True
    return points


def query_points(connection, source, metric, method, parameters):
    template = DETECTOR_SQL[method].read_text(encoding="utf-8")
    query = sql.SQL(template).format(measurements=source)
    points = read_points(connection.execute(query, parameters))
    points["is_anomaly"] = points["is_anomaly"].astype(object)
    for column in ("baseline", "lower_bound", "upper_bound"):
        points[column] = points[column].astype(float)
    points["metric"] = metric
    return points


def read_points(cursor):
    rows = cursor.fetchall()
    if not rows:
        raise CatalogError("Нет замеров для анализа.")

    points = pd.DataFrame(rows)
    points["timestamp"] = pd.to_datetime(points["timestamp"])
    points["series"] = points["series"].map(tuple)
    points["value"] = points["value"].astype(float)
    return points
