from html import escape
from pathlib import Path
from uuid import uuid4

import streamlit as st

from components.preview import render_preview
from preprocessing.preparation import prepare
from config.column_roles import auxiliary_column
from config.limits import MAX_FILE_MB, MAX_FILE_ROWS
from preprocessing.profiler import suggest, summarize_file
from readers.loader import load_file
from readers.validation import FileError


TIME_MODES = {'auto': 'Авто', 'DMY': 'ДД/ММ/ГГГГ', 'MDY': 'ММ/ДД/ГГГГ'}
CODECS = {'auto': 'Авто', 'utf-8-sig': 'UTF-8', 'cp1251': 'Windows-1251', 'utf-16': 'UTF-16'}
SEPARATORS = {'auto': 'Авто', ',': 'Запятая', ';': 'Точка с запятой', '\t': 'Табуляция', '|': 'Черта'}


def file_picker(label, key, set_context, width='stretch'):
    st.file_uploader(label, type=['csv', 'json', 'xml'], key=key, width=width,
                     max_upload_size=MAX_FILE_MB, label_visibility='collapsed',
                     on_change=accept_upload, args=(set_context, key))


def accept_upload(set_context, key):
    upload = st.session_state[key]
    if upload is not None:
        identity = uuid4().hex
        set_context(('file', identity))
        st.session_state.file_input = (identity, upload.name, upload.getvalue())


def render_upload(set_context):
    with st.container(border=True, key="file_drop"):
        row_limit = f"{MAX_FILE_ROWS:,}".replace(",", " ")
        st.html(f"""
            <div class="upload-intro">
                <h3>Таблица с замерами</h3>
                <p>Для анализа используются последние <strong>{row_limit}</strong> записей.
                Если записей меньше, используется весь файл.</p>
            </div>
        """)
        file_picker('Загрузить файл', 'input_upload', set_context)
        st.html('<div class="upload-requirements"><p>CSV, JSON, XML</p></div>')


def choose(label, choices, default, key):
    return st.segmented_control(label, list(choices), default=default, required=True,
                                format_func=choices.get, key=key, wrap=True)


def preview_file(identity, name, data, set_context):
    state = st.session_state
    suffix = Path(name).suffix.lower()
    with st.container(horizontal=True, horizontal_alignment='distribute', vertical_alignment='center'):
        st.html(f'<div class="file-name"><span>{escape(suffix[1:].upper())}</span>'
                f'<strong>{escape(name)}</strong></div>', width='content')
        # A fresh picker for each preview also allows reselecting the same file.
        file_picker('Другой файл', f'replace_{identity}', set_context, width=165)

    codec = separator = 'auto'
    if suffix == '.csv':
        previous = state.get('file_csv_options', ('auto', 'auto'))
        with st.expander('Дополнительные настройки CSV', icon=':material/tune:'):
            codec = choose('Кодировка', CODECS, previous[0], f'codec_{identity}')
            separator = choose('Разделитель столбцов', SEPARATORS, previous[1], f'sep_{identity}')
        state.file_csv_options = (codec, separator)

    options = (identity, codec, separator)
    cached = state.get('file_preview')
    if not cached or cached[0] != options:
        state.pop('file_preview', None)
        try:
            raw = load_file(name, data, encoding=None if codec == 'auto' else codec,
                            delimiter=None if separator == 'auto' else separator)
        except FileError as error:
            st.error(str(error))
            if suffix == '.csv':
                st.caption('Проверь кодировку и разделитель в настройках CSV или выбери другой файл.')
            return None
        state.file_preview = (options, raw, suggest(raw))
    _, raw, suggestions = state.file_preview
    total = raw.attrs["total_rows"]
    render_preview(raw, total=total)
    if total > len(raw):
        st.info(f"Для анализа взяты последние {len(raw):,} записей из {total:,} в порядке файла.".replace(",", " "))
    if suffix == '.csv':
        st.caption(f"Кодировка {CODECS[raw.attrs['encoding']]}, разделитель столбцов «{SEPARATORS[raw.attrs['delimiter']].lower()}».")
    return raw, suggestions, options


