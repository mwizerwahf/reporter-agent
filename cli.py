"""
Interactive terminal CLI for the Report Agent.
Talks to the local FastAPI server.

Usage:
  python cli.py register
  python cli.py login
  python cli.py run
  python cli.py run --weekly
  python cli.py run --dry-run
  python cli.py profile
  python cli.py history
  python cli.py admin-config   (admin only)
"""

import sys
import json
import argparse
import getpass
from pathlib import Path

import requests

sys.path.insert(0, str(Path(__file__).resolve().parent))

BASE_URL   = "http://localhost:8777"
TOKEN_FILE = Path(".cli_token")


# ── Token helpers ─────────────────────────────────────────────────────────────

def save_token(token: str):
    TOKEN_FILE.write_text(token)

def load_token() -> str:
    if TOKEN_FILE.exists():
        return TOKEN_FILE.read_text().strip()
    return ""

def auth_headers() -> dict:
    token = load_token()
    if not token:
        print("Not logged in. Run: python cli.py login")
        sys.exit(1)
    return {"Authorization": f"Bearer {token}"}


# ── Pretty print ──────────────────────────────────────────────────────────────

def pprint(data: dict):
    print(json.dumps(data, indent=2, default=str))

def separator():
    print("─" * 55)


# ── Commands ──────────────────────────────────────────────────────────────────

def cmd_register():
    separator()
    print("  KIIN INNOVATION — Register New User")
    separator()

    username        = input("Username:              ").strip()
    password        = getpass.getpass("Password:              ")
    full_name       = input("Full name:             ").strip()
    department      = input("Department     [Information Technology]: ").strip() or "Information Technology"
    position        = input("Position       [IT Officer]:             ").strip() or "IT Officer"
    supervisor_name = input("Supervisor name:       ").strip()
    phone           = input("Phone:                 ").strip()
    work_location   = input("Work location  [Office]: ").strip() or "Office"

    print()
    print("── Notion ──────────────────────────────────────")
    notion_token    = input("Notion token (ntn_...):         ").strip()
    notion_db_id    = input("Notion database ID (32 chars):  ").strip()

    print()
    print("── Gmail ───────────────────────────────────────")
    gmail_sender    = input("Gmail sender (your@gmail.com):  ").strip()
    gmail_password  = getpass.getpass("Gmail app password:             ")
    leader_email    = input("Leader's email:                 ").strip()

    payload = {
        "username": username, "password": password,
        "full_name": full_name, "department": department,
        "position": position, "supervisor_name": supervisor_name,
        "phone": phone, "work_location": work_location,
        "notion_token": notion_token, "notion_db_id": notion_db_id,
        "gmail_sender": gmail_sender, "gmail_password": gmail_password,
        "leader_email": leader_email,
    }

    resp = requests.post(f"{BASE_URL}/auth/register", json=payload)
    separator()
    if resp.ok:
        data = resp.json()
        print(f"  Registered: {username}")
        if data.get("is_admin"):
            print("  Role: ADMIN (first user)")
        print(f"  Tip: {data.get('tip','')}")
    else:
        print(f"  Error: {resp.json().get('detail','Unknown error')}")
    separator()


def cmd_login():
    separator()
    print("  KIIN INNOVATION — Login")
    separator()
    username = input("Username: ").strip()
    password = getpass.getpass("Password: ")

    resp = requests.post(
        f"{BASE_URL}/auth/login",
        data={"username": username, "password": password},
    )
    separator()
    if resp.ok:
        token = resp.json()["access_token"]
        save_token(token)
        print(f"  Logged in as: {username}")
        print("  Token saved. You can now run: python cli.py run")
    else:
        print(f"  Error: {resp.json().get('detail','Login failed')}")
    separator()


def cmd_run(report_type: str = "auto", dry_run: bool = False):
    separator()
    label = "DRY RUN — " if dry_run else ""
    print(f"  {label}Running {report_type.upper()} report...")
    separator()

    payload = {"report_type": report_type, "dry_run": dry_run}
    resp    = requests.post(f"{BASE_URL}/report/run", json=payload, headers=auth_headers(), timeout=120)

    if resp.ok:
        d = resp.json()
        print(f"  Status:      {d['status']}")
        print(f"  Type:        {d['report_type']}")
        print(f"  Activities:  {d['activities']}")
        print(f"  PDF:         {d['pdf']}")
        print(f"  Email:       {d['email']}")
        print()
        print("  Summary:")
        print(f"  {d.get('summary','')}")
    else:
        print(f"  Error: {resp.json().get('detail','Unknown')}")
    separator()


def cmd_profile():
    resp = requests.get(f"{BASE_URL}/me", headers=auth_headers())
    separator()
    print("  Your Profile")
    separator()
    if resp.ok:
        d = resp.json()
        for k, v in d.items():
            print(f"  {k:<20} {v}")
    else:
        print(f"  Error: {resp.json().get('detail')}")
    separator()


def cmd_history():
    resp = requests.get(f"{BASE_URL}/report/history", headers=auth_headers())
    separator()
    print("  Report History")
    separator()
    if resp.ok:
        d = resp.json()
        print(f"  Daily reports:   {d['daily_count']}")
        print(f"  Weekly reports:  {d['weekly_count']}")
        print(f"  Monthly reports: {d['monthly_count']}")
        print()
        print("  Last 7 daily entries:")
        for entry in d.get("recent_daily", []):
            print(f"    {entry['date']} ({entry['weekday']}): {entry['summary'][:60]}...")
    else:
        print(f"  Error: {resp.json().get('detail')}")
    separator()


def cmd_admin_config():
    print()
    print("  [1] View current config")
    print("  [2] Set a config value (e.g. GROQ_API_KEY)")
    choice = input("  Choice: ").strip()

    if choice == "1":
        resp = requests.get(f"{BASE_URL}/admin/config", headers=auth_headers())
        separator()
        if resp.ok:
            for k, v in resp.json()["config"].items():
                print(f"  {k:<25} {v}")
        else:
            print(f"  Error: {resp.json().get('detail')}")

    elif choice == "2":
        key   = input("  Config key   (e.g. GROQ_API_KEY): ").strip()
        value = getpass.getpass(f"  Value for {key}: ").strip()
        resp  = requests.put(f"{BASE_URL}/admin/config",
                              json={"key": key, "value": value},
                              headers=auth_headers())
        separator()
        if resp.ok:
            print(f"  {resp.json()['message']}")
        else:
            print(f"  Error: {resp.json().get('detail')}")
    separator()


# ── Entry point ───────────────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(description="KIIN INNOVATION Report Agent CLI")
    parser.add_argument("command", choices=["register","login","run","profile","history","admin-config"],
                        help="Command to run")
    parser.add_argument("--weekly",   action="store_true")
    parser.add_argument("--monthly",  action="store_true")
    parser.add_argument("--dry-run",  action="store_true")
    args = parser.parse_args()

    if args.command == "register":
        cmd_register()
    elif args.command == "login":
        cmd_login()
    elif args.command == "run":
        report_type = "weekly" if args.weekly else "monthly" if args.monthly else "auto"
        cmd_run(report_type=report_type, dry_run=args.dry_run)
    elif args.command == "profile":
        cmd_profile()
    elif args.command == "history":
        cmd_history()
    elif args.command == "admin-config":
        cmd_admin_config()


if __name__ == "__main__":
    main()
