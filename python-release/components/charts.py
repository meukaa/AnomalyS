from html import escape

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from config.analysis_options import COMPARISON_METHOD_NUMERALS, METHOD_LABELS as METHODS
from components.quality import reference_label


CHART_FONT = "-apple-system, BlinkMacSystemFont, system-ui, sans-serif"
SERIES_COLOR = "#6048db"
SIGNAL_COLOR = "#b74d1d"
INSUFFICIENT_HISTORY = "Мало данных для расчёта"
NO_DECISION = "Без решения"
CHART_CONFIG = {
    "displaylogo": False,
    "scrollZoom": False,
    "doubleClick": False,
    "displayModeBar": True,
    "locale": "ru",
    "locales": {"ru": {"dictionary": {
        "Zoom": "Выделить область",
        "Pan": "Переместить график",
        "Zoom in": "Увеличить",
        "Zoom out": "Уменьшить",
        "Reset axes": "Сбросить масштаб",
        "Download plot as a PNG": "Скачать график (PNG)",
    }}},
    "modeBarButtonsToRemove": ["autoScale2d", "lasso2d", "select2d", "toggleSpikelines"],
}
STATUSES = {True: "Срабатывание", False: "Норма", None: INSUFFICIENT_HISTORY}

def format_bound(value):
    if pd.isna(value):
        return "—"
    return str(float(value)).removesuffix(".0")


def format_time(stamp, show_date=True):
    label = stamp.strftime("%Y-%m-%d %H:%M:%S" if show_date else "%H:%M:%S")
    fraction = f"{stamp.microsecond:06d}{stamp.nanosecond:03d}".rstrip("0")
    return label + ("." + fraction if fraction else "")


REASONS = {"missing": "Нет значения", "warmup": "Прогрев", "gap": "Пропуск в окне"}


def status_label(point):
    if point.is_anomaly is None or pd.isna(point.is_anomaly):
        return REASONS.get(getattr(point, "reason", None), NO_DECISION)
    return STATUSES[point.is_anomaly]


def hover_bound(value):
    short = format(float(value), ".6g")
    return short if float(short) == float(value) else "≈ " + short


def hover_text(point, labeled, metric_label=None):
    label = metric_label or getattr(point, "metric", "Значение")
    series = " → ".join(str(part) for part in getattr(point, "series", ()))
    if label == "value" and series:
        label, series = series, ""
    lines = [
        f"<b>{escape(str(label), quote=False)} — {format_bound(point.value)}</b>",
        format_time(point.timestamp),
    ]
    if series:
        lines.append("Ряд: " + escape(series, quote=False))
    if not getattr(point, "technical_key", False):
        identifier = getattr(point, "display_id", point.source_row_id)
        lines.append("ID: " + escape(str(identifier), quote=False))
    lower, upper = point.lower_bound, point.upper_bound
    if pd.notna(lower) and pd.notna(upper):
        bounds = hover_bound(lower) if lower == upper else f"{hover_bound(lower)} — {hover_bound(upper)}"
        lines.append("Границы нормы: " + bounds if lower != upper else "Ожидаемое значение: " + bounds)
    elif pd.notna(lower):
        lines.append("Нижняя граница: " + hover_bound(lower))
    elif pd.notna(upper):
        lines.append("Верхняя граница: " + hover_bound(upper))
    status = status_label(point)
    if status == STATUSES[True]:
        if pd.notna(upper) and point.value > upper:
            status += " (выше нормы)"
        elif pd.notna(lower) and point.value < lower:
            status += " (ниже нормы)"
    lines.append(f"<b>{status}</b>")
    if labeled:
        lines.append("Эталонная метка: " + reference_label(point.anomaly_label))
    return "<br>".join(lines)


