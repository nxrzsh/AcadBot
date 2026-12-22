from app.models import INSTITUTE_TYPES

MAX_TITLE_LENGTH = 60

# Offered first for each institute type. Display only: a title never changes what a person may do.
TITLES_BY_TYPE: dict[str, list[str]] = {
    "school": [
        "Teacher", "Senior Teacher", "Class Teacher", "Subject Coordinator",
        "Head of Department", "Vice Principal", "Principal", "Librarian",
        "Lab Assistant", "Account Maintainer", "Office Staff",
    ],
    "university": [
        "Professor", "Associate Professor", "Assistant Professor", "Lecturer",
        "Visiting Faculty", "Teaching Assistant", "Lab Instructor",
        "Head of Department", "Dean", "Registrar", "Account Maintainer", "Office Staff",
    ],
    "institute": [
        "Instructor", "Trainer", "Faculty", "Course Coordinator", "Centre Head",
        "Director", "Teaching Assistant", "Account Maintainer", "Office Staff",
    ],
}

_DEFAULT_TERM_LABELS = {"school": "class", "university": "semester", "institute": None}

__all__ = ["INSTITUTE_TYPES", "TITLES_BY_TYPE", "default_term_label", "validate_title"]


def default_term_label(institute_type: str) -> str | None:
    return _DEFAULT_TERM_LABELS[institute_type]


def validate_title(value: str | None) -> str | None:
    """Trim a title and check its length. None is allowed (students have no title)."""
    if value is None:
        return None
    value = value.strip()
    if not 1 <= len(value) <= MAX_TITLE_LENGTH:
        raise ValueError(f"Title must be 1 to {MAX_TITLE_LENGTH} characters.")
    return value
