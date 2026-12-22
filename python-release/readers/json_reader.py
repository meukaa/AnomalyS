import json

from .validation import FileError, record


def invalid_number(value):
    raise FileError(f"Недопустимое число JSON — {value}. Для пропуска используй null.")


def read(data):
    text = data.decode("utf-8-sig")
    # Числа читаем как текст, чтобы не округлять их до обработки столбцов.
    rows = json.loads(
        text,
        parse_int=str,
        parse_float=str,
        parse_constant=invalid_number,
        object_pairs_hook=record,
    )
    if not isinstance(rows, list):
        raise FileError("JSON должен содержать массив однотипных объектов.")
    return rows
