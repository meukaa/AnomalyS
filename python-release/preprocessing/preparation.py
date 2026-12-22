import pandas as pd

from readers.validation import FileError
from .profiler import numbers, time_values


ERROR_ROWS_TO_SHOW = 5


def require_valid(mask, message):
    invalid_rows = mask[mask].index
    if invalid_rows.empty:
        return

    row_numbers = []
    for index in invalid_rows[:ERROR_ROWS_TO_SHOW]:
        row_numbers.append(str(index + 1))

    examples = ", ".join(row_numbers)
    raise FileError(f"{message} Записей с ошибкой — {len(invalid_rows)}. Первые номера — {examples}.")


def parse_metric(values, name, decimal):
    result = numbers(values, decimal)
    invalid = values.notna() & result.isna()
    require_valid(invalid, f"В столбце «{name}» есть некорректные числа.")
    return result


def check_columns(raw, time, groups, metrics, identifier):
    selected = [time]
    selected.extend(groups)
    selected.extend(metrics)
    if identifier:
        selected.append(identifier)

    if not metrics:
        raise FileError("Выбери хотя бы один показатель.")
    if len(selected) != len(set(selected)):
        raise FileError("Роли столбцов не должны пересекаться.")
    for name in selected:
        if name not in raw:
            raise FileError(f"В таблице нет столбца «{name}».")


def series_keys(raw, groups):
    if not groups:
        return [()] * len(raw)

    missing = raw[groups].isna().any(axis=1)
    require_valid(missing, "Не заполнены поля группировки.")
    return list(raw[groups].itertuples(index=False, name=None))


def prepare(raw, time, groups, metrics, mode="DMY", *, identifier=None, skip_missing=False,
            decimal="auto"):
    check_columns(raw, time, groups, metrics, identifier)
    if skip_missing:
        raw = raw.dropna(subset=[time])
    if raw.empty:
        raise FileError("Не осталось записей с временем.")

    timestamps = time_values(raw[time], mode)
    require_valid(timestamps.isna(), "Проверь время и выбранный формат даты.")

    frame = pd.DataFrame(index=raw.index)
    frame["timestamp"] = timestamps.dt.tz_localize(None)
    frame["series"] = series_keys(raw, groups)
    frame["source_row_id"] = raw.index + 1

    if identifier:
        ids = raw[identifier]
        invalid = ids.isna() | ids.duplicated(keep=False)
        require_valid(invalid, "Идентификаторы должны быть уникальными и непустыми.")
        frame["display_id"] = ids

    # Внутренние имена исключают совпадения со служебными столбцами.
    columns = {}
    for index, name in enumerate(metrics):
        column = f"m{index}"
        columns[name] = column
        frame[column] = parse_metric(raw[name], name, decimal)

    order = ["series", "timestamp", "source_row_id"]
    frame = frame.sort_values(order, ignore_index=True)
    return frame, columns
