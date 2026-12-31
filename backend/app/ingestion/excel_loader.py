"""
Reads Excel files as text a model can understand.

A row only makes sense together with its column names, so every value is
written with its own: "Name: Asha; Physics: 91; Chemistry: 84."
"""

from dataclasses import dataclass
from datetime import date, datetime, time

from openpyxl import load_workbook


@dataclass
class SheetRow:
    sheet: str
    number: int
    # One "Column: value" text per filled cell.
    cells: list[str]


def read_excel_rows(file_path: str) -> list[SheetRow]:
    # data_only gives the results of formulas, as last saved by Excel.
    workbook = load_workbook(file_path, read_only=True, data_only=True)

    try:
        return [
            row
            for sheet in workbook.worksheets
            for row in _read_sheet(sheet)
        ]
    finally:
        workbook.close()


def _read_sheet(sheet) -> list[SheetRow]:
    # Some programs save a wrong sheet size, which would hide rows.
    sheet.reset_dimensions()

    rows = []

    for number, cells in enumerate(sheet.iter_rows(), start=1):
        values = {
            index: cell
            for index, cell in enumerate(cells)
            if _format(cell)
        }

        if values:
            rows.append((number, values))

    header_position = _find_header(rows)
    header = {}
    result = []

    for position, (number, cells) in enumerate(rows):
        if position == header_position:
            header = {i: _format(cell) for i, cell in cells.items()}
            result.append(SheetRow(
                sheet=sheet.title,
                number=number,
                cells=["Columns: " + ", ".join(header.values())]
            ))
            continue

        result.append(SheetRow(
            sheet=sheet.title,
            number=number,
            cells=[
                f"{header[i]}: {_format(cell)}" if i in header else _format(cell)
                for i, cell in cells.items()
            ]
        ))

    return result


def _find_header(rows) -> int | None:
    """
    Find the row with the column names, skipping titles above the table.
    """
    width = max((len(cells) for _, cells in rows[:20]), default=0)

    if width < 2:
        return None

    for position, (_, cells) in enumerate(rows[:20]):
        if len(cells) * 2 <= width:
            continue

        has_data_below = position + 1 < len(rows)
        names = [cell.value for cell in cells.values()]

        if (
            has_data_below
            and any(isinstance(name, str) for name in names)
            and all(map(_can_be_column_name, names))
        ):
            return position

        return None

    return None


def _can_be_column_name(value) -> bool:
    # Years and dates are common column names, other numbers are data.
    if isinstance(value, bool):
        return False

    if isinstance(value, (int, float)):
        return value == int(value) and 1900 <= value <= 2100

    return isinstance(value, (str, date))


def _format(cell) -> str:
    value = cell.value

    if value is None:
        return ""

    if isinstance(value, bool):
        return "Yes" if value else "No"

    if isinstance(value, datetime):
        has_time = (value.hour, value.minute, value.second) != (0, 0, 0)
        return value.strftime("%Y-%m-%d %H:%M" if has_time else "%Y-%m-%d")

    if isinstance(value, date):
        return value.isoformat()

    if isinstance(value, time):
        return value.strftime("%H:%M")

    if isinstance(value, (int, float)):
        # Excel stores 85% as 0.85.
        if "%" in (cell.number_format or ""):
            return f"{value * 100:.10g}%"

        return f"{value:.15g}" if isinstance(value, float) else str(value)

    return " ".join(str(value).split())
