import json
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, EmailStr
from sqlalchemy.orm import Session
from ..database import get_db
from ..models import User, AuditLog
from ..deps import admin_only, iso
from ..security import hash_password, strong_enough
from ..services.integrity import audit, verify_audit_chain

router = APIRouter(prefix="/api/admin", tags=["admin"])


class UserIn(BaseModel):
    name: str
    email: EmailStr
    password: str
    role: str = "investigator"


class UserPatch(BaseModel):
    role: Optional[str] = None
    status: Optional[str] = None
    password: Optional[str] = None


def out(u):
    return {"id": u.id, "name": u.name, "email": u.email, "role": u.role, "status": u.status, "created_at": iso(u.created_at)}


@router.get("/users")
def users(db: Session = Depends(get_db), _: User = Depends(admin_only)):
    return [out(u) for u in db.query(User).order_by(User.id)]


@router.post("/users", status_code=201)
def create_user(body: UserIn, db: Session = Depends(get_db), admin: User = Depends(admin_only)):
    if body.role not in ("admin", "investigator"):
        raise HTTPException(422, "Invalid role")
    if not strong_enough(body.password):
        raise HTTPException(422, "Password needs 8+ characters with letters and digits")
    if db.query(User).filter_by(email=body.email.lower()).first():
        raise HTTPException(409, "Email already registered")
    u = User(name=body.name.strip(), email=body.email.lower(), password_hash=hash_password(body.password), role=body.role)
    db.add(u)
    db.commit()
    audit(db, admin.id, "create_user", u.email, meta={"role": u.role})
    return out(u)


@router.patch("/users/{uid}")
def patch_user(uid: int, body: UserPatch, db: Session = Depends(get_db), admin: User = Depends(admin_only)):
    u = db.get(User, uid)
    if not u:
        raise HTTPException(404, "User not found")
    if uid == admin.id and (body.status == "disabled" or (body.role and body.role != "admin")):
        raise HTTPException(409, "You cannot demote or disable yourself")
    if body.role:
        if body.role not in ("admin", "investigator"):
            raise HTTPException(422, "Invalid role")
        u.role = body.role
    if body.status:
        if body.status not in ("active", "disabled"):
            raise HTTPException(422, "Invalid status")
        u.status = body.status
    if body.password:
        if not strong_enough(body.password):
            raise HTTPException(422, "Password too weak")
        u.password_hash = hash_password(body.password)
    db.commit()
    audit(db, admin.id, "update_user", u.email, meta={k: v for k, v in body.model_dump(exclude_unset=True).items() if k != "password"})
    return out(u)


@router.get("/audit")
def audit_log(action: Optional[str] = None, limit: int = 200, db: Session = Depends(get_db), _: User = Depends(admin_only)):
    q = db.query(AuditLog)
    if action:
        q = q.filter(AuditLog.action == action)
    names = {u.id: u.email for u in db.query(User).all()}
    rows = q.order_by(AuditLog.id.desc()).limit(min(limit, 1000)).all()
    return [{"id": r.id, "user": names.get(r.user_id, "-"), "action": r.action, "resource": r.resource,
             "result": r.result, "timestamp": iso(r.timestamp), "metadata": json.loads(r.metadata_json or "{}"),
             "hash": r.entry_hash} for r in rows]


@router.get("/audit/verify")
def audit_verify(db: Session = Depends(get_db), _: User = Depends(admin_only)):
    return verify_audit_chain(db)
