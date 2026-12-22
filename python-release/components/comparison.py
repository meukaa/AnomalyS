from html import escape

import psycopg
import streamlit as st

from config.analysis_options import COMPARISON_METHOD_NUMERALS, FORECAST_METHODS, METHOD_LABELS, methods_for
from readers.validation import FileError
from components.charts import STATUSES, render_comparison_chart
from services.analysis import PERIODS, detection_points, chart_viewport, load_points, points_in_period
from components.parameters import (
    parameter_controls,
    parameter_defaults,
    parameter_widget_key,
    reset_parameters,
    series_filters,
    series_picker,
    filter_series,
)
from components.quality import format_score
from services.metrics import summarize_points
from db.catalog import CatalogError
from services.training_quality import TrainingLabelsError, attach_training_labels, read_training_labels


def seed_comparison(mapping, methods):
    analysis = st.session_state.get("dashboard_result")
    current = analysis["inputs"] if analysis and analysis["mapping"] == mapping else None
    if (
        st.session_state.get("comparison_method_a") in methods
        and st.session_state.get("comparison_method_b") in methods
        and (current is None or current == st.session_state.get("comparison_seed"))
    ):
        return
    method = current[1] if current and current[1] in methods else methods[0]
    st.session_state.comparison_method_a = method
    if st.session_state.get("comparison_method_b") not in methods:
        st.session_state.comparison_method_b = next(other for other in methods if other != method)
    for name, default in parameter_defaults(method).items():
        key = parameter_widget_key(method, name)
        st.session_state[f"comparison_a_{key}"] = st.session_state.get(key, default) if current else default
    st.session_state.comparison_seed = current


def method_controls(side, number, methods):
    with st.container(key=f"compare_chart_{side}"):
        selector, settings = st.columns([2, 1], gap="small", vertical_alignment="bottom")
        method = selector.selectbox(
            f"Метод {number}", methods, format_func=METHOD_LABELS.get,
            key=f"comparison_method_{side}", filter_mode=None, persist_state="session",
        )
        with settings.popover("Параметры", icon=":material/tune:", width="stretch"):
            prefix = f"comparison_{side}_"
            parameters = parameter_controls(method, prefix)
            st.button("Сбросить параметры", icon=":material/restart_alt:", key=f"{prefix}reset",
                      on_click=reset_parameters, args=(method, prefix))
    return method, parameters


def common_ids(frames, *, labeled=False):
    eligible = []
    for points in frames:
        mask = points.is_anomaly.notna()
        if labeled:
            mask &= points.anomaly_label.notna()
        eligible.append(points.index[mask])
    shared, *others = eligible
    for ids in others:
        shared = shared.intersection(ids)
    return shared


def comparison_rows(first, second):
    common = common_ids((first, second))
    columns = ["is_anomaly"]
    if "display_id" in first:
        columns.append("display_id")
    rows = first.loc[common, columns].join(second.loc[common, "is_anomaly"].rename("is_anomaly_b"))
    a = rows.is_anomaly.eq(True)
    b = rows.is_anomaly_b.eq(True)
    return rows, {"different": a ^ b, "both": a & b, "a": a & ~b, "b": b & ~a}


def measurement_table(rows, key, names):
    table = rows[[]].copy()
    table["№ замера"] = rows.get("display_id", rows.index).astype(str)
    signals = {(True, False): names[0], (False, True): names[1], (True, True): "Оба метода"}
    table["Сработал"] = [signals[pair] for pair in zip(rows.is_anomaly, rows.is_anomaly_b)]
    state = st.dataframe(
        table, hide_index=True, height=37 + 5 * 36, key=key, width="stretch",
        on_select="rerun", selection_mode="single-row", row_height=36,
        column_config={"№ замера": st.column_config.TextColumn(width=105)},
    )
    selected = state.selection.rows
    return rows.index[selected[0]] if selected and selected[0] < len(rows) else None


def render_measurement_details(row, names):
    details = []
    for name, status in zip(names, (row.is_anomaly, row.is_anomaly_b)):
        tone = "is-signal" if status else "is-normal"
        details.append(
            f'<div class="comparison-measurement-row"><dt>{escape(name)}</dt>'
            f'<dd><span class="comparison-status {tone}">{STATUSES[status]}</span></dd></div>'
        )
    st.html(
        f'<div class="comparison-measurement"><h4>Замер № {escape(str(row.get("display_id", row.name)))}</h4>'
        f"<dl>{''.join(details)}</dl></div>"
    )


