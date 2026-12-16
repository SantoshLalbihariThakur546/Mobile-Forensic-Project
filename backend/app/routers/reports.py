import csv
import io
import json
import hashlib
from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy.orm import Session
from ..database import get_db
from ..models import Artifact, Evidence, Finding, User, CustodyEvent
from ..deps import current_user, get_case_or_403, iso
from ..services.integrity import audit, verify_custody_chain

router = APIRouter(prefix="/api", tags=["reports"])


def build_summary(db: Session, case, user):
    evs = db.query(Evidence).filter_by(case_id=case.id).all()
    stats = {}
    for a in db.query(Artifact.artifact_type).filter_by(case_id=case.id):
        stats[a[0]] = stats.get(a[0], 0) + 1
    names = {u.id: u.name for u in db.query(User).all()}
    arts = {a.id: a for a in db.query(Artifact).filter_by(case_id=case.id)}
    findings = []
    for f in db.query(Finding).filter_by(case_id=case.id).order_by(Finding.id):
        refs = json.loads(f.evidence_refs or "[]")
        findings.append({"id": f.id, "severity": f.severity, "title": f.title, "description": f.description,
                         "created_by": names.get(f.created_by), "created_at": iso(f.created_at),
                         "references": [{"artifact_id": r, "summary": arts[r].summary, "timestamp": iso(arts[r].timestamp),
                                         "source_path": arts[r].source_path, "artifact_hash": arts[r].hash}
                                        for r in refs if r in arts]})
    timeline = db.query(Artifact).filter(Artifact.case_id == case.id, Artifact.timestamp.isnot(None),
                                         Artifact.artifact_type.notin_(["contact", "filesystem"])).order_by(Artifact.timestamp).limit(200).all()
    return {
        "generated_at": datetime.now(timezone.utc).isoformat(), "generated_by": user.name,
        "tool": "MobileForensic v1.0 (academic prototype)",
        "disclaimer": "Automated risk scores are investigative aids, not conclusive proof. Findings are technical observations tied to evidence records.",
        "case": {"case_number": case.case_number, "title": case.title, "description": case.description,
                 "status": case.status, "incident_start": iso(case.incident_start), "incident_end": iso(case.incident_end)},
        "evidence": [{"uid": e.evidence_uid, "name": e.name, "size": e.size, "sha256": e.sha256, "source": e.source,
                      "status": e.status, "last_verify": e.last_verify_result, "artifacts": e.artifact_count,
                      "custody_chain_valid": verify_custody_chain(db, e.id)["valid"]} for e in evs],
        "artifact_statistics": stats, "findings": findings,
        "timeline": [{"timestamp": iso(a.timestamp), "type": a.artifact_type, "summary": a.summary,
                      "risk": a.risk_score} for a in timeline],
    }


