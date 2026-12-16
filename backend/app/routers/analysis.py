import json
from datetime import datetime
from typing import Optional
from collections import Counter, defaultdict
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy import func, or_
from sqlalchemy.orm import Session
from ..database import get_db
from ..models import Artifact, Case, Evidence, Finding, User
from ..deps import current_user, get_case_or_403, iso

router = APIRouter(prefix="/api", tags=["analysis"])


def art_out(a: Artifact, full=False):
    d = {"id": a.id, "evidence_id": a.evidence_id, "type": a.artifact_type, "source_path": a.source_path,
         "timestamp": iso(a.timestamp), "summary": a.summary, "risk_score": a.risk_score,
         "flags": [f for f in (a.flags or "").split(",") if f]}
    if full:
        d["content"] = json.loads(a.content_json or "{}")
        d["hash"] = a.hash
    return d


def filtered(db, case_id, q=None, types=None, start=None, end=None, min_risk=None, indicator=None):
    qs = db.query(Artifact).filter(Artifact.case_id == case_id)
    if types:
        qs = qs.filter(Artifact.artifact_type.in_([t for t in types.split(",") if t]))
    if q:
        like = f"%{q}%"
        qs = qs.filter(or_(Artifact.summary.ilike(like), Artifact.content_json.ilike(like), Artifact.source_path.ilike(like)))
    if start:
        qs = qs.filter(Artifact.timestamp >= start)
    if end:
        qs = qs.filter(Artifact.timestamp <= end)
    if min_risk is not None:
        qs = qs.filter(Artifact.risk_score >= min_risk)
    if indicator:  # indicator search, e.g. domain / email / IP / phone
        qs = qs.filter(Artifact.content_json.ilike(f"%{indicator}%"))
    return qs


def _dt(s):
    if not s:
        return None
    try:
        return datetime.fromisoformat(s.replace("Z", "+00:00")).replace(tzinfo=None)
    except ValueError:
        raise HTTPException(422, "Invalid datetime (use ISO-8601)")


@router.get("/cases/{case_id}/artifacts")
def artifacts(case_id: int, q: Optional[str] = None, types: Optional[str] = None, start: Optional[str] = None,
              end: Optional[str] = None, min_risk: Optional[float] = None, indicator: Optional[str] = None,
              sort: str = "time", page: int = 1, page_size: int = Query(50, le=500),
              db: Session = Depends(get_db), user: User = Depends(current_user)):
    get_case_or_403(db, user, case_id)
    qs = filtered(db, case_id, q, types, _dt(start), _dt(end), min_risk, indicator)
    total = qs.count()
    qs = qs.order_by(Artifact.risk_score.desc(), Artifact.id) if sort == "risk" else qs.order_by(Artifact.timestamp.is_(None), Artifact.timestamp, Artifact.id)
    rows = qs.offset((max(page, 1) - 1) * page_size).limit(page_size).all()
    return {"total": total, "page": page, "page_size": page_size, "items": [art_out(a) for a in rows]}


