from pathlib import Path
from uuid import uuid4

import psycopg
import streamlit as st

from components.setup import set_source_context
from db.catalog import load_catalog


source_page = Path(__file__).resolve().parents[1] / "assets" / "source" / "source"
st.html(source_page.with_suffix(".css"))
source = st.components.v2.component(
    "anomalys_sources",
    html=source_page.with_suffix(".html").read_text(encoding="utf-8"),
    js=source_page.with_suffix(".js").read_text(encoding="utf-8"),
    isolate_styles=False,
)
result = source(
    data=st.session_state.get("connection_form", {"fields": {}}),
    key="anomalys_sources",
    on_choose_change=lambda: None,
    on_connect_change=lambda: None,
)
if result.choose in ("file", "training"):
    set_source_context((result.choose, uuid4().hex))
    st.session_state.source_mode = result.choose
    st.session_state.pop("connection_form", None)
    st.switch_page("views/settings.py", query_params={"source": result.choose})
if isinstance(result.connect, dict):
    fields = {
        key: value.strip()
        for key in ("host", "port", "dbname", "user")
        if isinstance(value := result.connect.get(key), str)
    }
    password = result.connect.get("password")
    try:
        if (
            len(fields) != 4 or not all(fields.values())
            or not fields["port"].isascii() or not fields["port"].isdigit()
            or not 1 <= int(fields["port"]) <= 65535
            or not isinstance(password, str)
            or any("\0" in value for value in (*fields.values(), password))
        ):
            raise ValueError
        settings = {**fields, "password": password}
        catalog = load_catalog(settings)
    except ValueError:
        error = "Проверь хост, имя базы, пользователя и порт от 1 до 65535."
    except psycopg.Error:
        error = "Не удалось подключиться к PostgreSQL. Проверь адрес, порт и реквизиты."
    else:
        set_source_context(("postgres", uuid4().hex))
        st.session_state.postgres_settings = settings
        st.session_state.postgres_catalog = catalog
        st.session_state.source_mode = "postgres"
        st.session_state.pop("connection_form", None)
        st.switch_page("views/settings.py")
    st.session_state.connection_form = {"fields": fields, "error": error}
    st.rerun()
