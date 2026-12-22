import re
from typing import Annotated

from pydantic import StringConstraints

# Level, section and subject names: trimmed, 1 to 100 characters.
Name100 = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]


def natural_key(text: str) -> list[int | str]:
    """Sort key so 'Semester 2' comes before 'Semester 10'."""
    return [int(part) if part.isdigit() else part.lower() for part in re.split(r"(\d+)", text)]
