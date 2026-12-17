"""eBiblio -> Kobo: turn library .acsm loans into books on the Kobo with no manual steps.

Runs inside Calibre's Python (via the `ebk` wrapper, i.e. `calibre-debug -e`), so it can
reuse the ACSM Input plugin (>= 0.1.1, ByteBooks) for Adobe/ByteBooks fulfilment and share
its account and its list of loans with the Calibre GUI.

Books keep their DRM. The Kobo must be authorized with the same ByteBooks ID as the plugin
(`ebk doctor` checks this); it then opens the books and enforces the loan period itself.

Books reach the Kobo by USB (copied as soon as it is plugged in) or over Wi-Fi: `ebk watch`
also serves the loans on the local network, and the Kobo gets an "eBiblio" NickelMenu item
that downloads new loans, deletes ended ones and refreshes the library.

Commands:
  ebk add FILE.acsm...   fulfil ACSM files now
  ebk watch              daemon: fulfil new .acsm in Downloads, sync the Kobo by USB, serve it over Wi-Fi
  ebk sync [--eject]     copy new loans to the plugged-in Kobo, delete ended ones
  ebk list               loans, days left, whether they are on the Kobo
  ebk return N           return loan N (from `ebk list`) early and delete its files
  ebk forget N           delete loan N's files without returning it
  ebk kobo-install       set up Wi-Fi sync on the plugged-in Kobo (installs NickelMenu if needed)
  ebk phone-export       hand over to the phone app: ZIP with the ByteBooks account + Kobo pairing
  ebk doctor             check plugin, account, Kobo authorization and Wi-Fi sync
"""

import hashlib
import http.server
import json
import os
import re
import secrets
import shutil
import socket
import subprocess
import sys
import tarfile
import threading
import time
import traceback
import urllib.request
import zipfile
from datetime import datetime, timezone
from xml.etree import ElementTree as ET

APP = "ebiblio-kobo"
ADEPT = "{http://ns.adobe.com/adept}"
DC = "{http://purl.org/dc/elements/1.1/}"

DATA_DIR = os.path.join(os.environ.get("XDG_DATA_HOME", os.path.expanduser("~/.local/share")), APP)
CONFIG_DIR = os.path.join(os.environ.get("XDG_CONFIG_HOME", os.path.expanduser("~/.config")), APP)
CONFIG_FILE = os.path.join(CONFIG_DIR, "config.json")
TOKEN_FILE = os.path.join(CONFIG_DIR, "token")
LIBRARY = os.path.join(DATA_DIR, "books")
ACSM_ARCHIVE = os.path.join(DATA_DIR, "acsm")
ACSM_FAILED = os.path.join(DATA_DIR, "acsm-failed")

NICKELMENU_URL = "https://github.com/pgaskin/NickelMenu/releases/download/v0.6.0/KoboRoot.tgz"
sys.path.insert(0, os.path.join(os.path.dirname(os.path.realpath(__file__)), "core"))
from ebiblio import kobo                                     # noqa: E402  (shared with the phone app)
from ebiblio.kobo import MAGIC as MANIFEST_MAGIC, book_id   # noqa: E402


def xdg_download_dir():
    try:
        out = subprocess.run(["xdg-user-dir", "DOWNLOAD"], capture_output=True, text=True, timeout=5).stdout.strip()
        if out and os.path.isdir(out):
            return out
    except Exception:
        pass
    return os.path.expanduser("~/Downloads")


DEFAULTS = {
    "downloads_dir": None,          # None = XDG download dir
    "kobo_folder": "eBiblio",       # folder on the Kobo that this tool manages
    "auto_eject": False,            # eject the Kobo after a USB sync that copied books
    "archive_acsm": True,           # keep processed .acsm files (else delete them)
    "poll_seconds": 2,
    "wireless": True,               # serve loans to the Kobo over Wi-Fi
    "port": 8765,
    "server_hosts": None,           # None = this computer's LAN addresses and host name
    "phone_hub": False,             # the phone app serves the Kobo; this computer only does setup
}


