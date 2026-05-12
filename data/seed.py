"""
Run this once to seed MongoDB and ChromaDB:
    python data/seed.py
"""
import sys, os, asyncio, json
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from motor.motor_asyncio import AsyncIOMotorClient
from config import settings
from auth import hash_password
from rag import index_college_data

with open(os.path.join(os.path.dirname(__file__), "college_data.json")) as f:
    DATA = json.load(f)

async def seed_mongodb():
    client = AsyncIOMotorClient(settings.MONGODB_URL)
    db = client[settings.DB_NAME]
    students_col = db["students"]

    for s in DATA["students"]:
        student = dict(s)
        student["password"] = hash_password(student["password"])
        await students_col.update_one(
            {"usn": student["usn"]},
            {"$set": student},
            upsert=True
        )
        print(f"Seeded: {student['name']} ({student['usn']})")

    client.close()

def seed_chroma():
    index_college_data(DATA)

if __name__ == "__main__":
    print("Seeding MongoDB...")
    asyncio.run(seed_mongodb())
    print("\nSeeding ChromaDB...")
    seed_chroma()
    print("\nDone.")
