import chromadb
from chromadb.utils.embedding_functions import DefaultEmbeddingFunction

chroma = chromadb.PersistentClient(path="./chroma_db")
collection = chroma.get_or_create_collection(
    name="college_docs",
    embedding_function=DefaultEmbeddingFunction()
)

def index_college_data(data: dict):
    docs, ids = [], []

    college = data["college"]
    entries = {
        "policy_attendance":  f"Attendance policy: {college['exam_policy']}",
        "policy_grading":     f"Grading system: {college['grading_policy']}",
        "policy_backlog":     f"Backlog policy: {college['backlog_policy']}",
        "policy_internship":  f"Internship policy: {college['internship_policy']}",
        "policy_fee":         f"Fee payment: {college['fee_payment_deadline']}",
        "info_hours":         f"College working hours: {college['working_hours']}",
        "info_library":       f"Library timings: {college['library_timings']}",
        "info_contact":       f"College contact — Email: {college['contact_email']}, Phone: {college['contact_phone']}",
    }

    for course in data["courses"]["CS"]:
        entries[f"course_{course['code']}"] = (
            f"Course {course['code']} - {course['name']}: "
            f"{course['credits']} credits, Semester {course['semester']}, "
            f"In-charge: {course['incharge']}"
        )

    existing_ids = set(collection.get()["ids"])
    for doc_id, doc_text in entries.items():
        if doc_id not in existing_ids:
            docs.append(doc_text)
            ids.append(doc_id)

    if docs:
        collection.add(documents=docs, ids=ids)
        print(f"Indexed {len(docs)} documents into ChromaDB.")
    else:
        print("ChromaDB already up to date.")

def retrieve(query: str, k: int = 3) -> list:
    results = collection.query(query_texts=[query], n_results=k)
    return results["documents"][0] if results["documents"] else []
