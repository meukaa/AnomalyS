import json

import streamlit as st

from config.analysis_options import METHOD_LABELS, FILE_METHODS, FORECAST_METHODS


ZSCORE_DEFAULTS = {"window": 20, "threshold": 3.0}
EWMA_DEFAULTS = {**ZSCORE_DEFAULTS, "alpha": 0.3}

FILE_DEFAULTS = {
    "rolling": ZSCORE_DEFAULTS,
    "ewma": EWMA_DEFAULTS,
}

FORECAST_DEFAULTS = {"train_pct": 20, "calibration_pct": 5, "percentile": 95.0}

METHOD_DEFAULTS = {
    "catboost": {**FORECAST_DEFAULTS, "iterations": 300, "depth": 4, "learning_rate": 0.05},
    "seasonal_median": {**FORECAST_DEFAULTS, "normalize": True},
    "rolling_samples": ZSCORE_DEFAULTS,
    "ewma_samples": EWMA_DEFAULTS,
}


def parameter_defaults(method):
    return (FILE_DEFAULTS if method in FILE_METHODS else METHOD_DEFAULTS)[method].copy()


def parameter_widget_key(method, name):
    if method in FORECAST_METHODS:
        return f"{method}_{name}"
    if method in FILE_METHODS:
        return f"file_{method}_{name}"
    if name == "window":
        return "observation_window"
    return f"threshold_{method}" if name == "threshold" else name


def reset_parameters(method, prefix=""):
    st.session_state.update({
        prefix + parameter_widget_key(method, name): value
        for name, value in parameter_defaults(method).items()
    })


def parameter_controls(method, prefix=""):
    parameters = parameter_defaults(method)

    def field(label, name, minimum, maximum=None, step=None, *, help=None):
        key = prefix + parameter_widget_key(method, name)
        if name == "threshold" and st.session_state.get(key, minimum) < minimum:
            st.session_state[key] = minimum
        parameters[name] = st.number_input(
            label, min_value=minimum, max_value=maximum, value="min" if key in st.session_state else parameters[name],
            step=step, help=help,
            key=key, persist_state="session",
        )

    if method in FORECAST_METHODS:
        field("Начальная история, %" if method == "seasonal_median" else "Обучение, %",
              "train_pct", 1, 99)
        field("Калибровка, %", "calibration_pct", 1, 99,
              help="Доля всех замеров каждого ряда для скользящего окна ошибок прогноза.")
        field("Процентиль, %", "percentile", 50.0, 100.0, 0.5,
              help="Порог рассчитывается по предыдущим ошибкам прогноза.")
        return parameters

    field("Число предыдущих замеров", "window", 2, 50_000)
    if "threshold" in parameters:
        field("Порог, σ", "threshold", 1.0, step=0.1)
    if "alpha" in parameters:
        field("Коэффициент сглаживания α", "alpha", 0.01, 1.0, 0.01)
    return parameters


def series_filters(metric_col, period_col, available, periods):
    if st.session_state.get("dashboard_metric") not in available:
        st.session_state.pop("dashboard_metric", None)
    metric = metric_col.selectbox("Показатель", available,
                                  key="dashboard_metric", filter_mode=None, persist_state="session")
    if st.session_state.get("dashboard_period") not in periods:
        st.session_state.pop("dashboard_period", None)
    period = period_col.selectbox("Период", list(periods), format_func=periods.__getitem__,
                                  key="dashboard_period", filter_mode=None, persist_state="session")
    return metric, period


def dashboard_controls(available, methods, periods):
    with st.container(border=True, key="dashboard_toolbar"):
        metric_col, period_col, method_col = st.columns([1.22, 1.12, 1.12], vertical_alignment="bottom")
        metric, period = series_filters(metric_col, period_col, available, periods)
        if st.session_state.get("method") not in methods:
            st.session_state.pop("method", None)
        method = method_col.selectbox("Метод", methods, format_func=METHOD_LABELS.get,
                                      key="method", filter_mode=None, persist_state="session")
    return metric, method, period


def series_picker(points):
    groups = points.series.drop_duplicates().tolist()
    if len(groups) < 2:
        return None
    options = {json.dumps(group, ensure_ascii=False): group for group in groups}

    def label(key):
        return " → ".join("∅" if item is None else str(item) for item in options[key])

    key = "dashboard_series"
    if st.session_state.get(key) not in options:
        st.session_state.pop(key, None)
    if len(groups) <= 4:
        selected = st.segmented_control("Ряд", list(options), format_func=label, default=next(iter(options)),
                                        required=True, wrap=True, label_visibility="collapsed",
                                        key=key, persist_state="session")
    else:
        selected = st.selectbox("Ряд", list(options), format_func=label, key=key, persist_state="session")
    return options[selected]


def filter_series(points, group):
    if group is None:
        return points
    return points.loc[points.series.isin([group])]
