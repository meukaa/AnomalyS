import numpy as np
from scipy.signal import correlate, find_peaks
from scipy.stats import rankdata

from readers.validation import FileError


MIN_PERIOD = 2
MIN_CYCLES = 3


def autocorrelation(values):
    ranks = rankdata(values)
    ranks = ranks - ranks.mean()

    # Вторая половина результата начинается с нулевого сдвига.
    correlation = correlate(ranks, ranks)
    zero_lag = len(ranks) - 1
    correlation = correlation[zero_lag:]

    energy = np.dot(ranks, ranks)
    if energy == 0:
        return correlation
    return correlation / energy


def candidate_periods(values):
    correlation = autocorrelation(values)
    max_period = len(values) // MIN_CYCLES
    peaks, _ = find_peaks(correlation)

    candidates = []
    for peak in peaks:
        if MIN_PERIOD <= peak <= max_period:
            candidates.append(int(peak))

    if not candidates:
        search = correlation[MIN_PERIOD:max_period + 1]
        best_period = MIN_PERIOD + int(np.argmax(search))
        return [best_period]

    candidates.sort(key=lambda period: correlation[period], reverse=True)
    strongest = candidates[0]

    # Если первый период равен 7, периоды 14 и 21 не берём вторым вариантом.
    for period in candidates:
        if period % strongest != 0:
            return [strongest, period]
    return [strongest]


def predict_period(values, period, train):
    phase = np.arange(len(values)) % period
    groups = values.groupby(phase)
    medians = groups.expanding().median()
    medians = medians.droplevel(0).sort_index()

    # Для каждой фазы берём медиану только по завершённым циклам.
    forecast = medians.shift(period)
    return forecast.iloc[train:].to_numpy()


def predict(values, train, window):
    minimum_history = MIN_PERIOD * MIN_CYCLES
    if train < minimum_history:
        raise FileError(f"Для Seasonal Median требуется минимум {minimum_history} наблюдений в начальной истории.")

    periods = candidate_periods(values.iloc[:train])
    actual = values.iloc[train:train + window].to_numpy()
    best_prediction = None
    best_error = None

    for period in periods:
        prediction = predict_period(values, period, train)
        error = np.mean(np.abs(actual - prediction[:window]))
        if best_error is None or error < best_error:
            best_error = error
            best_prediction = prediction

    return best_prediction
