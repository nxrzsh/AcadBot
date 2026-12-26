import pytest

from app.student_csv import MAX_ROWS, CsvFileError, parse_students_csv

HEADER = "student_id,name,level,section,password\n"


def parse(text: str | bytes):
    return parse_students_csv(text.encode() if isinstance(text, str) else text)


def test_parses_rows_and_trims_values():
    parsed = parse(HEADER + " S1 , Asha Rao ,Class 10, A ,secret123\n")
    assert parsed.errors == []
    row = parsed.rows[0]
    assert (row.student_id, row.name, row.level, row.section, row.password) == (
        "S1", "Asha Rao", "Class 10", "A", "secret123",
    )
    assert row.line == 2  # the header is line 1


def test_header_names_are_case_and_space_insensitive_and_extras_are_ignored():
    parsed = parse("Student ID,NAME,Level,Section,Password,Phone\nS1,Asha,C10,A,pw123456,999\n")
    assert parsed.errors == [] and parsed.rows[0].student_id == "S1"


def test_utf8_bom_is_tolerated():
    parsed = parse(b"\xef\xbb\xbf" + (HEADER + "S1,Asha,C10,A,pw123456\n").encode())
    assert parsed.errors == [] and len(parsed.rows) == 1


def test_semicolon_separated_files_from_spreadsheets_work():
    parsed = parse("student_id;name;level;section;password\nS1;Asha;C10;A;pw123456\n")
    assert parsed.errors == [] and parsed.rows[0].name == "Asha"


def test_quoted_commas_are_kept():
    parsed = parse(HEADER + 'S1,"Rao, Asha",C10,A,pw123456\n')
    assert parsed.rows[0].name == "Rao, Asha"


def test_blank_lines_are_skipped_and_not_counted():
    parsed = parse(HEADER + "\nS1,Asha,C10,A,pw123456\n,,,,\n\nS2,Ravi,C10,A,pw123456\n")
    assert [r.student_id for r in parsed.rows] == ["S1", "S2"]
    assert parsed.total_rows == 2
    assert parsed.rows[1].line == 6


def test_missing_header_lists_what_was_found():
    with pytest.raises(CsvFileError) as caught:
        parse("id,name,level,section\nS1,Asha,C10,A\n")
    message = str(caught.value)
    assert "student_id" in message and "password" in message
    assert "id, name, level, section" in message


def test_non_utf8_file_is_refused():
    with pytest.raises(CsvFileError, match="UTF-8"):
        parse(HEADER.encode() + "S1,Ásha,C10,A,pw123456\n".encode("latin-1"))


def test_empty_file_is_refused():
    with pytest.raises(CsvFileError):
        parse("")
    with pytest.raises(CsvFileError):
        parse(HEADER)


@pytest.mark.parametrize("text", [",,,\n,,,\n", '""', '"\n"\n', ";;\n"])
def test_a_file_with_only_blank_cells_is_refused_not_a_crash(text):
    # An empty sheet saved as CSV looks like this. It used to end in an AssertionError (a 500).
    with pytest.raises(CsvFileError, match="empty"):
        parse(text)


def test_too_many_rows_is_refused():
    body = "".join(f"S{i},N{i},C10,A,pw123456\n" for i in range(MAX_ROWS + 1))
    with pytest.raises(CsvFileError, match="5,000"):
        parse(HEADER + body)


def test_exactly_the_row_limit_is_fine():
    body = "".join(f"S{i},N{i},C10,A,pw123456\n" for i in range(MAX_ROWS))
    assert parse(HEADER + body).total_rows == MAX_ROWS


@pytest.mark.parametrize(
    "line,field",
    [
        (",Asha,C10,A,pw123456", "student_id"),
        ("S1,,C10,A,pw123456", "name"),
        ("S1,Asha,,A,pw123456", "level"),
        ("S1,Asha,C10,,pw123456", "section"),
    ],
)
def test_missing_required_value_is_a_row_error(line, field):
    parsed = parse(HEADER + line + "\n")
    assert parsed.rows == []
    assert parsed.errors[0].row == 2 and field in parsed.errors[0].message


def test_too_long_values_are_row_errors():
    parsed = parse(HEADER + f"S1,{'n' * 201},C10,A,pw123456\nS2,Ok,{'l' * 101},A,pw123456\n")
    assert len(parsed.errors) == 2 and parsed.rows == []


def test_control_characters_are_row_errors():
    parsed = parse(HEADER + "S1,As\x00ha,C10,A,pw123456\n")
    assert parsed.rows == [] and "character" in parsed.errors[0].message


def test_duplicate_student_id_in_the_file_errors_the_later_row_only():
    parsed = parse(HEADER + "S1,Asha,C10,A,pw123456\ns1,Other,C10,B,pw123456\n")
    assert [r.name for r in parsed.rows] == ["Asha"]
    assert parsed.errors[0].row == 3
    assert "s1" in parsed.errors[0].message.lower() and "first on row 2" in parsed.errors[0].message
    assert parsed.total_rows == 2
