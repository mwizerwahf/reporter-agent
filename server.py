"""
KIIN INNOVATION Report Agent — FastAPI Server

Endpoints:
  POST /auth/register       Register a new user (admin creates first user)
  POST /auth/login          Login, get JWT token
  GET  /me                  View your profile
  PUT  /me                  Update your profile / credentials
  POST /report/run          Run report (daily/weekly/monthly)
  GET  /report/history      List past reports
  GET  /admin/config        View server config (admin)
  PUT  /admin/config        Update server config e.g. GROQ_API_KEY (admin)
  POST /admin/users/{id}/make-admin  Promote user to admin
"""

import os
import sys
import logging
from datetime import datetime
from pathlib import Path

# Fix path for imports
sys.path.insert(0, str(Path(__file__).resolve().parent))

from fastapi import FastAPI, Depends, HTTPException, Query
from fastapi.security import OAuth2PasswordRequestForm
from pydantic import BaseModel, EmailStr
from sqlalchemy.orm import Session
from dotenv import load_dotenv

from db.database import engine, get_db, Base
from db.models   import User, ServerConfig
from auth.jwt    import (hash_password, verify_password, create_token,
                          get_current_user, require_admin)
from core.notion  import NotionClient
from core.ai      import ReportAI
from core.emailer import Emailer
from memory.store import MemoryStore
from reports.builder import ReportBuilder

load_dotenv()
logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
log = logging.getLogger("server")

# Create tables on startup
Base.metadata.create_all(bind=engine)

app = FastAPI(
    title="KIIN INNOVATION Report Agent",
    description="Multi-user daily/weekly/monthly report automation",
    version="1.0.0",
)


# ══════════════════════════════════════════════════════════════════════════════
# Pydantic schemas
# ══════════════════════════════════════════════════════════════════════════════

class RegisterRequest(BaseModel):
    username:        str
    password:        str
    full_name:       str
    department:      str  = "Information Technology"
    position:        str  = "IT Officer"
    supervisor_name: str  = ""
    phone:           str  = ""
    work_location:   str  = "Office"
    notion_token:    str
    notion_db_id:    str
    gmail_sender:    str
    gmail_password:  str
    leader_email:    str

class UpdateProfileRequest(BaseModel):
    full_name:       str  = None
    department:      str  = None
    position:        str  = None
    supervisor_name: str  = None
    phone:           str  = None
    work_location:   str  = None
    notion_token:    str  = None
    notion_db_id:    str  = None
    gmail_sender:    str  = None
    gmail_password:  str  = None
    leader_email:    str  = None

class ConfigUpdate(BaseModel):
    key:   str
    value: str

class RunReportRequest(BaseModel):
    report_type: str = "auto"   # auto | daily | weekly | monthly
    dry_run:     bool = False


# ══════════════════════════════════════════════════════════════════════════════
# Helpers
# ══════════════════════════════════════════════════════════════════════════════

def get_groq_key(db: Session) -> str:
    cfg = db.query(ServerConfig).filter(ServerConfig.key == "GROQ_API_KEY").first()
    if cfg:
        return cfg.value
    key = os.getenv("GROQ_API_KEY", "")
    if not key:
        raise HTTPException(500, "GROQ_API_KEY not configured. Ask admin to set it via PUT /admin/config")
    return key

def resolve_report_type(requested: str) -> str:
    if requested != "auto":
        return requested
    today = datetime.now()
    if today.day == 1:
        return "monthly"
    if today.weekday() == 4:
        return "weekly"
    return "daily"


# ══════════════════════════════════════════════════════════════════════════════
# Auth routes
# ══════════════════════════════════════════════════════════════════════════════

@app.post("/auth/register", tags=["Auth"])
def register(req: RegisterRequest, db: Session = Depends(get_db)):
    if db.query(User).filter(User.username == req.username).first():
        raise HTTPException(400, f"Username '{req.username}' already exists")

    # First user ever becomes admin automatically
    is_admin = db.query(User).count() == 0

    user = User(
        username=req.username,
        hashed_password=hash_password(req.password),
        is_admin=is_admin,
        full_name=req.full_name,
        department=req.department,
        position=req.position,
        supervisor_name=req.supervisor_name,
        phone=req.phone,
        work_location=req.work_location,
        notion_token=req.notion_token,
        notion_db_id=req.notion_db_id,
        gmail_sender=req.gmail_sender,
        gmail_password=req.gmail_password,
        leader_email=req.leader_email,
    )
    db.add(user)
    db.commit()
    db.refresh(user)

    log.info(f"Registered user: {user.username} (admin={is_admin})")
    return {
        "message": f"User '{user.username}' registered successfully",
        "is_admin": is_admin,
        "tip": "Login with POST /auth/login to get your token",
    }


@app.post("/auth/login", tags=["Auth"])
def login(form: OAuth2PasswordRequestForm = Depends(), db: Session = Depends(get_db)):
    user = db.query(User).filter(User.username == form.username).first()
    if not user or not verify_password(form.password, user.hashed_password):
        raise HTTPException(401, "Invalid username or password")
    token = create_token(user.username)
    log.info(f"Login: {user.username}")
    return {"access_token": token, "token_type": "bearer"}


# ══════════════════════════════════════════════════════════════════════════════
# User profile routes
# ══════════════════════════════════════════════════════════════════════════════

