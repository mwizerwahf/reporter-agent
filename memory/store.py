"""
Per-user memory store.
Each user gets their own memory file: data/memory_{username}.json
"""

import json
import logging
from datetime import datetime, timedelta
from pathlib import Path

log = logging.getLogger("memory")

DATA_DIR = Path(__file__).resolve().parent.parent / "data"
DATA_DIR.mkdir(exist_ok=True)


class MemoryStore:
    def __init__(self, username: str):
        self.username = username
        self.path     = DATA_DIR / f"memory_{username}.json"
        self.data     = self._load()

    def _load(self) -> dict:
        if self.path.exists():
            try:
                with open(self.path, "r", encoding="utf-8") as f:
                    data = json.load(f)
                log.info(f"[{self.username}] Memory: {len(data.get('daily', []))} daily entries")
                return data
            except Exception as e:
                log.warning(f"Could not load memory: {e}")
        return {"daily": [], "weekly": [], "monthly": []}

    def _save(self):
        try:
            with open(self.path, "w", encoding="utf-8") as f:
                json.dump(self.data, f, indent=2, ensure_ascii=False)
        except Exception as e:
            log.error(f"Could not save memory: {e}")

    def save_daily(self, date: datetime, report: dict, notes: list):
        entry = {
            "date":        date.strftime("%Y-%m-%d"),
            "weekday":     date.strftime("%A"),
            "summary":     report.get("summary", ""),
            "highlights":  report.get("highlights", ""),
            "note_titles": [n["title"] for n in notes],
        }
        self.data["daily"] = [
            d for d in self.data["daily"] if d["date"] != entry["date"]
        ] + [entry]
        cutoff = (date - timedelta(days=90)).strftime("%Y-%m-%d")
        self.data["daily"] = [d for d in self.data["daily"] if d["date"] >= cutoff]
        if date.weekday() == 4:
            self._auto_weekly(date)
        if (date + timedelta(days=1)).month != date.month:
            self._auto_monthly(date)
        self._save()

    def get_recent_summaries(self, days: int = 3) -> list:
        recent = sorted(self.data["daily"], key=lambda x: x["date"], reverse=True)
        return [f"{d['date']} ({d['weekday']}): {d['summary']}" for d in recent[:days]]

    def get_week_summaries(self) -> list:
        today      = datetime.now()
        monday_str = (today - timedelta(days=today.weekday())).strftime("%Y-%m-%d")
        return sorted([d for d in self.data["daily"] if d["date"] >= monday_str], key=lambda x: x["date"])

    def get_month_summaries(self) -> list:
        prefix   = datetime.now().strftime("%Y-%m")
        weeklies = [w for w in self.data["weekly"] if w["week"].startswith(prefix[:4])]
        if weeklies:
            return weeklies
        entries = [d for d in self.data["daily"] if d["date"].startswith(prefix)]
        weeks = {}
        for e in entries:
            k = datetime.strptime(e["date"], "%Y-%m-%d").strftime("%Y-W%W")
            weeks.setdefault(k, []).append(e)
        return [{"week": k, "summary": " | ".join(e["summary"] for e in v)} for k, v in sorted(weeks.items())]

    def _auto_weekly(self, friday: datetime):
        monday = friday - timedelta(days=4)
        label  = f"{friday.strftime('%Y-%m')} (Week of {monday.strftime('%b %d')})"
        entries = self.get_week_summaries()
        if entries:
            combined = " | ".join(e["summary"] for e in entries)
            self.data["weekly"] = [w for w in self.data["weekly"] if w["week"] != label] + [{"week": label, "summary": combined, "highlights": ""}]

    def _auto_monthly(self, last_day: datetime):
        label   = last_day.strftime("%Y-%m")
        entries = self.get_month_summaries()
        if entries:
            combined = " | ".join(e["summary"] for e in entries)
            self.data["monthly"] = [m for m in self.data["monthly"] if m["month"] != label] + [{"month": label, "summary": combined}]
