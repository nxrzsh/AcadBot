import pytest
from sqlalchemy import select

from app.models import Assignment, Document, Level, Section
from app.rag.embedder import HashingEmbedder, set_embedder
from app.rag.ingest import ingest_document, remove_document
from app.rag.retrieve import find_passages
from tests.helpers import make_document, make_user


@pytest.fixture
async def world(session):
    level = Level(name="Class 10")
    session.add(level)
    await session.commit()
    a, b = Section(level_id=level.id, name="A"), Section(level_id=level.id, name="B")
    session.add_all([a, b])
    await session.commit()
    teacher = await make_user(session, "t1", "staff", name="Dr Rao", title="Lecturer")
    return {"a": a.id, "b": b.id, "teacher": teacher}


async def add(session, world, text, name, **kw):
    document = await make_document(session, world["teacher"], text.encode(), name, **kw)
    await ingest_document(document.id)
    return document


async def search(session, question, section_id=None, **kw):
    kw.setdefault("min_similarity", 0.0)
    return await find_passages(session, question=question, section_id=section_id, **kw)


LIBRARY = "The library is open from nine in the morning to six in the evening, Monday to Friday."
HOSTEL = "The hostel gate closes at ten at night and visitors are not allowed after eight."
FEES = "Exam fees must be paid at the accounts office before the tenth of January."


async def test_the_best_matching_passage_comes_first_with_its_source(session, world):
    await add(session, world, LIBRARY, "library.txt", title="Library rules")
    await add(session, world, HOSTEL, "hostel.txt", title="Hostel rules")
    await add(session, world, FEES, "fees.txt", title="Fee notice")
    found = await search(session, "When does the library open?")
    assert [p.title for p in found][0] == "Library rules"
    top = found[0]
    assert top.text == LIBRARY and top.page is None and 0.0 < top.similarity <= 1.0 and top.document_id and top.chunk_id


async def test_a_student_only_finds_institute_wide_documents_and_their_own_sections(session, world):
    await add(session, world, LIBRARY, "library.txt", title="Library rules")
    await add(session, world, "Section A class trip is on Friday to the science museum.", "a.txt", title="A trip", scope="section", section_id=world["a"])
    await add(session, world, "Section B class trip is on Friday to the science museum.", "b.txt", title="B trip", scope="section", section_id=world["b"])
    question = "class trip Friday science museum"
    in_a = {p.title for p in await search(session, question, world["a"])}
    in_b = {p.title for p in await search(session, question, world["b"])}
    unplaced = {p.title for p in await search(session, question, None)}
    assert "A trip" in in_a and "B trip" not in in_a
    assert "B trip" in in_b and "A trip" not in in_b
    assert "A trip" not in unplaced and "B trip" not in unplaced
    assert "Library rules" in {p.title for p in await search(session, "library open", None)}  # institute-wide, for everyone


async def test_removed_and_replaced_documents_are_never_found(session, world):
    old = await add(session, world, "The library opens at nine.", "library.txt", title="Old library")
    new = await add(session, world, "The library opens at eight.", "library.txt", title="New library")
    gone = await add(session, world, "Secret exam paper location is room 7.", "exam.txt", title="Exam")
    await remove_document(session, gone, by=world["teacher"], reason="removed")
    await session.commit()
    titles = {p.title for p in await search(session, "library opens exam paper room")}
    assert titles == {"New library"} and old.id != new.id


async def test_passages_below_the_similarity_cutoff_are_dropped(session, world):
    await add(session, world, LIBRARY, "library.txt")
    assert await search(session, "When does the library open?", min_similarity=0.99) == []
    assert await search(session, "Quantum chromodynamics lagrangian", min_similarity=0.3) == []
    assert len(await search(session, "When does the library open?", min_similarity=0.2)) == 1


async def test_a_keyword_match_is_found_even_when_the_meaning_search_misses_it(session, world):
    class Blind(HashingEmbedder):
        """Every text looks the same to it, so only the keyword search can tell passages apart."""

        def _embed(self, text):
            return [1.0] + [0.0] * (self.dim - 1)

    set_embedder(Blind())
    for i in range(6):
        await add(session, world, f"Library timetable number {i} for the study hall.", f"lib{i}.txt", title=f"Library {i}")
    await add(session, world, "Syllabus code ZX9QV covers sorting algorithms and graph traversal.", "syllabus.txt", title="Syllabus")
    found = await search(session, "ZX9QV", pool=3, top_k=10)
    assert "Syllabus" in {p.title for p in found}  # the newest passage, far outside the first three by meaning


async def test_at_most_top_k_passages_come_back(session, world):
    for i in range(8):
        await add(session, world, f"Rule {i}: the library is open for students every weekday.", f"r{i}.txt")
    assert len(await search(session, "library open weekday", top_k=3)) == 3


async def test_a_short_follow_up_is_searched_together_with_the_previous_question(session, world):
    await add(session, world, "The library is open until noon on Saturday.", "library.txt", title="Library")
    await add(session, world, "The hostel gate closes at nine on Saturday night.", "hostel.txt", title="Hostel")
    follow_up = await search(session, "What about Saturday?", previous_question="When does the library open?")
    assert follow_up[0].title == "Library"


@pytest.mark.parametrize("question", ["", "   ", "'; DROP TABLE documents; --", "a & b | !c (d) :*", "\"unbalanced quote", "पुस्तकालय कब खुलता है?", "x" * 5000])
async def test_odd_questions_never_break_the_search(session, world, question):
    await add(session, world, LIBRARY, "library.txt")
    assert isinstance(await search(session, question), list)
    assert (await session.execute(select(Document))).scalars().first() is not None  # the table is still there


async def test_each_kind_of_search_can_be_used_on_its_own(session, world):
    class Blind(HashingEmbedder):
        def _embed(self, text):
            return [1.0] + [0.0] * (self.dim - 1)

    set_embedder(Blind())
    for i in range(6):
        await add(session, world, f"Library timetable number {i} for the study hall.", f"lib{i}.txt", title=f"Library {i}")
    await add(session, world, "Syllabus code ZX9QV covers sorting algorithms and graph traversal.", "syllabus.txt", title="Syllabus")
    by_keyword = await search(session, "ZX9QV", pool=3, top_k=10, mode="keyword")
    assert [p.title for p in by_keyword] == ["Syllabus"]
    by_meaning = await search(session, "ZX9QV", pool=3, top_k=10, mode="meaning")
    assert "Syllabus" not in {p.title for p in by_meaning} and len(by_meaning) == 3
    assert "Syllabus" in {p.title for p in await search(session, "ZX9QV", pool=3, top_k=10, mode="hybrid")}


async def test_an_unknown_search_kind_is_refused(session, world):
    with pytest.raises(ValueError):
        await search(session, "library", mode="guess")