@app.get("/me", tags=["Profile"])
def get_profile(current_user: User = Depends(get_current_user)):
    return {
        "username":        current_user.username,
        "full_name":       current_user.full_name,
        "department":      current_user.department,
        "position":        current_user.position,
        "supervisor_name": current_user.supervisor_name,
        "phone":           current_user.phone,
        "work_location":   current_user.work_location,
        "gmail_sender":    current_user.gmail_sender,
        "leader_email":    current_user.leader_email,
        "is_admin":        current_user.is_admin,
        "created_at":      current_user.created_at,
    }


@app.put("/me", tags=["Profile"])
def update_profile(req: UpdateProfileRequest,
                   current_user: User = Depends(get_current_user),
                   db: Session = Depends(get_db)):
    fields = req.model_dump(exclude_none=True)
    for k, v in fields.items():
        setattr(current_user, k, v)
    db.commit()
    return {"message": "Profile updated", "updated_fields": list(fields.keys())}


# ══════════════════════════════════════════════════════════════════════════════
# Report routes
# ══════════════════════════════════════════════════════════════════════════════

@app.post("/report/run", tags=["Reports"])
def run_report(
    req: RunReportRequest = RunReportRequest(),
    current_user: User    = Depends(get_current_user),
    db: Session           = Depends(get_db),
):
    report_type = resolve_report_type(req.report_type)
    log.info(f"Running {report_type} report for {current_user.username}")

    # 1. Fetch notes
    notion = NotionClient(current_user.notion_token, current_user.notion_db_id)
    memory = MemoryStore(current_user.username)
    notes  = notion.fetch_notes(report_type, memory)
    log.info(f"  Notion: {len(notes)} notes fetched")

    # 2. Generate report
    groq_key = get_groq_key(db)
    groq_model = db.query(ServerConfig).filter(ServerConfig.key == "GROQ_MODEL").first()
    model    = groq_model.value if groq_model else os.getenv("GROQ_MODEL", "llama-3.1-8b-instant")

    ai       = ReportAI(groq_key, model)
    report   = ai.generate(notes, report_type, memory,
                            current_user.full_name, current_user.position)
    log.info(f"  AI: {len(report.get('activities', []))} activities generated")

    # 3. Build PDF
    builder  = ReportBuilder(current_user)
    pdf_path = builder.build(report, notes, report_type)
    log.info(f"  PDF: {pdf_path}")

    # 4. Save memory
    memory.save_daily(datetime.now(), report, notes)

    # 5. Send email (unless dry run)
    if req.dry_run:
        log.info(f"  DRY RUN — skipping email")
        email_status = "skipped (dry_run=true)"
    else:
        emailer = Emailer(
            current_user.gmail_sender,
            current_user.gmail_password,
            current_user.leader_email,
            current_user.full_name,
            current_user.supervisor_name,
        )
        emailer.send(pdf_path, report, report_type)
        email_status = f"sent to {current_user.leader_email}"

    return {
        "status":      "success",
        "report_type": report_type,
        "pdf":         pdf_path,
        "activities":  len(report.get("activities", [])),
        "email":       email_status,
        "summary":     report.get("summary", "")[:200],
    }


@app.get("/report/history", tags=["Reports"])
def report_history(current_user: User = Depends(get_current_user)):
    memory  = MemoryStore(current_user.username)
    daily   = sorted(memory.data.get("daily", []),   key=lambda x: x["date"], reverse=True)
    weekly  = sorted(memory.data.get("weekly", []),  key=lambda x: x.get("week",""), reverse=True)
    monthly = sorted(memory.data.get("monthly", []), key=lambda x: x.get("month",""), reverse=True)
    return {
        "username":      current_user.username,
        "daily_count":   len(daily),
        "weekly_count":  len(weekly),
        "monthly_count": len(monthly),
        "recent_daily":  daily[:7],
        "recent_weekly": weekly[:4],
        "monthly":       monthly,
    }


# ══════════════════════════════════════════════════════════════════════════════
# Admin routes
# ══════════════════════════════════════════════════════════════════════════════

@app.get("/admin/config", tags=["Admin"])
def get_config(admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    configs = db.query(ServerConfig).all()
    result  = {c.key: ("***hidden***" if "KEY" in c.key or "PASSWORD" in c.key else c.value) for c in configs}
    return {"config": result}


@app.put("/admin/config", tags=["Admin"])
def set_config(req: ConfigUpdate, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    cfg = db.query(ServerConfig).filter(ServerConfig.key == req.key).first()
    if cfg:
        cfg.value = req.value
    else:
        db.add(ServerConfig(key=req.key, value=req.value))
    db.commit()
    log.info(f"Admin {admin.username} updated config: {req.key}")
    return {"message": f"Config '{req.key}' updated"}


@app.get("/admin/users", tags=["Admin"])
def list_users(admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    users = db.query(User).all()
    return [{"id": u.id, "username": u.username, "full_name": u.full_name,
             "is_admin": u.is_admin, "created_at": u.created_at} for u in users]


@app.post("/admin/users/{user_id}/make-admin", tags=["Admin"])
def make_admin(user_id: int, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(404, "User not found")
    user.is_admin = True
    db.commit()
    return {"message": f"{user.username} is now an admin"}


@app.get("/", tags=["Health"])
def root():
    return {"service": "KIIN INNOVATION Report Agent", "version": "1.0.0", "status": "running"}