def build_chart(points, signals, period, *, labeled, viewport=None, metric_label=None):
    figure = go.Figure()
    bounds_style = {"color": "#9785d5", "width": 1, "dash": "dot", "simplify": False}
    breaks = set()
    if "series" in points:
        groups = points.series.tolist()
        breaks = {index for index in range(1, len(groups)) if groups[index] != groups[index - 1]}

    def with_gaps(values):
        result = []
        for index, value in enumerate(values):
            if index in breaks:
                result.append(None)
            result.append(value)
        return result

    times = with_gaps(points.timestamp)
    point_ids = with_gaps(points.source_row_id.astype(str))
    lower_only = points.upper_bound.isna().all() and points.lower_bound.notna().any()
    one_sided = lower_only or (points.lower_bound.isna().all() and points.upper_bound.notna().any())
    if not one_sided:
        figure.add_scatter(
            x=times, y=with_gaps(points.lower_bound), ids=point_ids, name="Нижняя граница", mode="lines",
            line=bounds_style, legendgroup="bounds", showlegend=False, hoverinfo="skip",
        )
    figure.add_scatter(
        x=times, y=with_gaps(points.lower_bound if lower_only else points.upper_bound), ids=point_ids,
        name="Нижняя граница" if lower_only else "Верхняя граница" if one_sided else "Границы нормы", mode="lines",
        line=bounds_style, legendgroup="upper_bound" if one_sided else "bounds",
        fill="none" if one_sided else "tonexty", fillcolor="rgba(96, 72, 219, .12)",
        hoverinfo="skip",
    )
    if points.baseline.notna().any():
        figure.add_scatter(
            x=times, y=with_gaps(points.baseline), ids=point_ids, name="Опорный уровень", mode="lines", visible="legendonly",
            line={"color": "#7e7591", "width": 1, "dash": "dash", "simplify": False}, hoverinfo="skip",
        )
    hover_by_id = {point.source_row_id: hover_text(point, labeled, metric_label) for point in points.itertuples()}
    hover = "%{hovertext}<extra></extra>"
    dense = len(points) > 500
    figure.add_scatter(
        x=times, y=with_gaps(points.value), ids=point_ids, name="Значение", mode="lines+markers",
        line={"color": SERIES_COLOR, "width": 1.25 if dense else 2.3, "simplify": False},
        marker={"size": 2 if dense else 5, "color": SERIES_COLOR},
        hovertext=with_gaps(hover_by_id[row_id] for row_id in points.source_row_id), hovertemplate=hover,
    )
    figure.add_scatter(
        x=signals.timestamp, y=signals.value, ids=signals.source_row_id.astype(str).tolist(),
        name="Срабатывание", mode="markers",
        marker={"color": SIGNAL_COLOR, "size": 7 if dense else 9, "line": {"color": "#fff", "width": 1.5}},
        hovertext=[hover_by_id[row_id] for row_id in signals.source_row_id], hovertemplate=hover,
    )
    crosshair = {
        "showspikes": True, "spikemode": "across", "spikesnap": "hovered data",
        "spikethickness": 1, "spikecolor": "#83789e", "spikedash": "dot",
    }
    first, last = points.timestamp.min(), points.timestamp.max()
    tick_format = "%d.%m %H:%M" if first.date() != last.date() else "%H:%M:%S"
    if last - first < pd.Timedelta(seconds=10) and (points.timestamp.dt.microsecond != 0).any():
        tick_format = "%H:%M:%S.%L"
    if first == last:
        first -= pd.Timedelta(seconds=1)
        last += pd.Timedelta(seconds=1)
    visible_range = viewport if viewport is not None and viewport[0] < viewport[1] else (first, last)
    figure.update_layout(
        template="plotly_white",
        height=420,
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="#fff",
        font={"family": CHART_FONT, "color": "#565870", "size": 12},
        margin={"l": 50, "r": 18, "t": 38, "b": 36},
        dragmode="pan" if viewport is not None else "zoom",
        hovermode="closest",
        hoverdistance=16,
        spikedistance=-1,
        hoverlabel={"bgcolor": "#251e3d", "bordercolor": "#251e3d", "font": {"family": CHART_FONT, "color": "#fff", "size": 13}},
        legend={"orientation": "h", "x": 0, "y": 0,
                "yref": "container", "yanchor": "bottom", "itemclick": "toggle"},
        xaxis={"range": visible_range, "minallowed": first, "maxallowed": last, "nticks": 5,
               "tickformat": tick_format,
               "gridcolor": "#f0eff5", **crosshair},
        yaxis={"fixedrange": True, "gridcolor": "#eae8f1", "zeroline": False, **crosshair},
        uirevision=f"period-{period}",
    )
    return figure


