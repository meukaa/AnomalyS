import numpy as np
import pandas as pd

from readers.validation import FileError


LAGS = (1, 2, 3, 5, 10, 20, 50)
AVERAGE_WINDOWS = (5, 20, 50)
STD_WINDOW = 20


def build_features(values):
    features = pd.DataFrame(index=values.index)
    for lag in LAGS:
        features[f"lag_{lag}"] = values.shift(lag)

    # Текущий замер не должен попадать в признаки для его прогноза.
    previous_values = values.shift(1)
    for window in AVERAGE_WINDOWS:
        history = previous_values.rolling(window)
        features[f"median_{window}"] = history.median()
        features[f"mean_{window}"] = history.mean()

    features["std"] = previous_values.rolling(STD_WINDOW).std()
    return features


def predict(values, train, *, depth, iterations, learning_rate):
    from catboost import CatBoostRegressor

    longest_lag = max(LAGS)
    longest_window = max(AVERAGE_WINDOWS)
    first_row = max(longest_lag, longest_window, STD_WINDOW)
    if train <= first_row:
        raise FileError(f"Для CatBoost требуется больше {first_row} наблюдений в обучающей части.")

    # Логарифмируем модуль и возвращаем исходный знак.
    transformed = np.sign(values) * np.log1p(np.abs(values))
    features = build_features(transformed)

    model = CatBoostRegressor(
        depth=depth,
        iterations=iterations,
        learning_rate=learning_rate,
        loss_function="RMSE",
        random_seed=42,
        thread_count=2,
        allow_writing_files=False,
        verbose=False,
    )

    train_features = features.iloc[first_row:train]
    train_target = transformed.iloc[first_row:train]
    model.fit(train_features, train_target)

    prediction = model.predict(features.iloc[train:])
    return np.sign(prediction) * np.expm1(np.abs(prediction))
