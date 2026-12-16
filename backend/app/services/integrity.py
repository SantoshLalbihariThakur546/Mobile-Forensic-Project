"""Hashing + tamper-evident hash chains (chain of custody and audit log)."""
import hashlib
import json
from sqlalchemy.orm import Session
from ..models import CustodyEvent, AuditLog, Evidence, utcnow


def sha256_file(path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _chain(prev: str, payload: dict) -> str:
    return hashlib.sha256((prev + "|" + json.dumps(payload, sort_keys=True, default=str)).encode()).hexdigest()


# ---- chain of custody -------------------------------------------------------
def _cust_payload(e: CustodyEvent):
    return dict(evidence=e.evidence_id, actor=e.actor_id, action=e.action,
                ts=e.timestamp.isoformat(), notes=e.notes or "")


def add_custody(db: Session, evidence: Evidence, actor_id, action: str, notes: str = ""):
    last = (db.query(CustodyEvent).filter_by(evidence_id=evidence.id)
            .order_by(CustodyEvent.id.desc()).first())
    prev = last.event_hash if last else "GENESIS"
    ev = CustodyEvent(evidence_id=evidence.id, actor_id=actor_id, action=action,
                      timestamp=utcnow(), notes=notes, prev_hash=prev, event_hash="")
    ev.event_hash = _chain(prev, _cust_payload(ev))
    db.add(ev)
    db.flush()
    return ev


def verify_custody_chain(db: Session, evidence_id: int) -> dict:
    prev = "GENESIS"
    events = db.query(CustodyEvent).filter_by(evidence_id=evidence_id).order_by(CustodyEvent.id).all()
    for e in events:
        if e.prev_hash != prev or e.event_hash != _chain(prev, _cust_payload(e)):
            return {"valid": False, "broken_at_event": e.id, "events": len(events)}
        prev = e.event_hash
    return {"valid": True, "broken_at_event": None, "events": len(events)}


# ---- audit log ----------------------------------------------------------------
def _audit_payload(a: AuditLog):
    return dict(user=a.user_id, action=a.action, resource=a.resource, ts=a.timestamp.isoformat(),
                result=a.result, meta=a.metadata_json)


def audit(db: Session, user_id, action: str, resource: str = "", result: str = "success", meta: dict | None = None):
    last = db.query(AuditLog).order_by(AuditLog.id.desc()).first()
    prev = last.entry_hash if last else "GENESIS"
    a = AuditLog(user_id=user_id, action=action, resource=resource, timestamp=utcnow(), result=result,
                 metadata_json=json.dumps(meta or {}, default=str), prev_hash=prev, entry_hash="")
    a.entry_hash = _chain(prev, _audit_payload(a))
    db.add(a)
    db.commit()


def verify_audit_chain(db: Session) -> dict:
    prev = "GENESIS"
    rows = db.query(AuditLog).order_by(AuditLog.id).all()
    for a in rows:
        if a.prev_hash != prev or a.entry_hash != _chain(prev, _audit_payload(a)):
            return {"valid": False, "broken_at_entry": a.id, "entries": len(rows)}
        prev = a.entry_hash
    return {"valid": True, "broken_at_entry": None, "entries": len(rows)}
