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
