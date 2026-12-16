import os, sys, tempfile
from pathlib import Path
_tmp = tempfile.mkdtemp()
os.environ["DATABASE_URL"] = f"sqlite:///{_tmp}/test.db"
os.environ["EVIDENCE_DIR"] = f"{_tmp}/evidence"
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
import pytest
from fastapi.testclient import TestClient
from app.main import app
from generate_synthetic_dataset import generate


@pytest.fixture(scope="session")
def client():
    with TestClient(app) as c:
        yield c


@pytest.fixture(scope="session")
def dataset(tmp_path_factory):
    return generate(tmp_path_factory.mktemp("d") / "syn.zip")


def login(client, email, pw):
    r = client.post("/api/auth/login", json={"email": email, "password": pw})
    assert r.status_code == 200, r.text
    return {"Authorization": "Bearer " + r.json()["access_token"]}


@pytest.fixture(scope="session")
def admin(client):
    return login(client, "admin@mobileforensic.local", "Admin@12345")


@pytest.fixture(scope="session")
def inv(client):
    return login(client, "investigator@mobileforensic.local", "Investigator@123")
