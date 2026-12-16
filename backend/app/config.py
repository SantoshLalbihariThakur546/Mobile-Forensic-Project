import os
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
DATABASE_URL = os.getenv("DATABASE_URL", f"sqlite:///{BASE / 'mobileforensic.db'}")
SECRET_KEY = os.getenv("SECRET_KEY", "dev-only-secret-change-me-before-deploying-0123456789")
ALGORITHM = "HS256"
TOKEN_MINUTES = int(os.getenv("TOKEN_MINUTES", "60"))
EVIDENCE_DIR = Path(os.getenv("EVIDENCE_DIR", BASE / "storage" / "evidence"))
EVIDENCE_DIR.mkdir(parents=True, exist_ok=True)
MAX_UPLOAD_MB = int(os.getenv("MAX_UPLOAD_MB", "200"))
ALLOWED_EXT = {".zip", ".db", ".json"}
CORS_ORIGINS = os.getenv("CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173").split(",")
ADMIN_EMAIL = os.getenv("ADMIN_EMAIL", "admin@mobileforensic.local")
ADMIN_PASSWORD = os.getenv("ADMIN_PASSWORD", "Admin@12345")
MAX_FAILED_LOGINS = 5
LOCK_MINUTES = 15
