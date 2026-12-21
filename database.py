from motor.motor_asyncio import AsyncIOMotorClient
from config import settings

client = AsyncIOMotorClient(settings.MONGODB_URL)
db = client[settings.DB_NAME]

students_col = db["students"]
# One small state document per student: {usn, summary, summarized_upto, next_seq, updated_at}
chats_col = db["chats"]
# One document per message: {usn, seq, role, content, created_at}
messages_col = db["messages"]


async def ensure_indexes() -> None:
    await chats_col.create_index("usn", unique=True)
    await messages_col.create_index([("usn", 1), ("seq", 1)], unique=True)
