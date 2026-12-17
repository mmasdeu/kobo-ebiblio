"""The eBiblio hub: eBiblio account, loans, fulfilment into DRM EPUBs, books for the Kobo.

Runs the same on the phone (inside the Android app) and on a computer.
Data folder layout:
  config.json   eBiblio user/password, Kobo token, port, options
  account/      ByteBooks (Adobe) activation: activation.xml, device.xml, devicesalt
  books/        fulfilled loans (DRM EPUB/PDF), what the Kobo gets
  state.json    which eBiblio loan became which file
"""

import json
import os
import queue
import re
import secrets
import shutil
import socket
import subprocess
import threading
import time
import traceback
from datetime import datetime, timezone

from . import books as B
from . import fulfil as F
from . import i18n
from . import kobo
from .kobo import DEFAULT_PORT, manifest
from .odilo import Odilo, OdiloError

REFRESH_SECONDS = 15 * 60
# The newest APK built by GitHub Actions (.github/workflows/build.yml).
DEFAULT_UPDATE_URL = "https://github.com/mmasdeu/kobo-ebiblio/releases/latest/download/ebiblio-kobo.apk"
OLD_UPDATE_URLS = ("https://mat.uab.cat/~masdeu/ebiblio-kobo.apk",)
UPDATE_CHECK_SECONDS = 24 * 3600
DOC_KEEP_DAYS = 30


def image_type(data):
    if not data or len(data) < 100:
        return None
    if data[:3] == b"\xff\xd8\xff":
        return "image/jpeg"
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        return "image/png"
    if data[:6] in (b"GIF87a", b"GIF89a"):
        return "image/gif"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    return None


def document_type(head):
    """"pdf" or "epub" from a file's first bytes, else None."""
    if head.startswith(b"%PDF"):
        return "pdf"
    if head.startswith(b"PK\x03\x04") and b"mimetypeapplication/epub+zip" in head:
        return "epub"
    return None


def log(msg):
    print(time.strftime("%H:%M:%S"), msg, flush=True)


