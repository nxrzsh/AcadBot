"""Chat-history compaction.

Older messages are folded into a stored summary once the unsummarised part of the
conversation grows past a token budget. Only the *new* overflow is summarised each
time (the previous summary is passed in), so the number of summarisation calls
grows with the conversation, not with every request.

Token counts are an estimate (about 4 characters per token). They are used only to
decide when to compact, not for billing.
"""
from typing import Awaitable, Callable

KEEP_RECENT = 6          # messages always kept verbatim
TOKEN_BUDGET = 1500      # compact when summary + unsummarised messages exceed this

Message = dict           # {"seq": int, "role": str, "content": str, ...}
Summarizer = Callable[[str, list], Awaitable[str]]


def estimate_tokens(text: str) -> int:
    return max(1, len(text) // 4)


def context_tokens(summary: str, messages: list) -> int:
    total = estimate_tokens(summary) if summary else 0
    return total + sum(estimate_tokens(m["content"]) for m in messages)


async def compact(
    summary: str,
    messages: list,
    summarize: Summarizer,
    budget: int = TOKEN_BUDGET,
    keep: int = KEEP_RECENT,
):
    """Return (summary, messages_to_send, changed).

    `messages` are the unsummarised messages in ascending `seq` order. When the
    context is over budget, everything except the last `keep` messages is folded
    into the summary. `changed` tells the caller to persist the new summary and
    the new "summarised up to" marker (the `seq` of the first kept message).
    """
    if len(messages) <= keep or context_tokens(summary, messages) <= budget:
        return summary, messages, False
    overflow, kept = messages[:-keep], messages[-keep:]
    new_summary = await summarize(summary, overflow)
    return new_summary, kept, True