@router.get("/cases/{case_id}/artifacts/{artifact_id}")
def artifact_detail(case_id: int, artifact_id: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    get_case_or_403(db, user, case_id)
    a = db.get(Artifact, artifact_id)
    if not a or a.case_id != case_id:
        raise HTTPException(404, "Artifact not found")
    ev = db.get(Evidence, a.evidence_id)
    d = art_out(a, full=True)
    d["evidence_uid"], d["evidence_sha256"] = ev.evidence_uid, ev.sha256
    return d


@router.get("/cases/{case_id}/timeline")
def timeline(case_id: int, types: Optional[str] = None, start: Optional[str] = None, end: Optional[str] = None,
             q: Optional[str] = None, cluster_gap_min: int = 0, limit: int = Query(1000, le=5000),
             db: Session = Depends(get_db), user: User = Depends(current_user)):
    """Unified UTC timeline. cluster_gap_min>0 groups events separated by less than N minutes."""
    get_case_or_403(db, user, case_id)
    qs = filtered(db, case_id, q, types, _dt(start), _dt(end)).filter(Artifact.timestamp.isnot(None),
                                                                      Artifact.artifact_type != "contact")
    rows = qs.order_by(Artifact.timestamp, Artifact.id).limit(limit).all()
    events = [art_out(a) for a in rows]
    if cluster_gap_min <= 0:
        return {"events": events}
    clusters, cur = [], []
    prev = None
    for a, e in zip(rows, events):
        if prev and (a.timestamp - prev).total_seconds() > cluster_gap_min * 60:
            clusters.append(cur)
            cur = []
        cur.append(e)
        prev = a.timestamp
    if cur:
        clusters.append(cur)
    return {"clusters": [{"start": c[0]["timestamp"], "end": c[-1]["timestamp"], "count": len(c),
                          "types": sorted({x["type"] for x in c}),
                          "max_risk": max(x["risk_score"] for x in c), "events": c}
                         for c in clusters if len(c) > 0]}


@router.get("/cases/{case_id}/relationships")
def relationships(case_id: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    """Communication graph: who the device talked to via SMS and calls."""
    get_case_or_403(db, user, case_id)
    names = {}
    for a in db.query(Artifact).filter_by(case_id=case_id, artifact_type="contact"):
        c = json.loads(a.content_json)
        names[c.get("number")] = c.get("name")
    stats = defaultdict(lambda: {"sms_in": 0, "sms_out": 0, "calls": 0, "call_seconds": 0, "last": None})
    for a in db.query(Artifact).filter(Artifact.case_id == case_id, Artifact.artifact_type.in_(["sms", "call"])):
        c = json.loads(a.content_json)
        key = c.get("address") or c.get("number")
        s = stats[key]
        if a.artifact_type == "sms":
            s["sms_out" if c.get("direction") == "outbound" else "sms_in"] += 1
        else:
            s["calls"] += 1
            s["call_seconds"] += int(c.get("duration_s") or 0)
        if a.timestamp and (not s["last"] or a.timestamp > s["last"]):
            s["last"] = a.timestamp
    nodes = [{"number": k, "name": names.get(k, "Unknown"), **{**v, "last": iso(v["last"])},
              "total": v["sms_in"] + v["sms_out"] + v["calls"]} for k, v in stats.items()]
    return sorted(nodes, key=lambda n: -n["total"])


@router.get("/cases/{case_id}/stats")
def case_stats(case_id: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    get_case_or_403(db, user, case_id)
    by_type = dict(db.query(Artifact.artifact_type, func.count()).filter(Artifact.case_id == case_id).group_by(Artifact.artifact_type).all())
    per_day = Counter()
    for (ts,) in db.query(Artifact.timestamp).filter(Artifact.case_id == case_id, Artifact.timestamp.isnot(None), Artifact.artifact_type != "filesystem"):
        per_day[ts.strftime("%Y-%m-%d")] += 1
    top = db.query(Artifact).filter(Artifact.case_id == case_id).order_by(Artifact.risk_score.desc()).limit(8).all()
    return {"by_type": by_type, "per_day": [{"day": d, "count": c} for d, c in sorted(per_day.items())],
            "priority": [art_out(a) for a in top if a.risk_score > 0]}


@router.get("/dashboard")
def dashboard(db: Session = Depends(get_db), user: User = Depends(current_user)):
    cq = db.query(Case)
    if user.role != "admin":
        cq = cq.filter((Case.created_by == user.id) | (Case.assigned_to == user.id))
    ids = [c.id for c in cq.all()]
    if not ids:
        return {"cases": 0, "evidence": 0, "artifacts": 0, "findings": 0, "priority_events": 0, "processing": 0,
                "by_type": {}, "recent_cases": []}
    ev = db.query(Evidence).filter(Evidence.case_id.in_(ids))
    return {"cases": len(ids), "evidence": ev.count(),
            "artifacts": db.query(func.count(Artifact.id)).filter(Artifact.case_id.in_(ids)).scalar(),
            "findings": db.query(func.count(Finding.id)).filter(Finding.case_id.in_(ids)).scalar(),
            "priority_events": db.query(func.count(Artifact.id)).filter(Artifact.case_id.in_(ids), Artifact.risk_score >= 30).scalar(),
            "processing": ev.filter(Evidence.status == "processing").count(),
            "tampered": ev.filter(Evidence.status == "tampered").count(),
            "by_type": dict(db.query(Artifact.artifact_type, func.count()).filter(Artifact.case_id.in_(ids)).group_by(Artifact.artifact_type).all()),
            "recent_cases": [{"id": c.id, "case_number": c.case_number, "title": c.title, "status": c.status}
                             for c in cq.order_by(Case.id.desc()).limit(5)]}


# ------------------------------------------------------------------ findings / notes
class FindingIn(BaseModel):
    title: str
    description: str = ""
    severity: str = "info"
    evidence_refs: list[int] = []


@router.get("/cases/{case_id}/findings")
def list_findings(case_id: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    get_case_or_403(db, user, case_id)
    names = {u.id: u.name for u in db.query(User).all()}
    return [{"id": f.id, "title": f.title, "description": f.description, "severity": f.severity,
             "evidence_refs": json.loads(f.evidence_refs or "[]"), "created_by": names.get(f.created_by),
             "created_at": iso(f.created_at)} for f in db.query(Finding).filter_by(case_id=case_id).order_by(Finding.id.desc())]


@router.post("/cases/{case_id}/findings", status_code=201)
def create_finding(case_id: int, body: FindingIn, db: Session = Depends(get_db), user: User = Depends(current_user)):
    from ..services.integrity import audit
    get_case_or_403(db, user, case_id)
    if body.severity not in ("info", "low", "medium", "high", "critical"):
        raise HTTPException(422, "Invalid severity")
    valid = {i for (i,) in db.query(Artifact.id).filter(Artifact.case_id == case_id, Artifact.id.in_(body.evidence_refs or [0]))}
    f = Finding(case_id=case_id, title=body.title.strip(), description=body.description, severity=body.severity,
                evidence_refs=json.dumps(sorted(valid)), created_by=user.id)
    db.add(f)
    db.commit()
    audit(db, user.id, "create_finding", f"case:{case_id}", meta={"finding": f.id})
    return {"id": f.id}


@router.delete("/cases/{case_id}/findings/{finding_id}", status_code=204)
def delete_finding(case_id: int, finding_id: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    from ..services.integrity import audit
    get_case_or_403(db, user, case_id)
    f = db.get(Finding, finding_id)
    if not f or f.case_id != case_id:
        raise HTTPException(404, "Finding not found")
    if user.role != "admin" and f.created_by != user.id:
        raise HTTPException(403, "Only the author or an administrator can delete a finding")
    db.delete(f)
    db.commit()
    audit(db, user.id, "delete_finding", f"case:{case_id}", meta={"finding": finding_id})
