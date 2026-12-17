"""Entry points: the Android app calls start()/ui_url()/add_acsm(); on a computer run
`python3 -m ebiblio.app --data DIR` to serve the same thing."""

import argparse
import os
import sys
import time

_hub = None
_server = None


def _ssl_setup():
    # Android has no CA file where OpenSSL looks for one; use certifi's if available.
    if "SSL_CERT_FILE" not in os.environ:
        try:
            import certifi
            os.environ["SSL_CERT_FILE"] = certifi.where()
        except ImportError:
            pass


def start(data_dir, port=None, app_version=None, app_installed_ms=None):
    """Start the hub and its server once; returns the local UI URL. The Android app passes
    its versionName and install time, for the update check."""
    global _hub, _server
    if _hub is None:
        _ssl_setup()
        from .service import Hub
        from .web import serve
        _hub = Hub(data_dir)
        if port:
            _hub.cfg["port"] = port         # this run only
        _server = serve(_hub)
        print("eBiblio hub serving on port %d" % _hub.port, flush=True)
    if app_version:
        _hub.app_version = str(app_version)
    if app_installed_ms:
        _hub.app_installed = int(app_installed_ms) / 1000.0
    return ui_url()


def update_url():
    """Where the app downloads its update (Settings → App)."""
    return _hub.cfg.get("update_url")


def ui_url():
    return "http://127.0.0.1:%d/%s/ui/" % (_hub.port, _hub.token)


def add_acsm(data):
    """Fulfil an .acsm opened from another app. Returns the book's file name."""
    return os.path.basename(_hub.add_acsm(bytes(data)))


def add_file(path, name=None):
    """A file shared or opened from another app, already copied to `path` (it is moved or
    deleted): an .acsm is fulfilled, a PDF or EPUB becomes a document for the Kobo.
    Returns [ok, message] in the app's language."""
    from .i18n import tr
    lang = _hub.kobo_lang()
    with open(path, "rb") as f:
        head = f.read(4096)
    try:
        if b"fulfillmentToken" in head or (name or "").lower().endswith(".acsm"):
            with open(path, "rb") as f:
                data = f.read()
            os.remove(path)
            return [True, tr(lang, "Ready for the Kobo: ") + os.path.basename(_hub.add_acsm(data))]
        d = _hub.add_document(path, name)
        return [True, tr(lang, "“%s” goes to the Kobo at its next sync.", d["name"])]
    except Exception as e:
        if os.path.exists(path):
            os.remove(path)
        return [False, tr(lang, str(e)) if str(e) == "Only PDF and EPUB files can be sent to the Kobo." else
                tr(lang, "Couldn't open that file: ") + str(e)]


def reading_url(checkout_id):
    """eBiblio's online reader for a loan (the phone opens it in its reader window)."""
    return _hub.reading_url(str(checkout_id))


def document_path(doc_id):
    """Path of a shared document, for the phone's PDF reader ("" if unknown)."""
    return _hub.document_path(str(doc_id)) or ""


def kobo_setup_zip():
    """Bytes of the Kobo setup ZIP (see Hub.kobo_setup_zip)."""
    return _hub.kobo_setup_zip()


def kobo_account_check(activation_xml=None):
    """[ok, message] comparing the Kobo's activation.xml (bytes or None) with this account."""
    ok, msg = _hub.kobo_account_check(bytes(activation_xml) if activation_xml is not None else None)
    return [ok, msg]


def status():
    """Short text for the Android notification."""
    from .i18n import tr
    n = len(_hub.kobo_books()) if _hub else 0
    lang = _hub.kobo_lang() if _hub else "en"
    return tr(lang, "%d book ready for the Kobo" if n == 1 else "%d books ready for the Kobo", n)


def tr(text):
    """Translate one of the Android side's texts into the app's language."""
    from . import i18n
    return i18n.tr(_hub.kobo_lang() if _hub else "en", text)


def main(argv=None):
    ap = argparse.ArgumentParser(description="eBiblio hub (same as the phone app)")
    ap.add_argument("--data", default=os.path.expanduser("~/.local/share/ebiblio-hub"))
    ap.add_argument("--port", type=int)
    a = ap.parse_args(argv)
    os.makedirs(a.data, exist_ok=True)
    print("Open", start(a.data, a.port))
    for u in _hub.lan_urls():
        print("Kobo/LAN:", u + "/ui/")
    while True:
        time.sleep(3600)


if __name__ == "__main__":
    sys.exit(main())
