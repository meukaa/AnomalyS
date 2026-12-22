from pathlib import Path

import pandas as pd


LABELS_PATH = Path(__file__).resolve().parents[1] / "data" / "training_labels.csv"
LABEL_KEYS = ["source_row_id", "metric"]
LABEL_COLUMNS = LABEL_KEYS + ["anomaly_label"]


class TrainingLabelsError(Exception):
    pass


def read_csv(path):
    try:
        return pd.read_csv(path, dtype="string", keep_default_na=False)
    except FileNotFoundError as error:
        raise TrainingLabelsError("Файл training_labels.csv не найден.") from error
    except (OSError, UnicodeError, pd.errors.ParserError, pd.errors.EmptyDataError) as error:
        raise TrainingLabelsError("Не удалось прочитать файл training_labels.csv.") from error


def check_columns(labels, catalog_metrics):
    # При лишнем поле в строке pandas может принять первый столбец за индекс.
    correct_columns = set(labels.columns) == set(LABEL_COLUMNS)
    default_index = isinstance(labels.index, pd.RangeIndex)
    if not correct_columns or not default_index:
        raise TrainingLabelsError("В training_labels.csv нужны столбцы source_row_id, metric и anomaly_label.")

    metrics = labels["metric"]
    empty_name = (metrics.str.strip() == "").any()
    unknown_name = catalog_metrics is not None and not metrics.isin(catalog_metrics).all()
    if empty_name or unknown_name:
        raise TrainingLabelsError("В training_labels.csv указан неизвестный показатель.")

    if not labels["anomaly_label"].isin(["0", "1"]).all():
        raise TrainingLabelsError("Метки в training_labels.csv должны быть 0 или 1.")


def read_training_labels(path=None, *, catalog_metrics=None):
    if path is None:
        path = LABELS_PATH

    labels = read_csv(path)
    check_columns(labels, catalog_metrics)

    ids = labels["source_row_id"]
    if not ids.str.fullmatch(r"-?[0-9]+").all():
        raise TrainingLabelsError("В training_labels.csv идентификаторы замеров должны быть целыми числами.")
    try:
        labels["source_row_id"] = ids.astype("int64")
    except (OverflowError, ValueError) as error:
        raise TrainingLabelsError("В training_labels.csv идентификатор выходит за допустимый диапазон.") from error

    if labels.duplicated(LABEL_KEYS).any():
        raise TrainingLabelsError("В training_labels.csv есть повтор пары «замер — показатель».")

    labels["anomaly_label"] = labels["anomaly_label"].astype("Int8")
    return labels[LABEL_COLUMNS]


def attach_training_labels(points, labels, metric):
    missing_id = points["source_row_id"].isna().any()
    wrong_metric = not points["metric"].eq(metric).all()
    if missing_id or wrong_metric:
        raise TrainingLabelsError("В результате SQL есть замеры с неверным идентификатором или показателем.")

    selected = labels.loc[labels["metric"] == metric]
    if not selected["source_row_id"].isin(points["source_row_id"]).all():
        raise TrainingLabelsError("Разметка содержит идентификаторы, которых нет в учебной таблице.")

    # Сохраняем и замеры без метки. Они нужны для графика и общего числа замеров.
    try:
        return points.merge(selected, how="left", on=LABEL_KEYS, validate="one_to_one")
    except pd.errors.MergeError as error:
        raise TrainingLabelsError("При сопоставлении меток повторяется пара «замер — показатель».") from error
