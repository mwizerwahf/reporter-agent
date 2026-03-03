"""
Database models.
- User          : one row per registered user
- ServerConfig  : key/value store for admin settings (e.g. GROQ_API_KEY)
"""

from datetime import datetime
from sqlalchemy import Column, Integer, String, Boolean, DateTime, Text
from db.database import Base


class User(Base):
    __tablename__ = "users"

    id              = Column(Integer, primary_key=True, index=True)
    username        = Column(String(64),  unique=True, nullable=False, index=True)
    hashed_password = Column(String(256), nullable=False)
    is_admin        = Column(Boolean, default=False)
    created_at      = Column(DateTime, default=datetime.utcnow)

    # Personal info (shown on report header)
    full_name       = Column(String(128), nullable=False)
    department      = Column(String(128), default="")
    position        = Column(String(128), default="")
    supervisor_name = Column(String(128), default="")
    phone           = Column(String(64),  default="")
    work_location   = Column(String(128), default="Office")

    # Notion credentials (per user)
    notion_token    = Column(String(256), nullable=False)
    notion_db_id    = Column(String(64),  nullable=False)

    # Gmail credentials (per user)
    gmail_sender    = Column(String(128), nullable=False)
    gmail_password  = Column(String(256), nullable=False)   # app password
    leader_email    = Column(String(128), nullable=False)


class ServerConfig(Base):
    __tablename__ = "server_config"

    key   = Column(String(64),  primary_key=True)
    value = Column(Text,        nullable=False)
