"""Generates a FULLY SYNTHETIC Android forensic dataset (fictional employee, 555-01xx numbers, fabricated data).
Scenario (Appendix B): suspected data-leak, incident window 2026-03-10 14:00-16:00 UTC.
Usage: python scripts/generate_synthetic_dataset.py [output.zip]
"""
import io
import json
import random
import sqlite3
import sys
import tempfile
import zipfile
from datetime import datetime, timedelta
from pathlib import Path

random.seed(2026)
EPOCH = datetime(1970, 1, 1)
WEBKIT = datetime(1601, 1, 1)
ms = lambda d: int((d - EPOCH).total_seconds() * 1000)
wk = lambda d: int((d - WEBKIT).total_seconds() * 1_000_000)
iso = lambda d: d.strftime("%Y-%m-%dT%H:%M:%SZ")
D = lambda day, h, m, s=0: datetime(2026, 3, day, h, m, s)

CONTACTS = [("Jordan Lee (Manager)", "+15550101"), ("Sam Patel", "+15550102"), ("Riley Chen", "+15550103"),
            ("Casey Brown", "+15550104"), ("Unknown External", "+15550142")]


def build_db(path, ddl, inserts):
    con = sqlite3.connect(path)
    con.executescript(ddl)
    for sql, rows in inserts:
        con.executemany(sql, rows)
    con.commit()
    con.close()


def make_jpeg(color, exif=None, size=(64, 48)):
    from PIL import Image
    im = Image.new("RGB", size, color)
    buf = io.BytesIO()
    if exif:
        ex = Image.Exif()
        ex[0x010F], ex[0x0110] = "SynthPhone", "SP-1"
        ex.get_ifd(0x8769)[0x9003] = exif["dt"]
        gps = ex.get_ifd(0x8825)
        gps[1], gps[2], gps[3], gps[4] = "N", exif["lat"], "E", exif["lon"]
        im.save(buf, "JPEG", exif=ex)
    else:
        im.save(buf, "JPEG")
    return buf.getvalue()


