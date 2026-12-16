from datetime import timedelta
from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel
from sqlalchemy.orm import Session
from ..database import get_db
from ..models import User, utcnow
from ..security import verify_password, create_token
from ..deps import current_user
from ..config import MAX_FAILED_LOGINS, LOCK_MINUTES
from ..services.integrity import audit

router = APIRouter(prefix="/api/auth", tags=["auth"])


class LoginIn(BaseModel):
    email: str
    password: str


def user_out(u: User):
    return {"id": u.id, "name": u.name, "email": u.email, "role": u.role, "status": u.status}


@router.post("/login")
def login(body: LoginIn, request: Request, db: Session = Depends(get_db)):
    u = db.query(User).filter(User.email == body.email.lower().strip()).first()
    ip = request.client.host if request.client else "?"
    if u and u.locked_until and u.locked_until > utcnow():
        audit(db, u.id, "login", u.email, "denied", {"reason": "locked", "ip": ip})
        raise HTTPException(423, "Account temporarily locked. Try again later.")
    if not u or u.status != "active" or not verify_password(body.password, u.password_hash):
        if u:
            u.failed_attempts = (u.failed_attempts or 0) + 1
            if u.failed_attempts >= MAX_FAILED_LOGINS:
                u.locked_until = utcnow() + timedelta(minutes=LOCK_MINUTES)
                u.failed_attempts = 0
            db.commit()
        audit(db, u.id if u else None, "login", body.email, "failure", {"ip": ip})
        raise HTTPException(401, "Invalid credentials")
    u.failed_attempts, u.locked_until = 0, None
    db.commit()
    audit(db, u.id, "login", u.email, "success", {"ip": ip})
    return {"access_token": create_token(u.id, u.role), "token_type": "bearer", "user": user_out(u)}


@router.get("/me")
def me(user: User = Depends(current_user)):
    return user_out(user)
