import asyncio
from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from pymongo import ReturnDocument

from database import students_col, chats_col, messages_col
from auth import get_current_user
from agent import get_response, summarize
from history import compact
from rag import retrieve

router = APIRouter(prefix="/chat", tags=["Chat"])

class ChatRequest(BaseModel):
    message: str

@router.post("")
async def chat(req: ChatRequest, usn: str = Depends(get_current_user)):
    student = await students_col.find_one({"usn": usn}, {"_id": 0, "password": 0})
    if not student:
        raise HTTPException(status_code=404, detail="Student not found")

    # Stored summary + only the messages not yet folded into it
    state = await chats_col.find_one({"usn": usn}) or {}
    summary = state.get("summary", "")
    recent = await (
        messages_col.find({"usn": usn, "seq": {"$gte": state.get("summarized_upto", 0)}}, {"_id": 0})
        .sort("seq", 1)
        .to_list(None)
    )

    # Chroma's query embeds text on the CPU, so keep it off the event loop
    rag_chunks = await asyncio.to_thread(retrieve, req.message)

    summary, recent, changed = await compact(summary, recent, summarize)
    reply = await get_response(student, summary, recent, req.message, rag_chunks)

    # Reserve two sequence numbers atomically, then insert only the two new messages
    now = datetime.now(timezone.utc)
    update = {"$inc": {"next_seq": 2}, "$set": {"updated_at": now}}
    if changed:
        update["$set"].update({"summary": summary, "summarized_upto": recent[0]["seq"]})
    before = await chats_col.find_one_and_update(
        {"usn": usn}, update, upsert=True, return_document=ReturnDocument.BEFORE
    )
    seq = (before or {}).get("next_seq", 0)
    await messages_col.insert_many([
        {"usn": usn, "seq": seq,     "role": "user",      "content": req.message, "created_at": now},
        {"usn": usn, "seq": seq + 1, "role": "assistant", "content": reply,       "created_at": now},
    ])

    return {"reply": reply}

@router.get("/history")
async def get_history(
    limit: int = Query(50, ge=1, le=200),
    before_seq: Optional[int] = Query(None, ge=0),
    usn: str = Depends(get_current_user),
):
    """Newest `limit` messages, oldest first. Pass `before_seq=next_before_seq` for the next older page."""
    query = {"usn": usn}
    if before_seq is not None:
        query["seq"] = {"$lt": before_seq}
    docs = await (
        messages_col.find(query, {"_id": 0, "usn": 0})
        .sort("seq", -1)
        .limit(limit + 1)
        .to_list(limit + 1)
    )
    has_more = len(docs) > limit
    page = docs[:limit][::-1]
    return {
        "messages": page,
        "has_more": has_more,
        "next_before_seq": page[0]["seq"] if has_more else None,
    }

@router.delete("/history")
async def clear_history(usn: str = Depends(get_current_user)):
    await messages_col.delete_many({"usn": usn})
    await chats_col.delete_one({"usn": usn})
    return {"message": "Chat history cleared"}
