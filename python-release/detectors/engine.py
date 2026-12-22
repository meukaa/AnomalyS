import numpy as np
import pandas as pd

from config.analysis_options import FORECAST_METHODS
from readers.validation import FileError
from . import calibration, ewma, rolling_zscore


DETECTORS = {
    "rolling": rolling_zscore.bounds,
    "ewma": ewma.bounds,
}


def series_points(group, value_column):
    columns = ["source_row_id", "timestamp", "series", value_column]
    if "display_id" in group:
        columns.append("display_id")

    points = group[columns].copy()
    return points.rename(columns={value_column: "value"})


def detect_by_window(points, method, parameters):
    values = points["value"]
    window = parameters["window"]
    history = values.shift(1).rolling(window, min_periods=0)
    points["history_count"] = history.count().astype(int)

    if len(values) > window:
        calculate_bounds = DETECTORS[method]
        baseline, lower, upper = calculate_bounds(values, **parameters)
        points["baseline"] = baseline
        points["lower_bound"] = lower
        points["upper_bound"] = upper
    else:
        points["baseline"] = np.nan
        points["lower_bound"] = np.nan
        points["upper_bound"] = np.nan

    # Пропуск текущего замера важнее причины, по которой не заполнено окно.
    incomplete = points["history_count"] < window
    points["reason"] = pd.Series(None, index=values.index, dtype=object)
    points.loc[incomplete, "reason"] = "gap"
    points.loc[values.index[:window], "reason"] = "warmup"
    points.loc[values.isna(), "reason"] = "missing"

    below = values < points["lower_bound"]
    above = values > points["upper_bound"]
    points["is_anomaly"] = (below | above).astype(object)
    points.loc[points["reason"].notna(), "is_anomaly"] = None
    return points


def calculate(prepared, metric, method, parameters):
    frame, columns = prepared
    known_method = method in DETECTORS or method in FORECAST_METHODS
    if metric not in columns or not known_method:
        raise FileError("Выбери доступный показатель и метод.")

    results = []
    for _, group in frame.groupby("series", sort=False):
        points = series_points(group, columns[metric])
        if method in FORECAST_METHODS:
            points["metric"] = metric
            result = calibration.detect(points, method, **parameters)
        else:
            result = detect_by_window(points, method, parameters)
            result["metric"] = metric
        results.append(result)

    return pd.concat(results, ignore_index=True)