def load_config():
    cfg = dict(DEFAULTS)
    try:
        with open(CONFIG_FILE) as f:
            cfg.update(json.load(f))
    except FileNotFoundError:
        pass
    if not cfg["downloads_dir"]:
        cfg["downloads_dir"] = xdg_download_dir()
    cfg["downloads_dir"] = os.path.expanduser(cfg["downloads_dir"])
    return cfg


def token():
    """Secret path prefix, so only the Kobo (which got it over USB) can list the loans."""
    try:
        with open(TOKEN_FILE) as f:
            t = f.read().strip()
            if t:
                return t
    except FileNotFoundError:
        pass
    os.makedirs(CONFIG_DIR, exist_ok=True)
    t = secrets.token_urlsafe(18)
    fd = os.open(TOKEN_FILE, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        f.write(t + "\n")
    return t


def log(msg):
    print(time.strftime("%H:%M:%S"), msg, flush=True)


def notify(summary, body="", actions=None, urgency="normal"):
    """Desktop notification. With actions, blocks until clicked/dismissed; returns the action name."""
    cmd = ["notify-send", "-a", "eBiblio → Kobo", "-i", "ebook-reader", "-u", urgency, summary, body]
    for name, label in (actions or {}).items():
        cmd += ["-A", "%s=%s" % (name, label)]
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=None if actions else 10)
        return r.stdout.strip() or None
    except Exception:
        return None


# --------------------------------------------------------------------------- book metadata

def read_book_info(path):
    """Title, author, loan expiry, owner UUID and loan ID from a fulfilled (DRM) EPUB."""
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
                c = ET.fromstring(z.read("META-INF/container.xml"))
                rf = c.find(".//{urn:oasis:names:tc:opendocument:xmlns:container}rootfile")
                if rf is not None:
                    opf = rf.get("full-path")
            if opf and opf in names:
                o = ET.fromstring(z.read(opf))
                info["title"] = (o.findtext(".//" + DC + "title") or "").strip() or None
                info["author"] = (o.findtext(".//" + DC + "creator") or "").strip() or None
    except Exception as e:
        log("Could not read %s: %s" % (path, e))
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


def library_books():
    if not os.path.isdir(LIBRARY):
        return []
    books = [read_book_info(os.path.join(LIBRARY, f))
             for f in sorted(os.listdir(LIBRARY)) if f.lower().endswith((".epub", ".pdf"))]
    return sorted(books, key=lambda b: b.get("until") or "9999")


def current_books():
    return [b for b in library_books() if not is_expired(b)]


def prune_expired():
    """Delete expired loans from the library. Returns their file names."""
    gone = []
    for b in library_books():
        if is_expired(b):
            os.remove(b["path"])
            gone.append(b["file"])
            log("Expired, removed from library: %s" % b["file"])
    return gone


# --------------------------------------------------------------------------- ACSM Input plugin

_plugin = None


class PluginMissing(RuntimeError):
    pass


def plugin():
    """The initialized ACSM Input plugin (Calibre has already set its account path)."""
    global _plugin
    if _plugin is None:
        from calibre.customize.ui import find_plugin
        p = find_plugin("ACSM Input")
        if p is None:
            raise PluginMissing("The Calibre plugin 'ACSM Input' (v0.1.1 or newer) is not installed.")
        _plugin = p
    return _plugin


def plugin_mod(name):
    plugin()
    import importlib
    return importlib.import_module("calibre_plugins.deacsm." + name)


def plugin_account():
    """(activated, username or None, user UUID) of the plugin's account."""
    path = plugin_mod("libadobe").get_activation_xml_path()
    try:
        x = ET.parse(path).getroot()
    except Exception:
        return False, None, None
    cred = x.find(ADEPT + "credentials")
    if cred is None or x.find(ADEPT + "activationToken") is None:
        return False, None, None
    return True, cred.findtext(ADEPT + "username"), cred.findtext(ADEPT + "user")