def generate(out: Path):
    tmp = Path(tempfile.mkdtemp())
    # ---- SMS
    sms = [(1, 10, "+15550101", ms(D(10, 9, 5)), "Please send the Q1 numbers by EOD", 1, 1),
           (2, 10, "+15550101", ms(D(10, 9, 20)), "Will do", 2, 1),
           (3, 20, "+15550102", ms(D(9, 18, 40)), "Lunch tomorrow?", 1, 1),
           (4, 30, "+15550142", ms(D(10, 14, 12)), "Got the link? I need the customer list today", 1, 1),
           (5, 30, "+15550142", ms(D(10, 15, 2)), "Uploaded to file-share.example/d/ab12 password is Spring#26, delete this after", 2, 1),
           (6, 30, "+15550142", ms(D(10, 15, 40)), "Received. Don't tell anyone, call me from the burner 192.0.2.44 not needed lol", 1, 1),
           (7, 40, "+15550103", ms(D(11, 23, 55)), "Can't sleep, working late", 2, 1)]
    for i in range(25):
        n = random.choice(CONTACTS[:4])[1]
        sms.append((100 + i, 50 + i % 5, n, ms(D(random.randint(5, 12), random.randint(8, 20), random.randint(0, 59))),
                    random.choice(["ok", "thanks", "see you at 5", "running late", "sounds good"]), random.choice([1, 2]), 1))
    build_db(tmp / "mmssms.db", "CREATE TABLE sms(_id INTEGER, thread_id INTEGER, address TEXT, date INTEGER, body TEXT, type INTEGER, read INTEGER);",
             [("INSERT INTO sms VALUES(?,?,?,?,?,?,?)", sms)])
    # ---- contacts
    build_db(tmp / "contacts2.db", "CREATE TABLE contacts(name TEXT, number TEXT, label TEXT, account TEXT, created INTEGER);",
             [("INSERT INTO contacts VALUES(?,?,?,?,?)", [(n, p, "mobile", "alex.morgan@corp.example", ms(D(1, 8, 0))) for n, p in CONTACTS])])
    # ---- calls
    calls = [("+15550142", ms(D(10, 14, 5)), 312, 2, "Unknown External"), ("+15550142", ms(D(10, 15, 45)), 180, 1, "Unknown External"),
             ("+15550101", ms(D(10, 9, 30)), 95, 1, "Jordan Lee"), ("+15550102", ms(D(9, 12, 15)), 0, 3, "Sam Patel")]
    calls += [(random.choice(CONTACTS[:4])[1], ms(D(random.randint(5, 12), random.randint(8, 19), random.randint(0, 59))),
               random.randint(10, 600), random.choice([1, 2, 3]), None) for _ in range(12)]
    build_db(tmp / "calllog.db", "CREATE TABLE calls(number TEXT, date INTEGER, duration INTEGER, type INTEGER, name TEXT);",
             [("INSERT INTO calls VALUES(?,?,?,?,?)", calls)])
    # ---- browser (Chrome-style, mixed timestamp encodings on purpose)
    urls = [("https://intranet.corp.example/reports/q1", "Q1 Reports", 14, wk(D(10, 13, 40))),
            ("https://file-share.example/upload", "File Share - Upload", 3, wk(D(10, 14, 20))),
            ("https://file-share.example/d/ab12", "File Share - Download link", 2, wk(D(10, 15, 1))),
            ("https://news.example/tech", "Tech News", 30, ms(D(9, 20, 0))),  # unix ms instead of webkit -> normalised
            ("https://pastebin.example/raw/xyz", "Paste", 1, wk(D(10, 22, 30)))]
    downloads = [("/sdcard/Download/Q1_customer_list.xlsx", "https://intranet.corp.example/reports/q1", wk(D(10, 13, 55)), 482113)]
    build_db(tmp / "History", "CREATE TABLE urls(url TEXT,title TEXT,visit_count INTEGER,last_visit_time INTEGER);"
             "CREATE TABLE downloads(target_path TEXT,tab_url TEXT,start_time INTEGER,total_bytes INTEGER);"
             "CREATE TABLE bookmarks(title TEXT,url TEXT,date_added INTEGER);",
             [("INSERT INTO urls VALUES(?,?,?,?)", urls), ("INSERT INTO downloads VALUES(?,?,?,?)", downloads),
              ("INSERT INTO bookmarks VALUES(?,?,?)", [("Intranet", "https://intranet.corp.example", wk(D(1, 9, 0)))])])
    # ---- json artifacts
    (tmp / "notifications.json").write_text(json.dumps([
        {"package": "com.mail.synth", "title": "Jordan Lee", "text": "Where are the Q1 numbers?", "posted_at": iso(D(10, 13, 10)), "category": "email"},
        {"package": "com.example.cloudsync", "title": "Upload complete", "text": "Q1_customer_list.xlsx uploaded", "posted_at": iso(D(10, 14, 58)), "category": "progress"},
        {"package": "com.security.synth", "title": "VPN disconnected", "text": "Corporate VPN turned off", "posted_at": iso(D(10, 14, 0)), "category": "status"}]))
    (tmp / "locations.json").write_text(json.dumps([
        {"lat": 40.7128, "lon": -74.0060, "timestamp": iso(D(10, 8, 30)), "accuracy": 20, "provider": "network"},
        {"lat": 40.7306, "lon": -73.9866, "timestamp": iso(D(10, 14, 0)), "accuracy": 12, "provider": "gps"},
        {"lat": 40.7306, "lon": -73.9866, "timestamp": iso(D(10, 16, 0)), "accuracy": 10, "provider": "gps"}]))
    (tmp / "app_artifacts.json").write_text(json.dumps({"apps": [
        {"package": "com.example.cloudsync", "name": "CloudSync", "records": [
            {"type": "session", "timestamp": iso(D(10, 14, 40)), "detail": {"account": "alex.morgan@corp.example", "ip": "198.51.100.23"}},
            {"type": "upload", "timestamp": iso(D(10, 14, 55)), "detail": {"file": "Q1_customer_list.xlsx", "bytes": 482113, "target": "https://file-share.example/d/ab12"}}]},
        {"package": "com.messenger.synth", "name": "SynthChat", "records": [
            {"type": "message_sent", "timestamp": iso(D(10, 15, 30)), "detail": {"to": "riley.chen@corp.example", "text": "all done"}}]}]}))
    # ---- media (one with EXIF+GPS, one without, one duplicate)
    a = make_jpeg((200, 40, 40), {"dt": "2026:03:10 14:30:00", "lat": (40, 43, 50), "lon": (74, 0, 22)})
    (tmp / "IMG_0001.jpg").write_bytes(a)
    (tmp / "IMG_0002.jpg").write_bytes(make_jpeg((40, 200, 40)))
    (tmp / "IMG_0001_copy.jpg").write_bytes(a)
    (tmp / "Q1_customer_list.xlsx").write_bytes(b"PK\x03\x04 synthetic placeholder spreadsheet bytes")
    (tmp / "disguised.jpg").write_bytes(b"SQLite format 3\x00 synthetic extension-mismatch sample")
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for f in sorted(tmp.iterdir()):
            sub = {"mmssms.db": "data/data/com.android.providers.telephony/databases/", "contacts2.db": "data/data/com.android.providers.contacts/databases/",
                   "calllog.db": "data/data/com.android.providers.contacts/databases/", "History": "data/data/com.android.chrome/app_chrome/Default/",
                   "notifications.json": "data/system/", "locations.json": "data/misc/location/", "app_artifacts.json": "data/data/apps/"}.get(f.name, "sdcard/")
            zi = zipfile.ZipInfo(sub + f.name, date_time=(2026, 3, 10, 16, 5, 0))
            zi.compress_type = zipfile.ZIP_DEFLATED
            z.writestr(zi, f.read_bytes())
    return out


if __name__ == "__main__":
    target = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parent.parent / "data" / "synthetic" / "synthetic_android_MF-2026-001.zip"
    target.parent.mkdir(parents=True, exist_ok=True)
    print("written", generate(target))
