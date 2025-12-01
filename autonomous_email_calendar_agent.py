"""
Autonomous Email & Calendar Manager - Prototype
Single-file demo: autonomous_email_calendar_agent.py

Features included (demo/prototype):
- FastAPI web server with endpoints to receive email events and scheduling requests
- Abstract connectors for Gmail/Outlook and Google/Microsoft Calendar (placeholders)
- Simple in-memory preference store and task list
- Agent brain that calls an LLM (OpenAI) to decide actions (draft replies, propose times)
- Action executor that can send emails / create calendar events (placeholders)

NOTES / PREREQS
- This is a prototype. Replace placeholder functions with real API calls and robust error handling.
- Environment variables expected:
    OPENAI_API_KEY - your OpenAI API key
    GMAIL_CREDENTIALS_PATH - path to Google service account / OAuth creds (optional)
    MICROSOFT_CLIENT_ID / MICROSOFT_CLIENT_SECRET - for Microsoft Graph (optional)

How to run (local demo):
1. pip install fastapi uvicorn openai pydantic python-dotenv
2. export OPENAI_API_KEY="sk-..." (or create a .env file)
3. uvicorn autonomous_email_calendar_agent:app --reload --port 8000

This file is intentionally compact to make it easy to adapt into a multi-file project.
"""

from typing import List, Dict, Optional, Any
from fastapi import FastAPI, BackgroundTasks
from pydantic import BaseModel
import os
import uuid
import asyncio
import openai
from datetime import datetime, timedelta

# Load environment variables (optional .env)
from dotenv import load_dotenv
load_dotenv()

OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")
if not OPENAI_API_KEY:
    raise RuntimeError("OPENAI_API_KEY not set. Please set it in your environment.")
openai.api_key = OPENAI_API_KEY

app = FastAPI(title="Autonomous Email & Calendar Manager - Prototype")

# ----------------------------
# Simple in-memory stores (demo only)
# ----------------------------
USERS = {
    "user_1": {
        "email": "user@example.com",
        "preferences": {
            "preferred_meeting_times": ["15:00-17:00"],
            "work_hours": ["09:00-18:00"],
            "default_meeting_duration_minutes": 30,
        },
        "calendar_events": [],  # list of events
        "tasks": [],
    }
}

# ----------------------------
# Pydantic models for incoming webhook payloads (simplified)
# ----------------------------
class EmailMessage(BaseModel):
    id: str
    from_email: str
    subject: str
    body: str
    received_at: datetime

class MeetingProposal(BaseModel):
    email_id: str
    proposed_times: List[str]  # ISO datetimes as strings

# ----------------------------
# Connectors (placeholders)
# ----------------------------
class EmailConnector:
    """Abstracts sending & receiving email. Replace with Gmail / Outlook logic."""

    async def send_email(self, to_email: str, subject: str, body: str):
        # Placeholder: replace with Gmail API or SMTP logic
        print(f"[EmailConnector] Sending email to {to_email} - subject: {subject}")
        await asyncio.sleep(0.2)
        return {"status": "sent", "to": to_email}

    async def archive_email(self, email_id: str):
        print(f"[EmailConnector] Archiving email {email_id}")
        await asyncio.sleep(0.05)
        return {"status": "archived", "id": email_id}


class CalendarConnector:
    """Abstracts calendar operations. Replace with Google Calendar / Microsoft Graph."""

    async def create_event(self, user_email: str, title: str, start: datetime, end: datetime, attendees: Optional[List[str]] = None):
        ev_id = str(uuid.uuid4())
        print(f"[CalendarConnector] Creating event for {user_email}: {title} {start.isoformat()} - {end.isoformat()}")
        USERS['user_1']['calendar_events'].append({
            "id": ev_id,
            "title": title,
            "start": start.isoformat(),
            "end": end.isoformat(),
            "attendees": attendees or [],
        })
        await asyncio.sleep(0.1)
        return {"status": "created", "event_id": ev_id}

    async def get_busy_slots(self, user_email: str, day: datetime) -> List[Dict[str, Any]]:
        # Very naive busy detection: returns events on the same day
        busy = []
        for e in USERS['user_1']['calendar_events']:
            ev_start = datetime.fromisoformat(e['start'])
            if ev_start.date() == day.date():
                busy.append(e)
        return busy


email_connector = EmailConnector()
calendar_connector = CalendarConnector()

# ----------------------------
# Preference model & utilities
# ----------------------------
def user_pref(user_id: str) -> Dict[str, Any]:
    return USERS[user_id]['preferences']


def find_available_slot(user_id: str, day: datetime, duration_minutes: int = 30) -> Optional[Dict[str, datetime]]:
    """Naive availability finder: check day between 9-18 and return first free slot of duration."""
    work_start = datetime.combine(day.date(), datetime.strptime(user_pref(user_id)['work_hours'][0].split('-')[0], "%H:%M").time())
    work_end = datetime.combine(day.date(), datetime.strptime(user_pref(user_id)['work_hours'][0].split('-')[1], "%H:%M").time())

    candidate = work_start
    while candidate + timedelta(minutes=duration_minutes) <= work_end:
        overlap = False
        for ev in USERS[user_id]['calendar_events']:
            ev_start = datetime.fromisoformat(ev['start'])
            ev_end = datetime.fromisoformat(ev['end'])
            if not (candidate + timedelta(minutes=duration_minutes) <= ev_start or candidate >= ev_end):
                overlap = True
                break
        if not overlap:
            return {"start": candidate, "end": candidate + timedelta(minutes=duration_minutes)}
        candidate += timedelta(minutes=15)
    return None