def make_pdf(s: dict) -> bytes:
    from reportlab.lib.pagesizes import A4
    from reportlab.lib import colors
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.lib.units import mm
    from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, PageBreak
    from xml.sax.saxutils import escape as e
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=18*mm, rightMargin=18*mm, topMargin=18*mm, bottomMargin=16*mm,
                            title=f"Forensic Report {s['case']['case_number']}")
    st = getSampleStyleSheet()
    small = st["BodyText"].clone("small", fontSize=8, leading=10)
    story = [Paragraph("Digital Forensic Investigation Report", st["Title"]),
             Paragraph(f"{e(s['case']['case_number'])} — {e(s['case']['title'])}", st["Heading2"]),
             Paragraph(f"Generated {s['generated_at']} by {e(s['generated_by'])} | {e(s['tool'])}", small),
             Spacer(1, 6), Paragraph(e(s["disclaimer"]), small), Spacer(1, 10),
             Paragraph("1. Case summary", st["Heading3"]),
             Paragraph(e(s["case"]["description"] or "No description."), st["BodyText"]),
             Paragraph(f"Status: {s['case']['status']} | Incident window: {s['case']['incident_start'] or 'n/a'} → {s['case']['incident_end'] or 'n/a'}", small),
             Paragraph("2. Evidence inventory & integrity", st["Heading3"])]

    def table(rows, widths, header=True):
        t = Table(rows, colWidths=widths, repeatRows=1 if header else 0)
        t.setStyle(TableStyle([("FONTSIZE", (0, 0), (-1, -1), 7), ("GRID", (0, 0), (-1, -1), 0.25, colors.grey),
                               ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1e293b")), ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                               ("VALIGN", (0, 0), (-1, -1), "TOP")]))
        return t
    P = lambda t: Paragraph(e(str(t)), small)
    rows = [["ID", "File", "SHA-256", "Status", "Verify", "Custody"]] + [
        [P(x["uid"]), P(x["name"]), P(x["sha256"]), P(x["status"]), P(x["last_verify"] or "-"),
         P("valid" if x["custody_chain_valid"] else "BROKEN")] for x in s["evidence"]]
    story += [table(rows, [20*mm, 38*mm, 70*mm, 18*mm, 14*mm, 14*mm]), Paragraph("3. Artifact statistics", st["Heading3"])]
    story.append(table([["Type", "Count"]] + [[k, v] for k, v in s["artifact_statistics"].items()], [60*mm, 30*mm]))
    story.append(Paragraph("4. Findings", st["Heading3"]))
    for f in s["findings"] or [{"title": "No findings recorded", "severity": "-", "description": "", "references": [], "created_by": "", "created_at": ""}]:
        story.append(Paragraph(f"<b>[{e(f['severity']).upper()}] {e(f['title'])}</b> — {e(f.get('created_by') or '')} {f.get('created_at') or ''}", st["BodyText"]))
        story.append(Paragraph(e(f["description"]), small))
        for r in f["references"]:
            story.append(Paragraph(f"• Artifact #{r['artifact_id']} @ {r['timestamp']}: {e(r['summary'])} (hash {r['artifact_hash'][:16]}…)", small))
    story += [PageBreak(), Paragraph("5. Timeline (first 200 events, UTC)", st["Heading3"])]
    story.append(table([["Time (UTC)", "Type", "Event", "Risk"]] + [[P(t["timestamp"]), P(t["type"]), P(t["summary"]), P(int(t["risk"]))] for t in s["timeline"]],
                       [35*mm, 20*mm, 108*mm, 12*mm]))
    story += [Spacer(1, 10), Paragraph("Appendix — methodology", st["Heading3"]),
              Paragraph("Evidence was hashed (SHA-256) on receipt and re-verified before analysis. Originals are stored read-only; parsing operates on temporary copies. "
                        "Timestamps are normalised to UTC. Custody and audit records are hash-chained for tamper evidence.", small)]
    doc.build(story)
    return buf.getvalue()


@router.get("/cases/{case_id}/report")
def report(case_id: int, format: str = "pdf", db: Session = Depends(get_db), user: User = Depends(current_user)):
    case = get_case_or_403(db, user, case_id)
    if format not in ("pdf", "json", "csv"):
        raise HTTPException(422, "format must be pdf, json or csv")
    summary = build_summary(db, case, user)
    if format == "json":
        data, media = json.dumps(summary, indent=2).encode(), "application/json"
    elif format == "csv":
        out = io.StringIO()
        w = csv.writer(out)
        w.writerow(["artifact_id", "evidence_uid", "type", "timestamp_utc", "summary", "source_path", "risk_score", "flags", "sha256"])
        uids = {e.id: e.evidence_uid for e in db.query(Evidence).filter_by(case_id=case_id)}
        for a in db.query(Artifact).filter_by(case_id=case_id).order_by(Artifact.timestamp, Artifact.id):
            w.writerow([a.id, uids.get(a.evidence_id), a.artifact_type, iso(a.timestamp), a.summary, a.source_path,
                        a.risk_score, a.flags, a.hash])
        data, media = out.getvalue().encode(), "text/csv"
    else:
        data, media = make_pdf(summary), "application/pdf"
    digest = hashlib.sha256(data).hexdigest()
    audit(db, user.id, "export_report", case.case_number, meta={"format": format, "sha256": digest})
    return Response(data, media_type=media, headers={
        "Content-Disposition": f'attachment; filename="{case.case_number}-report.{format}"', "X-Report-SHA256": digest,
        "Access-Control-Expose-Headers": "X-Report-SHA256, Content-Disposition"})