def render_differences(first, second, identity, methods):
    rows, masks = comparison_rows(first, second)
    names = [METHOD_LABELS[m] for m in methods]
    if methods[0] == methods[1]:
        names = [f"Метод {n} · {name}" for n, name in enumerate(names, 1)]
    st.html("<h3>Совпадения и расхождения</h3>")
    labels = {"different": "Расхождения", "both": "Оба метода",
              "a": "Только первый метод", "b": "Только второй метод"}
    counts = {key: int(mask.sum()) for key, mask in masks.items()}
    # Streamlit can retain the displayed option text when only format_func changes.
    counts_key = "_".join(str(counts[key]) for key in labels)
    preferred = st.session_state.get("comparison_signal_group_choice", "different")
    selected = st.selectbox(
        "Фильтр сигналов", list(labels), index=list(labels).index(preferred),
        format_func=lambda key: f"{labels[key]} ({counts[key]})",
        key=f"comparison_signal_group_{counts_key}", label_visibility="collapsed",
        filter_mode=None, disabled=rows.empty,
    ) or preferred
    st.session_state.comparison_signal_group_choice = selected
    visible = rows.loc[masks[selected]]
    selected_id = measurement_table(visible, f"comparison_rows_{hash((identity, selected))}", names)
    if selected_id is not None:
        render_measurement_details(visible.loc[selected_id], names)
    elif rows.empty:
        st.caption("Нет совместно проверенных замеров. Измени период или параметры методов.")
    elif visible.empty:
        st.caption("Для этого фильтра нет сигналов.")
    return selected_id


def render_ranking(mapping, metric, period, reference, calculations, group):
    with st.container(border=True, key="compare_ranking", height="stretch"):
        st.html("<h3>Рейтинг методов по F1</h3>")
        baseline = {}
        try:
            for method in methods_for(mapping):
                parameters = parameter_defaults(method)
                points = next(
                    (points for selected, settings, points in calculations
                     if selected == method and settings == parameters),
                    None,
                )
                if points is None:
                    points = load_points(mapping, metric, method, parameters)
                    points = attach_training_labels(points, reference, metric).set_index("source_row_id", drop=False)
                points = filter_series(points, group)
                baseline[method] = points_in_period(points, chart_viewport(period, points))
        except (CatalogError, TrainingLabelsError, FileError, psycopg.Error):
            st.warning("Не удалось получить расчёт со стандартными параметрами для рейтинга.")
            return
        shared = common_ids(baseline.values(), labeled=True)
        if shared.empty:
            st.info("Нет общих проверенных замеров с эталонной меткой.")
            return
        metrics = ("f1", "precision", "recall")
        entries = []
        for method, points in baseline.items():
            summary = summarize_points(points.loc[shared])
            entries.append((method, [summary[key] for key in metrics]))
        entries.sort(key=lambda entry: -1 if entry[1][0] is None else entry[1][0], reverse=True)
        body = []
        previous, place = None, 0
        for position, (method, values) in enumerate(entries, start=1):
            if values[0] != previous:
                place, previous = position, values[0]
            rank = place if values[0] is not None else "—"
            cells = "".join(f"<td>{format_score(value)}</td>" for value in values)
            body.append(f"<tr><td>{rank}</td><th scope='row'>{escape(METHOD_LABELS[method])}</th>{cells}</tr>")
        st.html(
            '<table class="comparison-ranking" aria-label="Рейтинг методов по F1">'
            '<thead><tr><th scope="col">Место</th><th scope="col">Метод</th>'
            '<th scope="col">F1</th><th scope="col">Precision</th>'
            '<th scope="col">Recall</th></tr></thead><tbody>'
            + "".join(body) + "</tbody></table>"
        )


