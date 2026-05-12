from groq import Groq
from config import settings

# To switch to OpenAI later:
# from openai import OpenAI
# client = OpenAI(api_key=settings.OPENAI_API_KEY)
# model = "gpt-4o-mini"

client = Groq(api_key=settings.GROQ_API_KEY)
MODEL = "llama-3.1-8b-instant"

SYSTEM_PROMPT = """You are AcadBot, an academic advisory assistant for K S Institute of Technology, Bangalore.
Help students with courses, grades, attendance, backlogs, fees, and college policies.
Use the student profile and context provided. Be concise, friendly, and accurate.
If information is not in the provided data, say so and suggest contacting the college office."""

def _summarize(messages: list) -> str:
    text = "\n".join([f"{m['role']}: {m['content']}" for m in messages])
    resp = client.chat.completions.create(
        model=MODEL,
        messages=[
            {"role": "system", "content": "Summarize this conversation in 2-3 sentences, keeping key academic facts."},
            {"role": "user", "content": text}
        ],
        max_tokens=150
    )
    return resp.choices[0].message.content

def get_response(student: dict, history: list, user_message: str, rag_chunks: list) -> str:
    # Rolling summarization — keep last 6 turns, summarize the rest
    summary = ""
    messages = history
    if len(history) > 10:
        summary = _summarize(history[:-6])
        messages = history[-6:]

    # Build system context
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

    resp = client.chat.completions.create(
        model=MODEL,
        messages=prompt,
        max_tokens=500,
        temperature=0.3
    )
    return resp.choices[0].message.content
