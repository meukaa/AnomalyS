SQL_METHODS = {
    "rolling_samples": "Z-score",
    "ewma_samples": "EWMA",
}

FILE_METHODS = {
    "rolling": "Z-score",
    "ewma": "EWMA",
}

FORECAST_METHODS = {
    "catboost": "CatBoost (ML-модель)",
    "seasonal_median": "Seasonal Median",
}

METHOD_LABELS = SQL_METHODS.copy()
METHOD_LABELS.update(FILE_METHODS)
METHOD_LABELS.update(FORECAST_METHODS)

COMPARISON_METHOD_NUMERALS = ("1", "2")


def methods_for(mapping):
    if mapping["source_mode"] == "file":
        methods = tuple(FILE_METHODS)
    else:
        methods = tuple(SQL_METHODS)

    return methods + tuple(FORECAST_METHODS)
