from copy import deepcopy
from html import escape

import pandas as pd
import psycopg
import streamlit as st

from components.navigation import page_header

from config.analysis_options import methods_for
from readers.validation import FileError
from components.charts import NO_DECISION, REASONS, format_bound, format_time, render_series
from components.comparison import render_comparison
from services.analysis import PERIODS, detection_points, chart_viewport, load_points, points_in_period
from components.parameters import dashboard_controls, parameter_controls, reset_parameters, series_picker, filter_series
from components.quality import quality_panel
from services.metrics import summarize_points
from db.catalog import CatalogError
from services.training_quality import TrainingLabelsError, attach_training_labels, read_training_labels


STATUS = {True: "Срабатывание", False: "Норма"}


def render_kpis(summary, *, quality_error=None):
    kpis = (
        ("total", "Всего замеров", summary["total_count"]),
        ("checked", "Проверено", summary["checked_count"]),
        ("warmup", NO_DECISION, summary["no_decision_count"]),
        ("signals", "Срабатывания", summary["signal_count"]),
    )
    has_quality = "labeled_checked_count" in summary or quality_error is not None
    layout = (st.container(key="labeled_summary") if has_quality else
              st.grid(4, min_column_width=145, key="dashboard_kpis"))
    with layout:
        for key, label, value in kpis:
            with st.container(border=True, key=f"result_stat_{key}", height="stretch",
                              vertical_alignment="center"):
                st.metric(label, value)
        if has_quality:
            with st.container(border=True, key="dashboard_quality", gap="xxsmall", height="stretch"):
                if quality_error:
                    st.html("<h3>Качество по разметке</h3>")
                    st.warning(quality_error)
                else:
                    quality_panel(summary)


@st.fragment
def journal(points, labeled, metric, grouped=False):
    st.html("<h3>Замеры</h3>")
    with st.container(horizontal=True, horizontal_alignment="distribute", vertical_alignment="center"):
        count = st.empty()
        only_signals = st.toggle("Только срабатывания", value=True, key="dashboard_only_signals")
        rows = points[points.is_anomaly.eq(True)] if only_signals else points
        count.caption(f"Показано {len(rows)} из {len(points)} замеров", width="content")
    if rows.empty:
        if points.empty:
            st.info("За этот период замеров нет. Выбери другой период.")
        elif not points.is_anomaly.notna().any():
            st.info("В этом периоде ни один замер не прошёл проверку. Выключи «Только срабатывания», чтобы увидеть исходные значения.")
        else:
            st.info("Срабатываний нет. Выключи «Только срабатывания», чтобы увидеть все замеры.")
        return

    rows = rows.assign(status=rows.is_anomaly.map(STATUS).fillna(rows.reason.map(REASONS)).fillna(NO_DECISION))
    if "display_id" in rows:
        rows = rows.assign(source_row_id=rows.display_id)
    columns = {
        "source_row_id": "№",
        "timestamp": "Время",
        "value": "Значение",
        "status": "Статус",
    }
    if grouped:
        columns["series"] = "Ряд"
        rows = rows.assign(series=rows.series.map(lambda key: " → ".join(key)))
    if labeled:
        columns["anomaly_label"] = "Метка"
    rows = rows[list(columns)]
    headings = "".join(f'<th scope="col">{label}</th>' for label in columns.values())
    body = []
    for row in rows.itertuples(index=False):
        cells = (
            escape(str(row.source_row_id)), f'<span class="journal-time">{format_time(row.timestamp)}</span>',
            format_bound(row.value), escape(row.status),
        )
        if grouped:
            cells += (escape(row.series),)
        if labeled:
            cells += ("—" if pd.isna(row.anomaly_label) else str(row.anomaly_label),)
        body.append("<tr>" + "".join(f"<td>{value}</td>" for value in cells) + "</tr>")
    st.html(f"""
        <div class="journal-scroll" tabindex="0" role="region" aria-label="Таблица замеров">
            <table><thead><tr>{headings}</tr></thead><tbody>{"".join(body)}</tbody></table>
        </div>
    """)
    if grouped:
        rows = rows.assign(series=rows.series.map(
            lambda text: "'" + text if text.startswith(("=", "+", "-", "@")) else text))
    if "display_id" in points:
        rows = rows.assign(source_row_id=rows.source_row_id.map(
            lambda text: "'" + text if text.startswith(("=", "+", "-", "@")) else text))
    st.download_button(
        "Скачать CSV", rows.to_csv(index=False).encode("utf-8-sig"), f"anomalys-{metric}.csv",
        mime="text/csv", on_click="ignore",
    )


