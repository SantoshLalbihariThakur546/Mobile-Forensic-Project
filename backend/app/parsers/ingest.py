"""Forensic dataset ingestion: validates, safely unpacks and parses authorized Android datasets.

Supported inputs: .zip dataset, or a single .db / .json artifact file.
Recognised artifact files (by file name, case-insensitive):
  mmssms.db  contacts2.db  calllog.db  history (Chrome-style SQLite)
  notifications.json  locations.json  app_artifacts.json  *.jpg/*.jpeg/*.png
Every file is additionally inventoried as a file-system artifact (path, size, hashes, type).
Source evidence is never modified: files are read-only and unpacked to a temp dir.
"""
import hashlib
import json
import shutil
import sqlite3
import tempfile
import zipfile
from datetime import datetime, timedelta, timezone
from pathlib import Path, PurePosixPath

MAX_MEMBER = 200 * 1024 * 1024
MAX_TOTAL = 800 * 1024 * 1024
MAX_FILES = 5000

SIGNATURES = [(b"\xff\xd8\xff", "JPEG image"), (b"\x89PNG", "PNG image"), (b"SQLite format 3\x00", "SQLite database"),
              (b"PK\x03\x04", "ZIP archive"), (b"%PDF", "PDF document"), (b"GIF8", "GIF image")]
EXT_EXPECT = {"jpeg image": {".jpg", ".jpeg"}, "png image": {".png"}, "sqlite database": {".db", ".sqlite", ""}}


class ParserError(Exception):
    pass


# ---------------------------------------------------------------- time handling
def ts_from(v, kind="auto"):
    """Normalise Android/Chrome/ISO timestamps to naive UTC datetime (None if unusable)."""
    if v in (None, "", 0, "0"):
        return None
    try:
        x = float(v)
    except (TypeError, ValueError):
        try:
            return datetime.fromisoformat(str(v).replace("Z", "+00:00")).astimezone(timezone.utc).replace(tzinfo=None)
        except ValueError:
            return None
    try:
        if kind == "webkit" and x > 1e15:          # microseconds since 1601-01-01
            return datetime(1601, 1, 1) + timedelta(microseconds=x)
        if x > 1e14:                                # unix microseconds
            x /= 1e6
        elif x > 1e11:                              # unix milliseconds
            x /= 1e3
        return datetime(1970, 1, 1) + timedelta(seconds=x)
    except (OverflowError, ValueError):
        return None


# ---------------------------------------------------------------- helpers
def _open_ro(path: Path):
    with open(path, "rb") as f:
        if f.read(16) != b"SQLite format 3\x00":
            raise ParserError(f"{path.name}: not a valid SQLite database")
    conn = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    return conn


def _rows(path: Path, table: str, optional=False):
    try:
        conn = _open_ro(path)
        try:
            exists = conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (table,)).fetchone()
            if not exists:
                if optional:
                    return []
                raise ParserError(f"{path.name}: table '{table}' not found")
            return [dict(r) for r in conn.execute(f"SELECT * FROM {table}")]  # table name is a constant
        finally:
            conn.close()
    except sqlite3.DatabaseError as e:
        raise ParserError(f"{path.name}: malformed database ({e})")


def _json(path: Path):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (ValueError, UnicodeDecodeError) as e:
        raise ParserError(f"{path.name}: invalid JSON ({e})")


