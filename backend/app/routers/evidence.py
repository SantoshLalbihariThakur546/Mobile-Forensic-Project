import uuid
from datetime import datetime
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, UploadFile, File, Form, BackgroundTasks
from sqlalchemy.orm import Session
from ..database import get_db
from ..models import Evidence, CustodyEvent, User, utcnow
from ..deps import current_user, get_case_or_403, get_evidence_or_403, iso
from ..config import EVIDENCE_DIR, MAX_UPLOAD_MB, ALLOWED_EXT
from pathlib import Path
from ..services.integrity import sha256_file, add_custody, verify_custody_chain, audit
from ..services.processing import process_evidence

router = APIRouter(prefix="/api", tags=["evidence"])


def ev_out(e: Evidence):
    return {"id": e.id, "evidence_uid": e.evidence_uid, "case_id": e.case_id, "name": e.name, "type": e.type,
            "size": e.size, "sha256": e.sha256, "source": e.source, "description": e.description,
            "acquired_at": iso(e.acquired_at), "added_at": iso(e.added_at), "status": e.status,
            "last_verified_at": iso(e.last_verified_at), "last_verify_result": e.last_verify_result,
            "artifact_count": e.artifact_count}


@router.get("/cases/{case_id}/evidence")
def list_evidence(case_id: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    get_case_or_403(db, user, case_id)
    return [ev_out(e) for e in db.query(Evidence).filter_by(case_id=case_id).order_by(Evidence.id.desc())]


@router.post("/cases/{case_id}/evidence", status_code=201)
async def add_evidence(case_id: int, bg: BackgroundTasks, file: UploadFile = File(...), source: str = Form(""),
                       description: str = Form(""), acquired_at: Optional[str] = Form(None),
                       expected_sha256: Optional[str] = Form(None), auto_process: bool = Form(True),
                       db: Session = Depends(get_db), user: User = Depends(current_user)):
    case = get_case_or_403(db, user, case_id)
    if case.status == "closed":
        raise HTTPException(409, "Case is closed")
    name = Path(file.filename or "evidence").name
    ext = Path(name).suffix.lower()
    if ext not in ALLOWED_EXT:
        audit(db, user.id, "upload_evidence", name, "denied", {"reason": "extension"})
        raise HTTPException(415, f"Unsupported file type. Allowed: {', '.join(sorted(ALLOWED_EXT))}")
    ref = f"{uuid.uuid4().hex}{ext}"
    dest = EVIDENCE_DIR / ref
    size, limit = 0, MAX_UPLOAD_MB * 1024 * 1024
    with open(dest, "wb") as out:
        while chunk := await file.read(1024 * 1024):
            size += len(chunk)
            if size > limit:
                out.close()
                dest.unlink(missing_ok=True)
                raise HTTPException(413, f"File exceeds {MAX_UPLOAD_MB} MB limit")
            out.write(chunk)
    digest = sha256_file(dest)
    if expected_sha256 and expected_sha256.strip().lower() != digest:
        dest.unlink(missing_ok=True)
        audit(db, user.id, "upload_evidence", name, "failure", {"reason": "supplied hash mismatch"})
        raise HTTPException(422, f"SHA-256 mismatch. Calculated {digest}")
    dest.chmod(0o444)  # read-only original evidence
    acq = None
    if acquired_at:
        try:
            acq = datetime.fromisoformat(acquired_at.replace("Z", "+00:00")).replace(tzinfo=None)
        except ValueError:
            raise HTTPException(422, "acquired_at must be ISO-8601")
    ev = Evidence(evidence_uid="EV-" + uuid.uuid4().hex[:8].upper(), case_id=case_id, name=name,
                  type=ext.lstrip("."), size=size, sha256=digest, source=source, description=description,
                  acquired_at=acq, added_by=user.id, storage_ref=ref)
    db.add(ev)
    db.flush()
    add_custody(db, ev, user.id, "registered", f"Evidence received. SHA-256 {digest}. Source: {source or 'n/a'}")
    db.commit()
    audit(db, user.id, "upload_evidence", ev.evidence_uid, meta={"sha256": digest, "size": size})
    if auto_process:
        bg.add_task(process_evidence, ev.id, user.id)
    return ev_out(ev)


@router.post("/evidence/{evidence_id}/verify")
def verify(evidence_id: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    ev = get_evidence_or_403(db, user, evidence_id)
    path = EVIDENCE_DIR / ev.storage_ref
    if not path.exists():
        current, ok = "FILE MISSING", False
    else:
        current = sha256_file(path)
        ok = current == ev.sha256
    ev.last_verified_at, ev.last_verify_result = utcnow(), "PASS" if ok else "FAIL"
    if not ok:
        ev.status = "tampered"
    add_custody(db, ev, user.id, "integrity-verified-PASS" if ok else "integrity-verified-FAIL",
                f"Stored {ev.sha256} / current {current}")
    db.commit()
    audit(db, user.id, "verify_evidence", ev.evidence_uid, "success" if ok else "failure")
    return {"result": "PASS" if ok else "FAIL", "stored_sha256": ev.sha256, "current_sha256": current,
            "verified_at": iso(ev.last_verified_at)}


@router.post("/evidence/{evidence_id}/process")
def reprocess(evidence_id: int, bg: BackgroundTasks, db: Session = Depends(get_db), user: User = Depends(current_user)):
    ev = get_evidence_or_403(db, user, evidence_id)
    if ev.status == "processing":
        raise HTTPException(409, "Already processing")
    bg.add_task(process_evidence, ev.id, user.id)
    audit(db, user.id, "process_request", ev.evidence_uid)
    return {"status": "queued"}


@router.get("/evidence/{evidence_id}/custody")
def custody(evidence_id: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    ev = get_evidence_or_403(db, user, evidence_id)
    rows = db.query(CustodyEvent).filter_by(evidence_id=ev.id).order_by(CustodyEvent.id).all()
    names = {u.id: u.name for u in db.query(User).all()}
    audit(db, user.id, "view_custody", ev.evidence_uid)
    return {"evidence_uid": ev.evidence_uid, "chain": verify_custody_chain(db, ev.id),
            "events": [{"id": r.id, "actor": names.get(r.actor_id, "system"), "action": r.action,
                        "timestamp": iso(r.timestamp), "notes": r.notes, "hash": r.event_hash,
                        "prev_hash": r.prev_hash} for r in rows]}
