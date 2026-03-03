"""
Notion client — per-user credentials, reads shift times from database properties.
Expects columns: "Start Time" and "End Time" (time/date properties).
"""

import logging
from datetime import datetime, timezone, timedelta
import requests

log = logging.getLogger("notion")

NOTION_VERSION = "2022-06-28"
BASE_URL       = "https://api.notion.com/v1"


class NotionClient:
    def __init__(self, token: str, db_id: str):
        self.db_id   = db_id
        self.headers = {
            "Authorization": f"Bearer {token}",
            "Notion-Version": NOTION_VERSION,
            "Content-Type": "application/json",
        }

    # ── Public ─────────────────────────────────────────────────────────────
    def fetch_notes(self, report_type: str, memory) -> list[dict]:
        since  = self._range_start(report_type)
        log.info(f"Fetching Notion notes since {since.date()} ({report_type})")
        pages  = self._query(since)

        if not pages and report_type == "daily":
            log.warning("No pages edited today — falling back to all pages.")
            pages = self._query(since=None)

        notes = []
        for page in pages:
            title      = self._title(page)
            text_prop  = self._text_prop(page)
            blocks     = self._blocks(page["id"])
            shift      = self._shift_times(page)
            combined   = "\n".join(filter(None, [text_prop, blocks]))
            notes.append({
                "id":         page["id"],
                "title":      title,
                "content":    combined[:800],
                "shift_start": shift["start"],
                "shift_end":   shift["end"],
                "duration":    shift["duration"],
            })

        log.info(f"Fetched {len(notes)} notes")
        return notes

    # ── Shift time extraction ──────────────────────────────────────────────
    def _shift_times(self, page: dict) -> dict:
        """Read Start Time and End Time properties from a Notion page."""
        props = page.get("properties", {})
        start_raw = self._get_time_prop(props, "Start Time")
        end_raw   = self._get_time_prop(props, "End Time")

        start_str, end_str, duration = "—", "—", "—"

        if start_raw:
            start_str = self._fmt_time(start_raw)
        if end_raw:
            end_str = self._fmt_time(end_raw)

        if start_raw and end_raw:
            try:
                fmt   = "%Y-%m-%dT%H:%M:%S.%f%z" if "." in start_raw else "%Y-%m-%dT%H:%M:%S%z"
                s     = datetime.fromisoformat(start_raw.replace("Z", "+00:00"))
                e     = datetime.fromisoformat(end_raw.replace("Z", "+00:00"))
                delta = e - s
                hrs   = int(delta.total_seconds() // 3600)
                mins  = int((delta.total_seconds() % 3600) // 60)
                duration = f"{hrs}h {mins:02d}m" if mins else f"{hrs} hours"
            except Exception:
                duration = "—"

        return {"start": start_str, "end": end_str, "duration": duration}

    def _get_time_prop(self, props: dict, name: str):
        """Return raw ISO string from a date/time property."""
        prop = props.get(name)
        if not prop:
            return None
        ptype = prop.get("type")
        if ptype == "date":
            date_obj = prop.get("date") or {}
            return date_obj.get("start")
        if ptype == "rich_text":
            parts = prop.get("rich_text", [])
            return "".join(p.get("plain_text", "") for p in parts) or None
        return None

    def _fmt_time(self, iso: str) -> str:
        """Format ISO datetime to human-readable time."""
        try:
            dt = datetime.fromisoformat(iso.replace("Z", "+00:00"))
            return dt.strftime("%I:%M %p")
        except Exception:
            return iso

    # ── DB query ───────────────────────────────────────────────────────────
    def _range_start(self, report_type: str) -> datetime:
        now = datetime.now(timezone.utc)
        if report_type == "monthly":
            return now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
        if report_type == "weekly":
            monday = now - timedelta(days=now.weekday())
            return monday.replace(hour=0, minute=0, second=0, microsecond=0)
        return now.replace(hour=0, minute=0, second=0, microsecond=0)

    def _query(self, since: datetime | None) -> list:
        payload = {}
        if since:
            payload["filter"] = {
                "timestamp": "last_edited_time",
                "last_edited_time": {"on_or_after": since.isoformat()},
            }
        payload["sorts"] = [{"timestamp": "last_edited_time", "direction": "descending"}]

        url  = f"{BASE_URL}/databases/{self.db_id}/query"
        resp = requests.post(url, headers=self.headers, json=payload, timeout=30)
        if not resp.ok:
            log.error(f"Notion {resp.status_code}: {resp.text}")
            resp.raise_for_status()
        return resp.json().get("results", [])

    # ── Page helpers ───────────────────────────────────────────────────────
    def _title(self, page: dict) -> str:
        for prop in page.get("properties", {}).values():
            if prop.get("type") == "title":
                return "".join(p.get("plain_text", "") for p in prop["title"]) or "Untitled"
        return "Untitled"

    def _text_prop(self, page: dict) -> str:
        for prop in page.get("properties", {}).values():
            if prop.get("type") == "rich_text":
                text = "".join(p.get("plain_text", "") for p in prop.get("rich_text", []))
                if text:
                    return text
        return ""

    def _blocks(self, page_id: str) -> str:
        url  = f"{BASE_URL}/blocks/{page_id}/children"
        resp = requests.get(url, headers=self.headers, timeout=30)
        if not resp.ok:
            return ""
        lines = []
        for block in resp.json().get("results", []):
            btype = block.get("type", "")
            rich  = block.get(btype, {}).get("rich_text", [])
            text  = "".join(r.get("plain_text", "") for r in rich)
            if text:
                lines.append(text)
        return "\n".join(lines)