def fulfil(acsm_path):
    """Fulfil one ACSM into the library. Returns the book info or raises RuntimeError."""
    from calibre.utils.lock import SingleInstance
    p = plugin()
    activated, username, _ = plugin_account()
    if not activated:
        raise RuntimeError("ACSM Input has no account. Link your ByteBooks ID in its Calibre settings.")
    if not username:
        log("Warning: the plugin uses an anonymous authorization; a Kobo cannot read these books.")
    if not p.ADE_sanity_check():
        raise RuntimeError("ACSM Input's authorization is broken (see `ebk doctor`).")

    fulfill = plugin_mod("libadobeFulfill").fulfill
    prefs = plugin_mod("prefs").ACSMInput_Prefs()

    # Same lock the plugin takes in Calibre, so a GUI import can't run at the same time.
    deadline = time.time() + 120
    while True:
        with SingleInstance("__acsm_plugin_execute_run_acsm_file") as si:
            if si:
                ok, reply = fulfill(acsm_path, prefs["notify_fulfillment"])
                if not ok:
                    raise RuntimeError("Fulfilment failed: %s" % str(reply)[:500])
                tmp = p.download(reply)
                break
        if time.time() > deadline:
            raise RuntimeError("Timed out waiting for Calibre to finish another ACSM import.")
        time.sleep(0.5)
    if not tmp:
        raise RuntimeError("The book download failed (see log).")

    info = read_book_info(tmp)
    ext = os.path.splitext(tmp)[1]
    base = safe_name(" - ".join(x for x in (info["author"], info["title"]) if x) or
                     os.path.splitext(os.path.basename(acsm_path))[0])
    os.makedirs(LIBRARY, exist_ok=True)
    dest = os.path.join(LIBRARY, base + ext)
    n = 2
    while os.path.exists(dest):
        old = read_book_info(dest)
        if info["loan_id"] and old["loan_id"] == info["loan_id"]:
            break           # same loan downloaded again: replace
        dest = os.path.join(LIBRARY, "%s (%d)%s" % (base, n, ext))
        n += 1
    shutil.move(tmp, dest)
    return read_book_info(dest)


def process_acsm(path, cfg):
    name = os.path.basename(path)
    log("Fulfilling %s" % name)
    try:
        info = fulfil(path)
    except PluginMissing as e:
        log(str(e))
        notify("eBiblio: plugin missing", str(e), urgency="critical")
        return None
    except Exception as e:
        traceback.print_exc()
        os.makedirs(ACSM_FAILED, exist_ok=True)
        try:
            shutil.move(path, os.path.join(ACSM_FAILED, name))
        except OSError:
            pass
        notify("eBiblio: could not get “%s”" % name, "%s\nThe .acsm was moved to %s" % (e, ACSM_FAILED),
               urgency="critical")
        return None
    if cfg["archive_acsm"]:
        os.makedirs(ACSM_ARCHIVE, exist_ok=True)
        shutil.move(path, os.path.join(ACSM_ARCHIVE, name))
    else:
        os.remove(path)
    log("Got %s (%s)" % (info["file"], human_left(info)))
    return info


# --------------------------------------------------------------------------- Kobo over USB

def find_kobo():
    """(mount point, block device) of a mounted Kobo, or (None, None)."""
    try:
        with open("/proc/mounts") as f:
            for line in f:
                dev, mnt = line.split()[:2]
                mnt = mnt.encode().decode("unicode_escape")
                if dev.startswith("/dev/") and os.path.isfile(os.path.join(mnt, ".kobo", "KoboReader.sqlite")):
                    return mnt, dev
    except OSError:
        pass
    return None, None


