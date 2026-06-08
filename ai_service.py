import os
import json
from groq import Groq

MODEL = "llama-3.3-70b-versatile"


def get_client():
    key = os.getenv("GROQ_API_KEY")
    if not key:
        raise RuntimeError("GROQ_API_KEY не знайдено")
    return Groq(api_key=key)


def clean_json(text: str) -> str:
    text = text.strip()
    if text.startswith("```json"):
        text = text.replace("```json", "", 1).strip()
    if text.startswith("```"):
        text = text.replace("```", "", 1).strip()
    if text.endswith("```"):
        text = text[:-3].strip()
    return text


def parse_task(text: str) -> dict:
    system = """
You are an AI team task manager parser.

Extract a task from a message.
Return only valid JSON.

Rules:
- If the message is not a task, set intent to unknown.
- priority: low, normal, high, urgent.
- due_date can be natural text or date string if exact date is not known.
- assignee can be a name or null.

JSON:
{
  "intent": "create_task | unknown",
  "title": "short task title",
  "description": "task details",
  "assignee": "string or null",
  "due_date": "string or null",
  "priority": "low | normal | high | urgent",
  "reply": "short confirmation"
}
"""
    response = get_client().chat.completions.create(
        model=MODEL,
        messages=[{"role": "system", "content": system}, {"role": "user", "content": text}],
        temperature=0.2,
    )
    raw = clean_json(response.choices[0].message.content)
    try:
        return json.loads(raw)
    except Exception:
        return {
            "intent": "create_task",
            "title": text[:80],
            "description": text,
            "assignee": None,
            "due_date": None,
            "priority": "normal",
            "reply": "Task created.",
        }


def summarize_tasks(tasks: list[dict]) -> str:
    prompt = f"""
Summarize team tasks and suggest priorities.

Tasks:
{[dict(t) for t in tasks]}

Return:
- urgent items
- blocked/unclear items
- suggested next actions
"""
    response = get_client().chat.completions.create(
        model=MODEL,
        messages=[
            {"role": "system", "content": "You are a project management assistant."},
            {"role": "user", "content": prompt},
        ],
        temperature=0.4,
    )
    return response.choices[0].message.content
