"""10 concurrent LLM calls should take about as long as the slowest, not the sum."""
import asyncio
import time
from types import SimpleNamespace

import agent

DELAY = 0.3


class FakeCompletions:
    async def create(self, **kwargs):
        await asyncio.sleep(DELAY)  # stands in for network latency
        return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content="ok"))])


def test_concurrent_requests_overlap(monkeypatch):
    monkeypatch.setattr(agent, "client", SimpleNamespace(chat=SimpleNamespace(completions=FakeCompletions())))
    student = {"name": "Test Student One", "usn": "1XX00CS001"}

    async def run():
        start = time.perf_counter()
        replies = await asyncio.gather(*[
            agent.get_response(student, "", [], f"question {i}", []) for i in range(10)
        ])
        return replies, time.perf_counter() - start

    replies, elapsed = asyncio.run(run())
    assert replies == ["ok"] * 10
    assert elapsed < DELAY * 3, f"took {elapsed:.2f}s; a blocking client would take about {DELAY * 10:.1f}s"


def test_summarize_includes_previous_summary_and_only_new_messages(monkeypatch):
    seen = {}

    class Capture:
        async def create(self, **kwargs):
            seen["user"] = kwargs["messages"][1]["content"]
            return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content="new summary"))])

    monkeypatch.setattr(agent, "client", SimpleNamespace(chat=SimpleNamespace(completions=Capture())))
    out = asyncio.run(agent.summarize("old summary", [{"role": "user", "content": "new question"}]))
    assert out == "new summary"
    assert "old summary" in seen["user"] and "new question" in seen["user"]