def kobo_adobe(mnt):
    """(found, username, user UUID) of the Kobo's Adobe/ByteBooks activation."""
    path = os.path.join(mnt, ".adobe-digital-editions", "activation.xml")
    try:
        x = ET.parse(path).getroot()
    except Exception:
        return os.path.isdir(os.path.dirname(path)), None, None
    cred = x.find(ADEPT + "credentials")
    if cred is None:
        return True, None, None
    return True, cred.findtext(ADEPT + "username"), cred.findtext(ADEPT + "user")


def kobo_adds(mnt):
    return os.path.join(mnt, ".adds", "ebiblio")


def read_delivered(mnt):
    """Books already delivered to this Kobo (by USB or Wi-Fi); kept on the Kobo itself."""
    try:
        with open(os.path.join(kobo_adds(mnt), "delivered.lst"), encoding="utf-8") as f:
            return [l.rstrip("\n") for l in f if l.strip()]
    except FileNotFoundError:
        return []


def write_delivered(mnt, names):
    os.makedirs(kobo_adds(mnt), exist_ok=True)
    with open(os.path.join(kobo_adds(mnt), "delivered.lst"), "w", encoding="utf-8", newline="\n") as f:
        f.writelines(n + "\n" for n in names)


def eject(dev):
    r = subprocess.run(["udisksctl", "unmount", "-b", dev], capture_output=True, text=True)
    if r.returncode != 0:
        return False, r.stderr.strip()
    subprocess.run(["udisksctl", "power-off", "-b", dev], capture_output=True, text=True)
    return True, ""


def kobo_paired_elsewhere(mnt):
    """True if the Kobo's sync files carry another hub's secret (e.g. the phone app's)."""
    try:
        with open(os.path.join(kobo_adds(mnt), "ebiblio.conf"), encoding="utf-8") as f:
            m = re.search(r"^TOKEN=(\S+)", f.read(), re.M)
    except FileNotFoundError:
        return False
    return bool(m) and m.group(1) != token()


def sync(cfg, do_eject=None, interactive=False):
    mnt, dev = find_kobo()
    if not mnt:
        if interactive:
            print("No Kobo is mounted.")
        return False
    if kobo_paired_elsewhere(mnt):
        # Set up by the phone app (its own pairing secret): the phone manages the books and the
        # Kobo's sync files, so don't delete its books or overwrite its pairing.
        if interactive:
            print("This Kobo is paired with the phone app, which manages its books; not touching it.")
        return True
    if cfg.get("phone_hub"):
        # The phone app manages the Kobo's books; only keep the Kobo's sync files up to date.
        write_kobo_files(mnt, cfg)
        if interactive:
            print("The phone app manages the Kobo's books (phone_hub); updated the Kobo's sync files only.")
        return True
    target = os.path.join(mnt, cfg["kobo_folder"])
    os.makedirs(target, exist_ok=True)
    prune_expired()
    if cfg["wireless"]:
        try:
            write_kobo_files(mnt, cfg)
        except Exception:
            traceback.print_exc()

    books = {b["file"]: b for b in current_books()}
    delivered = read_delivered(mnt)
    copied, removed = [], []

    for name in sorted(os.listdir(target)):
        p = os.path.join(target, name)
        if os.path.isfile(p) and not name.startswith(".") and name not in books:
            # Expired, returned, or no longer in the library: the folder is managed by us.
            os.remove(p)
            removed.append(name)
    for name, b in books.items():
        dst = os.path.join(target, name)
        if os.path.exists(dst) or name in delivered:
            continue        # already there, or deleted on the Kobo by the user after delivery
        shutil.copy2(b["path"], dst + ".part")
        os.replace(dst + ".part", dst)
        delivered.append(name)
        copied.append(b)
        log("Copied to Kobo: %s" % name)
    write_delivered(mnt, [n for n in delivered if n in books])
    os.sync()

    if interactive:
        print("Kobo at %s: %d copied, %d removed." % (mnt, len(copied), len(removed)))
    if not copied and not removed:
        return True

    lines = ["+ %s (%s)" % (b["title"] or b["file"], human_left(b)) for b in copied]
    lines += ["− %s" % n for n in removed]
    body = "\n".join(lines[:8]) + ("\n…" if len(lines) > 8 else "")
    want_eject = cfg["auto_eject"] if do_eject is None else do_eject
    if want_eject and copied:
        ok, err = eject(dev)
        notify("Kobo updated and ejected" if ok else "Kobo updated, eject failed", body if ok else err)
        return True
    if interactive:
        print(body)
        return True

    def ask():
        if notify("Kobo updated", body, actions={"eject": "Eject Kobo"}) == "eject":
            ok, err = eject(dev)
            if not ok:
                notify("Could not eject the Kobo", err, urgency="critical")
    threading.Thread(target=ask, daemon=True).start()
    return True