def render_formats(raw, metrics, initial, scope):
    default_mode = initial.get('time_mode')
    if default_mode not in TIME_MODES:
        default_mode = 'auto'
    mode = choose('Формат даты и времени', TIME_MODES, default_mode, f'mode_{scope}')
    st.caption('На графике и в таблице — 2025-12-20 15:30:00. Время с часовым поясом приводится к UTC.')
    if mode == 'auto':
        st.caption('При неоднозначной дате день идёт первым. Например, 03/04/2025 — 3 апреля.')
    commas = sum(raw[c].str.contains(',', regex=False, na=False).sum() for c in metrics)
    dots = sum(raw[c].str.contains('.', regex=False, na=False).sum() for c in metrics)
    choices = {'auto': 'Авто (запятая)', '.': 'Точка'} if commas > dots else {'auto': 'Авто (точка)', ',': 'Запятая'}
    default = initial.get('decimal', 'auto')
    decimal = choose('Десятичный разделитель', choices, default if default in choices else 'auto',
                     f'decimal_{scope}_{commas > dots}')
    return mode, decimal


def suggest_group(raw, time, candidates):
    """Offer one unambiguous repeated category that separates simultaneous readings."""
    valid = raw[time].notna()
    if not raw.loc[valid, time].duplicated().any():
        return None
    match = None
    for column in candidates:
        values = raw.loc[valid, column]
        if values.isna().any() or values.nunique() < 2 or values.value_counts().min() < 3:
            continue
        if not raw.loc[valid, [time, column]].duplicated().any():
            if match is not None:
                return None
            match = column
    return match


def apply_group(key, column):
    st.session_state[key] = [column]