def _sha(path: Path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for c in iter(lambda: f.read(1 << 20), b""):
            h.update(c)
    return h.hexdigest()


def _rec(atype, src, ts, summary, content):
    return {"type": atype, "source_path": src, "timestamp": ts, "summary": summary[:490], "content": content}


# ---------------------------------------------------------------- parsers
def parse_sms(p: Path, rel: str):
    out = []
    for r in _rows(p, "sms"):
        direction = {1: "inbound", 2: "outbound"}.get(r.get("type"), "other")
        addr, body = r.get("address") or "unknown", r.get("body") or ""
        arrow = "to" if direction == "outbound" else "from"
        out.append(_rec("sms", rel, ts_from(r.get("date")), f"SMS {arrow} {addr}: {body[:90]}",
                        {"address": addr, "body": body, "direction": direction, "thread_id": r.get("thread_id"),
                         "raw_timestamp": r.get("date")}))
    return out


def parse_contacts(p: Path, rel: str):
    return [_rec("contact", rel, ts_from(r.get("created")), f"Contact {r.get('name')} ({r.get('number')})",
                 {"name": r.get("name"), "number": r.get("number"), "label": r.get("label"),
                  "account": r.get("account")}) for r in _rows(p, "contacts")]


def parse_calls(p: Path, rel: str):
    names = {1: "incoming", 2: "outgoing", 3: "missed", 5: "rejected"}
    out = []
    for r in _rows(p, "calls"):
        kind = names.get(r.get("type"), "other")
        out.append(_rec("call", rel, ts_from(r.get("date")),
                        f"{kind.title()} call {r.get('number')} ({r.get('duration', 0)}s)",
                        {"number": r.get("number"), "direction": kind, "duration_s": r.get("duration"),
                         "name": r.get("name")}))
    return out


def parse_browser(p: Path, rel: str):
    out = []
    for r in _rows(p, "urls"):
        ts = ts_from(r.get("last_visit_time"), "webkit")
        out.append(_rec("browser", rel, ts, f"Visited {r.get('title') or ''} {r.get('url')}".strip(),
                        {"kind": "visit", "url": r.get("url"), "title": r.get("title"),
                         "visit_count": r.get("visit_count"), "raw_timestamp": r.get("last_visit_time")}))
    for r in _rows(p, "downloads", optional=True):
        out.append(_rec("browser", rel, ts_from(r.get("start_time"), "webkit"),
                        f"Download {r.get('target_path')} from {r.get('tab_url')}",
                        {"kind": "download", "path": r.get("target_path"), "url": r.get("tab_url"),
                         "bytes": r.get("total_bytes")}))
    for r in _rows(p, "bookmarks", optional=True):
        out.append(_rec("browser", rel, ts_from(r.get("date_added"), "webkit"), f"Bookmark {r.get('title')} {r.get('url')}",
                        {"kind": "bookmark", "url": r.get("url"), "title": r.get("title")}))
    return out


def parse_notifications(p: Path, rel: str):
    data = _json(p)
    if not isinstance(data, list):
        raise ParserError(f"{p.name}: expected a JSON list")
    return [_rec("notification", rel, ts_from(n.get("posted_at")), f"[{n.get('package')}] {n.get('title')}: {str(n.get('text'))[:80]}",
                 {"package": n.get("package"), "title": n.get("title"), "text": n.get("text"),
                  "category": n.get("category")}) for n in data]


def parse_locations(p: Path, rel: str):
    data = _json(p)
    if not isinstance(data, list):
        raise ParserError(f"{p.name}: expected a JSON list")
    return [_rec("location", rel, ts_from(l.get("timestamp")), f"Location {l.get('lat')}, {l.get('lon')} ({l.get('provider', 'n/a')})",
                 {"latitude": l.get("lat"), "longitude": l.get("lon"), "accuracy_m": l.get("accuracy"),
                  "provider": l.get("provider")}) for l in data]


def parse_apps(p: Path, rel: str):
    data = _json(p)
    out = []
    for app in data.get("apps", []) if isinstance(data, dict) else []:
        for r in app.get("records", []):
            out.append(_rec("application", rel, ts_from(r.get("timestamp")), f"{app.get('name')}: {r.get('type')}",
                            {"package": app.get("package"), "app": app.get("name"), "record_type": r.get("type"),
                             "detail": r.get("detail", {})}))
    return out


def _dms(v):
    try:
        return float(v[0]) + float(v[1]) / 60 + float(v[2]) / 3600
    except Exception:
        return None


def parse_media(p: Path, rel: str, sha: str):
    meta = {"sha256": sha, "size": p.stat().st_size}
    ts = None
    try:
        from PIL import Image
        with Image.open(p) as im:
            meta.update(width=im.width, height=im.height, format=im.format)
            ex = im.getexif()
            if ex:
                meta["make"], meta["model"] = ex.get(0x010F), ex.get(0x0110)
                dt = (ex.get_ifd(0x8769) or {}).get(0x9003) or ex.get(0x0132)
                if dt:
                    meta["exif_datetime"] = str(dt)
                    try:
                        ts = datetime.strptime(str(dt), "%Y:%m:%d %H:%M:%S")
                    except ValueError:
                        pass
                gps = ex.get_ifd(0x8825)
                if gps and 2 in gps and 4 in gps:
                    lat, lon = _dms(gps[2]), _dms(gps[4])
                    if lat is not None and lon is not None:
                        meta["gps_latitude"] = -lat if gps.get(1) == "S" else lat
                        meta["gps_longitude"] = -lon if gps.get(3) == "W" else lon
    except Exception as e:  # corrupt/unsupported image -> still record, never assume location
        meta["metadata_error"] = type(e).__name__
    meta["has_exif"] = "exif_datetime" in meta or "make" in meta
    return _rec("media", rel, ts, f"Image {p.name} {meta.get('width', '?')}x{meta.get('height', '?')}"
                + (" (EXIF)" if meta["has_exif"] else " (no EXIF)"), meta)


def file_type(p: Path) -> str:
    with open(p, "rb") as f:
        head = f.read(32)
    for sig, name in SIGNATURES:
        if head.startswith(sig):
            return name
    return "JSON/text" if head.lstrip()[:1] in (b"{", b"[") else "unknown/text"


# ---------------------------------------------------------------- main entry
DISPATCH = {"mmssms.db": parse_sms, "contacts2.db": parse_contacts, "calllog.db": parse_calls,
            "history": parse_browser, "history.db": parse_browser, "notifications.json": parse_notifications,
            "locations.json": parse_locations, "app_artifacts.json": parse_apps}


def _safe_extract(zpath: Path, dest: Path, errors: list):
    meta = {}
    total = 0
    with zipfile.ZipFile(zpath) as zf:
        infos = [i for i in zf.infolist() if not i.is_dir()]
        if len(infos) > MAX_FILES:
            raise ParserError("archive contains too many files")
        for info in infos:
            parts = PurePosixPath(info.filename).parts
            if info.filename.startswith(("/", "\\")) or ".." in parts or ":" in parts[0]:
                errors.append(f"skipped unsafe path: {info.filename}")
                continue
            if info.file_size > MAX_MEMBER or total + info.file_size > MAX_TOTAL:
                errors.append(f"skipped oversized member: {info.filename}")
                continue
            target = dest.joinpath(*parts)
            target.parent.mkdir(parents=True, exist_ok=True)
            written = 0
            with zf.open(info) as src, open(target, "wb") as out:
                for chunk in iter(lambda: src.read(1 << 20), b""):
                    written += len(chunk)
                    if written > MAX_MEMBER:
                        raise ParserError(f"member too large when decompressed: {info.filename}")
                    out.write(chunk)
            total += written
            meta[str(PurePosixPath(*parts))] = datetime(*info.date_time)
    return meta


def ingest(path, original_name: str):
    """Returns (records, errors). Never raises for a single bad file; raises ParserError for unusable input."""
    path = Path(path)
    errors, records, media = [], [], []
    tmp = Path(tempfile.mkdtemp(prefix="mf_ingest_"))
    try:
        ext = Path(original_name).suffix.lower()
        if ext == ".zip":
            if not zipfile.is_zipfile(path):
                raise ParserError("file is not a valid ZIP archive")
            mtimes = _safe_extract(path, tmp, errors)
            files = [(tmp / rel, rel) for rel in mtimes]
        else:
            (tmp / original_name).write_bytes(path.read_bytes())
            mtimes = {original_name: datetime.fromtimestamp(path.stat().st_mtime, timezone.utc).replace(tzinfo=None)}
            files = [(tmp / original_name, original_name)]

        for fpath, rel in sorted(files, key=lambda x: x[1]):
            name = fpath.name.lower()
            sha = _sha(fpath)
            ftype = file_type(fpath)
            expected = EXT_EXPECT.get(ftype.lower())
            flags = []
            if expected and fpath.suffix.lower() not in expected:
                flags.append("extension-mismatch")
            records.append(_rec("filesystem", rel, mtimes.get(rel), f"File {rel} ({fpath.stat().st_size} bytes, {ftype})",
                                {"path": rel, "name": fpath.name, "extension": fpath.suffix.lower(),
                                 "size": fpath.stat().st_size, "sha256": sha, "file_type": ftype,
                                 "modified_at": mtimes.get(rel).isoformat() if mtimes.get(rel) else None,
                                 "anomalies": flags}))
            try:
                if name in DISPATCH:
                    records.extend(DISPATCH[name](fpath, rel))
                elif fpath.suffix.lower() in (".jpg", ".jpeg", ".png"):
                    m = parse_media(fpath, rel, sha)
                    media.append(m)
                    records.append(m)
            except ParserError as e:
                errors.append(str(e))
            except Exception as e:  # keep processing remaining files
                errors.append(f"{rel}: unexpected parser failure ({type(e).__name__}: {e})")

        seen = {}
        for m in media:  # duplicate detection by content hash
            h = m["content"]["sha256"]
            if h in seen:
                m["content"]["duplicate_of"] = seen[h]
            else:
                seen[h] = m["source_path"]
        return records, errors
    except zipfile.BadZipFile as e:
        raise ParserError(f"bad ZIP archive: {e}")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
