from app.models import User
from app.security import create_access_token, hash_password


async def make_user(
    session,
    login_id,
    role,
    password="password1",
    title=None,
    active=True,
    must_change=False,
    name="Test User",
) -> User:
    user = User(
        login_id=login_id,
        name=name,
        title=title,
        role=str(role),
        password_hash=hash_password(password),
        is_active=active,
        must_change_password=must_change,
    )
    session.add(user)
    await session.commit()
    return user


def auth(user: User) -> dict[str, str]:
    return {"Authorization": f"Bearer {create_access_token(user.id, user.token_version)}"}


async def make_institute(session, **kw):
    from app.models import Institute

    base = dict(id=1, name="Test Institute", institute_type="school", term_label="class")
    institute = Institute(**{**base, **kw})
    session.add(institute)
    await session.commit()
    return institute


class FakeProvider:
    """Stands in for an AI provider: no network, remembers what it was sent.

    replies: answers handed out in order (the last one repeats). error: raised instead of answering.
    delay: seconds to wait before answering, to hold a request in flight.
    """

    def __init__(self, replies=("Fake answer.",), error=None, delay=0.0):
        self.replies = list(replies)
        self.error = error
        self.delay = delay
        self.calls: list[tuple[str, list[dict]]] = []

    async def complete(self, system: str, messages: list[dict], max_tokens: int = 600) -> str:
        import asyncio

        self.calls.append((system, [dict(m) for m in messages]))
        if self.delay:
            await asyncio.sleep(self.delay)
        if self.error is not None:
            raise self.error
        return self.replies.pop(0) if len(self.replies) > 1 else self.replies[0]


async def make_document(session, uploader, content=b"The library opens at nine.", name="rules.txt", **kw):
    """A document row as an upload leaves it: waiting to be read (status "processing")."""
    from app.models import Document

    base = dict(
        scope="institute",
        title=name,
        file_name=name,
        file_format=name.rsplit(".", 1)[-1].lower(),
        file_size=len(content),
        content=content,
        uploaded_by=uploader.id,
        uploader_name=uploader.name,
        uploader_title=uploader.title,
    )
    document = Document(**{**base, **kw})
    session.add(document)
    await session.commit()
    return document
