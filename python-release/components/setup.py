from pathlib import Path
from uuid import uuid4

import pandas as pd
import psycopg
import streamlit as st

from components.preview import render_preview
from components.navigation import page_header

from components.file_setup import render_file_setup
from db.catalog import CatalogError, read_table, validate_fallback_key, source_counts
from db.connection import connect
from db.training import load_training_catalog


HERE = Path(__file__).resolve().parents[1] / "assets"


def find_table(catalog, payload):
    if not isinstance(payload, dict):
        return None
    schema = next((item for item in catalog if item["name"] == payload.get("schema")), None)
    if schema is None:
        return None
    return next((item for item in schema["tables"] if item["name"] == payload.get("table")), None)


def validate_mapping(catalog, payload):
    table = find_table(catalog, payload)
    if table is None:
        return None

    allowed_metrics = [metric["name"] for metric in table["metrics"]]
    metrics = payload.get("metrics")
    time = payload.get("time")
    groups = payload.get("groups", [])
    if (
        time not in table["timeColumns"]
        or not isinstance(groups, list)
        or any(group not in table["groupColumns"] for group in groups)
        or len(set(groups)) != len(groups)
        or not isinstance(metrics, list) or not metrics
        or any(metric not in allowed_metrics for metric in metrics)
        or len(set(metrics)) != len(metrics) or set(groups).intersection(metrics)
    ):
        return None

    return {
        "schema": payload["schema"],
        "table": table["name"],
        "time": time,
        "time_is_date": time in table.get("dateColumns", []),
        "metrics": metrics,
        **({"catalog_metrics": allowed_metrics} if "fixedGroupColumns" in table else {}),
        "group_columns": table.get("fixedGroupColumns", groups),
        "key_columns": table.get("keyColumns", []),
    }


def set_source_context(context):
    if "source_context" in st.session_state and st.session_state.source_context == context:
        return

    for key in ("mapping", "pending_mapping", "file_input", "file_prepared", "file_preview",
                "file_csv_options", "file_metric_choices", "dashboard_result", "comparison_seed", "postgres_settings",
                "postgres_catalog", "postgres_selection", "postgres_selection_error", "setup_feedback"):
        st.session_state.pop(key, None)
    st.session_state.source_context = context
    st.session_state.role_storage_scope = uuid4().hex


def finish_check(error=None):
    # A new response also resets the component on repeated identical errors.
    st.session_state.setup_feedback = {"id": uuid4().hex, "error": error}
    st.rerun()


