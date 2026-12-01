# backend/app/files/edit/xlsx_ops.py
"""Edit operations for xlsx through openpyxl: values only; a formula needs a leading `=` AND allow_formulas=true."""

import io
import re
from typing import Any

from openpyxl import Workbook, load_workbook
from openpyxl.utils.cell import coordinate_from_string

from app.files.edit.text_ops import MAX_TEXT_ARG, text_arg

MAX_CELLS_PER_OP = 500
MAX_SHEETS = 50
MAX_ROW, MAX_COL = 10_000, 200
_CELL = re.compile(r"^[A-Za-z]{1,3}[0-9]{1,5}$")
_SHEET_BAD = re.compile(r"[\\/*?:\[\]]")


def _check_value(value: Any, allow_formulas: bool) -> Any:
    if value is None or isinstance(value, (bool, int, float)):
        return value
    if not isinstance(value, str):
        raise ValueError("cell values must be text, numbers, booleans or null")
    if len(value) > MAX_TEXT_ARG:
        raise ValueError(f"a cell value is longer than {MAX_TEXT_ARG} characters")
    if value.startswith("=") and not allow_formulas:
        raise ValueError("formulas are refused (a value starting with '=' needs allow_formulas=true)")
    return value


class XlsxEditor:
    kinds = ("xlsx",)

    def __init__(self, raw: bytes, kind: str, allow_formulas: bool = False):
        self.wb: Workbook = load_workbook(io.BytesIO(raw))
        self.allow_formulas = allow_formulas

    def _sheet(self, op: dict[str, Any]) -> Any:
        name = op.get("sheet")
        if name is None:
            return self.wb.worksheets[0]
        if not isinstance(name, str) or name not in self.wb.sheetnames:
            raise ValueError(f"sheet not found: {str(name)[:40]!r}; sheets are {self.wb.sheetnames[:10]}")
        return self.wb[name]

    def op_set_cells(self, op: dict[str, Any]) -> None:
        cells = op.get("cells")
        if not isinstance(cells, dict) or not cells or len(cells) > MAX_CELLS_PER_OP:
            raise ValueError(f"cells must be an object {{A1: value}} with 1-{MAX_CELLS_PER_OP} entries")
        sheet = self._sheet(op)
        checked: list[tuple[str, Any]] = []
        for ref, value in cells.items():
            if not _CELL.match(str(ref)):
                raise ValueError(f"bad cell reference: {str(ref)[:20]!r}")
            _, row = coordinate_from_string(str(ref).upper())
            if row > MAX_ROW:
                raise ValueError(f"row above {MAX_ROW}: {ref}")
            checked.append((str(ref).upper(), _check_value(value, self.allow_formulas)))
        for ref, value in checked:  # nothing is written when one of the cells is refused
            sheet[ref] = value

    def op_append_row(self, op: dict[str, Any]) -> None:
        values = op.get("values")
        if not isinstance(values, list) or not values or len(values) > MAX_COL:
            raise ValueError(f"values must be a list of 1-{MAX_COL} cells")
        sheet = self._sheet(op)
        if sheet.max_row >= MAX_ROW:
            raise ValueError(f"the sheet already has {MAX_ROW} rows")
        sheet.append([_check_value(v, self.allow_formulas) for v in values])

    def op_add_sheet(self, op: dict[str, Any]) -> None:
        name = text_arg(op, "name").strip()
        if not name or len(name) > 31 or _SHEET_BAD.search(name):
            raise ValueError("sheet name must be 1-31 characters without \\ / * ? : [ ]")
        if name in self.wb.sheetnames or len(self.wb.sheetnames) >= MAX_SHEETS:
            raise ValueError("sheet already exists or the workbook has too many sheets")
        self.wb.create_sheet(name)

    def finish(self) -> bytes:
        out = io.BytesIO()
        self.wb.save(out)
        return out.getvalue()

    def diff(self) -> str | None:
        return None
