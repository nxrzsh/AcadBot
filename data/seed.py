"""
Run this once to seed MongoDB and ChromaDB:
    python data/seed.py
"""
import sys, os, asyncio, json, secrets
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

    generated = []
    for s in DATA["students"]:
        student = dict(s)
        if "password" in student:
            # Optional: an explicit password in the JSON is hashed as before
            student["password"] = hash_password(student["password"])
        elif not await students_col.find_one({"usn": student["usn"]}, {"_id": 1}):
            # New student without a password: generate one, show it once below
            plain = secrets.token_urlsafe(9)
            student["password"] = hash_password(plain)
            generated.append((student["usn"], plain))
        # Existing student without a password in the JSON: keep the stored hash
        await students_col.update_one(
            {"usn": student["usn"]},
            {"$set": student},
            upsert=True
        )
        print(f"Seeded: {student['name']} ({student['usn']})")

    client.close()

    if generated:
        print("\nGenerated passwords (shown once, not stored in plain text):")
        for usn, plain in generated:
            print(f"  {usn}  {plain}")

def seed_chroma():
    index_college_data(DATA)

if __name__ == "__main__":
    print("Seeding MongoDB...")
    asyncio.run(seed_mongodb())
    print("\nSeeding ChromaDB...")
    seed_chroma()
    print("\nDone.")