# ----------------------------
# Agent brain (LLM-driven decisions)
# ----------------------------

async def llm_decide_action(email: EmailMessage, user_id: str) -> Dict[str, Any]:
    """Use an LLM to decide what to do with incoming email.
    For demo, we prompt the model with context and ask for a JSON response.
    """
    prompt = f"""
You are an autonomous assistant that manages email & calendar.
User preferences: {user_pref(user_id)}
Email:
From: {email.from_email}
Subject: {email.subject}
Body: {email.body}

Return a JSON object with keys:
- action: one of [schedule_meeting, create_task, archive, draft_reply]
- if action == schedule_meeting: provide 'preferred_duration_minutes' (int) and 'note' (string)
- if action == draft_reply: provide 'draft' (string)
- if action == create_task: provide 'task_title' and 'due' (ISO8601 or plain date)
- if action == archive: no extra fields

Keep the JSON compact.
"""
    # Call OpenAI chat completion (structured output expectation)
    resp = openai.ChatCompletion.create(
        model="gpt-4o-mini",  # developer: replace with your preferred model
        messages=[{"role": "system", "content": "You are a precise JSON-output assistant."},
                  {"role": "user", "content": prompt}],
        max_tokens=300,
        temperature=0.0,
    )
    text = resp['choices'][0]['message']['content']

    # Very naive parse: try to eval JSON from the response
    import json
    try:
        obj = json.loads(text)
    except Exception:
        # fallback: be conservative and archive
        obj = {"action": "archive"}
    return obj

# ----------------------------
# Action executor
# ----------------------------
async def execute_action(email: EmailMessage, decision: Dict[str, Any], user_id: str):
    action = decision.get('action')
    if action == 'schedule_meeting':
        duration = decision.get('preferred_duration_minutes', user_pref(user_id)['default_meeting_duration_minutes'])
        # find next available slot tomorrow
        day = email.received_at + timedelta(days=1)
        slot = find_available_slot(user_id, day, duration)
        if slot:
            title = f"Meeting: {email.subject}"
            await calendar_connector.create_event(USERS[user_id]['email'], title, slot['start'], slot['end'], attendees=[email.from_email])
            draft = decision.get('note', f"I've scheduled a meeting on {slot['start'].isoformat()}.")
            await email_connector.send_email(email.from_email, f"Re: {email.subject}", draft)
        else:
            # fallback: draft a reply proposing times
            draft = f"Thanks for reaching out — I'm currently booked tomorrow. Could you do next available afternoon?"
            await email_connector.send_email(email.from_email, f"Re: {email.subject}", draft)
    elif action == 'draft_reply':
        draft = decision.get('draft', "Thanks — I'll get back to you.")
        await email_connector.send_email(email.from_email, f"Re: {email.subject}", draft)
    elif action == 'create_task':
        task = {"id": str(uuid.uuid4()), "title": decision.get('task_title', email.subject), "due": decision.get('due'), "created_at": datetime.utcnow().isoformat()}
        USERS[user_id]['tasks'].append(task)
        # optionally acknowledge
        await email_connector.send_email(email.from_email, f"Re: {email.subject}", f"Thanks — I've created a task: {task['title']}")
    else:
        # archive or unknown
        await email_connector.archive_email(email.id)

# ----------------------------
# FastAPI endpoints (simple webhooks / demo)
# ----------------------------
@app.post("/webhook/email/{user_id}")
async def incoming_email(user_id: str, email: EmailMessage, background_tasks: BackgroundTasks):
    """Receive incoming email events (from Gmail push or simulated webhook)."""
    # Kick off LLM decision-making in background
    background_tasks.add_task(process_incoming_email, email, user_id)
    return {"status": "received", "email_id": email.id}


async def process_incoming_email(email: EmailMessage, user_id: str):
    # 1) Ask the LLM what to do
    decision = await llm_decide_action(email, user_id)
    print(f"[Agent] Decision for {email.id}: {decision}")
    # 2) Execute action
    await execute_action(email, decision, user_id)


@app.post("/simulate/new_email")
async def simulate_new_email(background_tasks: BackgroundTasks):
    """Convenience endpoint to simulate an incoming email for demo purposes."""
    em = EmailMessage(
        id=str(uuid.uuid4()),
        from_email="sarah@example.com",
        subject="Can we meet tomorrow to review the Q4 report?",
        body="Hi — are you available tomorrow to go over the Q4 report?",
        received_at=datetime.utcnow(),
    )
    background_tasks.add_task(process_incoming_email, em, 'user_1')
    return {"status": "queued", "email": em.dict()}


@app.get("/user/{user_id}/state")
async def get_user_state(user_id: str):
    return USERS[user_id]

# ----------------------------
# Minimal demonstration runner
# ----------------------------
if __name__ == "__main__":
    import uvicorn
    uvicorn.run("autonomous_email_calendar_agent:app", host="0.0.0.0", port=8000, reload=True)