def render_series(metric, points, labeled, period, *, metric_label=None, viewport=None):
    title = metric_label or metric
    signals = points[points.is_anomaly.eq(True)]
    with st.container(key=f"result_chart_{metric}"):
        st.html(f"""
            <header class="series-heading">
                <h3>{escape(title)}</h3>
            </header>
        """)
        if points.empty or points.value.isna().all():
            st.info("За этот период нет значений для графика.")
            return
        figure = build_chart(points, signals, period, labeled=labeled, viewport=viewport, metric_label=title)
        st.plotly_chart(
            figure, key=f"result_plot_{metric}", theme=None, height=figure.layout.height,
            config={**CHART_CONFIG, "scrollZoom": viewport is not None},
            alt=f"{title}. График замеров и границ нормы.",
        )


def render_comparison_chart(first, second, period, methods, selected_id, *, labeled, viewport=None):
    figures = [
        build_chart(points, points[points.is_anomaly.eq(True)], period, labeled=labeled, viewport=viewport)
        for points in (first, second)
    ]
    figure = go.Figure(layout=figures[0].layout)
    axes = ("y", "y2")
    for number, panel, axis, method in zip(COMPARISON_METHOD_NUMERALS, figures, axes, methods):
        for trace in panel.data:
            trace.yaxis = axis
            trace.legendgroup = trace.legendgroup or trace.name
            trace.showlegend = (
                trace.showlegend is not False
                and (axis == "y" or trace.name not in {item.name for item in figures[0].data})
            )
            if trace.name == "Значение":
                trace.hovertext = [f"<b>Метод {number} — {METHODS[method]}</b><br>{content}"
                                   for content in trace.hovertext]
            elif trace.name == "Срабатывание":
                trace.hoverinfo, trace.hovertemplate = "skip", None
            figure.add_trace(trace)

    limits = pd.concat([points[["value", "lower_bound", "upper_bound", "baseline"]]
                        for points in (first, second)])
    lower, upper = limits.min().min(), limits.max().max()
    shared_range = None
    if pd.notna(lower) and pd.notna(upper):
        padding = max((upper - lower) * 0.06, abs(upper) * 0.005, 0.001)
        shared_range = [lower - padding, upper + padding]
    figure.update_layout(
        height=470,
        hovermode="x",
        hoversubplots="axis",
        hoverdistance=24,
        margin={"l": 57, "r": 18, "t": 32, "b": 78},
        xaxis={"anchor": "y2"},
        yaxis={"domain": [0.56, 1], "range": shared_range, "showspikes": False},
        yaxis2={**figures[0].layout.yaxis.to_plotly_json(), "domain": [0, 0.44],
                "matches": "y", "showspikes": False},
        uirevision=f"compare-{period}-{selected_id}",
    )
    for number, top, method in zip(COMPARISON_METHOD_NUMERALS, (1, 0.44), methods):
        figure.add_annotation(
            x=0, y=top, xref="paper", yref="paper", xanchor="left", yanchor="bottom",
            yshift=6, showarrow=False, text=f"<b>Метод {number} — {escape(METHODS[method])}</b>",
            font={"family": CHART_FONT, "size": 14, "color": "#1e2036"},
        )

    if selected_id is not None:
        selected = first.loc[selected_id]
        segment = first
        if "series" in first:
            segment = first[first.series.map(lambda series: series == selected.series)]
        position = segment.index.get_loc(selected_id)
        timestamp = selected.timestamp
        start, end = max(0, position - 3), min(len(segment) - 1, position + 3)
        if start != end:
            figure.update_xaxes(range=[segment.timestamp.iloc[start], segment.timestamp.iloc[end]])
        figure.add_shape(
            type="line", xref="x", yref="paper", x0=timestamp, x1=timestamp, y0=0, y1=1,
            line={"color": "#6048db", "dash": "dot", "width": 1.5},
        )
        for axis in axes:
            figure.add_scatter(
                x=[timestamp], y=[selected.value], yaxis=axis,
                mode="markers", marker={"size": 15, "symbol": "circle-open", "color": "#6048db"},
                showlegend=False, hoverinfo="skip",
            )

    st.plotly_chart(
        figure, key="comparison_plotly", theme=None, height=figure.layout.height,
        config={**CHART_CONFIG, "scrollZoom": viewport is not None},
        alt="Два графика замеров с общими шкалами времени и значения.",
    )
