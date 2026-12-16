# MobileForensic — Android Digital Evidence Acquisition & Analysis Platform

Final-year major project (Cyber Security / Digital Forensics). **Synthetic or legally authorized datasets only.**
The platform analyses authorized Android forensic exports; it never bypasses locks/encryption or touches live devices.

## Stack
FastAPI · SQLAlchemy 2 (SQLite default, PostgreSQL ready) · Argon2id · JWT · ReportLab · Pillow  |  React 18 · Vite · Tailwind · Recharts

## Run
```bash
# 1) backend
cd backend
python -m venv .venv && source .venv/bin/activate      # Windows: .venv\Scripts\activate
python -m pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000              # tables + demo users are created on first start

# 2) synthetic dataset (fictional device, scenario of Appendix B)
python ../scripts/generate_synthetic_dataset.py        # -> data/synthetic/synthetic_android_MF-2026-001.zip

# 3) frontend
cd ../frontend && npm install && npm run dev            # http://localhost:5173
```
Demo logins: `admin@mobileforensic.local / Admin@12345` · `investigator@mobileforensic.local / Investigator@123`
(change via `.env`, see `backend/.env.example`). API docs: http://localhost:8000/docs

PostgreSQL: `pip install psycopg2-binary` and set `DATABASE_URL=postgresql+psycopg2://user:pass@host/db`.

## Demo workflow (Appendix B)
1. Create case `MF-2026-001` with incident window 2026-03-10 14:00 → 16:00 UTC.
2. Evidence → Register the synthetic ZIP (SHA-256 stored, custody event #1, auto-analysis).
3. Overview / Artifacts / Timeline (cluster gap + incident-window filter) → find the upload to `file-share.example`.
4. Artifacts → link button → Findings (with source artifact IDs) → Report → PDF/JSON/CSV.
5. Evidence → verify hash (PASS). Modify the stored file and verify again (FAIL → status "tampered").
6. Admin → audit log with hash-chain verification.

## What is implemented (FR-01…FR-12)
| Requirement | Where |
|---|---|
| Cases, RBAC (admin/investigator), case-level access control | `routers/cases.py`, `deps.py` |
| Evidence registration, SHA-256, size/ext validation, read-only storage | `routers/evidence.py` |
| Hash verification, tamper detection | `POST /api/evidence/{id}/verify` |
| Chain of custody (hash-chained, verifiable) | `services/integrity.py` |
| Safe ZIP/SQLite/JSON parsing: SMS, contacts, calls, browser (visits/downloads/bookmarks), app artifacts, notifications, location, media (EXIF, duplicates), file-system inventory | `parsers/ingest.py` |
| UTC timestamp normalisation (Android ms, Chrome WebKit, ISO) | `ts_from()` |
| Indicator extraction (URL/email/IP/phone) + explainable risk score | `services/analytics.py` |
| Search (keyword/time/type/indicator/risk), timeline + clustering, relationships | `routers/analysis.py` |
| Findings/notes with artifact references | `routers/analysis.py` |
| PDF/JSON/CSV reports with SHA-256 of export | `routers/reports.py` |
| Audit log (hash-chained), login lockout, security headers | `services/integrity.py`, `routers/auth.py`, `main.py` |

## Tests (maps to TC-01…TC-12)
```bash
cd backend && pytest -v
```

## Security notes
Zip-slip and zip-bomb guards, parameterised ORM queries, upload allow-list, originals chmod 0444, separate
derived data, Argon2id hashing, JWT expiry, lockout after 5 failures. For production add TLS, signed reports and
append-only evidence storage (see Section 10 of the project report).
