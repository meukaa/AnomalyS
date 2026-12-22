import pandas as pd


class FileError(ValueError):
    """Сообщение, которое можно показать пользователю."""


def column_names(names):
    columns = []
    used = set()
    for name in names:
        name = name.strip()
        if name in used:
            raise FileError("Заголовки должны быть уникальными.")
        columns.append(name)
        if name:
            used.add(name)

    for index, name in enumerate(columns):
        if name:
            continue

        base = f"Столбец {index + 1}"
        new_name = base
        suffix = 2
        while new_name in used:
            new_name = f"{base} ({suffix})"
            suffix += 1
        columns[index] = new_name
        used.add(new_name)

    return columns


def record(pairs):
    row = {}
    for key, value in pairs:
        key = key.strip()
        if key in row:
            raise FileError("Заголовки должны быть уникальными.")
        if isinstance(value, (list, dict)):
            raise FileError("Нужна плоская таблица без вложенных объектов и списков.")
        row[key] = value
    return row


def check_json_rows(rows):
    for row in rows:
        if not isinstance(row, dict):
            raise FileError("Нужна таблица хотя бы с одной записью.")

    # В JSON заголовок может содержать недопустимый символ Unicode.
    for name in rows[0]:
        name.encode("utf-8")


def check_fields(rows):
    expected = rows[0].keys()
    for number, row in enumerate(rows, start=1):
        if row.keys() != expected:
            raise FileError(f"В записи {number} другой набор полей. Для пропуска оставь пустое значение.")


def table(rows, suffix):
    if not rows:
        raise FileError("Нужна таблица хотя бы с одной записью.")
    if suffix == ".json":
        check_json_rows(rows)

    if len(rows[0]) < 2:
        raise FileError("Нужны минимум два столбца — время и показатель.")
    # У CSV состав полей уже проверен при чтении каждой строки.
    if suffix != ".csv":
        check_fields(rows)

    frame = pd.DataFrame(rows, dtype=object)
    if "" in frame.columns:
        frame.columns = column_names(frame.columns)

    for column in frame:
        values = frame[column].astype("string")
        values = values.str.strip()
        frame[column] = values.replace("", None)
    return frame
