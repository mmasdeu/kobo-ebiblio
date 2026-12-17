"""Metadata of fulfilled (DRM) books: title, author and loan expiry from the EPUB itself."""

import os
import re
import zipfile
from datetime import datetime, timezone
from xml.etree import ElementTree as ET

ADEPT = "{http://ns.adobe.com/adept}"
DC = "{http://purl.org/dc/elements/1.1/}"


def read_book_info(path):
    info = {"file": os.path.basename(path), "path": path, "title": None, "author": None,
            "until": None, "user": None, "loan_id": None}
    try:
        with zipfile.ZipFile(path) as z:
            names = z.namelist()
            if "META-INF/rights.xml" in names:
                tok = ET.fromstring(z.read("META-INF/rights.xml")).find(ADEPT + "licenseToken")
                if tok is not None:
                    info["user"] = tok.findtext(ADEPT + "user")
                    info["loan_id"] = tok.findtext(ADEPT + "fulfillment")
                    info["until"] = tok.findtext("%spermissions/%sdisplay/%suntil" % (ADEPT, ADEPT, ADEPT))
            opf = None
            if "META-INF/container.xml" in names:
                rf = ET.fromstring(z.read("META-INF/container.xml")).find(
                    ".//{urn:oasis:names:tc:opendocument:xmlns:container}rootfile")
                if rf is not None:
                    opf = rf.get("full-path")
            if opf and opf in names:
                o = ET.fromstring(z.read(opf))
                info["title"] = (o.findtext(".//" + DC + "title") or "").strip() or None
                info["author"] = (o.findtext(".//" + DC + "creator") or "").strip() or None
    except Exception:
        pass
    return info


def parse_time(s):
    if not s:
        return None
    try:
        return datetime.fromisoformat(s.replace("Z", "+00:00"))
    except ValueError:
        return None


def remaining(info):
    t = parse_time(info.get("until"))
    return None if t is None else t - datetime.now(timezone.utc)


def is_expired(info):
    r = remaining(info)
    return r is not None and r.total_seconds() <= 0


def human_left(info):
    r = remaining(info)
    if r is None:
        return "no expiry"
    s = r.total_seconds()
    if s <= 0:
        return "expired"
    if s >= 86400:
        return "%d days left" % int(s // 86400)
    return "%d h left" % max(1, int(s // 3600))


def safe_name(s, limit=120):
    s = re.sub(r'[\x00-\x1f<>:"/\\|?*]', "_", s or "").strip(" .")
    return s.encode("utf-8")[:limit].decode("utf-8", "ignore").rstrip(" .") or "Book"


def library_books(folder):
    if not os.path.isdir(folder):
        return []
    books = [read_book_info(os.path.join(folder, f)) for f in sorted(os.listdir(folder))
             if f.lower().endswith((".epub", ".pdf")) and not f.startswith(".")]
    return sorted(books, key=lambda b: b.get("until") or "9999")


def prune_expired(folder):
    gone = []
    for b in library_books(folder):
        if is_expired(b):
            os.remove(b["path"])
            gone.append(b["file"])
    return gone
