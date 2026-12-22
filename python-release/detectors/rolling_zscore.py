def bounds(values, window, threshold):
    previous_values = values.shift(1)
    history = previous_values.rolling(window, min_periods=window)

    mean = history.mean()
    standard_deviation = history.std(ddof=1)
    margin = threshold * standard_deviation

    lower = mean - margin
    upper = mean + margin
    return mean, lower, upper
