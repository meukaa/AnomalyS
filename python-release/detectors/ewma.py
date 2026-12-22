def bounds(values, window, threshold, alpha):
    previous_values = values.shift(1)
    history = previous_values.rolling(window, min_periods=window)
    standard_deviation = history.std(ddof=1)

    smoothing = previous_values.ewm(alpha=alpha, adjust=False, ignore_na=True)
    level = smoothing.mean()
    baseline = level.where(standard_deviation.notna())

    # Для постоянного окна берём последнее значение, сохраняя ход сглаживания.
    constant_window = standard_deviation == 0
    baseline.loc[constant_window] = previous_values.loc[constant_window]

    margin = threshold * standard_deviation
    lower = baseline - margin
    upper = baseline + margin
    return baseline, lower, upper
