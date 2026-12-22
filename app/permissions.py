from typing import Literal

from app.models import Institute, Role, User

Scope = Literal["institute", "section"]


def can_upload_to_scope(user: User, institute: Institute, scope: Scope) -> bool:
    """May this user upload a document to this scope? One rule, used by every upload endpoint.

    Admins: anywhere. Staff: their sections, and the whole institute only while the admin allows it.
    Whether the section is one of the staff member's own is checked separately, where sections exist.
    """
    if user.role == Role.admin:
        return True
    if user.role == Role.staff:
        return scope == "section" or institute.staff_can_upload_institute_docs
    return False
