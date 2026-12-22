import csv
from pathlib import Path
from xml.parsers.expat import ExpatError

from config.limits import MAX_FILE_MB, MAX_FILE_ROWS
from . import csv_reader, json_reader, xml_reader
from .validation import FileError, table


SIZE_ERROR = f"Максимальный размер файла — {MAX_FILE_MB} МБ."


def read_table(suffix, data, encoding, delimiter):
    if suffix == ".csv":
        rows, total, encoding, delimiter = csv_reader.read(data, encoding, delimiter)
    elif suffix == ".json":
        rows = json_reader.read(data)
        total = len(rows)
        rows = rows[-MAX_FILE_ROWS:]
    elif suffix == ".xml":
        rows, total = xml_reader.read(data)
    else:
        raise FileError("Выбери CSV, JSON или XML.")

    frame = table(rows, suffix)
    if suffix == ".csv":
        frame.attrs["encoding"] = encoding
        frame.attrs["delimiter"] = delimiter

    # После обрезки сохраняем исходные номера строк для сопоставления с разметкой.
    first_row = total - len(frame)
    frame.index = range(first_row, total)
    frame.attrs["total_rows"] = total
    return frame


def load_file(name, data, *, encoding=None, delimiter=None):
    if not data:
        raise FileError("Файл пуст.")
    if len(data) > MAX_FILE_MB * 1024 * 1024:
        raise FileError(SIZE_ERROR)

    suffix = Path(name).suffix.lower()
    try:
        return read_table(suffix, data, encoding, delimiter)
    except FileError:
        raise
    except (ValueError, TypeError, LookupError, csv.Error, ExpatError, RecursionError, OverflowError) as error:
        file_type = suffix[1:].upper()
        raise FileError(f"Не удалось прочитать {file_type}. Проверь формат и кодировку.") from error
