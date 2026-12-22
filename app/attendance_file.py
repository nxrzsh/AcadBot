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
import pdfplumber

from app.models import MAX_CLASSES
from app.student_csv import RowError, detect_delimiter

MAX_ROWS = 5000
MAX_BYTES = 2 * 1024 * 1024
HEADER_SEARCH_ROWS = 15  # how far down to look for the header row (title rows sit above it)
MAX_UNPACKED_BYTES = 50 * 1024 * 1024  # an .xlsx is a zip; refuse one that expands beyond this
MAX_ZIP_ENTRIES = 500
MAX_SCANNED_SHEET_ROWS = 100_000
MAX_BLANK_RUN = 1000  # stop at this many empty rows in a row (Excel keeps formatted empty rows)
MAX_PDF_PAGES = 50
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
    if data[:5] == b"%PDF-":
        return _from_pdf(data)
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


def _trimmed(cells: list[str]) -> list[str]:
    while cells and not cells[-1]:
        cells = cells[:-1]
    return cells


def _from_pdf(data: bytes) -> ParsedAttendance:
    candidates: list[list[tuple[int, list[str]]]] = []
    try:
        with pdfplumber.open(io.BytesIO(data)) as pdf:
            if len(pdf.pages) > MAX_PDF_PAGES:
                raise AttendanceFileError(
                    f"The PDF has more than {MAX_PDF_PAGES} pages. Upload it as CSV or Excel instead."
                )
            lines = [_pdf_lines(page) for page in pdf.pages]
            if not any(line for page_lines in lines for line in page_lines):
                raise AttendanceFileError(
                    "No text was found in the PDF. A scanned or photographed page cannot be read. "
                    "Upload the original spreadsheet as CSV or Excel instead."
                )
            ruled = [row for page in pdf.pages for row in _pdf_ruled_rows(page)]
            candidates.append([(i + 1, row) for i, row in enumerate(ruled)])
            candidates.append(_pdf_positional_table([line for page in lines for line in page]))
    except AttendanceFileError:
        raise
    except Exception:  # pdfminer raises many types for damaged or protected files
        raise AttendanceFileError(
            "The PDF could not be read. It may be damaged or password-protected. "
            "Upload the original spreadsheet as CSV or Excel instead."
        ) from None
    first_problem: AttendanceFileError | None = None
    for table in candidates:  # tables drawn with lines first, then text laid out in columns
        try:
            return _from_table(table, format="pdf")  # PDF "row numbers" count table rows
        except AttendanceFileError as problem:
            first_problem = first_problem or problem
    raise first_problem or AttendanceFileError("No table was found in the PDF.")


@dataclass
class _PdfCell:
    text: str
    x0: float
    x1: float


PDF_LINE_TOLERANCE = 3  # points: words whose tops differ by less than this share a line
PDF_CELL_GAP = 7  # points: a bigger horizontal gap between two words starts a new cell


def _pdf_lines(page) -> list[list[_PdfCell]]:
    """The page's text as lines of cells, split wherever a wide horizontal gap separates words."""
    words = sorted(page.extract_words(), key=lambda w: (w["top"], w["x0"]))
    grouped: list[list[dict]] = []
    for word in words:
        if grouped and abs(word["top"] - grouped[-1][0]["top"]) <= PDF_LINE_TOLERANCE:
            grouped[-1].append(word)
        else:
            grouped.append([word])
    lines: list[list[_PdfCell]] = []
    for line_words in grouped:
        cells: list[_PdfCell] = []
        for word in sorted(line_words, key=lambda w: w["x0"]):
            if cells and word["x0"] - cells[-1].x1 <= PDF_CELL_GAP:
                cells[-1].text += " " + word["text"]
                cells[-1].x1 = word["x1"]
            else:
                cells.append(_PdfCell(word["text"], word["x0"], word["x1"]))
        lines.append(cells)
    return lines


def _pdf_ruled_rows(page) -> list[list[str]]:
    """Rows of tables drawn with ruling lines (text wrapped inside a cell is joined)."""
    rows = [
        ["" if cell is None else " ".join(str(cell).split()) for cell in row]
        for found in page.extract_tables()
        for row in found
    ]
    return [row for row in rows if any(row)]


def _pdf_positional_table(lines: list[list[_PdfCell]]) -> list[tuple[int, list[str]]]:
    """For tables without lines: find the header line, then put every cell under the header
    column it overlaps. A missing value leaves a gap instead of shifting the numbers beside it."""
    try:
        header_at, _ = _find_header([(i + 1, [c.text for c in line]) for i, line in enumerate(lines)])
    except AttendanceFileError:
        return []
    anchors = [(cell.x0, cell.x1) for cell in lines[header_at]]
    table: list[tuple[int, list[str]]] = []
    for number, line in enumerate(lines, start=1):
        row = [""] * len(anchors)
        for cell in line:
            column = _closest_column(cell, anchors)
            row[column] = f"{row[column]} {cell.text}".strip()
        table.append((number, row))
    return table


def _closest_column(cell: _PdfCell, anchors: list[tuple[float, float]]) -> int:
    def overlap(anchor: tuple[float, float]) -> float:
        return min(cell.x1, anchor[1]) - max(cell.x0, anchor[0])

    best = max(range(len(anchors)), key=lambda i: overlap(anchors[i]))
    if overlap(anchors[best]) > 0:
        return best
    middle = (cell.x0 + cell.x1) / 2  # no overlap with any header: take the nearest one
    return min(range(len(anchors)), key=lambda i: abs((anchors[i][0] + anchors[i][1]) / 2 - middle))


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
    header_cells = _trimmed([_normalise(c) for c in table[header_at][1]])
    parsed = ParsedAttendance(format=format)
    first_seen: dict[str, int] = {}
    for line, cells in table[header_at + 1 :]:
        if not any(c.strip() for c in cells):
            continue
        if _trimmed([_normalise(c) for c in cells]) == header_cells:
            continue  # a header repeated at the top of each PDF page or printed sheet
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
