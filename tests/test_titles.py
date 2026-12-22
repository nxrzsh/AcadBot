import pytest

from app.titles import INSTITUTE_TYPES, TITLES_BY_TYPE, default_term_label, validate_title


def test_institute_types():
    assert INSTITUTE_TYPES == ("school", "university", "institute")


def test_presets_match_spec():
    for kind in INSTITUTE_TYPES:
        assert "Account Maintainer" in TITLES_BY_TYPE[kind]
        assert "Office Staff" in TITLES_BY_TYPE[kind]
    assert {"Professor", "Associate Professor", "Assistant Professor"} <= set(TITLES_BY_TYPE["university"])
    assert {"Principal", "Vice Principal", "Head of Department"} <= set(TITLES_BY_TYPE["school"])
    assert {"Instructor", "Trainer", "Director"} <= set(TITLES_BY_TYPE["institute"])


def test_presets_have_no_duplicates_and_fit_the_length_limit():
    for titles in TITLES_BY_TYPE.values():
        assert len(titles) == len(set(titles))
        assert all(validate_title(t) == t for t in titles)


def test_default_term_label():
    assert default_term_label("school") == "class"
    assert default_term_label("university") == "semester"
    assert default_term_label("institute") is None


@pytest.mark.parametrize("bad", ["", "   ", "x" * 61])
def test_validate_title_rejects(bad):
    with pytest.raises(ValueError):
        validate_title(bad)


def test_validate_title_accepts_and_strips():
    assert validate_title("x" * 60) == "x" * 60
    assert validate_title("  Dean  ") == "Dean"
    assert validate_title(None) is None


async def test_titles_endpoint(client):
    response = await client.get("/api/titles", params={"institute_type": "university"})
    assert response.status_code == 200
    body = response.json()
    assert body["institute_type"] == "university"
    assert "Assistant Professor" in body["titles"]


async def test_titles_endpoint_unknown_type_422(client):
    response = await client.get("/api/titles", params={"institute_type": "college"})
    assert response.status_code == 422