def render_setup():
    assets = HERE / "setup"
    requested_source = st.query_params.get("source")
    if requested_source in ("training", "postgres", "file"):
        st.session_state.source_mode = requested_source
    source_mode = st.session_state.get("source_mode", "training")
    postgres = source_mode == "postgres"
    settings = st.session_state.get("postgres_settings") if postgres else None
    if postgres and settings is None:
        st.switch_page("views/source.py")
    setup = st.components.v2.component(
        "anomalys_data_setup",
        html='<div class="setup-app"></div>',
        css=(assets / "setup.css").read_text(encoding="utf-8"),
        js=(assets / "setup.js").read_text(encoding="utf-8"),
    )
    page_header()
    if source_mode == "file":
        if (st.session_state.get("source_context") or (None,))[0] != "file":
            set_source_context(("file", None))
        render_file_setup(set_source_context)
        return
    if postgres:
        catalog = st.session_state.postgres_catalog
        connection_id = st.session_state.source_context[1]
        selection = st.session_state.get("postgres_selection")
        if selection and "totalRows" not in selection["table"]:
            # Refresh previews kept in sessions opened before row counts were added.
            try:
                with connect(**settings) as connection:
                    selection["table"] = read_table(connection, selection["schema"], selection["table"]["name"])
            except (CatalogError, psycopg.Error):
                st.session_state.pop("postgres_selection", None)
                selection = None
                st.warning("Не удалось обновить предпросмотр. Выбери таблицу заново.")
        if not catalog:
            st.info("У этого пользователя нет доступных для чтения таблиц.")
            return
    else:
        context = st.session_state.get("source_context")
        if not context or context[0] != "training":
            set_source_context(("training",))
        try:
            connection_id, catalog = load_training_catalog()
        except (OSError, psycopg.Error, CatalogError) as error:
            set_source_context(None)
            if isinstance(error, CatalogError):
                st.error(str(error))
            else:
                st.error("Не удалось подключиться к учебной базе. Проверь PostgreSQL и настройки подключения.")
            st.button("Повторить подключение", key="retry_data_source")
            return
        set_source_context(("training", connection_id))
        selection = None

    initial = st.session_state.get("mapping") or {}
    if message := st.session_state.get("postgres_selection_error"):
        st.warning(message)
    data = {
        "feedback": st.session_state.pop("setup_feedback", None),
        "catalog": catalog,
        "initial": {key: initial[key] for key in ("schema", "table", "time", "metrics", "group_columns")
                    if key in initial},
        "selection": selection,
        "database": settings["dbname"] if postgres else "Учебная база",
        "postgres": postgres,
        "storageScope": st.session_state.role_storage_scope,
    }
    left, right = st.columns([1.05, 1], gap="medium")
    with left, st.container(border=True, key="file_preview_panel"):
        source = setup(data={**data, "panel": "source"}, key=f"source_picker_{source_mode}",
                       on_select_change=lambda: None, width="stretch", height="content")
        table = (selection or {}).get("table") if postgres else catalog[0]["tables"][0]
        if table:
            columns = [name for name in table["columns"] if postgres or not name.startswith("anomaly_")]
            frame = pd.DataFrame(table["rows"], columns=columns)
            render_preview(frame, total=table["totalRows"])
    with right:
        result = setup(data={**data, "panel": "roles"}, key=f"anomalys_setup_{source_mode}",
                       on_submit_change=lambda: None, width="stretch", height="content")
    if postgres and source.select is not None:
        if find_table(catalog, source.select) is None:
            st.error("Выбери таблицу из каталога подключения.")
            return
        st.session_state.pop("pending_mapping", None)
        schema, table = source.select["schema"], source.select["table"]
        st.session_state.pop("postgres_selection_error", None)
        st.session_state.pop("mapping", None)
        try:
            with connect(**settings) as connection:
                details = read_table(connection, schema, table)
            st.session_state.postgres_selection = {"schema": schema, "table": details}
        except (CatalogError, psycopg.Error):
            st.session_state.pop("postgres_selection", None)
            st.session_state.postgres_selection_error = "Не удалось прочитать таблицу. Проверь доступ и выбери её снова."
        st.rerun()

    if result.submit is not None:
        if postgres:
            catalog = [{"name": selection["schema"], "tables": [selection["table"]]}] if selection else []
        mapping = validate_mapping(catalog, result.submit)
        if mapping is None:
            finish_check("Проверь столбец времени и выбранные показатели.")
            return
        mapping["source_mode"] = source_mode
        mapping["connection_id"] = connection_id
        if postgres:
            st.session_state.pop("pending_mapping", None)
            try:
                with connect(**settings) as connection:
                    counts = source_counts(connection, mapping["schema"], mapping["table"], mapping["time"])
                    if not mapping["key_columns"]:
                        keys = mapping["group_columns"].copy()
                        keys.append(mapping["time"])
                        validate_fallback_key(connection, mapping["schema"], mapping["table"], keys)
                        mapping["key_columns"] = keys
                        mapping["derived_key"] = True
            except CatalogError as error:
                finish_check(str(error))
                return
            except psycopg.Error:
                finish_check("Не удалось проверить таблицу. Проверь подключение.")
                return
            mapping["skipped"] = counts["missing"]
            if counts["missing"]:
                st.session_state.pending_mapping = (mapping, counts["total"])
                finish_check()
        if not mapping.get("skipped"):
            open_results(mapping)
    if postgres and st.session_state.get("pending_mapping"):
        mapping, total = st.session_state.pending_mapping
        skipped = mapping["skipped"]
        st.warning(f'Поле «{mapping["time"]}». Всего строк — {total}, без времени — {skipped}. '
                   f'Останется — {total-skipped}.')
        if st.button("Продолжить без строк с пустым временем"):
            open_results(mapping)
        if st.button("Изменить выбор"):
            st.session_state.pop("pending_mapping", None)
            st.rerun()


def open_results(mapping):
    st.session_state.pop("pending_mapping", None)
    st.session_state.pop("dashboard_result", None)
    st.session_state.pop("dashboard_series", None)
    st.session_state.mapping = mapping
    st.switch_page("views/results.py")
