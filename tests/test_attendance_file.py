import pytest

from app.attendance_file import MAX_ROWS, AttendanceFileError, parse_attendance


def parse(text: str | bytes):
    return parse_attendance(text.encode() if isinstance(text, str) else text)


def pairs(parsed):
    return [(r.student_id, r.held, r.attended) for r in parsed.rows]


def test_basic_csv():
    parsed = parse("student_id,classes_held,classes_attended\nS1,40,32\nS2,40,40\n")
    assert parsed.format == "csv" and parsed.errors == []
    assert pairs(parsed) == [("S1", 40, 32), ("S2", 40, 40)]
    assert parsed.rows[0].line == 2


@pytest.mark.parametrize(
    "header",
    [
        "Roll No.,Total Classes,Classes Attended",
        "USN,Held,Present",
        "Student ID,Classes Conducted,Attended",
        "Reg No,No. of Classes,Classes Present",
        "ADMISSION NO,TOTAL,PRESENT",
    ],
)
def test_common_header_names_are_understood(header):
    assert pairs(parse(header + "\nS1,40,32\n")) == [("S1", 40, 32)]


def test_title_rows_above_the_header_are_skipped():
    text = "Class 10 A - Maths\nTerm 1 attendance\n\nRoll No,Total Classes,Classes Attended\nS1,40,32\n"
    parsed = parse(text)
    assert pairs(parsed) == [("S1", 40, 32)]
    assert parsed.rows[0].line == 5


def test_other_columns_such_as_name_and_percent_are_ignored():
    parsed = parse("Roll No,Name,Total Classes,Classes Attended,Percentage\nS1,Asha,40,32,80%\n")
    assert pairs(parsed) == [("S1", 40, 32)]


def test_spreadsheet_style_numbers_are_cleaned():
    parsed = parse("Roll No,Total Classes,Classes Attended\n1001.0,40.0,32.0\n")
    assert pairs(parsed) == [("1001", 40, 32)]


def test_semicolons_bom_and_blank_rows():
    parsed = parse(b"\xef\xbb\xbf" + b"student_id;classes_held;classes_attended\n\nS1;40;32\n;;\nS2;10;10\n")
    assert pairs(parsed) == [("S1", 40, 32), ("S2", 10, 10)] and parsed.total_rows == 2


@pytest.mark.parametrize(
    "row,fragment",
    [
        ("S1,40,41", "more than"),
        ("S1,-1,0", "between 0 and 5,000"),
        ("S1,5001,10", "between 0 and 5,000"),
        ("S1,forty,30", "classes held"),
        ("S1,40.5,30", "whole number"),
        ("S1,40,", "classes attended is empty"),
        (",40,30", "student ID is empty"),
    ],
)
def test_bad_rows_are_skipped_with_a_reason(row, fragment):
    parsed = parse("student_id,classes_held,classes_attended\n" + row + "\nS9,10,9\n")
    assert pairs(parsed) == [("S9", 10, 9)]
    assert parsed.errors[0].row == 2 and fragment in parsed.errors[0].message
    assert parsed.total_rows == 2


def test_zero_held_is_allowed():
    assert pairs(parse("student_id,classes_held,classes_attended\nS1,0,0\n")) == [("S1", 0, 0)]


def test_duplicate_ids_error_the_later_row():
    parsed = parse("student_id,classes_held,classes_attended\nS1,40,32\ns1,40,10\n")
    assert pairs(parsed) == [("S1", 40, 32)]
    assert parsed.errors[0].row == 3 and "more than once" in parsed.errors[0].message


def test_unrecognised_headers_are_listed_back():
    with pytest.raises(AttendanceFileError) as caught:
        parse("Name,Marks,Grade\nAsha,90,A\n")
    message = str(caught.value)
    assert "Name, Marks, Grade" in message and "classes held" in message


def test_only_some_columns_found_says_which_are_missing():
    with pytest.raises(AttendanceFileError, match="classes attended"):
        parse("Roll No,Total Classes,Remarks\nS1,40,ok\n")


def test_empty_non_utf8_and_header_only_files():
    with pytest.raises(AttendanceFileError):
        parse("")
    with pytest.raises(AttendanceFileError, match="UTF-8"):
        parse("student_id,classes_held,classes_attended\nÁ,1,1\n".encode("latin-1"))
    with pytest.raises(AttendanceFileError, match="no student rows"):
        parse("student_id,classes_held,classes_attended\n")


def test_row_limit():
    header = "student_id,classes_held,classes_attended\n"
    ok = "".join(f"S{i},10,9\n" for i in range(MAX_ROWS))
    assert parse(header + ok).total_rows == MAX_ROWS
    with pytest.raises(AttendanceFileError, match="5,000"):
        parse(header + ok + "S99999,10,9\n")


def test_a_header_repeated_in_the_middle_of_the_file_is_not_a_student():
    parsed = parse("Roll No,Total Classes,Classes Attended\nS1,40,32\nRoll No,Total Classes,Classes Attended\nS2,40,40\n")
    assert pairs(parsed) == [("S1", 40, 32), ("S2", 40, 40)]
    assert parsed.errors == [] and parsed.total_rows == 2
