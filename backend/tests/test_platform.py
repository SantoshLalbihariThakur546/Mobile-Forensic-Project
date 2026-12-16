import hashlib, io
from pathlib import Path
from .conftest import login  # noqa

def upload(client, h, case_id, path, name=None):
    with open(path, "rb") as f:
        return client.post(f"/api/cases/{case_id}/evidence", headers=h, files={"file": (name or Path(path).name, f)},
                           data={"source": "synthetic"})

def test_full_workflow(client, admin, inv, dataset):
    # TC-01 import + hash
    case = client.post("/api/cases", headers=inv, json={"case_number": "MF-T-1", "title": "T"}).json()
    r = upload(client, inv, case["id"], dataset)
    assert r.status_code == 201
    ev = r.json()
    assert ev["sha256"] == hashlib.sha256(Path(dataset).read_bytes()).hexdigest()
    # TC-05 SMS normalised (background task already finished in TestClient)
    arts = client.get(f"/api/cases/{case['id']}/artifacts?types=sms", headers=inv).json()
    assert arts["total"] >= 7
    # TC-02 verify PASS
    assert client.post(f"/api/evidence/{ev['id']}/verify", headers=inv).json()["result"] == "PASS"
    # TC-10 timeline sorted
    tl = client.get(f"/api/cases/{case['id']}/timeline", headers=inv).json()["events"]
    ts = [e["timestamp"] for e in tl]
    assert ts == sorted(ts)
    # TC-08/09 media with and without EXIF
    media = client.get(f"/api/cases/{case['id']}/artifacts?types=media&page_size=50", headers=inv).json()["items"]
    assert any("(EXIF)" in m["summary"] for m in media) and any("(no EXIF)" in m["summary"] for m in media)
    # findings + TC-11 report
    aid = arts["items"][0]["id"]
    assert client.post(f"/api/cases/{case['id']}/findings", headers=inv,
                       json={"title": "F", "severity": "high", "evidence_refs": [aid]}).status_code == 201
    for fmt, mt in (("json", "json"), ("csv", "csv"), ("pdf", "pdf")):
        rr = client.get(f"/api/cases/{case['id']}/report?format={fmt}", headers=inv)
        assert rr.status_code == 200 and mt in rr.headers["content-type"]
    assert b"MF-T-1" in client.get(f"/api/cases/{case['id']}/report?format=json", headers=inv).content
    # chain of custody valid
    assert client.get(f"/api/evidence/{ev['id']}/custody", headers=inv).json()["chain"]["valid"]
    # TC-12 audit + tamper-evidence
    acts = [a["action"] for a in client.get("/api/admin/audit", headers=admin).json()]
    assert "export_report" in acts and "upload_evidence" in acts
    assert client.get("/api/admin/audit/verify", headers=admin).json()["valid"]

def test_integrity_fail_after_modification(client, inv, dataset):  # TC-03
    case = client.post("/api/cases", headers=inv, json={"case_number": "MF-T-2", "title": "T2"}).json()
    ev = upload(client, inv, case["id"], dataset).json()
    from app.config import EVIDENCE_DIR
    from app.database import SessionLocal
    from app.models import Evidence
    db = SessionLocal(); ref = db.get(Evidence, ev["id"]).storage_ref; db.close()
    p = EVIDENCE_DIR / ref
    p.chmod(0o644)
    with open(p, "ab") as f:
        f.write(b"x")
    assert client.post(f"/api/evidence/{ev['id']}/verify", headers=inv).json()["result"] == "FAIL"

def test_rbac_denied(client, admin, inv):  # TC-04
    c = client.post("/api/cases", headers=admin, json={"case_number": "MF-T-3", "title": "Admin only"}).json()
    assert client.get(f"/api/cases/{c['id']}", headers=inv).status_code == 403
    assert client.get("/api/admin/users", headers=inv).status_code == 403
    assert client.get("/api/cases").status_code == 401

def test_malformed_db_rejected_safely(client, inv, tmp_path):  # TC-06
    case = client.post("/api/cases", headers=inv, json={"case_number": "MF-T-4", "title": "bad"}).json()
    bad = tmp_path / "mmssms.db"; bad.write_bytes(b"not a database at all")
    ev = upload(client, inv, case["id"], bad).json()
    cust = client.get(f"/api/evidence/{ev['id']}/custody", headers=inv).json()["events"]
    assert any("malformed" in e["notes"] or "not a valid SQLite" in e["notes"] for e in cust)

def test_bad_extension_and_hash_mismatch(client, inv, tmp_path):
    case = client.post("/api/cases", headers=inv, json={"case_number": "MF-T-5", "title": "x"}).json()
    exe = tmp_path / "a.exe"; exe.write_bytes(b"MZ")
    assert upload(client, inv, case["id"], exe).status_code == 415
    ok = tmp_path / "n.json"; ok.write_text("[]")
    r = client.post(f"/api/cases/{case['id']}/evidence", headers=inv, files={"file": ("n.json", ok.read_bytes())},
                    data={"expected_sha256": "0" * 64})
    assert r.status_code == 422

def test_login_lockout(client):
    for _ in range(5):
        client.post("/api/auth/login", json={"email": "investigator@mobileforensic.local", "password": "wrong"})
    assert client.post("/api/auth/login", json={"email": "investigator@mobileforensic.local", "password": "Investigator@123"}).status_code == 423
