import pytest
from fpdf import FPDF

from app.attendance_file import AttendanceFileError, parse_attendance

HEADER = ["Roll No", "Name", "Total Classes", "Classes Attended"]


def pdf_bytes(rows, *, title=None, borders="ALL", pages_of_text=0) -> bytes:
    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("Helvetica", size=10)
    if title:
        pdf.cell(0, 10, title, new_x="LMARGIN", new_y="NEXT")
    if rows:
        # Wide enough that no header wraps: in a table without ruling lines, a wrapped header
        # becomes two rows (a documented limit of PDF reading).
        widths = (1, 1.4, 1.2, 1.4) if len(rows[0]) == 4 else None
        with pdf.table(borders_layout=borders, col_widths=widths) as table:
            for values in rows:
                row = table.row()
                for value in values:
                    row.cell(str(value))
    for _ in range(pages_of_text):
        pdf.add_page()
        pdf.cell(0, 10, "extra page")
    return bytes(pdf.output())


def pairs(parsed):
    return [(r.student_id, r.held, r.attended) for r in parsed.rows]


def test_a_bordered_table():
    parsed = parse_attendance(pdf_bytes([HEADER, ["S1", "Asha", 40, 32], ["S2", "Ravi", 40, 40]]))
    assert parsed.format == "pdf" and parsed.errors == []
    assert pairs(parsed) == [("S1", 40, 32), ("S2", 40, 40)]


def test_a_table_without_borders():
    rows = [HEADER, ["S1", "Asha", 40, 32], ["S2", "Ravi", 40, 40], ["S3", "Meera", 38, 30]]
    parsed = parse_attendance(pdf_bytes(rows, borders="NONE"))
    assert pairs(parsed) == [("S1", 40, 32), ("S2", 40, 40), ("S3", 38, 30)]


def test_text_above_the_table_is_ignored():
    parsed = parse_attendance(pdf_bytes([HEADER, ["S1", "Asha", 40, 32]], title="Class 10 A - Maths - Term 1"))
    assert pairs(parsed) == [("S1", 40, 32)]


def test_a_table_spanning_pages_with_repeated_headers():
    rows = [HEADER] + [[f"S{i}", f"Student {i}", 40, 30] for i in range(1, 71)]
    parsed = parse_attendance(pdf_bytes(rows))
    assert parsed.errors == [] and len(parsed.rows) == 70
    assert parsed.rows[-1].student_id == "S70"


def test_a_scanned_pdf_without_text_is_explained():
    with pytest.raises(AttendanceFileError, match="scanned"):
        parse_attendance(pdf_bytes([], pages_of_text=0))


def test_too_many_pages_are_refused():
    with pytest.raises(AttendanceFileError, match="pages"):
        parse_attendance(pdf_bytes([HEADER, ["S1", "A", 4, 3]], pages_of_text=60))


def test_a_broken_pdf_gets_a_plain_message():
    with pytest.raises(AttendanceFileError, match="PDF could not be read"):
        parse_attendance(b"%PDF-1.7\n" + b"garbage" * 50)


def test_pdf_without_the_needed_columns_lists_what_was_found():
    with pytest.raises(AttendanceFileError, match="Name, Marks"):
        parse_attendance(pdf_bytes([["Name", "Marks"], ["Asha", 90]]))


def test_a_missing_cell_does_not_shift_the_numbers_beside_it():
    rows = [HEADER, ["S1", "Asha", 40, 32], ["S2", "", 40, 38], ["S3", "Meera", 38, 30]]
    parsed = parse_attendance(pdf_bytes(rows, borders="NONE"))
    assert parsed.errors == []
    assert pairs(parsed) == [("S1", 40, 32), ("S2", 40, 38), ("S3", 38, 30)]


def test_extra_columns_in_a_table_without_borders_are_ignored():
    rows = [HEADER + ["Percentage"], ["S1", "Asha", 40, 32, "80%"], ["S2", "Ravi", 40, 40, "100%"]]
    parsed = parse_attendance(pdf_bytes(rows, borders="NONE"))
    assert pairs(parsed) == [("S1", 40, 32), ("S2", 40, 40)]
