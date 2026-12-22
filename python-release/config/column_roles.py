import re


AUXILIARY_COLUMNS = {
    "id",
    "uuid",
    "is_warmup",
    "is_anomaly",
    "history_count",
    "history_mean",
    "history_stddev",
    "history_median",
    "history_q1",
    "history_q2",
    "history_q3",
    "history_values",
}


def normalize_column_name(name):
    # Приводим sensorId, sensor-id и Sensor ID к одному виду sensor_id.
    name = name.strip()
    name = re.sub(r"([a-z0-9])([A-Z])", r"\1_\2", name)
    name = name.casefold()
    return re.sub(r"[ .-]+", "_", name)


def auxiliary_column(name):
    key = normalize_column_name(name)
    if key in AUXILIARY_COLUMNS:
        return True
    if key.startswith(("id_", "anomaly_")):
        return True
    return key.endswith(("_id", "_uuid"))
