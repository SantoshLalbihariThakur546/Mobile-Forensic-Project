from datetime import datetime
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import func
from sqlalchemy.orm import Session
from ..database import get_db
from ..models import Case, Evidence, Artifact, Finding, User
from ..deps import current_user, get_case_or_403, iso
from ..services.integrity import audit

router = APIRouter(prefix="/api/cases", tags=["cases"])


class CaseIn(BaseModel):
    case_number: str
    title: str
    description: str = ""
    assigned_to: Optional[int] = None
    incident_start: Optional[datetime] = None
    incident_end: Optional[datetime] = None


class CasePatch(BaseModel):
    title: Optional[str] = None
    description: Optional[str] = None
    status: Optional[str] = None
    assigned_to: Optional[int] = None
    incident_start: Optional[datetime] = None
    incident_end: Optional[datetime] = None


def case_out(db: Session, c: Case):
    return {"id": c.id, "case_number": c.case_number, "title": c.title, "description": c.description,
            "status": c.status, "created_by": c.created_by, "assigned_to": c.assigned_to,
            "incident_start": iso(c.incident_start), "incident_end": iso(c.incident_end),
            "created_at": iso(c.created_at),
            "evidence_count": db.query(func.count(Evidence.id)).filter_by(case_id=c.id).scalar(),
            "artifact_count": db.query(func.count(Artifact.id)).filter_by(case_id=c.id).scalar(),
            "finding_count": db.query(func.count(Finding.id)).filter_by(case_id=c.id).scalar()}


@router.get("")
def list_cases(db: Session = Depends(get_db), user: User = Depends(current_user)):
    q = db.query(Case)
    if user.role != "admin":
        q = q.filter((Case.created_by == user.id) | (Case.assigned_to == user.id))
    return [case_out(db, c) for c in q.order_by(Case.id.desc()).all()]


@router.post("", status_code=201)
def create_case(body: CaseIn, db: Session = Depends(get_db), user: User = Depends(current_user)):
    if db.query(Case).filter_by(case_number=body.case_number.strip()).first():
        raise HTTPException(409, "Case number already exists")
    assigned = body.assigned_to if user.role == "admin" else None
    c = Case(case_number=body.case_number.strip(), title=body.title.strip(), description=body.description,
             created_by=user.id, assigned_to=assigned, incident_start=body.incident_start, incident_end=body.incident_end)
    db.add(c)
    db.commit()
    audit(db, user.id, "create_case", c.case_number)
    return case_out(db, c)


@router.get("/{case_id}")
def get_case(case_id: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    c = get_case_or_403(db, user, case_id)
    audit(db, user.id, "view_case", c.case_number)
    return case_out(db, c)


@router.patch("/{case_id}")
def update_case(case_id: int, body: CasePatch, db: Session = Depends(get_db), user: User = Depends(current_user)):
    c = get_case_or_403(db, user, case_id)
    data = body.model_dump(exclude_unset=True)
    if "status" in data and data["status"] not in ("open", "in_review", "closed"):
        raise HTTPException(422, "Invalid status")
    if "assigned_to" in data and user.role != "admin":
        raise HTTPException(403, "Only administrators can assign investigators")
    for k, v in data.items():
        setattr(c, k, v)
    db.commit()
    audit(db, user.id, "update_case", c.case_number, meta=data)
    return case_out(db, c)
