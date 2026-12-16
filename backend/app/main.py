from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from .config import CORS_ORIGINS, ADMIN_EMAIL, ADMIN_PASSWORD
from .database import Base, engine, SessionLocal
from .models import User
from .security import hash_password
from .routers import auth, cases, evidence, analysis, reports, admin


def seed():
    db = SessionLocal()
    try:
        if db.query(User).count() == 0:
            db.add(User(name="Administrator", email=ADMIN_EMAIL, password_hash=hash_password(ADMIN_PASSWORD), role="admin"))
            db.add(User(name="Demo Investigator", email="investigator@mobileforensic.local",
                        password_hash=hash_password("Investigator@123"), role="investigator"))
            db.commit()
            print(f"[seed] admin: {ADMIN_EMAIL} / {ADMIN_PASSWORD} | investigator@mobileforensic.local / Investigator@123")
    finally:
        db.close()


@asynccontextmanager
async def lifespan(_):
    Base.metadata.create_all(engine)
    seed()
    yield


app = FastAPI(title="MobileForensic API", version="1.0", lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=CORS_ORIGINS, allow_credentials=True,
                   allow_methods=["*"], allow_headers=["*"], expose_headers=["X-Report-SHA256", "Content-Disposition"])


@app.middleware("http")
async def security_headers(request, call_next):
    resp = await call_next(request)
    resp.headers.update({"X-Content-Type-Options": "nosniff", "X-Frame-Options": "DENY", "Referrer-Policy": "no-referrer",
                         "Cache-Control": "no-store"})
    return resp


for r in (auth, cases, evidence, analysis, reports, admin):
    app.include_router(r.router)


@app.get("/api/health")
def health():
    return {"status": "ok"}