# --------------------------------------------------------------------------- Kobo over Wi-Fi

class Handler(http.server.BaseHTTPRequestHandler):
    prefix = None

    def log_message(self, fmt, *args):
        pass

    def send(self, code, body=b"", ctype="text/plain; charset=utf-8"):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if not self.path.startswith(self.prefix):
            return self.send(404)
        rest = self.path[len(self.prefix):]
        if rest == "manifest":
            log("Kobo at %s asked for the loan list" % self.client_address[0])
            return self.send(200, kobo.manifest(current_books()).encode("utf-8"))
        if rest.startswith("f/"):
            for b in current_books():
                if book_id(b["file"]) == rest[2:]:
                    with open(b["path"], "rb") as f:
                        data = f.read()
                    log("Sending to Kobo over Wi-Fi: %s" % b["file"])
                    return self.send(200, data, "application/octet-stream")
        return self.send(404)


def start_server(cfg):
    Handler.prefix = "/%s/" % token()
    srv = http.server.ThreadingHTTPServer(("0.0.0.0", cfg["port"]), Handler)
    srv.daemon_threads = True
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    log("Serving loans for Wi-Fi sync on port %d" % cfg["port"])
    return srv


def lan_hosts():
    hosts = []
    try:
        out = subprocess.run(["ip", "-4", "-o", "addr", "show", "scope", "global"],
                             capture_output=True, text=True).stdout
        for line in out.splitlines():
            parts = line.split()
            if re.match(r"(wl|en|eth)", parts[1]):          # skip docker, bridges, VPNs
                hosts.append(parts[3].split("/")[0])
    except Exception:
        pass
    hosts.append(socket.gethostname())
    return hosts


def write_kobo_files(mnt, cfg):
    """(Re)write the sync script, pairing secret, server addresses and NickelMenu items."""
    urls = [] if cfg.get("phone_hub") else [
        "http://%s:%d/%s" % (h, cfg["port"], token()) for h in (cfg["server_hosts"] or lan_hosts())]
    kobo.write_kobo_files(mnt, token(), urls, cfg["port"], cfg["kobo_folder"])


def nickelmenu_installed(mnt):
    # NickelMenu creates .adds/nm/doc the first time it runs on the Kobo.
    return os.path.isfile(os.path.join(mnt, ".adds", "nm", "doc"))


