import numpy as np
import pandas as pd

from readers.validation import FileError


SAMPLE_SIZE = 200
MIN_MATCH_RATIO = 0.8
TIME_NAMES = ("timestamp", "date", "time", "datetime", "время", "дата")

CLOCK = r"\d{1,2}:\d{2}(:\d{2}([.,]\d+)?)?\s*(?:[Zz]|[+-]\d{2}:?\d{2})?"
YEAR_FIRST = r"^\d{4}[-/.]\d{1,2}[-/.]\d{1,2}(?:$|[ Tt])"
YEAR_LAST = r"^(\d{1,2})[-/.](\d{1,2})[-/.](\d{4})($|[ Tt].*)"


def numbers(values, decimal="auto"):
    text = values
    if decimal == ",":
        has_dot = text.str.contains(".", regex=False, na=False)
        text = text.mask(has_dot)
    if decimal != ".":
        text = text.str.replace(",", ".", regex=False)

    result = pd.to_numeric(text, errors="coerce").astype(float)
    return result.where(np.isfinite(result))


def date_order(parts):
    # Если возможны оба варианта, считаем первое число днём.
    first = pd.to_numeric(parts["first"])
    second = pd.to_numeric(parts["second"])
    if (first > 12).any():
        return "DMY"
    if (second > 12).any():
        return "MDY"
    return "DMY"


def normalize_time(values):
    # Время без даты привязываем к одному дню, независимо от даты запуска.
    clock = values.str.fullmatch(CLOCK, na=False)
    text = values.mask(clock, "1970-01-01 " + values)

    compact = text.str.fullmatch(r"\d{8}", na=False)
    if compact.any():
        year = text.str.slice(0, 4)
        month = text.str.slice(4, 6)
        day = text.str.slice(6, 8)
        text = text.mask(compact, year + "-" + month + "-" + day)

    return text


def time_values(values, mode):
    text = normalize_time(values)
    year_first = text.str.match(YEAR_FIRST, na=False)
    dates = text.where(year_first)
    result = pd.to_datetime(dates, format="mixed", yearfirst=True, utc=True, errors="coerce")

    parts = text.str.extract(YEAR_LAST)
    parts.columns = ["first", "second", "year", "time"]
    year_last = parts["year"].notna()
    if not year_last.any():
        return result

    if mode == "auto":
        mode = date_order(parts)
    if mode == "DMY":
        day = parts["first"]
        month = parts["second"]
    else:
        month = parts["first"]
        day = parts["second"]

    dates = parts["year"] + "-" + month + "-" + day + parts["time"]
    local = pd.to_datetime(dates, format="mixed", utc=True, errors="coerce")
    return result.mask(year_last, local)


def suggest(frame):
    numeric = []
    dates = []
    named = []
    for name in frame:
        if name.lower() in TIME_NAMES:
            named.append(name)

        sample = frame[name].dropna().head(SAMPLE_SIZE)
        if sample.empty:
            continue

        numeric_ratio = numbers(sample).notna().mean()
        if numeric_ratio >= MIN_MATCH_RATIO:
            numeric.append(name)
            continue

        date_ratio = time_values(sample, "DMY").notna().mean()
        if date_ratio >= MIN_MATCH_RATIO:
            dates.append(name)

    if dates:
        time = dates[0]
    elif named:
        time = named[0]
    else:
        time = frame.columns[0]
    return time, numeric


def summarize_file(frame, metrics):
    has_missing = False
    for name, column in metrics.items():
        missing = frame[column].isna()
        if missing.all():
            raise FileError(f"В столбце «{name}» нет чисел.")
        if missing.any():
            has_missing = True

    series_sizes = frame.groupby("series", sort=False).size()
    repeated_times = frame.duplicated(["series", "timestamp"])
    return {
        "series_count": len(series_sizes),
        "max_series_length": series_sizes.max(),
        "has_repeated_times": repeated_times.any(),
        "has_missing": has_missing,
    }
