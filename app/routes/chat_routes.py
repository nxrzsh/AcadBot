from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from database import students_col, chats_col
from auth import get_current_user
from agent import get_response
from rag import retrieve
from datetime import datetime

router = APIRouter(prefix="/chat", tags=["Chat"])

class ChatRequest(BaseModel):
    message: str

@router.post("")
async def chat(req: ChatRequest, usn: str = Depends(get_current_user)):
    student = await students_col.find_one({"usn": usn}, {"_id": 0, "password": 0})
    if not student:
        raise HTTPException(status_code=404, detail="Student not found")

    # Load chat history from MongoDB
    chat_doc = await chats_col.find_one({"usn": usn})
    history = chat_doc["messages"] if chat_doc else []

    # RAG retrieval
    rag_chunks = retrieve(req.message)

    # Get AI response
    reply = get_response(student, history, req.message, rag_chunks)

    # Append new messages to history
    history.append({"role": "user", "content": req.message})
    history.append({"role": "assistant", "content": reply})

    # Save back to MongoDB
    await chats_col.update_one(
        {"usn": usn},
        {"$set": {"messages": history, "updated_at": datetime.utcnow()}},
        upsert=True
    )

    return {"reply": reply}

@router.get("/history")
async def get_history(usn: str = Depends(get_current_user)):
    chat_doc = await chats_col.find_one({"usn": usn}, {"_id": 0, "password": 0})
    return {"messages": chat_doc["messages"] if chat_doc else []}

@router.delete("/history")
async def clear_history(usn: str = Depends(get_current_user)):
    await chats_col.delete_one({"usn": usn})
    return {"message": "Chat history cleared"}