class Hub:
    def __init__(self, data_dir):
        self.dir = data_dir
        self.account_dir = os.path.join(data_dir, "account")
        self.books_dir = os.path.join(data_dir, "books")
        self.docs_dir = os.path.join(data_dir, "documents")
        os.makedirs(self.books_dir, exist_ok=True)
        os.makedirs(self.docs_dir, exist_ok=True)
        self._lock = threading.RLock()
        self.cfg = self._load("config.json", {})
        self.cfg.setdefault("token", secrets.token_urlsafe(18))
        self.cfg.setdefault("port", DEFAULT_PORT)
        self.cfg.setdefault("auto_download", True)
        if self.cfg.get("update_url") in OLD_UPDATE_URLS + (None, ""):
            self.cfg["update_url"] = DEFAULT_UPDATE_URL
        self._save("config.json", self.cfg, private=True)
        self.state = self._load("state.json", {"loans": {}})
        self.odilo = Odilo(self.cfg.get("odilo_user"), self.cfg.get("odilo_password"))
        self.loans = None           # last list of eBiblio loans (dicts), None = never fetched
        self.holds = None
        self.loans_error = None
        self.loans_time = 0
        self._records = {}
        self.app_version = None     # set by the Android app: versionName, install time (s)
        self.app_installed = None
        self.update = None          # last update check, see check_update()
        self._jobs = queue.Queue()
        self._queued = set()
        threading.Thread(target=self._worker, daemon=True).start()
        threading.Thread(target=self._background, daemon=True).start()

    # ------------------------------------------------------------------ storage

    def _load(self, name, default):
        try:
            with open(os.path.join(self.dir, name), encoding="utf-8") as f:
                return json.load(f)
        except (FileNotFoundError, ValueError):
            return default

    def _save(self, name, obj, private=False):
        path = os.path.join(self.dir, name)
        tmp = path + ".tmp"
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600 if private else 0o644)
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(obj, f, indent=1, ensure_ascii=False)
        os.replace(tmp, path)

    def save_state(self):
        with self._lock:
            self._save("state.json", self.state)

    # ------------------------------------------------------------------ settings

    @property
    def token(self):
        return self.cfg["token"]

    @property
    def port(self):
        return int(self.cfg["port"])

    def set_odilo_login(self, user, password):
        test = Odilo(user, password)
        patron = test.login()               # raises OdiloError if wrong
        with self._lock:
            self.cfg["odilo_user"], self.cfg["odilo_password"] = user, password
            self._save("config.json", self.cfg, private=True)
            self.odilo = test
            self.loans = None
        self.refresh_async()
        return patron.get("name") or patron.get("firstName") or user

    def set_option(self, key, value):
        with self._lock:
            self.cfg[key] = value
            self._save("config.json", self.cfg, private=True)

    def saw_phone_language(self, lang):
        """The language the phone's pages are shown in; the Kobo's messages follow it."""
        if lang in ("ca", "en") and self.cfg.get("seen_lang") != lang:
            self.set_option("seen_lang", lang)

    def kobo_lang(self):
        pref = self.cfg.get("ui_lang", "auto")
        return pref if pref in ("ca", "en") else self.cfg.get("seen_lang") or "en"

    def kobo_file(self, name):
        """Current text of one of the Kobo's files (the sync script updates itself from these),
        or None. The pairing secret and the address list are not served here."""
        files = kobo.kobo_files(self.token, self.lan_urls(), self.port, kobo.KOBO_FOLDER, self.kobo_lang())
        return files.get({"sync.sh": ".adds/ebiblio/sync.sh", "nm.template": ".adds/ebiblio/nm.template"}.get(name))

    def set_token(self, token):
        """Use the Kobo pairing secret (pairing code) of another phone or of the laptop, so
        both serve the same Kobo. Raises ValueError if it doesn't look like one."""
        token = (token or "").strip()
        if not re.fullmatch(r"[A-Za-z0-9_-]{16,64}", token):
            raise ValueError("That isn't a pairing code.")
        self.set_option("token", token)

    def logged_in(self):
        return bool(self.cfg.get("odilo_user"))

    def account(self):
        return F.account_info(self.account_dir)

    def import_account(self, data):
        user = F.import_account_zip(data, self.account_dir)
        self.refresh_async()        # loans fetched with another account get downloaded again
        return user

    def activate_account(self, email, password):
        user = F.activate(self.account_dir, email, password)
        self.refresh_async()
        return user

    def licensed_elsewhere(self, path, me=None):
        """True if the book's DRM license is for another Adobe/ByteBooks account than this
        hub's: the Kobo (authorized with this hub's account) can't open it."""
        me = me or self.account()[2]
        u = B.read_book_info(path)["user"]
        return bool(u and me and u != me)

    def import_bundle(self, data):
        """ZIP from `ebk phone-export`: ADEPT account files plus kobo-token.txt."""
        import io
        import zipfile
        user = self.import_account(data)
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            for n in z.namelist():
                if n.rsplit("/", 1)[-1] == "kobo-token.txt":
                    self.set_token(z.read(n).decode().strip())
        return user

    # ------------------------------------------------------------------ catalogue

    def record(self, record_id):
        r = self._records.get(record_id)
        if r is None:
            r = self.odilo.record(record_id)
            self._records[record_id] = r
        return r

    def search(self, q, offset=0, limit=10, **filters):
        """See Odilo.search: {"total", "records", "facets"}."""
        res = self.odilo.search(q, offset, limit, **filters)
        for r in res["records"]:
            self._records.setdefault(r["id"], r)
        return res

    def cover_bytes(self, url):
        """(bytes, content type) of a cover image, kept in covers/ once downloaded, or (None, None).
        Some cover servers label JPEGs as application/octet-stream, so the type comes from the
        image's own first bytes."""
        import hashlib
        import urllib.request
        folder = os.path.join(self.dir, "covers")
        path = os.path.join(folder, hashlib.sha1(url.encode("utf-8")).hexdigest()[:20])
        try:
            with open(path, "rb") as f:
                data = f.read()
        except OSError:
            data = None
        if data is None:
            try:
                req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
                with urllib.request.urlopen(req, timeout=15) as r:
                    data = r.read(3_000_000)
            except Exception:
                return None, None
            if image_type(data) is None:
                return None, None
            os.makedirs(folder, exist_ok=True)
            with open(path + ".tmp", "wb") as f:
                f.write(data)
            os.replace(path + ".tmp", path)
            self._prune_covers(folder)
        ctype = image_type(data)
        return (data, ctype) if ctype else (None, None)

    @staticmethod
    def _prune_covers(folder, keep=800):
        try:
            files = [os.path.join(folder, f) for f in os.listdir(folder)]
            if len(files) > keep:
                for f in sorted(files, key=os.path.getmtime)[:len(files) - keep]:
                    os.remove(f)
        except OSError:
            pass

    def cover_for_file(self, file_name):
        """Cover URL of a downloaded book, from the loan it came from ("" if unknown)."""
        for st in self.state["loans"].values():
            if st.get("file") == file_name and st.get("record"):
                try:
                    return self.record(st["record"])["cover"]
                except Exception:
                    return ""
        return ""

    def new_arrivals(self, n=12):
        """Newest ebooks that can be borrowed right now (for the home page; cached an hour)."""
        cached = getattr(self, "_new_cache", None)
        if cached and time.time() - cached[0] < 3600:
            return cached[1]
        recs = self.search("", 0, n, available=True, order="fechaModifica_dt:desc")["records"]
        self._new_cache = (time.time(), recs)
        return recs

    # ------------------------------------------------------------------ app updates

    def set_update_url(self, url):
        url = (url or "").strip() or DEFAULT_UPDATE_URL
        if not url.startswith(("https://", "http://")):
            raise ValueError("The update address must start with https://")
        with self._lock:
            self.cfg["update_url"] = url
            self._save("config.json", self.cfg, private=True)
            self.update = None
        return url

    def check_update(self):
        """Look at the APK on the update address without downloading it: {"time", "ok",
        "modified" (epoch s or None), "size", "newer" (bool or None), "error"}."""
        import email.utils
        import urllib.request
        res = {"time": time.time(), "ok": False, "modified": None, "size": None, "newer": None, "error": None}
        try:
            req = urllib.request.Request(self.cfg["update_url"], method="HEAD",
                                         headers={"User-Agent": "eBiblio-Kobo-app"})
            with urllib.request.urlopen(req, timeout=15) as r:
                lm = r.headers.get("Last-Modified")
                res["size"] = int(r.headers.get("Content-Length") or 0) or None
                if lm:
                    res["modified"] = email.utils.parsedate_to_datetime(lm).timestamp()
            res["ok"] = True
            if res["modified"] and self.app_installed:
                # Published after this copy was installed (a minute of slack for clocks).
                res["newer"] = res["modified"] > self.app_installed + 60
        except Exception as e:
            res["error"] = str(e)[:200]
        self.update = res
        return res

    def borrow(self, record_id):
        self.odilo.checkout(record_id)
        self._records.pop(record_id, None)
        self.refresh()
        return self.record(record_id)["title"]

    def reserve(self, record_id):
        self.odilo.hold(record_id)
        self._records.pop(record_id, None)
        self.refresh()
        return self.record(record_id)["title"]

    def cancel_hold(self, hold_id):
        self.odilo.cancel_hold(hold_id)
        self.refresh()

    def renew(self, checkout_id):
        self.odilo.renew(checkout_id)
        self.refresh()

    def loan_file(self, checkout_id):
        """Path of a loan's downloaded book, or None."""
        st = self.state["loans"].get(str(checkout_id), {})
        path = os.path.join(self.books_dir, st["file"]) if st.get("file") else None
        return path if path and os.path.exists(path) else None

    def return_loan(self, checkout_id):
        """Return a loan before it ends. A downloaded one is returned through Adobe first (eBiblio
        doesn't take back a downloaded book itself), then eBiblio is asked as well."""
        path = self.loan_file(checkout_id)
        adobe_ok, adobe_msg = None, None
        if path:
            adobe_ok, adobe_msg = F.return_loan(self.account_dir, path)
            log("Adobe loan return of %s: %s %s" % (os.path.basename(path), adobe_ok, adobe_msg or ""))
        try:
            self.odilo.return_checkout(checkout_id)
        except OdiloError as e:
            if not adobe_ok:
                raise OdiloError("%s%s" % (e, " (Adobe: %s)" % adobe_msg if adobe_msg else ""), e.status, e.code)
        self._forget(checkout_id)
        self.refresh()

    def reading_url(self, checkout_id):
        for c in self.loans or []:
            if str(c.get("id")) == str(checkout_id):
                return self.odilo.reading_url(c)
        raise OdiloError("This loan can't be read online.")

    # ------------------------------------------------------------------ loans

    def refresh_async(self):
        threading.Thread(target=self.refresh, daemon=True).start()

    def refresh(self):
        """Fetch the loans from eBiblio and queue the new ones for download."""
        if not self.logged_in():
            return
        try:
            loans = self.odilo.checkouts()
            try:
                holds = self.odilo.holds()
            except OdiloError:
                holds = []
        except Exception as e:
            self.loans_error = str(e)
            log("Couldn't fetch loans: %s" % e)
            return
        with self._lock:
            self.loans, self.holds, self.loans_error, self.loans_time = loans, holds, None, time.time()
            current = {str(c.get("id")) for c in loans}
            for cid in list(self.state["loans"]):
                if cid not in current:      # returned or ended on eBiblio
                    self._forget(cid)
        me = self.account()[2]
        for c in loans:
            st = self.state["loans"].get(str(c.get("id")), {})
            if (st.get("status") == "ready" and st.get("file") and me
                    and self.licensed_elsewhere(os.path.join(self.books_dir, st["file"]), me)):
                # Downloaded with the account the app had before: get it again with this one.
                log("%s is licensed to another account; downloading it again" % st["file"])
                st.pop("status", None)
                if not self.cfg.get("auto_download"):
                    st.update(status="error", error="It was downloaded with your previous Adobe/"
                              "ByteBooks ID, so the Kobo can't open it. Tap Retry to get it again.")
            if self.cfg.get("auto_download") and st.get("status") not in ("ready", "error", "skipped"):
                self.queue_loan(c)
        self._fetch_missing_loan_token(loans)

    def _fetch_missing_loan_token(self, loans):
        """Loans downloaded before the app kept loan tokens have none, and the Kobo can't open
        them without it. Downloading one of them again brings a token from its library server
        that covers all of that server's current loans. Each loan is tried once."""
        if self._queued:            # a download is on its way, and it brings a fresh token
            return
        covered = F.loans_with_token(self.account_dir)
        for c in loans:
            cid = str(c.get("id"))
            st = self.state["loans"].get(cid, {})
            if st.get("status") != "ready" or not st.get("file") or st.get("token_tried"):
                continue
            info = B.read_book_info(os.path.join(self.books_dir, st["file"]))
            if info["loan_id"] and info["until"] and info["loan_id"] not in covered:
                log("%s has no loan token yet; downloading it again to get one" % st["file"])
                st["token_tried"] = True
                st.pop("status", None)
                self.save_state()
                self.queue_loan(c)
                return

    def reader_loan_data(self):
        return F.reader_loan_data(self.account_dir)

    def queue_loan(self, checkout):
        cid = str(checkout.get("id"))
        with self._lock:
            if cid in self._queued:
                return
            self._queued.add(cid)
            self.state["loans"].setdefault(cid, {})["status"] = "working"
        self._jobs.put(checkout)

    def retry(self, checkout_id):
        for c in self.loans or []:
            if str(c.get("id")) == checkout_id:
                self.state["loans"].get(checkout_id, {}).pop("status", None)
                self.queue_loan(c)

    def _forget(self, cid):
        st = self.state["loans"].pop(cid, None)
        if st and st.get("file"):
            try:
                os.remove(os.path.join(self.books_dir, st["file"]))
                log("Removed %s" % st["file"])
            except FileNotFoundError:
                pass
        self.save_state()

    def loan_title(self, c):
        if c.get("title"):
            return c["title"], c.get("author") or ""
        try:
            r = self.record(c.get("recordId"))
            return r["title"], r["author"]
        except Exception:
            return "Book %s" % c.get("recordId"), ""

    def loan_end(self, c):
        """End of an eBiblio loan as an aware datetime (the API gives epoch millis or ISO text)."""
        v = c.get("endTime") or c.get("endDate") or c.get("end")
        if isinstance(v, (int, float)):
            return datetime.fromtimestamp(v / 1000 if v > 1e11 else v, timezone.utc)
        if isinstance(v, str):
            return B.parse_time(v)
        return None

    def _worker(self):
        while True:
            c = self._jobs.get()
            cid = str(c.get("id"))
            try:
                self._download(c)
            except Exception as e:
                traceback.print_exc()
                with self._lock:
                    self.state["loans"].setdefault(cid, {}).update(status="error", error=str(e)[:300])
                    self.save_state()
            finally:
                with self._lock:
                    self._queued.discard(cid)

    def _download(self, c):
        cid = str(c.get("id"))
        title, author = self.loan_title(c)
        try:
            formats = self.record(c.get("recordId")).get("formats") or []
        except Exception:
            formats = []
        if formats and "ACSM" not in formats:
            with self._lock:
                self.state["loans"][cid] = {"status": "skipped", "title": title,
                                            "error": "No e-reader download for this book (read online only)."}
                self.save_state()
            return
        log("Downloading loan %s: %s" % (cid, title))
        old = self.state["loans"].get(cid, {}).get("file")
        old = old and os.path.join(self.books_dir, old)
        try:
            path = self.add_acsm(self.odilo.acsm(c), title, author)
        except Exception as e:
            if old and os.path.exists(old) and self.licensed_elsewhere(old):
                raise RuntimeError("%s. This loan was downloaded with your previous Adobe/ByteBooks "
                                   "ID and the library won't send it to the new one: return it and "
                                   "borrow it again." % e)
            raise
        if old and os.path.abspath(old) != os.path.abspath(path):
            try:
                os.remove(old)      # the copy licensed to the previous account
                log("Removed %s" % os.path.basename(old))
            except FileNotFoundError:
                pass
        with self._lock:
            self.state["loans"][cid] = {"status": "ready", "file": os.path.basename(path),
                                        "title": title, "record": c.get("recordId")}
            self.save_state()

    def add_acsm(self, acsm_bytes, title=None, author=None):
        """Fulfil an .acsm into books/. Returns the book's path."""
        tmp = F.fulfil(acsm_bytes, self.account_dir, self.books_dir)
        info = B.read_book_info(tmp)
        base = B.safe_name(" - ".join(x for x in (info["author"] or author, info["title"] or title) if x))
        ext = os.path.splitext(tmp)[1]
        dest = os.path.join(self.books_dir, base + ext)
        n = 2
        while os.path.exists(dest):
            # Same loan and same account: replace it. A copy for another account keeps its
            # name, so this one gets a new name and the Kobo swaps the files on its next sync.
            prev = B.read_book_info(dest)
            if info["loan_id"] and prev["loan_id"] == info["loan_id"] and prev["user"] == info["user"]:
                break
            dest = os.path.join(self.books_dir, "%s (%d)%s" % (base, n, ext))
            n += 1
        shutil.move(tmp, dest)
        log("Ready for the Kobo: %s (%s)" % (os.path.basename(dest), B.human_left(B.read_book_info(dest))))
        return dest

    # ------------------------------------------------------------------ Kobo

    # ------------------------------------------------------------------ documents
    #
    # PDFs and EPUBs shared to the app from the phone. Unlike loans they don't expire: the Kobo
    # gets each one once (into eBiblio/Documents/), keeps it until you delete it there, and the
    # phone drops its copy DOC_KEEP_DAYS after the Kobo got it.

    def add_document(self, src_path, name):
        """Take over the file at src_path (moved, not copied) as a document for the Kobo.
        Returns its entry. Raises ValueError if it isn't a PDF or an EPUB."""
        import hashlib
        with open(src_path, "rb") as f:
            head = f.read(64)
        ext = document_type(head)
        if not ext:
            os.remove(src_path)
            raise ValueError("Only PDF and EPUB files can be sent to the Kobo.")
        h = hashlib.sha1()
        with open(src_path, "rb") as f:
            for chunk in iter(lambda: f.read(1 << 20), b""):
                h.update(chunk)
        did = h.hexdigest()[:16]
        base = os.path.splitext(os.path.basename(name or ""))[0]
        name = B.safe_name(base or "Document", 100) + "." + ext
        with self._lock:
            docs = self.state.setdefault("docs", {})
            if did in docs and os.path.exists(os.path.join(self.docs_dir, docs[did]["file"])):
                os.remove(src_path)             # the same file again
                return dict(docs[did], id=did)
            dest = did + "." + ext
            shutil.move(src_path, os.path.join(self.docs_dir, dest))
            docs[did] = {"name": name, "file": dest, "size": os.path.getsize(os.path.join(self.docs_dir, dest)),
                         "added": time.time(), "delivered": None}
            self.save_state()
            log("Document for the Kobo: %s" % name)
            return dict(docs[did], id=did)

    def documents(self):
        docs = self.state.get("docs", {})
        out = [dict(d, id=k) for k, d in docs.items() if os.path.exists(os.path.join(self.docs_dir, d["file"]))]
        return sorted(out, key=lambda d: -d["added"])

    def document_path(self, did):
        d = self.state.get("docs", {}).get(did)
        return os.path.join(self.docs_dir, d["file"]) if d else None

    def remove_document(self, did):
        with self._lock:
            d = self.state.get("docs", {}).pop(did, None)
            self.save_state()
        if d:
            try:
                os.remove(os.path.join(self.docs_dir, d["file"]))
            except FileNotFoundError:
                pass
        return d

    def document_delivered(self, did):
        with self._lock:
            d = self.state.get("docs", {}).get(did)
            if d and not d.get("delivered"):
                d["delivered"] = time.time()
                self.save_state()
                log("The Kobo got %s" % d["name"])

    def docs_manifest(self):
        """Like manifest(), for the documents: id, size, name. The Kobo skips the ones it got."""
        lines = [kobo.MAGIC] + ["%s\t%d\t%s" % (d["id"], d["size"], d["name"]) for d in reversed(self.documents())]
        return "\n".join(lines) + "\n"

    def _prune_documents(self):
        for d in self.documents():
            if d.get("delivered") and time.time() - d["delivered"] > DOC_KEEP_DAYS * 86400:
                self.remove_document(d["id"])
                log("Removed %s from the phone (the Kobo has it)" % d["name"])

    def kobo_books(self):
        """Books to put on the Kobo: not expired, and licensed to this hub's account (the
        Kobo has the same one); a copy for another account would only say "not authorized"."""
        me = self.account()[2]
        return [b for b in B.library_books(self.books_dir)
                if not B.is_expired(b) and not (me and b["user"] and b["user"] != me)]

    def manifest(self):
        return manifest(self.kobo_books())

    def kobo_setup_zip(self):
        """ZIP to unpack at the root of the Kobo's drive: NickelMenu, the sync script and the
        pairing secret. Contains the secret, so it is only served behind the token."""
        return kobo.setup_zip(self.token, self.lan_urls(), self.port, kobo.KOBO_FOLDER,
                              kobo.nickelmenu(self.dir), self.kobo_lang())

    def kobo_account_check(self, activation_xml):
        """Compare the Kobo's .adobe-digital-editions/activation.xml (bytes, or None if it has
        none) with this hub's account. Returns (ok, message)."""
        import xml.etree.ElementTree as ET
        kuser = kname = None
        if activation_xml:
            try:
                cred = ET.fromstring(activation_xml).find(F.ADEPT + "credentials")
                if cred is not None:
                    kuser, kname = cred.findtext(F.ADEPT + "user"), cred.findtext(F.ADEPT + "username")
            except ET.ParseError:
                pass
        return self.check_kobo_ids(kuser, kname)

    def check_kobo_ids(self, kuser, kname=None, lang="en"):
        """(ok, message): is the Kobo's account (user UUID, user name) the same as this hub's?"""
        act, name, user = self.account()
        t = lambda text, *a: i18n.tr(lang, text, *a)
        if not kuser:
            return False, t("The Kobo has no Adobe/ByteBooks ID, so it can't open eBiblio books yet. "
                            "Authorizing it needs a computer once (Adobe Digital Editions, or Calibre's "
                            "ACSM Input plugin) with the same ByteBooks ID as the phone.")
        if not act:
            return False, t("The Kobo is authorized as %s. Sign the phone app in (Settings) with that same "
                            "ID; for an old Adobe ID, a ByteBooks ID with the same email.", kname or kuser)
        if kuser == user:
            return True, t("The Kobo and the phone use the same account (%s): eBiblio books will open.",
                           name or user)
        return False, t("The Kobo is authorized as %s, but the phone app uses %s: eBiblio books won't open "
                        "on the Kobo. Sign the app in with the Kobo's ID; for an old Adobe ID, a ByteBooks "
                        "ID with the same email.", kname or kuser, name or user)

    def report_kobo_id(self, kuser, kname):
        """Called by the Kobo's sync with its account (no keys). Remembers it for Settings."""
        with self._lock:
            self.state["kobo"] = {"user": kuser or None, "name": kname or None, "time": time.time()}
        self.save_state()
        return self.check_kobo_ids(kuser, kname, self.kobo_lang())

    def last_kobo_check(self, lang="en"):
        """(time, ok, message) from the last sync, or None if the Kobo never reported."""
        k = self.state.get("kobo")
        if not k:
            return None
        ok, msg = self.check_kobo_ids(k.get("user"), k.get("name"), lang)
        return k.get("time"), ok, msg

    def lan_urls(self):
        ips = []
        try:
            s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            s.connect(("10.255.255.255", 1))        # no packet is sent; picks the LAN interface
            ips.append(s.getsockname()[0])
            s.close()
        except OSError:
            pass
        try:
            out = subprocess.run(["ip", "-4", "-o", "addr", "show", "scope", "global"],
                                 capture_output=True, text=True, timeout=3).stdout
            for line in out.splitlines():
                p = line.split()
                if p[1].startswith(("wl", "en", "eth")):
                    ip = p[3].split("/")[0]
                    if ip not in ips:
                        ips.append(ip)
        except Exception:
            pass
        return ["http://%s:%d/%s" % (ip, self.port, self.token) for ip in ips]

    # ------------------------------------------------------------------ background

    def _background(self):
        time.sleep(2)
        while True:
            try:
                for f in B.prune_expired(self.books_dir):
                    log("Loan ended, removed %s" % f)
                self._prune_documents()
                self.refresh()
                if self.app_installed and (not self.update or
                                           time.time() - self.update["time"] > UPDATE_CHECK_SECONDS):
                    self.check_update()
            except Exception:
                traceback.print_exc()
            time.sleep(REFRESH_SECONDS)
