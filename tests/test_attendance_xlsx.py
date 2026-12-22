import io
import time
import zipfile

import pytest
from openpyxl import Workbook

from app.attendance_file import AttendanceFileError, parse_attendance


def workbook_bytes(build) -> bytes:
    book = Workbook()
    build(book)
    out = io.BytesIO()
    book.save(out)
    return out.getvalue()


def pairs(parsed):
    return [(r.student_id, r.held, r.attended) for r in parsed.rows]


def test_basic_workbook_with_numbers_stored_as_numbers():
    def build(book):
        sheet = book.active
        sheet.append(["Roll No", "Total Classes", "Classes Attended"])
        sheet.append([1001, 40, 32])  # real numbers, as Excel stores them
        sheet.append(["S2", 40.0, 40.0])

    parsed = parse_attendance(workbook_bytes(build))
    assert parsed.format == "xlsx" and parsed.errors == []
    assert pairs(parsed) == [("1001", 40, 32), ("S2", 40, 40)]


def test_title_rows_and_excel_row_numbers():
    def build(book):
        sheet = book.active
        sheet.append(["Class 10 A - Maths"])
        sheet.append([])
        sheet.append(["USN", "Name", "Held", "Present", "%"])
        sheet.append(["S1", "Asha", 40, 32, "80%"])

    parsed = parse_attendance(workbook_bytes(build))
    assert pairs(parsed) == [("S1", 40, 32)]
    assert parsed.rows[0].line == 4  # the row number a teacher sees in Excel


def test_the_sheet_that_has_the_header_is_used():
    def build(book):
        book.active.append(["Notes", "for", "staff"])
        second = book.create_sheet("Attendance")
        second.append(["Student ID", "Classes Held", "Classes Attended"])
        second.append(["S1", 10, 9])

    assert pairs(parse_attendance(workbook_bytes(build))) == [("S1", 10, 9)]


def test_bad_rows_are_skipped_with_reasons():
    def build(book):
        sheet = book.active
        sheet.append(["Student ID", "Classes Held", "Classes Attended"])
        sheet.append(["S1", 10, 12])
        sheet.append(["S2", 10, 9])

    parsed = parse_attendance(workbook_bytes(build))
    assert pairs(parsed) == [("S2", 10, 9)]
    assert parsed.errors[0].row == 2 and "more than" in parsed.errors[0].message


def test_formulas_without_a_saved_value_are_skipped_not_crashed():
    def build(book):
        sheet = book.active
        sheet.append(["Student ID", "Classes Held", "Classes Attended"])
        sheet.append(["S1", "=20+20", 30])  # written by a script: no cached result exists
        sheet.append(["S2", 40, 30])

    parsed = parse_attendance(workbook_bytes(build))
    assert pairs(parsed) == [("S2", 40, 30)]
    assert "classes held" in parsed.errors[0].message


def test_a_stray_cell_far_below_does_not_make_the_reader_crawl():
    def build(book):
        sheet = book.active
        sheet.append(["Student ID", "Classes Held", "Classes Attended"])
        sheet.append(["S1", 10, 9])
        sheet["A900000"] = "stray"

    started = time.monotonic()
    parsed = parse_attendance(workbook_bytes(build))
    assert time.monotonic() - started < 5
    assert pairs(parsed) == [("S1", 10, 9)]


def test_no_matching_headers_in_any_sheet_lists_what_was_found():
    def build(book):
        book.active.append(["Name", "Marks"])

    with pytest.raises(AttendanceFileError, match="Name, Marks"):
        parse_attendance(workbook_bytes(build))


def test_a_zip_that_unpacks_to_something_huge_is_refused():
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as bomb:
        bomb.writestr("xl/workbook.xml", b"0" * (60 * 1024 * 1024))
    assert len(out.getvalue()) < 200_000  # tiny on disk
    with pytest.raises(AttendanceFileError, match="too large"):
        parse_attendance(out.getvalue())


def test_a_zip_that_is_not_a_workbook_is_refused():
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as archive:
        archive.writestr("hello.txt", "hi")
    with pytest.raises(AttendanceFileError, match="Excel"):
        parse_attendance(out.getvalue())


def test_old_xls_files_get_a_helpful_message():
    with pytest.raises(AttendanceFileError, match=r"\.xls"):
        parse_attendance(b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + b"0" * 100)