def cmd_kobo_install(args, cfg):
    mnt, dev = find_kobo()
    if not mnt:
        print("Plug the Kobo in by USB first.")
        return 1
    write_kobo_files(mnt, cfg)
    print("Wrote the eBiblio sync script and menu item to the Kobo.")
    if nickelmenu_installed(mnt):
        print("NickelMenu is already installed: eject the Kobo and use the new 'eBiblio' menu item.")
        return 0
    pending = os.path.join(mnt, ".kobo", "KoboRoot.tgz")
    if os.path.exists(pending):
        print("A KoboRoot.tgz is already waiting to be installed; eject the Kobo to install it.")
        return 1
    print("Downloading NickelMenu from %s" % NICKELMENU_URL)
    with urllib.request.urlopen(NICKELMENU_URL, timeout=60) as r:
        data = r.read()
    tmp = os.path.join(DATA_DIR, "KoboRoot.tgz")
    os.makedirs(DATA_DIR, exist_ok=True)
    with open(tmp, "wb") as f:
        f.write(data)
    with tarfile.open(tmp) as t:
        members = t.getnames()
    if not any(m.endswith("libnm.so") for m in members):
        print("The download doesn't look like NickelMenu (%s); not installing it." % members[:5])
        return 1
    print("NickelMenu v0.6.0, sha256 %s" % hashlib.sha256(data).hexdigest())
    shutil.copyfile(tmp, pending + ".part")
    os.replace(pending + ".part", pending)
    os.sync()
    print("Copied to the Kobo. Now eject it: it installs NickelMenu and restarts by itself.")
    print("Afterwards there is an 'eBiblio' item in the bottom-right menu (and in My Books' menu).")
    if "--eject" in args:
        ok, err = eject(dev)
        print("Ejected." if ok else "Eject failed: " + err)
    return 0


# --------------------------------------------------------------------------- commands

def cmd_add(args, cfg):
    rc = 0
    for a in args:
        info = process_acsm(os.path.abspath(a), cfg)
        if info:
            print("%s  (%s)" % (info["path"], human_left(info)))
        else:
            rc = 1
    if find_kobo()[0]:
        sync(cfg, interactive=True)
    return rc


def pending_acsm(cfg, seen):
    d = cfg["downloads_dir"]
    try:
        names = os.listdir(d)
    except OSError:
        return []
    out = []
    now = time.time()
    for n in names:
        if not n.lower().endswith(".acsm"):
            continue
        p = os.path.join(d, n)
        try:
            st = os.stat(p)
        except OSError:
            continue
        key = (p, st.st_mtime, st.st_size)
        if st.st_size == 0 or now - st.st_mtime < 1.5 or key in seen:
            continue        # still being written, or already tried
        seen.add(key)
        out.append(p)
    return out


def cmd_watch(args, cfg):
    if cfg.get("phone_hub"):
        log("The phone app is the hub now (phone_hub in %s); nothing to do here." % CONFIG_FILE)
        log("Disable this service: systemctl --user disable --now %s" % APP)
        while True:
            time.sleep(86400)
    log("Watching %s for .acsm files; Kobo folder '%s'." % (cfg["downloads_dir"], cfg["kobo_folder"]))
    if cfg["wireless"]:
        try:
            start_server(cfg)
        except OSError as e:
            log("Wi-Fi sync disabled, can't listen on port %d: %s" % (cfg["port"], e))
    seen, kobo_was, last_prune = set(), None, 0
    while True:
        try:
            got = []
            for p in pending_acsm(cfg, seen):
                info = process_acsm(p, cfg)
                if info:
                    got.append(info)
            mnt, _ = find_kobo()
            if got:
                if mnt:
                    sync(cfg)
                else:
                    how = "Tap eBiblio on the Kobo, or connect it by USB." if cfg["wireless"] \
                        else "Connect the Kobo by USB to copy them."
                    notify("eBiblio: %d book(s) ready" % len(got),
                           "\n".join("%s (%s)" % (b["title"] or b["file"], human_left(b)) for b in got) +
                           "\n" + how)
            elif mnt and mnt != kobo_was:
                sync(cfg)
            kobo_was = mnt
            if time.time() - last_prune > 3600:
                prune_expired()
                last_prune = time.time()
        except Exception:
            traceback.print_exc()
        time.sleep(cfg["poll_seconds"])


def cmd_list(args, cfg):
    mnt, _ = find_kobo()
    books = library_books()
    if not books:
        print("No loans in %s" % LIBRARY)
    for i, b in enumerate(books, 1):
        on = ""
        if mnt:
            on = "  [on Kobo]" if os.path.exists(os.path.join(mnt, cfg["kobo_folder"], b["file"])) else "  [not on Kobo]"
        print("%2d. %s — %s  (%s)%s" % (i, b["title"] or b["file"], b["author"] or "?", human_left(b), on))
    return 0


