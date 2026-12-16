from datetime import datetime, timezone
from sqlalchemy import Column, Integer, String, Text, DateTime, ForeignKey, Float, Index
from .database import Base


def utcnow():
    """Naive UTC timestamp (all datetimes in the DB are UTC)."""
    return datetime.now(timezone.utc).replace(tzinfo=None, microsecond=0)


class User(Base):
    __tablename__ = "users"
    id = Column(Integer, primary_key=True)
    name = Column(String(120), nullable=False)
    email = Column(String(200), unique=True, nullable=False, index=True)
    password_hash = Column(String(300), nullable=False)
    role = Column(String(20), nullable=False, default="investigator")  # admin | investigator
    status = Column(String(20), nullable=False, default="active")      # active | disabled
    failed_attempts = Column(Integer, default=0)
    locked_until = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=utcnow)


class Case(Base):
    __tablename__ = "cases"
    id = Column(Integer, primary_key=True)
    case_number = Column(String(50), unique=True, nullable=False, index=True)
    title = Column(String(200), nullable=False)
    description = Column(Text, default="")
    status = Column(String(20), default="open")  # open | in_review | closed
    created_by = Column(Integer, ForeignKey("users.id"), nullable=False)
    assigned_to = Column(Integer, ForeignKey("users.id"), nullable=True)
    incident_start = Column(DateTime, nullable=True)
    incident_end = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=utcnow)


class Evidence(Base):
    __tablename__ = "evidence"
    id = Column(Integer, primary_key=True)
    evidence_uid = Column(String(40), unique=True, index=True)
    case_id = Column(Integer, ForeignKey("cases.id"), nullable=False, index=True)
    name = Column(String(255), nullable=False)
    type = Column(String(40))
    size = Column(Integer)
    sha256 = Column(String(64), nullable=False)
    source = Column(String(300), default="")
    description = Column(Text, default="")
    acquired_at = Column(DateTime, nullable=True)
    added_at = Column(DateTime, default=utcnow)
    added_by = Column(Integer, ForeignKey("users.id"))
    status = Column(String(20), default="registered")  # registered|processing|processed|failed|tampered
    storage_ref = Column(String(300), nullable=False)
    last_verified_at = Column(DateTime, nullable=True)
    last_verify_result = Column(String(10), nullable=True)  # PASS | FAIL
    artifact_count = Column(Integer, default=0)


class CustodyEvent(Base):
    __tablename__ = "custody_events"
    id = Column(Integer, primary_key=True)
    evidence_id = Column(Integer, ForeignKey("evidence.id"), nullable=False, index=True)
    actor_id = Column(Integer, ForeignKey("users.id"))
    action = Column(String(80), nullable=False)
    timestamp = Column(DateTime, default=utcnow)
    notes = Column(Text, default="")
    prev_hash = Column(String(64), nullable=False)
    event_hash = Column(String(64), nullable=False)


class Artifact(Base):
    __tablename__ = "artifacts"
    id = Column(Integer, primary_key=True)
    case_id = Column(Integer, ForeignKey("cases.id"), nullable=False)
    evidence_id = Column(Integer, ForeignKey("evidence.id"), nullable=False, index=True)
    artifact_type = Column(String(30), nullable=False)  # sms|contact|call|browser|application|media|location|notification|filesystem
    source_path = Column(String(500))
    timestamp = Column(DateTime, nullable=True)
    summary = Column(String(500))
    content_json = Column(Text)
    hash = Column(String(64))
    risk_score = Column(Float, default=0)
    flags = Column(String(300), default="")
    __table_args__ = (Index("ix_art_case_type", "case_id", "artifact_type"),
                      Index("ix_art_case_ts", "case_id", "timestamp"))


class Finding(Base):
    __tablename__ = "findings"
    id = Column(Integer, primary_key=True)
    case_id = Column(Integer, ForeignKey("cases.id"), nullable=False, index=True)
    severity = Column(String(20), default="info")  # info|low|medium|high|critical
    title = Column(String(200), nullable=False)
    description = Column(Text, default="")
    evidence_refs = Column(Text, default="[]")  # JSON list of artifact ids
    created_by = Column(Integer, ForeignKey("users.id"))
    created_at = Column(DateTime, default=utcnow)


class AuditLog(Base):
    __tablename__ = "audit_log"
    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, nullable=True)
    action = Column(String(80), nullable=False)
    resource = Column(String(200), default="")
    timestamp = Column(DateTime, default=utcnow)
    result = Column(String(20), default="success")
    metadata_json = Column(Text, default="{}")
    prev_hash = Column(String(64), nullable=False)
    entry_hash = Column(String(64), nullable=False)
