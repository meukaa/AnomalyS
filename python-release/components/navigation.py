import streamlit as st


def page_header(*, results=False, refresh=False):
    stage = 3 if results else 2
    steps = []
    for index, label in enumerate(("Источник", "Настройка", "Дашборд"), 1):
        current = ' aria-current="step"' if index == stage else ""
        steps.append(f'<li{current}><span aria-hidden="true">{index}</span>{label}</li>')
    page = "results" if results else "settings"
    st.html(f"""
        <div class="workflow" data-page="{page}">
            <div class="wordmark">AnomalyS</div>
            <ol class="dashboard-steps" aria-label="Этапы">{''.join(steps)}</ol>
        </div>
    """)
    with st.container(key="page_nav", horizontal=True, horizontal_alignment="distribute",
                      vertical_alignment="center"):
        st.title("Обнаружение аномалий" if results else "Настройка данных", anchor=False, width="content")
        with st.container(horizontal=True, width="content", vertical_alignment="center", gap="small"):
            st.page_link("views/settings.py" if results else "views/source.py",
                         label="К настройке данных" if results else "К источникам", icon=":material/arrow_back:")
            if refresh and st.button("Обновить данные", icon=":material/refresh:"):
                st.session_state.pop("dashboard_result", None)
                st.session_state.pop("comparison_seed", None)
