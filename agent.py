from groq import AsyncGroq
from config import settings

# To switch to OpenAI later:
# from openai import AsyncOpenAI
# client = AsyncOpenAI(api_key=settings.OPENAI_API_KEY)
# model = "gpt-4o-mini"

client = AsyncGroq(api_key=settings.GROQ_API_KEY)
MODEL = "llama-3.1-8b-instant"

SYSTEM_PROMPT = """You are AcadBot, an academic advisory assistant for K S Institute of Technology, Bangalore.
Help students with courses, grades, attendance, backlogs, fees, and college policies.
Use the student profile and context provided. Be concise, friendly, and accurate.
If information is not in the provided data, say so and suggest contacting the college office."""

async def summarize(previous_summary: str, messages: list) -> str:
    """Fold `messages` into `previous_summary`. Only new messages are sent each time."""
    text = "\n".join(f"{m['role']}: {m['content']}" for m in messages)
    if previous_summary:
        text = f"Existing summary:\n{previous_summary}\n\nNew messages:\n{text}"
    resp = await client.chat.completions.create(
        model=MODEL,
        messages=[
            {"role": "system", "content": "Update the conversation summary in 2-4 sentences, keeping key academic facts."},
            {"role": "user", "content": text}
        ],
        max_tokens=200
    )
    return resp.choices[0].message.content

async def get_response(student: dict, summary: str, messages: list, user_message: str, rag_chunks: list) -> str:
    """`summary` and `messages` come from history.compact(); this function only builds the prompt."""
    system = SYSTEM_PROMPT
    system += f"""

Student Profile:
- Name: {student.get('name')}
- USN: {student.get('usn')}
- Department: {student.get('department')}
- Current Semester: {student.get('current_semester')}
- GPA: {student.get('gpa')}
- Attendance: {student.get('attendance')}%
- Current Courses: {', '.join(student.get('current_courses', []))}
- Backlogs: {', '.join(student.get('backlogs', [])) or 'None'}
- Fee Status: {student.get('fee_status')}
- Internship: {student.get('internship_status')}
"""
    if summary:
        system += f"\nConversation Summary:\n{summary}\n"

    if rag_chunks:
        system += f"\nRelevant College Info:\n" + "\n".join(rag_chunks)

    prompt = [{"role": "system", "content": system}]
    prompt += [{"role": m["role"], "content": m["content"]} for m in messages]
    prompt.append({"role": "user", "content": user_message})

    resp = await client.chat.completions.create(
        model=MODEL,
        messages=prompt,
        max_tokens=500,
        temperature=0.3
    )
    return resp.choices[0].message.content
