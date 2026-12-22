import csv
from codecs import BOM_UTF16_BE, BOM_UTF16_LE
from collections import deque
from io import StringIO

from config.limits import MAX_FILE_ROWS
from .validation import FileError, column_names


DELIMITERS = (",", ";", "\t", "|")
SAMPLE_ROWS = 30


def decode_csv(data, encoding):
    if encoding:
        return data.decode(encoding), encoding
    if data.startswith((BOM_UTF16_LE, BOM_UTF16_BE)):
        return data.decode("utf-16"), "utf-16"

    try:
        return data.decode("utf-8-sig"), "utf-8-sig"
    except UnicodeDecodeError:
        return data.decode("cp1251"), "cp1251"


def delimiter_score(text, delimiter):
    reader = csv.reader(StringIO(text, newline=""), delimiter=delimiter)
    widths = []
    for row in reader:
        if row:
            widths.append(len(row))
        if len(widths) == SAMPLE_ROWS:
            break

    if not widths or widths[0] < 2:
        return 0, 0

    column_count = widths[0]
    matches = widths.count(column_count)
    return matches / len(widths), column_count


def detect_delimiter(text):
    # При равной доле совпадений выбираем разделитель, который дал больше столбцов.
    best_delimiter = DELIMITERS[0]
    best_score = (0, 0)
    for delimiter in DELIMITERS:
        score = delimiter_score(text, delimiter)
        if score > best_score:
            best_score = score
            best_delimiter = delimiter
    return best_delimiter


def read_header(reader):
    for row in reader:
        if row:
            return row
    raise FileError("Нужна таблица хотя бы с одной записью.")


def read(data, encoding=None, delimiter=None):
    text, encoding = decode_csv(data, encoding)
    text = text.lstrip("\ufeff")
    if "\x00" in text:
        raise FileError("Проверь кодировку CSV.")
    if not delimiter:
        delimiter = detect_delimiter(text)

    reader = csv.reader(StringIO(text, newline=""), delimiter=delimiter, strict=True)
    header = read_header(reader)
    names = column_names(header)

    unnamed = []
    for index, name in enumerate(header):
        if not name.strip():
            unnamed.append(index)

    empty_columns = set(unnamed)
    first_is_index = 0 in empty_columns
    rows = deque(maxlen=MAX_FILE_ROWS)
    total = 0
    for row in reader:
        if not row:
            continue
        if len(row) != len(names):
            raise FileError(
                f"Строка {reader.line_num} содержит {len(row)} полей вместо {len(names)}. Проверь разделитель."
            )

        # Безымянный индекс должен идти от нуля без пропусков по всему файлу.
        if first_is_index and row[0].strip() != str(total):
            first_is_index = False
        for index in unnamed:
            if row[index].strip():
                empty_columns.discard(index)

        rows.append(dict(zip(names, row)))
        total += 1

    if first_is_index:
        empty_columns.add(0)
    for index in empty_columns:
        for row in rows:
            del row[names[index]]

    return list(rows), total, encoding, delimiter
