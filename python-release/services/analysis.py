from config.analysis_options import FORECAST_METHODS
from db.catalog import CatalogError
from db.connection import connection_identity
from db.detectors import load_mapped_points
from db.training import training_connection_settings
from detectors.engine import calculate


PERIODS = {
    0: "Весь период",
    "half": "Половина",
    "tenth": "1/10 периода",
}


def detection_points(points, method):
    if method not in FORECAST_METHODS:
        return points

    # Для прогнозных методов график начинается после обучения и калибровки.
    checked = points["is_anomaly"].notna()
    return points.loc[checked]


def chart_viewport(period, points):
    if points.empty:
        return None

    start = points["timestamp"].min()
    end = points["timestamp"].max()
    duration = end - start

    if period == "half":
        start = end - duration / 2
    elif period == "tenth":
        start = end - duration / 10

    return start, end


def points_in_period(points, viewport):
    if viewport is None:
        return points

    start, end = viewport
    in_period = points["timestamp"].between(start, end)
    return points.loc[in_period]


def load_points(mapping, metric, method, parameters, *, settings=None):
    source = mapping["source_mode"]
    if source == "file":
        return calculate(settings, metric, method, parameters)

    if source == "training":
        settings = training_connection_settings()
        if mapping["connection_id"] != connection_identity(settings):
            raise CatalogError("Учебное подключение изменилось. Открой настройку данных заново.")

    return load_mapped_points(settings, mapping, metric, method, parameters)
