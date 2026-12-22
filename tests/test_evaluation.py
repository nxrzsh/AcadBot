import json
from pathlib import Path

import pytest

from evaluation.run import best_cutoff, evaluate, first_rank, outcome_at, retrieval_scores

DATA = Path(__file__).resolve().parent.parent / "evaluation"
DOCS = json.loads((DATA / "docs.json").read_text())
QUESTIONS = json.loads((DATA / "questions.json").read_text())
KEYS = {d["key"] for d in DOCS}


# ---- the data itself ----

def test_every_document_has_a_file_and_every_file_a_document():
    files = {p.stem for p in (DATA / "corpus").glob("*.md")}
    assert files == KEYS


def test_documents_are_institute_wide_or_for_section_a_or_b():
    for doc in DOCS:
        assert doc["scope"] in ("institute", "section")
        assert (doc["scope"] == "section") == ("section" in doc) and doc.get("section", "A") in ("A", "B")


def test_questions_point_at_real_documents_and_cover_every_kind():
    kinds = {q["kind"] for q in QUESTIONS}
    assert kinds == {"answerable", "unanswerable", "offtopic", "cross"}
    for q in QUESTIONS:
        assert q["as"] in ("A", "B", "none") and q["q"].strip()
        assert set(q.get("expect", [])) <= KEYS and set(q.get("forbid", [])) <= KEYS
        assert (q["kind"] == "answerable") == bool(q.get("expect"))
        assert (q["kind"] == "cross") == bool(q.get("forbid"))
    assert sum(q["kind"] == "answerable" for q in QUESTIONS) >= 30
    assert any(q.get("type") == "keyword" for q in QUESTIONS)


def test_an_answerable_question_can_only_expect_a_document_its_asker_can_see():
    section_of = {d["key"]: d.get("section") for d in DOCS}
    for q in QUESTIONS:
        for key in q.get("expect", []):
            assert section_of[key] in (None, q["as"]), q["q"]
        for key in q.get("forbid", []):
            assert section_of[key] not in (None, q["as"]), q["q"]  # a cross question really is out of reach


# ---- the scoring, on small examples ----

def test_first_rank_is_the_place_of_the_first_expected_document():
    assert first_rank({"a"}, ["b", "a", "a"]) == 2
    assert first_rank({"a", "c"}, ["b", "c", "a"]) == 2
    assert first_rank({"a"}, ["b"]) is None and first_rank({"a"}, []) is None


def test_retrieval_scores_count_hits_within_k_and_the_reciprocal_rank():
    scores = retrieval_scores([1, 2, 4, 6, None])
    assert scores == {"hit1": 0.2, "hit3": 0.4, "hit5": 0.6, "mrr": pytest.approx((1 + 0.5 + 0.25 + 1 / 6) / 5)}
    assert retrieval_scores([]) == {"hit1": 0.0, "hit3": 0.0, "hit5": 0.0, "mrr": 0.0}


def results():
    # (kind, expect, forbid, [(doc key, similarity), ...] best first)
    return [
        ("answerable", {"a"}, set(), [("a", 0.8), ("b", 0.5)]),
        ("answerable", {"a"}, set(), [("b", 0.7), ("a", 0.45)]),
        ("answerable", {"a"}, set(), [("b", 0.3)]),
        ("unanswerable", set(), set(), [("b", 0.42)]),
        ("offtopic", set(), set(), [("b", 0.2)]),
        ("cross", set(), {"x"}, [("x", 0.35), ("b", 0.3)]),
    ]


def test_outcome_at_a_cutoff_counts_answers_found_abstentions_and_leaks():
    low = outcome_at(0.0, results())
    assert (low["answered"], low["abstained"], low["leaks"]) == (pytest.approx(2 / 3), 0.0, 1)
    mid = outcome_at(0.4, results())
    assert (mid["answered"], mid["abstained"], mid["leaks"]) == (pytest.approx(2 / 3), pytest.approx(2 / 3), 0)
    high = outcome_at(0.6, results())
    assert (high["answered"], high["abstained"]) == (pytest.approx(1 / 3), 1.0)
    assert mid["balanced"] == pytest.approx((2 / 3 + 2 / 3) / 2)


def test_only_the_top_five_passages_after_the_cutoff_count():
    six = [("n", 0.9)] * 5 + [("a", 0.9)]
    assert outcome_at(0.0, [("answerable", {"a"}, set(), six)])["answered"] == 0.0


def test_the_best_cutoff_has_the_best_balance_and_ties_go_to_the_lower_one():
    rows = [{"cutoff": 0.1, "balanced": 0.7}, {"cutoff": 0.2, "balanced": 0.8}, {"cutoff": 0.3, "balanced": 0.8}, {"cutoff": 0.4, "balanced": 0.5}]
    assert best_cutoff(rows)["cutoff"] == 0.2


# ---- end to end, with the model-free stand-in ----

async def test_a_run_reports_every_search_kind_and_never_leaks_a_section_document(session):
    report = await evaluate(session)
    assert set(report["retrieval"]) == {"hybrid", "meaning", "keyword"}
    for scores in report["retrieval"].values():
        assert set(scores) >= {"hit1", "hit3", "hit5", "mrr", "by_type"}
        assert all(0.0 <= scores[k] <= 1.0 for k in ("hit1", "hit3", "hit5", "mrr"))
    assert [row["cutoff"] for row in report["sweep"]][:3] == [0.0, 0.05, 0.1]
    assert all(row["leaks"] == 0 for row in report["sweep"])  # the scope is applied before ranking, at every cutoff
    assert report["retrieval"]["hybrid"]["hit5"] >= 0.8
    assert report["best"]["cutoff"] in {row["cutoff"] for row in report["sweep"]}
    assert report["counts"]["answerable"] >= 30


async def test_a_run_leaves_nothing_behind(session):
    from sqlalchemy import func, select

    from app.models import Chunk, Document, Level, Section

    await evaluate(session)
    for model in (Document, Chunk, Section, Level):
        assert (await session.execute(select(func.count()).select_from(model))).scalar_one() == 0
