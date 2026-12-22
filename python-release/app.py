from pathlib import Path

import streamlit as st

BASE_DIR = Path(__file__).resolve().parent
icon_path = BASE_DIR / "assets" / "images" / "logo.jpeg"

st.set_page_config(
    page_title="AnomalyS — Анализ временных рядов",
    page_icon=str(icon_path),
    layout="wide",
    initial_sidebar_state="auto",
)
sources = st.Page("views/source.py", title="Источники данных", icon=":material/database:", default=True)
settings = st.Page("views/settings.py", title="Настройка данных", icon=":material/tune:", url_path="settings")
results = st.Page("views/results.py", title="Обнаружение аномалий", icon=":material/monitoring:", url_path="results")
page = st.navigation([sources, settings, results], position="hidden")
st.html(BASE_DIR / "assets" / "styles" / "dashboard.css")

page.run()
