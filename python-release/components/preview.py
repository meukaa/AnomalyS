import streamlit as st

from config.limits import PREVIEW_ROWS


def render_preview(frame, *, total):
    rows = frame.head(PREVIEW_ROWS)
    count = f"Всего строк {total:,}".replace(",", " ")
    st.html(f'<div class="file-preview-title"><h3>Предпросмотр</h3><span>{count}</span></div>')
    st.dataframe(rows, hide_index=True, width="stretch", height=36 * len(rows) + 39)