def pick(args, what):
    books = library_books()
    if len(args) != 1 or not args[0].isdigit() or not 1 <= int(args[0]) <= len(books):
        print("Usage: ebk %s N   (N from `ebk list`)" % what)
        return None
    return books[int(args[0]) - 1]


def after_removal(cfg):
    if find_kobo()[0]:
        sync(cfg, interactive=True)
    else:
        print("It will be deleted from the Kobo at its next sync (Wi-Fi or USB).")


def cmd_return(args, cfg):
    b = pick(args, "return")
    if b is None:
        return 2
    prefs = plugin_mod("prefs").ACSMInput_Prefs()
    rec = next((r for r in prefs["list_of_rented_books"] if r.get("loanID") == b["loan_id"]), None)
    if rec is None:
        print("No return record for this loan (it may have been fulfilled elsewhere).")
        print("Return it on biblioteca.ebiblio.cat instead, then run `ebk forget %s`." % args[0])
        return 1
    ok, msg = plugin_mod("libadobeFulfill").tryReturnBook(rec)
    if not ok:
        print("Return failed: %s" % msg)
        return 1
    prefs.remove_loan(rec["loanID"])
    os.remove(b["path"])
    print("Returned: %s" % (b["title"] or b["file"]))
    after_removal(cfg)
    return 0


def cmd_forget(args, cfg):
    b = pick(args, "forget")
    if b is None:
        return 2
    os.remove(b["path"])
    print("Removed: %s" % (b["title"] or b["file"]))
    after_removal(cfg)
    return 0


def cmd_sync(args, cfg):
    return 0 if sync(cfg, do_eject=True if "--eject" in args else None, interactive=True) else 1


def cmd_doctor(args, cfg):
    good = True

    def report(ok, msg):
        nonlocal good
        good &= bool(ok)
        print(("  ok    " if ok else "  FIX   ") + msg)

    print("Computer:")
    uuid = None
    try:
        p = plugin()
        ver = ".".join(map(str, p.version))
        report(tuple(p.version) >= (0, 1, 1), "ACSM Input plugin v%s (needs ≥ 0.1.1 for ByteBooks)" % ver)
        activated, username, uuid = plugin_account()
        report(activated, "plugin authorized" if activated else "plugin not authorized: Calibre → Preferences → "
               "Plugins → ACSM Input → Customize → Link to Digital Editions account")
        if activated:
            report(bool(username), "account: %s" % (username or "ANONYMOUS (a Kobo can't use it; link a ByteBooks ID)"))
            report(p.ADE_sanity_check(), "authorization usable")
    except PluginMissing as e:
        report(False, str(e) + " Install ACSM_Input_v0.1.1.zip via Calibre → Preferences → Plugins → "
               "Load plugin from file.")
    report(os.path.isdir(cfg["downloads_dir"]), "watching downloads folder %s" % cfg["downloads_dir"])
    r = subprocess.run(["systemctl", "--user", "is-active", APP], capture_output=True, text=True)
    report(r.stdout.strip() == "active", "background service %s: %s" % (APP, r.stdout.strip() or "?"))
    if cfg["wireless"]:
        url = "http://127.0.0.1:%d/%s/manifest" % (cfg["port"], token())
        try:
            with urllib.request.urlopen(url, timeout=3) as resp:
                ok = resp.read().decode().startswith(MANIFEST_MAGIC)
        except Exception:
            ok = False
        report(ok, "Wi-Fi sync server on port %d (addresses: %s)" % (cfg["port"], ", ".join(lan_hosts())))

    print("Kobo:")
    mnt, dev = find_kobo()
    if not mnt:
        print("  --    not connected (plug it in by USB and rerun to check it)")
    else:
        print("  ok    mounted at %s (%s)" % (mnt, dev))
        found, kuser, kuuid = kobo_adobe(mnt)
        if not found:
            report(False, "no .adobe-digital-editions folder: the Kobo has never been authorized "
                   "(authorize it from the plugin settings: 'Authorize eReader over USB')")
        elif not kuuid:
            report(False, "Kobo has no Adobe/ByteBooks activation: use 'Authorize eReader over USB' in the plugin")
        else:
            same = uuid is not None and kuuid == uuid
            report(same, "Kobo authorized as %s%s" % (kuser or kuuid,
                   "" if same else " — DIFFERENT account from the plugin: eBiblio books will not open. "
                                   "Best: link the plugin to the Kobo's ID (for an old Adobe ID, a "
                                   "ByteBooks ID with the same email). Re-authorizing the Kobo instead "
                                   "makes books of its current ID stop opening."))
        for b in library_books():
            if b["user"] and kuuid and b["user"] != kuuid:
                report(False, "“%s” belongs to another account than the Kobo's" % (b["title"] or b["file"]))
        if cfg["wireless"]:
            if nickelmenu_installed(mnt):
                report(True, "NickelMenu installed")
            elif os.path.exists(os.path.join(mnt, ".kobo", "KoboRoot.tgz")):
                report(False, "NickelMenu waiting to be installed: eject the Kobo")
            else:
                report(False, "NickelMenu not installed: run `ebk kobo-install`")
            report(os.path.isfile(os.path.join(kobo_adds(mnt), "sync.sh")), "eBiblio Wi-Fi sync script on the Kobo")
    print("\nAll good." if good else "\nFix the items marked FIX.")
    return 0 if good else 1


