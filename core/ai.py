"""
AI layer — Groq via LangChain.
GROQ_API_KEY is loaded from ServerConfig (DB) so admins can update it live.
Falls back to .env if not set in DB.
"""

import os
import json
import logging
from datetime import datetime, timedelta
from langchain_groq import ChatGroq
from langchain.prompts import PromptTemplate

log = logging.getLogger("ai")

COMPANY = "KIIN INNOVATION"

# ── Prompts ───────────────────────────────────────────────────────────────────

DAILY_PROMPT = PromptTemplate(
    input_variables=["date", "name", "notes", "past_context", "default_followup"],
    template="""You are a professional IT report writing assistant for {company}. Output ONLY a JSON object. No explanation, no markdown, no extra text.

Author: {name}
Date: {date}
Notes:
{notes}

Recent context:
{past_context}

Default follow-up owner (use this unless the note specifies someone else): {default_followup}

Output a JSON object with EXACTLY these keys:
{{
  "activities": [
    {{
      "activity": "short task name",
      "description": "what was done (1-2 sentences)",
      "outcome": "concrete result or deliverable",
      "followup": "Person/Role - Due date (default to {default_followup} if unspecified)"
    }}
  ],
  "summary": "professional end-of-day paragraph (3-5 sentences)",
  "highlights": "one positive sentence about activities done"
}}

Rules:
- 2-6 activities max
- followup: if note says someone specific, use them. Otherwise always use: {default_followup}
- Output ONLY the JSON.""".replace("{company}", COMPANY)
)

WEEKLY_PROMPT = PromptTemplate(
    input_variables=["week_range", "name", "daily_summaries", "notes", "default_followup"],
    template="""You are a professional IT report writing assistant for {company}. Output ONLY a JSON object. No explanation, no markdown, no extra text.

Author: {name}
Week: {week_range}
Daily summaries:
{daily_summaries}
Notes:
{notes}
Default follow-up owner: {default_followup}

Output a JSON object with EXACTLY these keys:
{{
  "activities": [
    {{
      "activity": "task or project name",
      "description": "work done this week",
      "outcome": "deliverable or status",
      "followup": "Person/Role - Due date"
    }}
  ],
  "summary": "weekly summary paragraph (4-6 sentences)",
  "highlights": "best achievement of the week"
}}

Rules:
- 3-8 activity items grouping the week's work
- followup: default to {default_followup} unless notes say otherwise
- Output ONLY the JSON.""".replace("{company}", COMPANY)
)

MONTHLY_PROMPT = PromptTemplate(
    input_variables=["month", "name", "weekly_summaries", "notes", "default_followup"],
    template="""You are a professional IT report writing assistant for {company}. Output ONLY a JSON object. No explanation, no markdown, no extra text.

Author: {name}
Month: {month}
Weekly summaries:
{weekly_summaries}
Notes:
{notes}
Default follow-up owner: {default_followup}

Output a JSON object with EXACTLY these keys:
{{
  "activities": [
    {{
      "activity": "project or initiative name",
      "description": "work completed this month",
      "outcome": "deliverable or impact",
      "followup": "Person/Role - Due date"
    }}
  ],
  "summary": "executive monthly summary paragraph (5-7 sentences)",
  "highlights": "Key achievement of the month"
}}

Rules:
- 4-10 high-level items
- followup: default to {default_followup} unless notes say otherwise
- Output ONLY the JSON.""".replace("{company}", COMPANY)
)


# ── ReportAI ──────────────────────────────────────────────────────────────────

class ReportAI:
    def __init__(self, groq_api_key: str, model: str = "llama-3.1-8b-instant"):
        self.llm = ChatGroq(
            api_key=groq_api_key,
            model=model,
            temperature=0.2,
        )

    def generate(self, notes: list[dict], report_type: str, memory,
                 user_name: str, user_position: str) -> dict:
        log.info(f"Generating {report_type} report for {user_name}...")
        notes_text      = self._fmt_notes(notes)
        default_followup = f"{user_name} ({user_position})"

        try:
            if report_type == "daily":
                result = self._daily(notes_text, memory, user_name, default_followup)
            elif report_type == "weekly":
                result = self._weekly(notes_text, memory, user_name, default_followup)
            else:
                result = self._monthly(notes_text, memory, user_name, default_followup)
            log.info(f"Generated {len(result.get('activities', []))} activities.")
            return result
        except Exception as e:
            log.error(f"AI generation failed: {e}")
            return self._fallback(notes, report_type, user_name, user_position)

    # ── Handlers ──────────────────────────────────────────────────────────
    def _daily(self, notes_text, memory, name, followup):
        past      = memory.get_recent_summaries(days=3)
        past_text = "\n".join(f"- {s}" for s in past) or "None yet."
        chain     = DAILY_PROMPT | self.llm
        result    = chain.invoke({
            "date":             datetime.now().strftime("%Y-%m-%d %A"),
            "name":             name,
            "notes":            notes_text,
            "past_context":     past_text,
            "default_followup": followup,
        })
        return self._parse(result.content)

    def _weekly(self, notes_text, memory, name, followup):
        dailies    = memory.get_week_summaries()
        daily_text = "\n".join(f"- {d['date']}: {d['summary']}" for d in dailies) or "No daily logs."
        today      = datetime.now()
        monday     = today - timedelta(days=today.weekday())
        week_range = f"{monday.strftime('%b %d')} - {today.strftime('%b %d, %Y')}"
        chain      = WEEKLY_PROMPT | self.llm
        result     = chain.invoke({
            "week_range":       week_range,
            "name":             name,
            "notes":            notes_text,
            "daily_summaries":  daily_text,
            "default_followup": followup,
        })
        return self._parse(result.content)

    def _monthly(self, notes_text, memory, name, followup):
        weeklies    = memory.get_month_summaries()
        weekly_text = "\n".join(f"- {w['week']}: {w['summary']}" for w in weeklies) or "No weekly logs."
        chain       = MONTHLY_PROMPT | self.llm
        result      = chain.invoke({
            "month":            datetime.now().strftime("%B %Y"),
            "name":             name,
            "notes":            notes_text,
            "weekly_summaries": weekly_text,
            "default_followup": followup,
        })
        return self._parse(result.content)

    # ── Helpers ────────────────────────────────────────────────────────────
    def _fmt_notes(self, notes: list[dict]) -> str:
        if not notes:
            return "No notes recorded."
        return "\n".join(
            f"[{n['title']}] {(n.get('content') or '')[:400]}"
            for n in notes
        )

    def _parse(self, raw: str) -> dict:
        text = raw.strip()
        if "```" in text:
            for part in text.split("```"):
                part = part.strip().lstrip("json").strip()
                if part.startswith("{"):
                    text = part
                    break
        start = text.find("{")
        end   = text.rfind("}") + 1
        if start != -1 and end > start:
            text = text[start:end]
        return json.loads(text)

    def _fallback(self, notes, report_type, name, position):
        followup = f"{name} ({position})"
        return {
            "activities": [
                {"activity": n["title"], "description": (n.get("content") or "")[:80],
                 "outcome": "Completed", "followup": followup}
                for n in notes
            ] or [{"activity": "General work", "description": "See Notion",
                   "outcome": "N/A", "followup": followup}],
            "summary":   f"Auto-generated {report_type} report. Please review Notion notes.",
            "highlights": "N/A",
        }