def render_analysis(mapping, settings):
    metric, method, period = dashboard_controls(
        mapping["metrics"], methods_for(mapping), PERIODS,
    )
    feedback = st.empty()
    with st.container(border=True, key="dashboard_reading"):
        chart, side = st.columns([2.65, 1], gap="medium")
        with side, st.container(key="series_parameters", height="stretch", border=False):
            st.html("<h3>Параметры</h3>")
            parameters = parameter_controls(method)
            st.button("Сбросить параметры", icon=":material/restart_alt:", key="reset_parameters",
                      on_click=reset_parameters, args=(method,))
    training = mapping["source_mode"] == "training"
    draft = (metric, method, parameters)
    result = st.session_state.get("dashboard_result")
    if result is not None and result["mapping"] != mapping:
        st.session_state.pop("dashboard_result", None)
        result = None
    if result is None or draft != result["inputs"]:
        try:
            points = load_points(mapping, *draft, settings=settings)
        except (CatalogError, FileError) as error:
            feedback.error(str(error))
            return
        except psycopg.Error:
            feedback.error("Не удалось получить расчёт из PostgreSQL. Проверь подключение.")
            st.button("Повторить расчёт", key="retry_analysis")
            return
        result = {
            "mapping": deepcopy(mapping),
            "inputs": draft,
            "points": points,
        }
        st.session_state.dashboard_result = result
    points = result["points"]
    quality_error = None
    if training:
        try:
            points = attach_training_labels(points, read_training_labels(catalog_metrics=mapping.get("catalog_metrics")), metric)
        except TrainingLabelsError as error:
            quality_error = str(error)
    with chart:
        points = filter_series(points, series_picker(points))
    points = detection_points(points, method)
    viewport = chart_viewport(period, points)
    visible = points_in_period(points, viewport)
    labeled = "anomaly_label" in points
    with chart:
        render_series(metric, points, labeled, period, metric_label=metric, viewport=viewport)
    if mapping["source_mode"] == "file" and not visible.is_anomaly.notna().any():
        st.info("Нет полного окна. Уменьши число предыдущих замеров или проверь пропуски и группировку.")
    summary = summarize_points(visible)
    render_kpis(summary, quality_error=quality_error)
    with st.container(border=True, key="dashboard_records"):
        journal(visible, labeled, metric, mapping["source_mode"] == "file" and bool(mapping["group_columns"]))


if not (mapping := st.session_state.get("mapping")):
    st.switch_page("views/settings.py")

settings = st.session_state.get("postgres_settings")
if mapping["source_mode"] == "file":
    settings = st.session_state.get("file_prepared")
    if settings is None or st.session_state.get("source_context") != ("file", mapping["connection_id"]):
        st.switch_page("views/settings.py")
if mapping["source_mode"] == "postgres" and (
    settings is None or st.session_state.get("source_context") != ("postgres", mapping["connection_id"])
):
    st.switch_page("views/source.py")

page_header(results=True, refresh=mapping["source_mode"] == "postgres")
if mapping.get("skipped"):
    st.caption(f"При настройке исключено строк без времени — {mapping['skipped']}.")
analysis_tab, comparison_tab = st.tabs(
    ["Анализ ряда", "Сравнение методов"], key="dashboard_tabs", on_change="rerun",
)
if analysis_tab.open:
    with analysis_tab:
        render_analysis(mapping, settings)
if comparison_tab.open:
    with comparison_tab:
        render_comparison(mapping, settings)
