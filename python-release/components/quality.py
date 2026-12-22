import pandas as pd
import streamlit as st


def reference_label(label):
    if pd.isna(label):
        return "Нет метки"
    return "Аномалия" if label == 1 else "Норма"


def format_score(value):
    if value is None:
        return "—"
    return f"{value * 100:.1f}".removesuffix(".0").replace(".", ",") + "%"


def confusion_matrix(summary):
    return f"""
        <table class="confusion-table" aria-label="Матрица ошибок">
            <thead>
                <tr>
                    <th scope="col">Решение метода</th>
                    <th scope="col">Аномалия по разметке</th>
                    <th scope="col">Норма по разметке</th>
                </tr>
            </thead>
            <tbody>
                <tr>
                    <th scope="row">Есть сигнал</th>
                    <td>TP {summary["tp"]}</td>
                    <td>FP {summary["fp"]}</td>
                </tr>
                <tr>
                    <th scope="row">Нет сигнала</th>
                    <td>FN {summary["fn"]}</td>
                    <td>TN {summary["tn"]}</td>
                </tr>
            </tbody>
        </table>
    """


def quality_panel(summary):
    st.html("<h3>Качество по разметке</h3><h4>Матрица ошибок</h4>")
    if not summary["labeled_checked_count"]:
        st.info("В этом периоде нет проверенных замеров с эталонной меткой.")
        return
    st.html(confusion_matrix(summary))
    measures = (
        ("precision", "Precision", "Верные среди срабатываний"),
        ("recall", "Recall", "Найденные среди аномалий"),
        ("f1", "F1", "Среднее гармоническое"),
    )
    items = []
    for key, label, description in measures:
        value = format_score(summary[key])
        items.append(f"<div><dt>{label}<small>{description}</small></dt><dd>{value}</dd></div>")
    st.html('<dl class="quality-scores">' + "".join(items) + "</dl>")


