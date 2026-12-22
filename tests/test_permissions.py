import itertools

import pytest

from app.models import Institute, Role, User
from app.permissions import can_upload_to_scope


def _case(role, scope, switch):
    expected = {
        (Role.admin, "institute"): True,
        (Role.admin, "section"): True,
        (Role.staff, "institute"): switch,
        (Role.staff, "section"): True,
        (Role.student, "institute"): False,
        (Role.student, "section"): False,
    }[(role, scope)]
    return role, scope, switch, expected


@pytest.mark.parametrize(
    "role,scope,switch,expected",
    [_case(r, s, sw) for r, s, sw in itertools.product(Role, ("institute", "section"), (True, False))],
)
def test_can_upload_matrix(role, scope, switch, expected):
    user = User(role=role.value)
    institute = Institute(staff_can_upload_institute_docs=switch)
    assert can_upload_to_scope(user, institute, scope) is expected
