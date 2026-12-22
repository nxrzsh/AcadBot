"""Reads an attendance file: one row per student with classes held and classes attended.

Every format (CSV now; XLSX and PDF later) first becomes a plain table of text cells. One shared
routine then finds the header (it may sit under title rows), matches column names through a
synonym list, and checks each row. Pure: no database, no side effects.
"""
import csv
import io
import re
import zipfile
from dataclasses import dataclass, field

import openpyxl

from app.models import MAX_CLASSES
from app.student_csv import RowError, detect_delimiter

MAX_ROWS = 5000
MAX_BYTES = 2 * 1024 * 1024
HEADER_SEARCH_ROWS = 15  # how far down to look for the header row (title rows sit above it)
MAX_UNPACKED_BYTES = 50 * 1024 * 1024  # an .xlsx is a zip; refuse one that expands beyond this
MAX_ZIP_ENTRIES = 500
MAX_SCANNED_SHEET_ROWS = 100_000
MAX_BLANK_RUN = 1000  # stop at this many empty rows in a row (Excel keeps formatted empty rows)
_OLE_MAGIC = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"  # old .xls, also password-protected .xlsx

# Normalised header text (lower case, punctuation turned into single spaces) for each column.
SYNONYMS = {
    "student id": {
        "student id", "studentid", "id", "roll no", "roll number", "rollno", "roll", "usn",
        "reg no", "registration no", "registration number", "register no", "register number",
        "reg number", "admission no", "admission number", "enrollment no", "enrolment no",
        "student no", "student number",
    },
    "classes held": {
        "classes held", "held", "total classes", "total", "conducted", "classes conducted",
        "no of classes", "number of classes", "total no of classes", "total classes held",
        "total classes conducted",
    },
    "classes attended": {
        "classes attended", "attended", "present", "classes present", "no of classes attended",
        "total attended", "total present", "classes attended by student",
    },
}
NEEDED = ("student id", "classes held", "classes attended")


class AttendanceFileError(Exception):
    """The whole file is unusable; the message is shown to the teacher."""


@dataclass
class AttendanceRow:
    line: int
    student_id: str
    held: int
    attended: int


@dataclass
class ParsedAttendance:
    format: str
    rows: list[AttendanceRow] = field(default_factory=list)
    errors: list[RowError] = field(default_factory=list)
    total_rows: int = 0  # non-blank data rows, valid or not


def parse_attendance(data: bytes) -> ParsedAttendance:
    """Format comes from the file's first bytes, never from its name."""
    if data[:8] == _OLE_MAGIC:
        raise AttendanceFileError(
            "Old .xls files, and password-protected workbooks, are not supported. "
            "Save the sheet as .xlsx or CSV without a password."
        )
    if data[:4] == b"PK\x03\x04":
        return _from_workbook(data)
    return _from_table(_csv_table(data), format="csv")


