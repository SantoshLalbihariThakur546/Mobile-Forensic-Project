"""Indicator extraction + explainable risk scoring (assistive only, never conclusive)."""
import re

RX = {
    "url": re.compile(r"https?://[^\s'\"<>]+", re.I),
    "email": re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+"),
    "ipv4": re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}\b"),
    "phone": re.compile(r"\+?\d[\d\s().-]{8,}\d"),
}
KEYWORDS = {"confidential": 15, "password": 15, "delete this": 20, "don't tell": 20, "leak": 15,
            "customer list": 15, "wetransfer": 10, "dropbox": 8, "mega.nz": 12, "pastebin": 12, "vpn": 6,
            "usb": 6, "exfil": 20, "upload": 6, "cloudsync": 8, "burner": 10, "file-share": 10}
SENSITIVE_EXT = {".xlsx", ".csv", ".sql", ".kdbx", ".pem", ".zip", ".7z"}


def _texts(content: dict):
    for k in ("body", "title", "text", "url", "path", "detail", "name"):
        v = content.get(k)
        if v:
            yield str(v)


def indicators(content: dict) -> dict:
    found = {}
    blob = "\n".join(_texts(content))
    for k, rx in RX.items():
        vals = sorted(set(m.strip() for m in rx.findall(blob)))
        if k == "ipv4":
            vals = [v for v in vals if all(int(o) <= 255 for o in v.split("."))]
        if vals:
            found[k] = vals[:20]
    return found


def score(rec: dict, ind: dict):
    s, flags = 0.0, []
    blob = " ".join(_texts(rec["content"])).lower() + " " + (rec["summary"] or "").lower()
    for kw, w in KEYWORDS.items():
        if kw in blob:
            s += w
            flags.append(f"kw:{kw}")
    ts = rec["timestamp"]
    if ts and rec["type"] not in ("filesystem", "contact") and (ts.hour >= 22 or ts.hour < 5):
        s += 10
        flags.append("off-hours")
    if rec["type"] == "filesystem" and rec["content"].get("extension") in SENSITIVE_EXT:
        s += 5
        flags.append("sensitive-extension")
    if rec["content"].get("anomalies"):
        s += 12
        flags.append("extension-mismatch")
    if rec["content"].get("duplicate_of"):
        s += 5
        flags.append("duplicate-media")
    s += min(9, 3 * sum(len(v) for k, v in ind.items() if k in ("url", "email", "ipv4")))
    return min(100.0, s), flags
