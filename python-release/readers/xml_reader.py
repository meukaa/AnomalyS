from collections import deque
from xml.parsers import expat

from config.limits import MAX_FILE_ROWS
from .validation import FileError, record


ROW_DEPTH = 2
FIELD_DEPTH = 3


def reject_doctype(*args):
    raise FileError("XML с DTD и объявлениями сущностей не поддерживается.")


def read(data):
    rows = deque(maxlen=MAX_FILE_ROWS)
    total = 0
    row_tag = None
    fields = []
    text = []

    # Допустимы три уровня XML — корень, запись и поле записи.
    depth = 0

    def start_element(name, attributes):
        nonlocal depth, row_tag
        depth += 1
        if attributes or depth > FIELD_DEPTH:
            raise FileError("XML должен содержать записи с простыми полями без атрибутов.")
        if depth != ROW_DEPTH:
            return

        if row_tag is None:
            row_tag = name
        elif name != row_tag:
            raise FileError("У записей XML должны быть одинаковые теги.")

    def read_text(chunk):
        if depth == FIELD_DEPTH:
            text.append(chunk)
        elif chunk.strip():
            raise FileError("Текст XML допустим только внутри поля записи.")

    def end_element(name):
        nonlocal depth, total
        if depth == FIELD_DEPTH:
            value = "".join(text)
            fields.append((name, value))
            text.clear()
        elif depth == ROW_DEPTH:
            rows.append(record(fields))
            fields.clear()
            total += 1
        depth -= 1

    parser = expat.ParserCreate("UTF-8")
    parser.StartDoctypeDeclHandler = reject_doctype
    parser.EntityDeclHandler = reject_doctype
    parser.StartElementHandler = start_element
    parser.CharacterDataHandler = read_text
    parser.EndElementHandler = end_element
    document = data.decode("utf-8-sig")
    parser.Parse(document, True)
    return list(rows), total