def _normalise(header: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", header.lower()).strip()


def _csv_table(data: bytes) -> list[tuple[int, list[str]]]:
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise AttendanceFileError(
            "The file is not UTF-8 text. In Excel use Save As, then CSV UTF-8."
        ) from None
    if not text.strip():
        raise AttendanceFileError("The file is empty.")
    first_line = next(line for line in text.splitlines() if line.strip())
    reader = csv.reader(io.StringIO(text, newline=""), delimiter=detect_delimiter(first_line))
    return [(reader.line_num, cells) for cells in reader]


def _from_workbook(data: bytes) -> ParsedAttendance:
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            entries = archive.infolist()
            names = {entry.filename for entry in entries}
            declared = sum(entry.file_size for entry in entries)
    except zipfile.BadZipFile:
        raise AttendanceFileError("This is not a valid Excel (.xlsx) file.") from None
    if len(entries) > MAX_ZIP_ENTRIES or declared > MAX_UNPACKED_BYTES:
        raise AttendanceFileError("The Excel file is too large when unpacked.")
    if "xl/workbook.xml" not in names:
        raise AttendanceFileError("This is not an Excel (.xlsx) workbook.")

    try:
        book = openpyxl.load_workbook(io.BytesIO(data), read_only=True, data_only=True)
    except Exception:  # openpyxl raises many types for damaged files; the teacher needs one message
        raise AttendanceFileError("The Excel file could not be opened. Is it damaged?") from None
    first_problem: AttendanceFileError | None = None
    try:
        for sheet in book.worksheets:
            try:
                return _from_table(_sheet_table(sheet), format="xlsx")
            except AttendanceFileError as problem:  # try the next sheet; report the first sheet's problem
                first_problem = first_problem or problem
    finally:
        book.close()
    raise first_problem or AttendanceFileError("The workbook has no sheets.")


def _sheet_table(sheet) -> list[tuple[int, list[str]]]:
    table: list[tuple[int, list[str]]] = []
    blank_run = 0
    for number, values in enumerate(sheet.iter_rows(values_only=True), start=1):
        cells = ["" if value is None else str(value) for value in values]
        blank_run = 0 if any(c.strip() for c in cells) else blank_run + 1
        if blank_run > MAX_BLANK_RUN or number > MAX_SCANNED_SHEET_ROWS:
            break
        table.append((number, cells))  # number is the row number a teacher sees in Excel
    return table


def _from_table(table: list[tuple[int, list[str]]], *, format: str) -> ParsedAttendance:
    """table: (line number, cells) for every line of the file, blank lines included."""
    header_at, columns = _find_header(table)
    parsed = ParsedAttendance(format=format)
    first_seen: dict[str, int] = {}
    for line, cells in table[header_at + 1 :]:
        if not any(c.strip() for c in cells):
            continue
        parsed.total_rows += 1
        if parsed.total_rows > MAX_ROWS:
            raise AttendanceFileError(
                f"The file has more than {MAX_ROWS:,} rows. Split it into several files."
            )
        row, problem = _read_row(line, cells, columns)
        if row is not None:
            key = row.student_id.lower()
            if key in first_seen:
                row, problem = None, (
                    f"Student ID {row.student_id} appears more than once (first on row {first_seen[key]})"
                )
            else:
                first_seen[key] = line
        if row is None:
            parsed.errors.append(RowError(row=line, message=problem or "unreadable row"))
        else:
            parsed.rows.append(row)
    if parsed.total_rows == 0:
        raise AttendanceFileError("The file has a header but no student rows.")
    return parsed


def _find_header(table: list[tuple[int, list[str]]]) -> tuple[int, dict[str, int]]:
    seen: list[list[str]] = []
    best: dict[str, int] = {}
    for index, (_, cells) in enumerate(table):
        if not any(c.strip() for c in cells):
            continue
        if len(seen) >= HEADER_SEARCH_ROWS:
            break
        seen.append(cells)
        columns: dict[str, int] = {}
        for position, cell in enumerate(cells):
            name = _normalise(cell)
            for column, words in SYNONYMS.items():
                if name in words and column not in columns:
                    columns[column] = position
        if all(n in columns for n in NEEDED):
            return index, columns
        if len(columns) > len(best):
            best = columns
    first = ", ".join(c.strip() for c in seen[0] if c.strip()) if seen else ""
    missing = [n for n in NEEDED if n not in best]
    raise AttendanceFileError(
        f"Could not find the column(s): {', '.join(missing)}. "
        f"The first row of the file has: {first}. "
        f"Needed: {', '.join(NEEDED)} (common names like Roll No, USN, Total Classes and Present also work)."
    )


def _read_row(
    line: int, cells: list[str], columns: dict[str, int]
) -> tuple[AttendanceRow | None, str | None]:
    def cell(column: str) -> str:
        position = columns[column]
        return cells[position].strip() if position < len(cells) else ""

    student_id = cell("student id")
    if re.fullmatch(r"\d+\.0+", student_id):  # spreadsheets turn 1001 into 1001.0
        student_id = student_id.split(".")[0]
    if not student_id:
        return None, "student ID is empty"
    if len(student_id) > 100 or any(ord(ch) < 32 or ord(ch) == 127 for ch in student_id):
        return None, "student ID is not valid"

    numbers: dict[str, int] = {}
    for column in ("classes held", "classes attended"):
        value, problem = _whole_number(column, cell(column))
        if problem:
            return None, problem
        numbers[column] = value
    held, attended = numbers["classes held"], numbers["classes attended"]
    if not 0 <= held <= MAX_CLASSES or attended < 0:
        return None, f"classes must be between 0 and {MAX_CLASSES:,}"
    if attended > held:
        return None, f"classes attended ({attended}) is more than classes held ({held})"
    return AttendanceRow(line=line, student_id=student_id, held=held, attended=attended), None


def _whole_number(column: str, raw: str) -> tuple[int, str | None]:
    if not raw:
        return 0, f"{column} is empty"
    try:
        return int(raw), None
    except ValueError:
        pass
    try:
        number = float(raw)
    except ValueError:
        return 0, f"{column} is not a number: {raw[:20]!r}"
    if not number.is_integer():
        return 0, f"{column} must be a whole number, not {raw[:20]!r}"
    return int(number), None
