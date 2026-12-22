"""Measures how well document search works, on an invented school and an invented question set.

    python -m evaluation.run            # model-free stand-in, runs anywhere (what the tests use)
    python -m evaluation.run --real     # the real embedding model: these are the numbers to quote

It loads the documents in evaluation/corpus into a scratch scope, asks every question in
evaluation/questions.json as a student of section A, section B or no section, and scores what comes
back. Everything here is invented; nothing from a real institute is used. The database must be a
throwaway one (its name ends in _test or _eval): the run adds rows and deletes them again.

What is measured
  retrieval   for answerable questions: is a document that holds the answer among the first 1, 3 or 5
              passages (hit@k), and how high is it on average (MRR)? Shown for meaning-only,
              keyword-only and hybrid search, so the value of combining them is visible.
  cutoff      the similarity below which a passage is dropped. For each cutoff: how many answerable
              questions still get a passage from a right document, and how many questions that should
              get no answer (not covered, off topic, or about another section) get no passage at all.
              The best cutoff balances the two.
  leaks       passages from a document the asker must not see. Must be zero at every cutoff.
"""
import argparse
import asyncio
import json
import sys
from pathlib import Path

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Document, Level, Section
from app.rag.embedder import FastEmbedEmbedder, HashingEmbedder, get_embedder, set_embedder
from app.rag.ingest import ingest_document
from app.rag.retrieve import find_passages

DATA = Path(__file__).resolve().parent
TOP_K = 5
CUTOFFS = [round(i * 0.05, 2) for i in range(0, 17)]  # 0.0 to 0.8
MODES = ("hybrid", "meaning", "keyword")


# ---- scoring (pure) ----

def first_rank(expected: set[str], ranked: list[str]) -> int | None:
    """1-based place of the first passage that comes from an expected document."""
    for place, key in enumerate(ranked, start=1):
        if key in expected:
            return place
    return None


def retrieval_scores(ranks: list[int | None]) -> dict:
    n = len(ranks)
    if n == 0:
        return {"hit1": 0.0, "hit3": 0.0, "hit5": 0.0, "mrr": 0.0}
    within = lambda k: sum(r is not None and r <= k for r in ranks) / n
    return {"hit1": within(1), "hit3": within(3), "hit5": within(5), "mrr": sum(1 / r for r in ranks if r) / n}


def outcome_at(cutoff: float, results: list[tuple]) -> dict:
    """results: (kind, expected keys, forbidden keys, [(document key, similarity), ...] best first)."""
    answerable = abstain = answered = abstained = leaks = 0
    for kind, expected, forbidden, passages in results:
        kept = [(key, sim) for key, sim in passages if sim >= cutoff][:TOP_K]
        leaks += sum(key in forbidden for key, _ in kept)
        if kind == "answerable":
            answerable += 1
            answered += any(key in expected for key, _ in kept)
        else:
            abstain += 1
            abstained += not kept
    a = answered / answerable if answerable else 0.0
    b = abstained / abstain if abstain else 0.0
    return {"cutoff": cutoff, "answered": a, "abstained": b, "balanced": (a + b) / 2, "leaks": leaks}


def best_cutoff(rows: list[dict]) -> dict:
    """The row with the best balance; on a tie the lower cutoff (an extra passage costs less than a missed one)."""
    return max(rows, key=lambda row: (round(row["balanced"], 9), -row["cutoff"]))


# ---- running it ----

async def _load(session: AsyncSession) -> dict:
    docs = json.loads((DATA / "docs.json").read_text())
    level = Level(name="Evaluation")
    session.add(level)
    await session.commit()
    sections = {name: Section(level_id=level.id, name=name) for name in ("A", "B")}
    session.add_all(sections.values())
    await session.commit()
    ids = {}
    for doc in docs:
        content = (DATA / "corpus" / f"{doc['key']}.md").read_bytes()
        row = Document(
            scope=doc["scope"],
            section_id=sections[doc["section"]].id if doc["scope"] == "section" else None,
            section_label=f"Evaluation / {doc['section']}" if doc["scope"] == "section" else None,
            title=doc["title"], file_name=f"{doc['key']}.md", file_format="md", file_size=len(content), content=content,
            uploader_name="evaluation",
        )
        session.add(row)
        await session.commit()
        ids[row.id] = doc["key"]
        await ingest_document(row.id)
    return {"keys": ids, "sections": {name: s.id for name, s in sections.items()}, "level": level.id}


async def _unload(session: AsyncSession, loaded: dict) -> None:
    await session.rollback()
    await session.execute(delete(Document).where(Document.id.in_(loaded["keys"])))  # its passages go with it
    await session.execute(delete(Section).where(Section.id.in_(loaded["sections"].values())))
    await session.execute(delete(Level).where(Level.id == loaded["level"]))
    await session.commit()