def save_config_key(key, value):
    try:
        with open(CONFIG_FILE) as f:
            data = json.load(f)
    except FileNotFoundError:
        data = {}
    data[key] = value
    os.makedirs(CONFIG_DIR, exist_ok=True)
    with open(CONFIG_FILE, "w") as f:
        json.dump(data, f, indent=1)


def cmd_phone_export(args, cfg):
    """ZIP for the phone app: the plugin's ByteBooks activation and the Kobo pairing secret."""
    activated, username, _ = plugin_account()
    if not activated or not username:
        print("Link the ACSM Input plugin to your ByteBooks ID first (see `ebk doctor`).")
        return 1
    acct = os.path.dirname(plugin_mod("libadobe").get_activation_xml_path())
    out = os.path.join(cfg["downloads_dir"], "ebiblio-phone-setup.zip")
    fd = os.open(out, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "wb") as f, zipfile.ZipFile(f, "w") as z:
        for name in ("activation.xml", "device.xml", "devicesalt"):
            z.write(os.path.join(acct, name), name)
        z.writestr("kobo-token.txt", token() + "\n")
    print("Wrote %s (ByteBooks account %s + Kobo pairing)." % (out, username))
    print("It contains your DRM key: delete it after importing it on the phone.")
    if "--adb" in args:
        r = subprocess.run(["adb", "push", out, "/sdcard/Download/"], capture_output=True, text=True)
        print("Copied to the phone's Download folder." if r.returncode == 0 else "adb push failed: " + r.stderr)
    save_config_key("phone_hub", True)
    print("From now on the phone app manages the Kobo's books; this computer won't touch them.")
    print("In the app: Settings → Import → choose ebiblio-phone-setup.zip.")
    mnt, _ = find_kobo()
    if mnt:
        cfg["phone_hub"] = True
        write_kobo_files(mnt, cfg)
        print("Updated the Kobo's sync files for the phone.")
    return 0


COMMANDS = {"phone-export": cmd_phone_export, "add": cmd_add, "watch": cmd_watch, "sync": cmd_sync, "list": cmd_list,
            "return": cmd_return, "forget": cmd_forget, "kobo-install": cmd_kobo_install,
            "doctor": cmd_doctor}


def main(argv):
    if not argv or argv[0] not in COMMANDS:
        print(__doc__.split("Commands:")[1].rstrip())
        return 2
    return COMMANDS[argv[0]](argv[1:], load_config())


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