def render_roles(raw, suggestions, options, identity, name):
    state = st.session_state
    initial = state.get('mapping') or {}
    if initial.get('read_options') != options:
        initial = {}
    scope = f'{identity}_{options[1]}_{list(SEPARATORS).index(options[2])}'
    default_time, numeric = suggestions
    names = list(raw)
    st.html('<h3>Столбцы анализа</h3>')
    time_slot, group_slot = st.columns(2)
    time = time_slot.selectbox('Дата и время замера', names, index=names.index(initial.get('time', default_time)),
                               key=f'time_{scope}')
    metric_slot = st.container(key='file_metrics', gap='xsmall')
    with st.expander('Форматы и идентификатор', icon=':material/tune:'):
        candidates = [None] + [n for n in names if n != time]
        previous = initial.get('identifier')
        identifier = st.selectbox('Идентификатор записи', candidates,
            index=candidates.index(previous) if previous in candidates else 0,
            format_func=lambda value: value or 'Автоматически (номер записи)',
            key=f'id_{scope}_{time}')
        format_slot = st.container()

    group_options = [n for n in names if n not in (time, identifier)]
    group_key = f'groups_{scope}_{time}_{identifier}'
    groups = group_slot.multiselect('Группировка', group_options,
        default=[n for n in initial.get('group_columns', []) if n in group_options],
        placeholder='Без группировки', key=group_key)
    available = [n for n in group_options if n not in groups]
    defaults = [n for n in numeric if not auxiliary_column(n)]
    extra = [n for n in available if n not in defaults]
    selected = state.get('file_metric_choices', {}).get(scope, initial.get('metrics', defaults))
    if extra and not format_slot.toggle('Показать остальные столбцы в показателях',
                                        value=any(n in extra for n in selected) or not set(defaults).intersection(available),
                                        key=f'extra_{scope}_{time}_{identifier}_{groups}'):
        available = [n for n in available if n in defaults]
    with metric_slot:
        st.html('<h4>Показатели</h4>')
        if not available:
            st.info('Проверь группировку или включи остальные столбцы в разделе «Форматы и идентификатор».')
            return
        visible_names = set(available)
        metrics = st.pills('Показатели', available, selection_mode='multi', wrap=True,
                           default=[n for n in selected if n in available], label_visibility='collapsed',
                           key=f'metrics_{scope}_{tuple(i for i, n in enumerate(names) if n in visible_names)}')
        state.file_metric_choices = {scope: metrics}
        if not metrics:
            st.info('Выбери хотя бы один числовой показатель.')
            return
    with format_slot:
        mode, decimal = render_formats(raw, metrics, initial, scope)

    total = len(raw)
    for columns, label, required in [
        ([time], 'с пустым временем', True),
        (groups, 'с пропусками в группировке', True),
        (metrics, 'с пропусками в выбранных показателях', False),
    ]:
        if not columns:
            continue
        missing = raw[columns].isna().any(axis=1)
        count = int(missing.sum())
        if not count:
            continue
        if count == len(raw) and required:
            st.error(f'Все оставшиеся записи {label}. Проверь выбор столбцов.')
            return
        st.warning(f'Записей {label} — {count} из {len(raw)}. После исключения останется {len(raw)-count}.')
        if not required:
            st.caption('Строка исключается для всех выбранных показателей. Для CatBoost и Seasonal Median нужен ряд без пропусков.')
        if st.checkbox(f'Продолжить без записей {label}', key=f'skip_{scope}_{time}_{groups}_{columns}_{total-len(raw)}'):
            raw = raw.loc[~missing]
            if raw.empty:
                st.error('После исключения не осталось записей. Измени выбор показателей.')
                return
        elif required:
            return

    skipped = total - len(raw)
    try:
        prepared = prepare(raw, time, groups, metrics, mode, identifier=identifier, decimal=decimal)
        summary = summarize_file(*prepared)
    except FileError as error:
        st.error(str(error))
        return
    if summary['max_series_length'] < 3:
        st.warning('Нужно хотя бы три замера в одном ряду. Проверь группировку.')
        return
    if summary['has_repeated_times']:
        candidates = [n for n in extra if n not in metrics and not auxiliary_column(n)]
        suggestion = suggest_group(raw, time, candidates) if not groups else None
        if suggestion:
            with st.container(horizontal=True, vertical_alignment='center', horizontal_alignment='distribute'):
                st.caption('Есть одновременные замеры', width='content')
                st.button(f'Разделить по {suggestion}', icon=':material/account_tree:',
                          on_click=apply_group, args=(group_key, suggestion))
        else:
            st.warning('Время повторяется. Для таких замеров сохранён порядок строк файла.')
    if summary['has_missing']:
        st.warning('Точки с пропусками в значении или в окне останутся без решения.')
    st.html(f'<div class="file-ready">Готово к анализу<span>Рядов {summary["series_count"]}</span></div>')
    if st.button('Открыть дашборд', type='primary', icon=':material/arrow_forward:',
                 icon_position='right', width='stretch'):
        state.pop('dashboard_result', None)
        state.pop('comparison_seed', None)
        state.pop('dashboard_series', None)
        state.file_prepared = prepared
        state.mapping = dict(source_mode='file', connection_id=identity, schema='file', table=name,
                             read_options=options, identifier=identifier, decimal=decimal, skipped=skipped,
                             time=time, time_mode=mode, group_columns=groups, key_columns=[],
                             metrics=metrics)
        st.switch_page('views/results.py')


def render_file_setup(set_context):
    source = st.session_state.get('file_input')
    if source is None:
        render_upload(set_context)
        return
    identity, name, data = source
    with st.container(key='file_workspace'):
        left, right = st.columns([1.05, 1], gap='medium')
        with left, st.container(border=True, key='file_preview_panel'):
            preview = preview_file(identity, name, data, set_context)
            if preview is None:
                return
        with right, st.container(border=True, key='file_roles'):
            render_roles(*preview, identity, name)
