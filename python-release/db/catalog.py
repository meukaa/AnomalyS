from psycopg import sql

from db.connection import connect
from config.limits import MAX_ROWS, PREVIEW_ROWS
from config.column_roles import auxiliary_column


TIME_TYPES = {"timestamp without time zone", "timestamp with time zone"}
NUMERIC_TYPES = {"smallint", "integer", "bigint", "numeric", "real", "double precision"}
GROUP_TYPES = {"text", "character varying", "character", "boolean"}


class CatalogError(Exception):
    pass


def load_catalog(settings):
    with connect(**settings) as connection:
        rows = connection.execute("""
            select table_schema, table_name
            from information_schema.tables
            where table_type in ('BASE TABLE', 'VIEW', 'FOREIGN')
                and table_schema <> 'information_schema' and left(table_schema, 3) <> 'pg_'
                and has_schema_privilege(table_schema, 'usage')
                and has_table_privilege(format('%I.%I', table_schema, table_name), 'select')
            order by table_schema, table_name
        """).fetchall()
    schemas = {}
    for row in rows:
        schema = row["table_schema"]
        if schema not in schemas:
            schemas[schema] = []
        schemas[schema].append({"name": row["table_name"]})

    catalog = []
    for schema, tables in schemas.items():
        catalog.append({"name": schema, "tables": tables})
    return catalog


def read_table(connection, schema, table, *, preferred_time=None):
    columns = connection.execute("""
        select column_name, data_type
        from information_schema.columns
        where table_schema = %s and table_name = %s
        order by ordinal_position
    """, (schema, table)).fetchall()
    if not columns:
        raise CatalogError("Таблица недоступна. Проверь схему и права чтения.")

    relation = sql.Identifier(schema, table)
    keys = primary_key(connection, relation)
    details = column_roles(columns, keys, preferred_time)
    details["name"] = table
    details["rows"], details["totalRows"] = table_preview(connection, relation)
    return details


def primary_key(connection, relation):
    # Порядок полей составного ключа задаётся при создании ключа.
    query = """
        select attname as column_name
        from pg_catalog.pg_constraint
        join pg_catalog.pg_attribute on attrelid = conrelid and attnum = any(conkey)
        where contype = 'p' and conrelid = %s::regclass
        order by array_position(conkey, attnum)
    """
    rows = connection.execute(query, (relation.as_string(connection),)).fetchall()
    keys = []
    for row in rows:
        keys.append(row["column_name"])
    return keys


def column_roles(metadata, keys, preferred_time):
    columns = []
    times = []
    dates = []
    groups = []
    metrics = []

    for column in metadata:
        name = column["column_name"]
        data_type = column["data_type"]
        columns.append(name)

        if data_type in TIME_TYPES:
            times.append(name)
        elif data_type == "date":
            dates.append(name)

        if name.startswith("anomaly_"):
            continue
        if data_type in GROUP_TYPES or data_type in NUMERIC_TYPES:
            groups.append(name)
        if data_type in NUMERIC_TYPES and name not in keys:
            metrics.append({"name": name, "auxiliary": auxiliary_column(name)})

    times.extend(dates)
    if preferred_time in times:
        times.remove(preferred_time)
        times.insert(0, preferred_time)

    return {
        "columns": columns,
        "timeColumns": times,
        "dateColumns": dates,
        "groupColumns": groups,
        "keyColumns": keys,
        "metrics": metrics,
    }


def table_preview(connection, relation):
    query = sql.SQL("select * from {} limit %s").format(relation)
    rows = connection.execute(query, (PREVIEW_ROWS,)).fetchall()

    total = len(rows)
    if total == PREVIEW_ROWS:
        count_query = sql.SQL("select count(*) as total from {}").format(relation)
        total = connection.execute(count_query).fetchone()["total"]

    for row in rows:
        for name, value in row.items():
            if value is not None:
                row[name] = str(value)
    return rows, total


def source_counts(connection, schema, table, time):
    query = sql.SQL("""
        select count(*) as total, count(*) - count(measured_at) as missing
        from (select {} as measured_at from {} limit %s) as sample
    """).format(sql.Identifier(time), sql.Identifier(schema, table))
    counts = connection.execute(query, (MAX_ROWS + 1,)).fetchone()
    if counts["total"] > MAX_ROWS:
        limit = f"{MAX_ROWS:,}".replace(",", " ")
        raise CatalogError(f"В таблице больше {limit} записей. Выбери меньшую таблицу или представление.")
    if counts["total"] == counts["missing"]:
        raise CatalogError("В таблице нет записей с заполненным временем.")
    return counts


def validate_fallback_key(connection, schema, table, columns):
    # Без первичного ключа замер определяют группа и время.
    time = columns[-1]
    keys = []
    problems = [sql.SQL("count(*) > 1")]
    for name in columns:
        column = sql.Identifier(name)
        keys.append(column)
        if name != time:
            problems.append(sql.SQL("{} is null").format(column))

    query = sql.SQL("""
        select 1 from {table}
        where {time} is not null
        group by {keys}
        having {problems}
        limit 1
    """).format(
        table=sql.Identifier(schema, table),
        time=sql.Identifier(time),
        keys=sql.SQL(", ").join(keys),
        problems=sql.SQL(" or ").join(problems),
    )
    if connection.execute(query).fetchone() is None:
        return

    if len(columns) == 1:
        raise CatalogError(
            f"В столбце «{time}» время повторяется. У источника нет первичного ключа. "
            "Выбери группировку, чтобы в каждом ряду на одно время приходился один замер."
        )
    raise CatalogError(
        "У источника нет первичного ключа. Время повторяется внутри группы или в группировке есть пропуски. "
        "Проверь столбцы группировки."
    )
