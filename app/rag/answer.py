"""Checks the model's reply before the student sees it.

Two things are agreed with the model in the prompt: it cites the passages it used as [1], [2] ...,
and it begins with [NO_ANSWER] when it cannot answer from what it was given. The model is not
trusted to do either correctly, so this module removes the marker, drops citations that point at
nothing, and builds the list of sources from the citations that are real.
"""
import re
from collections.abc import Sequence
from dataclasses import dataclass

from pydantic import BaseModel

from app.rag.retrieve import Passage

NO_ANSWER = "[NO_ANSWER]"
DEFAULT_NO_ANSWER_REPLY = "I do not have that information. Please ask your teacher or the office."

_CITATION = re.compile(r"\[(\d{1,3})\]")


class Source(BaseModel):
    n: int
    title: str
    page: int | None


@dataclass(frozen=True)
class CheckedReply:
    reply: str
    sources: list[Source]
    unanswered: bool


def check_reply(reply: str, passages: Sequence[Passage]) -> CheckedReply:
    unanswered = NO_ANSWER in reply
    text = reply.replace(NO_ANSWER, "")
    cited: set[int] = set()
    removed = unanswered

    def keep(match: re.Match) -> str:
        nonlocal removed
        n = int(match.group(1))
        if not unanswered and 1 <= n <= len(passages):
            cited.add(n)
            return match.group(0)
        removed = True
        return ""

    text = _CITATION.sub(keep, text)
    if removed:
        text = re.sub(r"[ \t]{2,}", " ", text)
        text = re.sub(r" +([.,;:!?])", r"\1", text)
    text = text.strip()
    if not text:
        text, unanswered = DEFAULT_NO_ANSWER_REPLY, True
    sources = [] if unanswered else [Source(n=n, title=passages[n - 1].title, page=passages[n - 1].page) for n in sorted(cited)]
    return CheckedReply(reply=text, sources=sources, unanswered=unanswered)
