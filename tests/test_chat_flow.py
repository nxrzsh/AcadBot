"""Chat route against an in-memory Mongo stand-in, with the LLM and retrieval faked.

Covers: one document per message (writes touch only the new messages), stored
summary reuse across requests, and paginated history.
"""
import functools

import pytest
from fastapi.testclient import TestClient
from mongomock_motor import AsyncMongoMockClient

import main
from app.routes import chat_routes
from auth import create_token
from history import compact

USN = "1XX00CS001"


@pytest.fixture
def env(monkeypatch):
    db = AsyncMongoMockClient()["acadbot_test"]
    students = db["students"]
    chats = db["chats"]
    messages = db["messages"]

    monkeypatch.setattr(chat_routes, "students_col", students)
    monkeypatch.setattr(chat_routes, "chats_col", chats)
    monkeypatch.setattr(chat_routes, "messages_col", messages)

    summarised_batches = []

    async def fake_summarize(prev, batch):
        summarised_batches.append((prev, [m["seq"] for m in batch]))
        return f"summary-{len(summarised_batches)}"

    async def fake_get_response(student, summary, msgs, user_message, rag_chunks):
        return f"reply to: {user_message}"

    monkeypatch.setattr(chat_routes, "summarize", fake_summarize)
    monkeypatch.setattr(chat_routes, "get_response", fake_get_response)
    monkeypatch.setattr(chat_routes, "retrieve", lambda q: [])
    # small budget so a short test chat triggers compaction
    monkeypatch.setattr(chat_routes, "compact", functools.partial(compact, budget=60, keep=4))

    client = TestClient(main.app)
    client.headers["Authorization"] = f"Bearer {create_token(USN)}"
    return client, students, chats, messages, summarised_batches


def send(client, text):
    r = client.post("/chat", json={"message": text})
    assert r.status_code == 200, r.text
    return r.json()["reply"]


def prime_student(client, students):
    import asyncio
    asyncio.run(students.insert_one({"usn": USN, "name": "Test Student One", "password": "x"}))


def test_each_request_inserts_exactly_two_message_documents(env):
    client, students, chats, messages, _ = env
    prime_student(client, students)
    import asyncio

    for i in range(5):
        before = asyncio.run(messages.count_documents({}))
        send(client, f"question {i}")
        assert asyncio.run(messages.count_documents({})) == before + 2

    seqs = sorted(d["seq"] for d in asyncio.run(messages.find({}).to_list(None)))
    assert seqs == list(range(10))


def test_summary_is_stored_and_old_messages_are_not_summarised_twice(env):
    client, students, chats, messages, batches = env
    prime_student(client, students)
    import asyncio

    for i in range(12):
        send(client, f"a fairly long question number {i} about attendance and backlogs")

    assert batches, "compaction should have triggered"
    all_seqs = [s for _, seqs in batches for s in seqs]
    assert len(all_seqs) == len(set(all_seqs)), "a message was summarised twice"
    assert batches[0][0] == ""                                    # first call: no previous summary
    assert all(prev.startswith("summary-") for prev, _ in batches[1:])  # later calls reuse the stored one

    state = asyncio.run(chats.find_one({"usn": USN}))
    assert state["summary"] == f"summary-{len(batches)}"
    assert state["summarized_upto"] > 0
    assert state["next_seq"] == 24


def test_history_is_paginated_oldest_first_without_overlap(env):
    client, students, *_ = env
    prime_student(client, students)
    for i in range(6):
        send(client, f"q{i}")          # 12 messages, seq 0..11

    first = client.get("/chat/history", params={"limit": 5}).json()
    assert [m["seq"] for m in first["messages"]] == [7, 8, 9, 10, 11]
    assert first["has_more"] and first["next_before_seq"] == 7

    second = client.get("/chat/history", params={"limit": 5, "before_seq": 7}).json()
    assert [m["seq"] for m in second["messages"]] == [2, 3, 4, 5, 6]

    last = client.get("/chat/history", params={"limit": 5, "before_seq": 2}).json()
    assert [m["seq"] for m in last["messages"]] == [0, 1]
    assert not last["has_more"] and last["next_before_seq"] is None
    assert set(first["messages"][0]) == {"seq", "role", "content", "created_at"}


def test_delete_clears_messages_and_state(env):
    client, students, chats, messages, _ = env
    prime_student(client, students)
    import asyncio

    send(client, "hello")
    assert client.delete("/chat/history").status_code == 200
    assert asyncio.run(messages.count_documents({})) == 0
    assert asyncio.run(chats.count_documents({})) == 0
    assert client.get("/chat/history").json()["messages"] == []