def render_outcomes(first, second, methods):
    shared = common_ids((first, second), labeled=True)
    with st.container(border=True, key="compare_outcomes", height="stretch"):
        st.html("<h3>Сравнение результатов методов</h3>")
        if shared.empty:
            st.info("Нет общих проверенных замеров с эталонной меткой.")
            return
        summaries = [summarize_points(points.loc[shared]) for points in (first, second)]
        headings = "".join(
            f'<th scope="col">Метод {number}<br>{escape(METHOD_LABELS[method])}</th>'
            for number, method in zip(COMPARISON_METHOD_NUMERALS, methods)
        )
        outcomes = (
            ("tp", "Верно обнаружено"),
            ("fp", "Ложные срабатывания"),
            ("fn", "Пропуски"),
            ("tn", "Верная норма"),
            ("precision", "Precision"),
            ("recall", "Recall"),
            ("f1", "F1"),
        )
        body = []
        for key, label in outcomes:
            row_class = ' class="comparison-error-row"' if key in {"fp", "fn"} else ""
            values = [summary[key] for summary in summaries]
            if key in {"precision", "recall", "f1"}:
                values = [format_score(value) for value in values]
            cells = "".join(f"<td>{value}</td>" for value in values)
            body.append(f'<tr{row_class}><th scope="row">{label}</th>{cells}</tr>')
        st.html(
            '<table class="comparison-ranking comparison-outcomes" aria-label="Сравнение результатов методов">'
            f'<thead><tr><th scope="col">Результат</th>{headings}</tr></thead>'
            f"<tbody>{''.join(body)}</tbody></table>"
        )


def render_comparison(mapping, settings):
    methods = methods_for(mapping)
    seed_comparison(mapping, methods)
    with st.container(border=True, key="compare_filters", gap="small"):
        metric, period = series_filters(*st.columns(2, gap="small"), mapping["metrics"], PERIODS)
        first_controls, second_controls = st.columns(2, gap="small")
        first_number, second_number = COMPARISON_METHOD_NUMERALS
        with first_controls:
            method_a, params_a = method_controls("a", first_number, methods)
        with second_controls:
            method_b, params_b = method_controls("b", second_number, methods)
    try:
        first = load_points(mapping, metric, method_a, params_a, settings=settings)
        second = load_points(mapping, metric, method_b, params_b, settings=settings)
    except (CatalogError, FileError) as error:
        st.error(str(error))
        return
    except psycopg.Error:
        st.error("Не удалось получить расчёт из PostgreSQL. Проверь подключение.")
        st.button("Повторить расчёт", key="retry_comparison")
        return

    quality_error = None
    reference = None
    if mapping["source_mode"] == "training":
        try:
            reference = read_training_labels(catalog_metrics=mapping.get("catalog_metrics"))
            first, second = (attach_training_labels(points, reference, metric) for points in (first, second))
        except TrainingLabelsError as error:
            quality_error = str(error)
    first = first.set_index("source_row_id", drop=False)
    second = second.set_index("source_row_id", drop=False)
    with st.container(key="compare_workspace"):
        chart, differences = st.columns([2, 1], border=True)
    with chart:
        group = series_picker(first)
    first, second = filter_series(first, group), filter_series(second, group)
    if method_a in FORECAST_METHODS or method_b in FORECAST_METHODS:
        first = detection_points(first, method_a)
        second = detection_points(second, method_b)
        shared = first.index.intersection(second.index)
        first, second = first.loc[shared], second.loc[shared]
    viewport = chart_viewport(period, first)
    visible_a = points_in_period(first, viewport)
    visible_b = points_in_period(second, viewport)
    labeled = "anomaly_label" in first and "anomaly_label" in second
    identity = (
        mapping["source_mode"], mapping.get("connection_id"), mapping["schema"], mapping["table"],
        tuple(mapping["key_columns"]), tuple(mapping["group_columns"]), mapping["time"],
        metric, period, group, method_a, tuple(sorted(params_a.items())), method_b, tuple(sorted(params_b.items())),
    )
    with differences:
        selected_id = render_differences(visible_a, visible_b, identity, (method_a, method_b))
    with chart:
        st.html(f"<h3>{escape(metric)}</h3>")
        if first.empty or second.empty:
            st.info("За этот период замеров нет. Выбери другой период.")
        else:
            render_comparison_chart(
                first, second, period, (method_a, method_b), selected_id, labeled=labeled, viewport=viewport,
            )
    if labeled and reference is not None:
        with st.container(key="compare_quality"):
            calculations = ((method_a, params_a, first), (method_b, params_b, second))
            render_ranking(mapping, metric, period, reference, calculations, group)
            render_outcomes(visible_a, visible_b, (method_a, method_b))
    elif quality_error:
        st.warning(quality_error)
