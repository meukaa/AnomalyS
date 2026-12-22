import numpy as np
import pandas as pd

from readers.validation import FileError


def normalized_bounds(pred, limit):
    # Возвращаем порог нормированной ошибки в единицы исходного показателя.
    magnitude = np.abs(pred)
    half_limit_squared = limit ** 2 / 2
    root = np.sqrt(half_limit_squared ** 2 + 8 * half_limit_squared * magnitude)

    high = magnitude + (half_limit_squared + root) / 2
    low = magnitude + (half_limit_squared - root) / 2
    crosses_zero = half_limit_squared >= magnitude
    low = np.where(crosses_zero, magnitude - half_limit_squared, low)

    # Для отрицательного прогноза отражаем обе границы относительно нуля.
    lower = np.where(pred >= 0, low, -high)
    upper = np.where(pred >= 0, high, -low)
    return lower, upper


def forecast_errors(actual, prediction, normalize):
    errors = np.abs(actual - prediction)
    if normalize:
        scale = np.sqrt((np.abs(actual) + np.abs(prediction)) / 2)
        scale[scale == 0] = 1.0
        errors = errors / scale
    return errors


def forecast_bounds(actual, prediction, errors, limit, normalize):
    if normalize:
        lower, upper = normalized_bounds(prediction, limit)
    else:
        lower = prediction - limit
        upper = prediction + limit

    # При равенстве порогу округление границы не должно создавать выброс на графике.
    on_limit = errors == limit
    lower = np.where(on_limit & (actual <= prediction), actual, lower)
    upper = np.where(on_limit & (actual >= prediction), actual, upper)
    return lower, upper


def detect(points, method, *, train_pct, calibration_pct, percentile, normalize=False, **options):
    values = points["value"].reset_index(drop=True).astype(float)
    size = len(values)
    train = int(size * train_pct / 100)
    window = int(size * calibration_pct / 100)
    start = train + window

    if window < 1 or start >= size:
        raise FileError("Проверь доли истории и калибровки. Нужен хотя бы один замер для проверки.")
    if values.isna().any():
        raise FileError("Для выбранного метода нужен ряд без пропусков.")

    if method == "catboost":
        from . import catboost_detector
        prediction = catboost_detector.predict(values, train, **options)
    else:
        from . import seasonal_median
        prediction = seasonal_median.predict(values, train, window)

    actual = values.iloc[train:].to_numpy()
    errors = forecast_errors(actual, prediction, normalize)

    # Порог для текущего замера зависит только от предыдущих ошибок.
    previous_errors = pd.Series(errors).shift(1)
    history = previous_errors.rolling(window)
    limit = history.quantile(percentile / 100).to_numpy()
    lower, upper = forecast_bounds(actual, prediction, errors, limit, normalize)

    # Оставляем строки обучения и калибровки для сопоставления с разметкой.
    positions = np.arange(size)
    points["history_count"] = np.clip(positions - train, 0, window)
    empty_history = np.full(train, np.nan)
    points["baseline"] = np.concatenate((empty_history, prediction))
    points["lower_bound"] = np.concatenate((empty_history, lower))
    points["upper_bound"] = np.concatenate((empty_history, upper))
    points["reason"] = np.where(positions < start, "warmup", None)

    anomalies = errors[window:] > limit[window:]
    points["is_anomaly"] = [None] * start + anomalies.tolist()
    return points
