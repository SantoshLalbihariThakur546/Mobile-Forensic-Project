from datetime import datetime
from fastapi import Depends, HTTPException
from fastapi.security import HTTPBearer
from sqlalchemy.orm import Session
from .database import get_db
from .models import User, Case, Evidence
from .security import decode_token

bearer = HTTPBearer(auto_error=False)


def current_user(creds=Depends(bearer), db: Session = Depends(get_db)) -> User:
    if not creds:
        raise HTTPException(401, "Not authenticated")
    try:
        data = decode_token(creds.credentials)
        user = db.get(User, int(data["sub"]))
    except Exception:
        raise HTTPException(401, "Invalid or expired token")
    if not user or user.status != "active":
        raise HTTPException(401, "Account unavailable")
    return user


def admin_only(user: User = Depends(current_user)) -> User:
    if user.role != "admin":
        raise HTTPException(403, "Administrator role required")
    return user


def get_case_or_403(db: Session, user: User, case_id: int) -> Case:
    case = db.get(Case, case_id)
    if not case:
        raise HTTPException(404, "Case not found")
    if user.role != "admin" and user.id not in (case.created_by, case.assigned_to):
        raise HTTPException(403, "You do not have access to this case")
    return case


def get_evidence_or_403(db: Session, user: User, evidence_id: int) -> Evidence:
    ev = db.get(Evidence, evidence_id)
    if not ev:
        raise HTTPException(404, "Evidence not found")
    get_case_or_403(db, user, ev.case_id)
    return ev


def iso(d: datetime | None):
    return d.isoformat() + "Z" if d else None
