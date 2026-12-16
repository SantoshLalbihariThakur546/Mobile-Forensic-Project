import json
import traceback
from ..database import SessionLocal
from ..models import Evidence, Artifact
from ..config import EVIDENCE_DIR
from ..parsers import ingest, ParserError
from .integrity import sha256_file, sha256_bytes, add_custody, audit
from .analytics import indicators, score


def process_evidence(evidence_id: int, actor_id: int):
    """Hash re-check -> parse -> normalise -> enrich -> store. Runs in its own DB session."""
    db = SessionLocal()
    try:
        ev = db.get(Evidence, evidence_id)
        path = EVIDENCE_DIR / ev.storage_ref
        ev.status = "processing"
        add_custody(db, ev, actor_id, "analysis-started", "Automated artifact extraction started")
        db.commit()

        if sha256_file(path) != ev.sha256:  # never analyse evidence that changed
            ev.status, ev.last_verify_result = "tampered", "FAIL"
            add_custody(db, ev, actor_id, "integrity-check-failed", "Hash mismatch before analysis; processing aborted")
            db.commit()
            audit(db, actor_id, "process_evidence", ev.evidence_uid, "failure", {"reason": "hash mismatch"})
            return

        db.query(Artifact).filter_by(evidence_id=ev.id).delete()
        records, errors = ingest(path, ev.name)
        for r in records:
            ind = indicators(r["content"])
            if ind:
                r["content"]["indicators"] = ind
            sc, flags = score(r, ind)
            body = json.dumps(r["content"], default=str, sort_keys=True)
            db.add(Artifact(case_id=ev.case_id, evidence_id=ev.id, artifact_type=r["type"],
                            source_path=r["source_path"], timestamp=r["timestamp"], summary=r["summary"],
                            content_json=body, hash=sha256_bytes(body.encode()), risk_score=sc,
                            flags=",".join(flags)))
        ev.artifact_count = len(records)
        ev.status = "processed"
        note = f"Extracted {len(records)} artifacts" + (f"; {len(errors)} parser warning(s): " + " | ".join(errors)[:900] if errors else "")
        add_custody(db, ev, actor_id, "analysis-completed", note)
        db.commit()
        audit(db, actor_id, "process_evidence", ev.evidence_uid, "success", {"artifacts": len(records), "warnings": errors})
    except ParserError as e:
        db.rollback()
        _fail(db, evidence_id, actor_id, str(e))
    except Exception as e:  # noqa
        db.rollback()
        _fail(db, evidence_id, actor_id, f"{type(e).__name__}: {e}")
        traceback.print_exc()
    finally:
        db.close()


def _fail(db, evidence_id, actor_id, msg):
    ev = db.get(Evidence, evidence_id)
    ev.status = "failed"
    add_custody(db, ev, actor_id, "analysis-failed", msg[:500])
    db.commit()
    audit(db, actor_id, "process_evidence", ev.evidence_uid, "failure", {"error": msg[:500]})
