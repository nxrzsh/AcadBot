import asyncio

from app.history import compact


def msgs(start, count, size=80):
    return [{"seq": i, "role": "user" if i % 2 == 0 else "assistant", "content": "x" * size}
            for i in range(start, start + count)]


def test_under_budget_does_nothing():
    calls = []

    async def summarize(prev, batch):
        calls.append(batch)
        return "S"

    summary, kept, changed = asyncio.run(compact("", msgs(0, 8, size=8), summarize, budget=1500))
    assert (summary, changed, len(kept), calls) == ("", False, 8, [])


def test_summary_is_stored_and_reused_over_a_30_message_chat():
    """Each overflow is summarised once; old messages are never summarised twice."""
    summarised_seqs = []
    previous_summaries = []

    async def summarize(prev, batch):
        previous_summaries.append(prev)
        summarised_seqs.extend(m["seq"] for m in batch)
        return f"summary-through-{batch[-1]['seq']}"

    async def chat():
        summary, upto, all_msgs = "", 0, []
        for turn in range(15):                       # 15 turns = 30 messages
            all_msgs += msgs(turn * 2, 2)
            unsummarised = [m for m in all_msgs if m["seq"] >= upto]
            summary, kept, changed = await compact(summary, unsummarised, summarize, budget=120, keep=6)
            if changed:
                upto = kept[0]["seq"]
        return summary

    final = asyncio.run(chat())

    assert summarised_seqs, "summarisation should have triggered"
    assert len(summarised_seqs) == len(set(summarised_seqs)), "a message was summarised twice"
    assert previous_summaries[0] == ""
    assert all(p.startswith("summary-through-") for p in previous_summaries[1:]), \
        "later calls must receive the stored summary"
    assert final.startswith("summary-through-")
    # far fewer calls than one per request once history is long
    assert len(previous_summaries) < 15


def test_last_messages_are_always_kept_verbatim():
    async def summarize(prev, batch):
        return "S"

    _, kept, changed = asyncio.run(compact("", msgs(0, 20), summarize, budget=10, keep=6))
    assert changed and [m["seq"] for m in kept] == list(range(14, 20))