async def evaluate(session: AsyncSession) -> dict:
    questions = json.loads((DATA / "questions.json").read_text())
    loaded = await _load(session)
    try:
        ranked: dict[str, list[tuple]] = {mode: [] for mode in MODES}
        for q in questions:
            section_id = loaded["sections"].get(q["as"])
            for mode in MODES:
                found = await find_passages(session, question=q["q"], section_id=section_id, top_k=10, min_similarity=0.0, mode=mode)
                passages = [(loaded["keys"][p.document_id], p.similarity) for p in found]
                ranked[mode].append((q["kind"], set(q.get("expect", [])), set(q.get("forbid", [])), passages, q.get("type")))
        retrieval = {}
        for mode in MODES:
            answerable = [r for r in ranked[mode] if r[0] == "answerable"]
            rank_of = lambda r: first_rank(r[1], [key for key, _ in r[3]][:10])
            scores = retrieval_scores([rank_of(r) for r in answerable])
            scores["by_type"] = {
                kind: retrieval_scores([rank_of(r) for r in answerable if r[4] == kind]) for kind in sorted({r[4] for r in answerable})
            }
            retrieval[mode] = scores
        sweep = [outcome_at(c, [r[:4] for r in ranked["hybrid"]]) for c in CUTOFFS]
        # What the cutoff is up against: how similar the best passage is, when it is right and when nothing should be found.
        right = sorted(max((s for k, s in r[3] if k in r[1]), default=0.0) for r in ranked["hybrid"] if r[0] == "answerable")
        wrong = sorted(max((s for _, s in r[3]), default=0.0) for r in ranked["hybrid"] if r[0] != "answerable")
        counts = {kind: sum(q["kind"] == kind for q in questions) for kind in ("answerable", "unanswerable", "offtopic", "cross")}
        return {
            "embedder": get_embedder().model_name,
            "counts": counts,
            "documents": len(loaded["keys"]),
            "retrieval": retrieval,
            "sweep": sweep,
            "best": best_cutoff(sweep),
            "best_similarity": {"right_answer": right, "should_abstain": wrong},
        }
    finally:
        await _unload(session, loaded)


# ---- command line ----

def _percent(x: float) -> str:
    return f"{100 * x:5.1f}%"


def format_report(report: dict) -> str:
    lines = [f"Embedder: {report['embedder']}   documents: {report['documents']}   questions: {report['counts']}", "", "Retrieval on answerable questions (any right document among the first k passages)"]
    lines.append(f"  {'search':9} {'hit@1':>7} {'hit@3':>7} {'hit@5':>7} {'MRR':>6}")
    for mode, s in report["retrieval"].items():
        lines.append(f"  {mode:9} {_percent(s['hit1']):>7} {_percent(s['hit3']):>7} {_percent(s['hit5']):>7} {s['mrr']:6.3f}")
        for kind, t in s["by_type"].items():
            lines.append(f"    {kind:11} {_percent(t['hit1']):>7} {_percent(t['hit3']):>7} {_percent(t['hit5']):>7} {t['mrr']:6.3f}")
    lines += ["", "Cutoff sweep (hybrid)", f"  {'cutoff':>6} {'answered':>9} {'abstained':>10} {'balanced':>9} {'leaks':>6}"]
    for row in report["sweep"]:
        mark = "  <- best" if row is report["best"] or row["cutoff"] == report["best"]["cutoff"] else ""
        lines.append(f"  {row['cutoff']:6.2f} {_percent(row['answered']):>9} {_percent(row['abstained']):>10} {_percent(row['balanced']):>9} {row['leaks']:6d}{mark}")
    median = lambda xs: xs[len(xs) // 2] if xs else 0.0
    lines += ["", f"Best passage similarity, median: right answers {median(report['best_similarity']['right_answer']):.3f}, questions that should get no answer {median(report['best_similarity']['should_abstain']):.3f}"]
    return "\n".join(lines)


async def _main(args) -> int:
    from app.config import settings
    from app.db import SessionLocal

    name = settings.DATABASE_URL.rsplit("/", 1)[-1].split("?")[0]
    if not (name.endswith("_test") or name.endswith("_eval")):
        print(f"Refusing to run on database {name!r}: the run adds and deletes rows, so use one whose name ends in _test or _eval.", file=sys.stderr)
        return 2
    set_embedder(FastEmbedEmbedder(settings.EMBED_CACHE_DIR or None) if args.real else HashingEmbedder())
    async with SessionLocal() as session:
        report = await evaluate(session)
    print(format_report(report))
    if args.json:
        Path(args.json).write_text(json.dumps(report, indent=1))
    return 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--real", action="store_true", help="use the real embedding model instead of the model-free stand-in")
    parser.add_argument("--json", help="also write the full report to this file")
    sys.exit(asyncio.run(_main(parser.parse_args())))
