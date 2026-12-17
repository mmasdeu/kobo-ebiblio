"""HTTP server: Kobo Wi-Fi sync (manifest + files) and the eBiblio pages.

The pages are plain HTML with no JavaScript, so they work in the Kobo's old built-in browser
as well as in the phone app. The phone gets a modern stylesheet (cards, bottom tab bar); the
Kobo gets a high-contrast one for e-ink. Every URL starts with the secret token, so only the
devices it was given to can use the server.
"""

import email.parser
import email.policy
import html
import http.server
import os
import re
import threading
import traceback
import urllib.parse
import urllib.request
from datetime import datetime, timezone

from . import books as B
from . import i18n
from .kobo import book_id
from .odilo import OdiloError, SEARCH_FIELDS, SORT_ORDERS

PAGE = 12

LANGS = {"cat": "Català", "spa": "Castellano", "eng": "English", "fre": "Français", "ger": "Deutsch",
         "ita": "Italiano", "por": "Português", "glg": "Galego", "baq": "Euskara", "ara": "Arabic",
         "chi": "Chinese", "rus": "Russian", "jpn": "Japanese", "dut": "Nederlands", "oci": "Occitan"}

PHONE_CSS = """
:root{--bg:#f3f4f6;--card:#fff;--ink:#17191e;--muted:#5d6470;--line:#e2e4e9;--accent:#0d6e62;
--accent2:#e3f1ee;--ok:#17713a;--okbg:#e3f3e8;--warn:#875500;--warnbg:#fcf0d9;--bad:#b3261e;--badbg:#fbe8e6}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--ink);font:15px/1.4 system-ui,-apple-system,Roboto,"Segoe UI",sans-serif;padding-bottom:62px}
a{color:var(--accent);text-decoration:none}
header.top{background:var(--accent);color:#fff;padding:9px 12px 8px}
header.top .t{font-size:17px;font-weight:700;letter-spacing:.2px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
header.top .s{font-size:12px;opacity:.85}
main{padding:6px 6px 4px;max-width:760px;margin:0 auto}
nav.tabs{position:fixed;bottom:0;left:0;right:0;z-index:6;display:flex;background:var(--card);border-top:1px solid var(--line)}
nav.tabs a{flex:1;text-align:center;padding:4px 0 5px;color:var(--muted);font-size:11px;font-weight:600;line-height:1.2}
nav.tabs .ic{display:block;margin:0 auto 1px;width:48px;height:24px;padding:2px 14px;border-radius:12px}
nav.tabs a.on{color:var(--accent)}nav.tabs a.on .ic{background:var(--accent2)}
h1{font-size:19px;margin:4px 4px 6px}h2{font-size:14px;margin:12px 6px 5px;color:var(--muted);font-weight:700;text-transform:uppercase;letter-spacing:.4px}
.card{background:var(--card);border-radius:12px;padding:9px 10px;margin:0 0 6px;box-shadow:0 1px 2px rgba(0,0,0,.08)}
.item{display:flex;gap:10px}
.item .cv{width:58px;min-width:58px}
.item>div:last-child{min-width:0;flex:1;overflow-wrap:anywhere}
.cv img{width:100%;border-radius:6px;box-shadow:0 1px 3px rgba(0,0,0,.25);display:block}
.cv .ph{width:58px;height:84px;border-radius:6px;background:linear-gradient(135deg,#cfe6e1,#9cc9c0)}
.ttl{font-weight:700;font-size:15.5px;color:var(--ink);line-height:1.25}
.by{color:var(--muted);margin:1px 0 2px;font-size:14px}.by a{color:var(--muted)}
.meta{color:var(--muted);font-size:13px}
.badge{display:inline-block;font-size:12px;font-weight:700;padding:2px 8px;border-radius:999px;margin:3px 4px 1px 0}
.b-ok{background:var(--okbg);color:var(--ok)}.b-warn{background:var(--warnbg);color:var(--warn)}
.b-bad{background:var(--badbg);color:var(--bad)}.b-info{background:var(--accent2);color:var(--accent)}
.acts{margin-top:4px}
.badge+.acts{display:inline-block;margin:0;vertical-align:middle}
button,.btn{font:inherit;font-size:14px;font-weight:700;padding:6px 13px;border-radius:999px;border:1.5px solid var(--accent);background:transparent;color:var(--accent);display:inline-block;margin:3px 4px 1px 0;text-decoration:none;cursor:pointer;line-height:1.25}
button.main,.btn.main{background:var(--accent);color:#fff}
button:active,.btn:active,.chip:active,a.card:active{filter:brightness(.85);transform:scale(.97)}
button.danger,.btn.danger{border-color:var(--bad);color:var(--bad)}
form.inline{display:inline}
input[type=text],input[type=password],input[type=search],input[type=email],input[type=url],select{font:inherit;font-size:16px;padding:8px 11px;border:1.5px solid var(--line);border-radius:10px;width:100%;background:#fff;color:var(--ink);margin:3px 0 8px}
input:focus,select:focus{outline:none;border-color:var(--accent)}
label{font-size:13px;color:var(--muted);font-weight:600}
.sbar{display:flex;gap:6px;align-items:center}.sbar input{margin:0;flex:1;border-radius:999px;padding-left:14px}
.sbar button{margin:0;padding:8px 14px}
.srow{display:flex;gap:8px;align-items:center;margin-top:7px;flex-wrap:wrap}
.srow select{width:auto;margin:0;padding:5px 10px;border-radius:999px;font-size:14px}
.chk{display:flex;gap:5px;align-items:center;color:var(--ink);font-size:14px}
.chk input{width:18px;height:18px;accent-color:var(--accent)}
details{margin-top:6px}summary{color:var(--accent);font-weight:700;cursor:pointer;padding:3px 0;font-size:14px}
.grid2{display:flex;gap:8px}.grid2>label{flex:1}
.chips{margin:2px 0 4px;padding:0 2px}
.chip{display:inline-block;padding:4px 10px;border-radius:999px;background:var(--card);border:1px solid var(--line);color:var(--ink);font-size:13px;margin:2px 4px 2px 0}
.chip.on{background:var(--accent);border-color:var(--accent);color:#fff}
.chips.scroll{white-space:nowrap;overflow-x:auto;scrollbar-width:none;margin-right:-6px;padding-right:6px}
.chip .n{color:var(--muted);font-size:11px;margin-left:3px}.chip.on .n{color:#d9efeb}
.count{color:var(--muted);font-size:13px;margin:2px 6px 4px}
.row{display:flex;gap:8px;overflow-x:auto;padding:2px 2px 6px;scrollbar-width:none}
.row a{width:84px;min-width:84px;color:var(--ink);font-size:12px;line-height:1.2}
.row img,.row .ph{width:84px;height:121px;object-fit:cover;border-radius:7px;box-shadow:0 1px 3px rgba(0,0,0,.25);display:block;margin-bottom:4px}
.row .ph{background:linear-gradient(135deg,#cfe6e1,#9cc9c0)}
.msg{border-radius:10px;padding:8px 11px;margin:0 0 6px;font-weight:600;font-size:14px;background:var(--okbg);color:var(--ok)}
.msg.err{background:var(--badbg);color:var(--bad)}.msg.info{background:var(--accent2);color:var(--accent)}
.msg a{color:inherit;text-decoration:underline}
.small{font-size:13px;color:var(--muted)}
p{margin:6px 0}
.pager{display:flex;justify-content:space-between;margin:4px 0}
.hero{display:flex;gap:12px}.hero .cv{width:100px;min-width:100px}.hero .cv .ph{width:100px;height:145px}
.hero h1{margin:0 0 2px;font-size:18px}
dl{display:grid;grid-template-columns:auto 1fr;gap:2px 12px;margin:2px 0 0;font-size:14px}dt{color:var(--muted)}dd{margin:0}
.desc{font-size:15px;line-height:1.5;white-space:pre-line}
ol{padding-left:20px;margin:6px 0}li{margin:3px 0}
code{background:var(--bg);padding:1px 4px;border-radius:4px}
"""

KOBO_CSS = """
html{font-size:32px;font-size:2.7vw}
body{font-family:sans-serif;font-size:1rem;line-height:1.35;margin:0;padding:0 2.4vw 2rem;color:#000;background:#fff}
a{color:#000}
header.top{display:none}
.card.sync{border:.2rem solid #000;padding:.5rem .7rem}.sync .big{font-size:1.4rem}.sync p{margin:.3rem 0}.sync ul{margin:.2rem 0;padding-left:1.2rem}
nav.tabs{display:table;width:100%;table-layout:fixed;border-bottom:.12rem solid #000;margin-bottom:.5rem}
nav.tabs a{display:table-cell;text-align:center;font-weight:bold;text-decoration:none;font-size:.95rem;padding:.55rem .1rem}
nav.tabs a.on{background:#000;color:#fff}nav.tabs .ic{display:none}
h1{font-size:1.35rem;margin:.5rem 0}h2{font-size:1.1rem;margin:.9rem 0 .35rem}
input[type=text],input[type=password],input[type=search],input[type=email],input[type=url],select{font-size:1rem;padding:.35rem .4rem;border:.08rem solid #000;width:100%;box-sizing:border-box;margin:.15rem 0 .45rem;background:#fff;color:#000}
input[type=checkbox]{width:1rem;height:1rem;vertical-align:middle}
button,.btn{font-size:1rem;padding:.35rem .75rem;border:.08rem solid #000;background:#fff;color:#000;border-radius:.25rem;font-weight:bold;text-decoration:none;display:inline-block;margin:.2rem .3rem .2rem 0}
button.main,.btn.main{background:#000;color:#fff}
button:active,.btn:active,.chip:active{background:#000;color:#fff}
button.main:active,.btn.main:active{background:#fff;color:#000}
form.inline{display:inline}
.card{border-bottom:.05rem solid #000;padding:.5rem 0}
.item,.hero{display:table;width:100%}
.item>div,.hero>div{display:table-cell;vertical-align:top}
.cv{width:4.5rem;padding-right:.6rem}.cv img{width:4.5rem;border:.05rem solid #000;display:block}.cv .ph{display:none}
.hero .cv{width:7.5rem}.hero .cv img{width:7.5rem}
.ttl{font-weight:bold;font-size:1.05rem}.meta,.by{font-size:.85rem}.by a{color:#000}
.badge{display:inline-block;font-weight:bold;font-size:.85rem;border:.05rem solid #000;padding:.05rem .35rem;margin:.2rem .35rem .1rem 0}
.acts{margin-top:.2rem}
.chips{margin:.2rem 0 .3rem}
.chip{display:inline-block;border:.05rem solid #000;padding:.15rem .45rem;margin:.15rem .25rem .15rem 0;text-decoration:none;font-size:.85rem}
.chip.on{background:#000;color:#fff}.chip .n{font-size:.7rem;margin-left:.25rem}
.msg{border:.12rem solid #000;padding:.45rem;margin:.45rem 0;font-weight:bold}.err{border-style:dashed}
.small,.count{font-size:.8rem}
label{font-size:.85rem}
summary{font-weight:bold;padding:.3rem 0}
.srow select{display:inline-block;width:auto;margin-right:.5rem}
.chk{font-size:.95rem}
.row a{display:inline-block;width:31%;margin:0 2% .7rem 0;vertical-align:top;text-decoration:none;font-size:.8rem}
.row img{width:100%;border:.05rem solid #000;display:block;margin-bottom:.2rem}.row .ph{display:none}
.pager{margin:.8rem 0}
dl{font-size:.85rem}dt{font-weight:bold;float:left;clear:left;margin-right:.4rem}dd{margin:0 0 .1rem}
.desc{white-space:pre-line;font-size:.95rem}
.sbar input{margin-bottom:.3rem}
"""

PLACEHOLDER_SVG = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 72 104"><defs><linearGradient id="g" '
                   'x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#cfe6e1"/><stop offset="1" '
                   'stop-color="#9cc9c0"/></linearGradient></defs><rect width="72" height="104" fill="url(#g)"/>'
                   '<path d="M24 34h24v36H24z" fill="none" stroke="#0d6e62" stroke-width="2.5" opacity=".55"/>'
                   '<path d="M29 43h14M29 50h14M29 57h9" stroke="#0d6e62" stroke-width="2.5" opacity=".55"/></svg>')

ICONS = {
    "": "M10 20v-6h4v6h5v-8h3L12 3 2 12h3v8z",
    "search": "M15.5 14h-.79l-.28-.27A6.47 6.47 0 0 0 16 9.5 6.5 6.5 0 1 0 9.5 16c1.61 0 3.09-.59 4.23-1.57"
              "l.27.28v.79l5 4.99L20.49 19l-4.99-5zm-6 0C7.01 14 5 11.99 5 9.5S7.01 5 9.5 5 14 7.01 14 9.5 "
              "11.99 14 9.5 14z",
    "loans": "M4 6H2v14c0 1.1.9 2 2 2h14v-2H4V6zm16-4H8c-1.1 0-2 .9-2 2v12c0 1.1.9 2 2 2h12c1.1 0 2-.9 "
             "2-2V4c0-1.1-.9-2-2-2zm-1 9H9V9h10v2zm-4 4H9v-2h6v2zm4-8H9V5h10v2z",
    "settings": "M19.14 12.94c.04-.3.06-.61.06-.94 0-.32-.02-.64-.07-.94l2.03-1.58a.49.49 0 0 0 .12-.61"
                "l-1.92-3.32a.49.49 0 0 0-.59-.22l-2.39.96c-.5-.38-1.03-.7-1.62-.94l-.36-2.54a.48.48 0 0 "
                "0-.48-.41h-3.84a.47.47 0 0 0-.47.41l-.36 2.54c-.59.24-1.13.57-1.62.94l-2.39-.96a.49.49 0 0 "
                "0-.59.22L2.74 8.87a.48.48 0 0 0 .12.61l2.03 1.58c-.05.3-.09.63-.09.94s.02.64.07.94l-2.03 "
                "1.58a.49.49 0 0 0-.12.61l1.92 3.32c.12.22.37.29.59.22l2.39-.96c.5.38 1.03.7 1.62.94l.36 "
                "2.54c.05.24.24.41.48.41h3.84c.24 0 .44-.17.47-.41l.36-2.54c.59-.24 1.13-.56 1.62-.94l2.39"
                ".96c.22.08.47 0 .59-.22l1.92-3.32c.12-.22.07-.47-.12-.61l-2.01-1.58zM12 15.6a3.6 3.6 0 1 "
                "1 0-7.2 3.6 3.6 0 0 1 0 7.2z",
}


def esc(s):
    return html.escape(str(s if s is not None else ""), quote=True)


def strip_tags(s):
    s = re.sub(r"<\s*(br|/p|/div|/li)\s*/?>", "\n", s or "", flags=re.I)
    s = html.unescape(re.sub(r"<[^>]+>", " ", s))
    return re.sub(r"\n\s*\n+", "\n\n", re.sub(r"[ \t\r\f\v]+", " ", s)).strip()


def lang_name(code, label=None):
    return LANGS.get(code) or label or code


def short_date(ts):
    return datetime.fromtimestamp(ts).strftime("%d/%m/%Y %H:%M") if ts else "?"


class Handler(http.server.BaseHTTPRequestHandler):
    hub = None
    protocol_version = "HTTP/1.1"

    def log_message(self, fmt, *args):
        pass

    # ------------------------------------------------------------------ helpers

    @property
    def prefix(self):
        return "/%s/" % self.hub.token

    @property
    def lang(self):
        if not hasattr(self, "_lang"):
            self._lang = i18n.pick(self.hub.cfg.get("ui_lang", "auto"), self.headers.get("Accept-Language"))
            if not self.is_kobo:
                self.hub.saw_phone_language(self._lang)   # the Kobo's messages follow the phone
        return self._lang

    def t(self, text, *args):
        return i18n.tr(self.lang, text, *args)

    def days_left(self, dt):
        if not dt:
            return ""
        s = (dt - datetime.now(timezone.utc)).total_seconds()
        if s <= 0:
            return self.t("ended")
        if s >= 2 * 86400:
            return self.t("%d days left", int(s // 86400))
        if s >= 86400:
            return self.t("1 day left")
        return self.t("%d h left", max(1, int(s // 3600)))

    def human_left(self, info):
        r = B.remaining(info)
        if r is None:
            return ""
        return self.days_left(datetime.now(timezone.utc) + r)

    def send(self, code, body=b"", ctype="text/html; charset=utf-8", headers=None):
        if isinstance(body, str):
            body = body.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        for k, v in (headers or {}).items():
            self.send_header(k, v)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def redirect(self, where, msg=None, err=False):
        where, _, frag = where.partition("#")
        if msg:
            where += ("&" if "?" in where else "?") + urllib.parse.urlencode({"err" if err else "msg": msg})
        self.send(303, b"", headers={"Location": self.prefix + "ui/" + where + ("#" + frag if frag else "")})

    def page(self, title, body, tab=None, subtitle=""):
        q = self.query
        flash = ""
        # Messages from the Android side come in English; translate the ones we know.
        if q.get("msg"):
            flash = '<div class="msg">%s</div>' % esc(self.t_msg(q["msg"]))
        if q.get("err"):
            flash = '<div class="msg err">%s</div>' % esc(self.t_msg(q["err"]))
        tabs = [("", "Home"), ("search", "Search"), ("loans", "My loans"), ("settings", "Settings")]
        nav = "".join('<a href="%sui/%s"%s><svg class="ic" viewBox="0 0 24 24"><path fill="currentColor" d="%s"/>'
                      '</svg>%s</a>' % (self.prefix, k, ' class="on"' if k == tab else "", ICONS[k], self.t(n))
                      for k, n in tabs)
        head = ('<header class="top"><div class="t">%s</div>%s</header>'
                % (esc(title if tab is None else "eBiblio"), '<div class="s">%s</div>' % esc(subtitle) if subtitle else ""))
        css = KOBO_CSS if self.is_kobo else PHONE_CSS
        if self.is_kobo:
            doc_body = '<nav class="tabs">%s</nav>%s%s' % (nav, flash, body)
        else:
            doc_body = '%s<main>%s%s</main><nav class="tabs">%s</nav>' % (head, flash, body, nav)
        doc = ('<!DOCTYPE html><html lang="%s"><head><meta charset="utf-8">'
               '<meta name="viewport" content="width=device-width, initial-scale=1">'
               '<meta name="theme-color" content="#0d6e62">'
               '<title>%s</title><style>%s</style></head><body>%s</body></html>'
               % (self.lang, esc(title), css, doc_body))
        self.send(200, doc)

    def t_msg(self, msg):
        """Translate a message that may be a known text, or a known prefix plus details."""
        if self.lang != "ca":
            return msg
        if msg in i18n.CA:
            return i18n.CA[msg]
        for en, ca in i18n.CA.items():
            if en.endswith(": ") and msg.startswith(en):
                return ca + msg[len(en):]
        return msg

    @property
    def is_kobo(self):
        return "kobo" in (self.headers.get("User-Agent") or "").lower()

    def cover(self, url, cls="cv"):
        if not url:
            return '<div class="%s"><div class="ph"></div></div>' % cls if cls else '<div class="ph"></div>'
        img = '<img src="%scover?u=%s" alt="" loading="lazy">' % (self.prefix, urllib.parse.quote(url, safe=""))
        return '<div class="%s">%s</div>' % (cls, img) if cls else img

    def read_body(self):
        n = int(self.headers.get("Content-Length") or 0)
        return self.rfile.read(n) if n else b""

    def form(self, body):
        ctype = self.headers.get("Content-Type") or ""
        if ctype.startswith("multipart/form-data"):
            msg = email.parser.BytesParser(policy=email.policy.HTTP).parsebytes(
                b"Content-Type: " + ctype.encode() + b"\r\n\r\n" + body)
            out = {}
            for part in msg.iter_parts():
                name = part.get_param("name", header="content-disposition")
                if name:
                    payload = part.get_payload(decode=True) or b""
                    out[name] = payload if part.get_filename() else payload.decode("utf-8", "replace")
                    if part.get_filename():
                        out[name + ".filename"] = part.get_filename()
            return out
        return {k: v[0] for k, v in urllib.parse.parse_qs(body.decode("utf-8", "replace")).items()}

    def post_button(self, action, label, fields, cls=""):
        hidden = "".join('<input type="hidden" name="%s" value="%s">' % (esc(k), esc(v)) for k, v in fields.items())
        return ('<form class="inline" method="post" action="%sui/%s">%s<button%s>%s</button></form>'
                % (self.prefix, action, hidden, ' class="%s"' % cls if cls else "", esc(label)))

    # ------------------------------------------------------------------ routing

    def do_HEAD(self):
        self.do_GET()

    def do_GET(self):
        self.route("GET")

    def do_POST(self):
        self.route("POST")

    def route(self, method):
        url = urllib.parse.urlsplit(self.path)
        if not url.path.startswith(self.prefix):
            return self.send(404, "Not found", "text/plain")
        rest = url.path[len(self.prefix):]
        self.query = {k: v[0] for k, v in urllib.parse.parse_qs(url.query).items()}
        try:
            if rest == "manifest":
                return self.send(200, self.hub.manifest(), "text/plain; charset=utf-8")
            if rest.startswith("f/"):
                return self.send_book(rest[2:])
            if rest == "cover":
                return self.send_cover()
            if rest == "kobo-id":
                ok, msg = self.hub.report_kobo_id(self.query.get("user", "").strip(),
                                                  self.query.get("name", "").strip())
                lang = self.hub.kobo_lang()
                return self.send(200, "OK" if ok else i18n.tr(lang, "Warning: ") + msg, "text/plain; charset=utf-8")
            if rest.startswith("read/"):  # files of a shared EPUB, for the in-app reader
                return self.send_epub_part(rest[5:])
            if rest == "docs":          # documents shared from the phone (see Hub.add_document)
                return self.send(200, self.hub.docs_manifest(), "text/plain; charset=utf-8")
            if rest == "loans.xml":     # loan tokens for the Kobo's activation.xml (see fulfil.py)
                return self.send(200, self.hub.reader_loan_data(), "text/xml; charset=utf-8")
            if rest.startswith("kobo/"):   # current Kobo files: the sync script updates itself
                text = self.hub.kobo_file(rest[5:])
                if text is None:
                    return self.send(404, "Not found", "text/plain")
                return self.send(200, text, "text/plain; charset=utf-8")
            if rest == "kobo-setup.zip":
                return self.send(200, self.hub.kobo_setup_zip(), "application/zip",
                                 {"Content-Disposition": 'attachment; filename="ebiblio-kobo-setup.zip"'})
            if rest in ("", "ui", "ui/"):
                return self.redirect("") if rest != "ui/" else self.ui_home()
            name = rest[3:] if rest.startswith("ui/") else None
            handler = getattr(self, "%s_%s" % ("post" if method == "POST" else "ui", (name or "x").replace("-", "_")), None)
            if handler is None:
                return self.send(404, "Not found", "text/plain")
            if method == "POST":
                return handler(self.form(self.read_body()))
            return handler()
        except OdiloError as e:
            back = "loans" if method == "POST" else ""
            return self.redirect(back, self.t_msg(str(e)), err=True)
        except Exception as e:
            traceback.print_exc()
            return self.page(self.t("Error"), '<div class="msg err">%s</div>' % esc(self.t_msg(str(e))))

    # ------------------------------------------------------------------ Kobo sync

    def send_book(self, bid):
        """A loan or a document for the Kobo. Honours "Range: bytes=N-", so the Kobo can resume
        a download an earlier tap had to stop (each tap only gets a few seconds)."""
        path, doc = None, False
        for b in self.hub.kobo_books():
            if book_id(b["file"]) == bid:
                path = b["path"]
                break
        if path is None:
            path = self.hub.document_path(bid)
            doc = path is not None
        if not path or not os.path.exists(path):
            return self.send(404, "Not found", "text/plain")
        size = os.path.getsize(path)
        m = re.match(r"bytes=(\d+)-\s*$", self.headers.get("Range") or "")
        start = int(m.group(1)) if m else 0
        if start >= size and size:
            return self.send(416, b"", "text/plain", {"Content-Range": "bytes */%d" % size})
        self.send_response(206 if m else 200)
        self.send_header("Content-Type", "application/octet-stream")
        self.send_header("Content-Length", str(size - start))
        self.send_header("Accept-Ranges", "bytes")
        if m:
            self.send_header("Content-Range", "bytes %d-%d/%d" % (start, size - 1, size))
        self.end_headers()
        if self.command == "HEAD":
            return
        print("Sending to Kobo: %s%s" % (os.path.basename(path), " from byte %d" % start if start else ""), flush=True)
        try:
            with open(path, "rb") as f:
                f.seek(start)
                for chunk in iter(lambda: f.read(1 << 16), b""):
                    self.wfile.write(chunk)
        except (BrokenPipeError, ConnectionResetError):
            # The Kobo's tap ran out of time; it resumes from here next time.
            self.close_connection = True
            return
        if doc:
            self.hub.document_delivered(bid)

    COVER_HOSTS = ("odilo.io", "cloudfront.net")    # where eBiblio's records point for covers

    def send_cover(self):
        u = self.query.get("u", "")
        host = urllib.parse.urlsplit(u).hostname or ""
        data = ctype = None
        if u.startswith("https://") and any(host == h or host.endswith("." + h) for h in self.COVER_HOSTS):
            data, ctype = self.hub.cover_bytes(u)
        if not data:
            # A plain placeholder rather than a broken-image icon.
            return self.send(200, PLACEHOLDER_SVG, "image/svg+xml", {"Cache-Control": "max-age=3600"})
        return self.send(200, data, ctype, {"Cache-Control": "max-age=604800"})

    # ------------------------------------------------------------------ building blocks

    def setup_warning(self):
        hub, out = self.hub, []
        if not hub.logged_in():
            out.append(self.t('Add your eBiblio user in <a href="%s">Settings</a>.', self.prefix + "ui/settings"))
        if not hub.account()[0]:
            out.append(self.t('Set up your ByteBooks account in <a href="%s">Settings</a>.', self.prefix + "ui/settings"))
        return "".join('<div class="msg err">%s</div>' % m for m in out)

    def update_banner(self):
        u = self.hub.update
        if u and u.get("newer") and not self.is_kobo:
            return '<div class="msg info">%s</div>' % self.t(
                'A new version of the app is available. <a href="%s">Update</a>', self.prefix + "ui/settings#app")
        return ""

    def sync_hint(self):
        name = esc(i18n.kobo_text(self.hub.kobo_lang(), "eBiblio sync"))
        if self.is_kobo:
            return self.t("To bring them to this Kobo: menu at the bottom right → <b>%s</b>.", name)
        return self.t("On the Kobo: open <b>eBiblio</b>, then its menu (bottom right) → <b>%s</b>.", name)

    def status_badge(self, r):
        if r.get("checkout_id"):
            return '<span class="badge b-info">%s</span>' % self.t("On loan to you")
        if r["available"]:
            n = r.get("copies")
            text = (self.t("Available · %s of %s", n, r.get("total")) if n is not None and r.get("total")
                    else self.t("Available"))
            return '<span class="badge b-ok">%s</span>' % esc(text)
        q = r.get("queue") or 0
        return '<span class="badge b-warn">%s</span>' % (self.t("Waiting list: %d", q) if q else self.t("All copies on loan"))

    def action_buttons(self, r):
        if r.get("checkout_id"):
            return '<a class="btn" href="%sui/loans">%s</a>' % (self.prefix, self.t("My loans"))
        if "ACSM" not in (r.get("formats") or ["ACSM"]):
            return '<span class="small">%s</span>' % self.t("Online reading only (no e-reader download)")
        if r["available"]:
            return self.post_button("borrow", self.t("Borrow"), {"id": r["id"]}, "main")
        return self.post_button("reserve", self.t("Reserve"), {"id": r["id"]})

    def pages(self, r):
        p = r.get("pages") or ""
        return p.replace(" pages", " pàgines") if self.lang == "ca" else p

    def author_link(self, author):
        if not author:
            return ""
        return '<a href="%s">%s</a>' % (self.surl({}, q=author, f="author"), esc(author))

    def result_card(self, r):
        meta = " · ".join(x for x in (r.get("year"), lang_name(r.get("language")), self.pages(r)) if x)
        return ('<div class="card item">%s<div><a class="ttl" href="%sui/book?id=%s">%s</a>'
                '<div class="by">%s</div><div class="meta">%s</div>%s<div class="acts">%s</div></div></div>'
                % (self.cover(r["cover"]), self.prefix, esc(r["id"]), esc(r["title"]), self.author_link(r["author"]),
                   esc(meta), self.status_badge(r), self.action_buttons(r)))

    # ------------------------------------------------------------------ search

    SEARCH_KEYS = ("q", "f", "av", "lang", "subj", "sort")

    def search_params(self):
        p = {k: (self.query.get(k) or "").strip() for k in self.SEARCH_KEYS}
        if p["f"] not in SEARCH_FIELDS:
            p["f"] = "all"
        if p["sort"] not in SORT_ORDERS:
            p["sort"] = ""
        return p

    def surl(self, p, **change):
        d = dict(p)
        d.update(change)
        d = {k: v for k, v in d.items() if k in self.SEARCH_KEYS + ("o",) and v not in ("", None, "all")}
        return self.prefix + "ui/search" + ("?" + urllib.parse.urlencode(d) if d else "")

    def search_form(self, p, facets=None, compact=False):
        t = self.t
        fields = "".join('<option value="%s"%s>%s</option>' % (k, " selected" if p["f"] == k else "", t(v))
                         for k, v in SEARCH_FIELDS.items())
        form = ('<form class="card" action="%sui/search" method="get"><div class="sbar">'
                '<input type="search" name="q" value="%s" placeholder="%s">'
                '<button class="main">%s</button></div>'
                % (self.prefix, esc(p["q"]), t("Title, author, subject…"), t("Search")))
        if compact:
            return form + "</form>"
        langs = [("", t("Any language"))]
        seen = set()
        for code, label, n in (facets or {}).get("idioma_facet_ss", []):
            langs.append((code, "%s (%d)" % (lang_name(code, label), n)))
            seen.add(code)
        for code in ("cat", "spa", "eng"):
            if code not in seen:
                langs.append((code, lang_name(code)))
        if p["lang"] and p["lang"] not in seen and p["lang"] not in ("cat", "spa", "eng"):
            langs.append((p["lang"], lang_name(p["lang"])))
        lang_opts = "".join('<option value="%s"%s>%s</option>' % (esc(c), " selected" if p["lang"] == c else "", esc(l))
                            for c, l in langs)
        sort_opts = '<option value="">%s</option>' % t("Best match") + "".join(
            '<option value="%s"%s>%s</option>' % (k, " selected" if p["sort"] == k else "", t(v))
            for k, v in SORT_ORDERS.items() if k != "relevance:desc")
        form += ('<div class="srow"><select name="f" aria-label="%s">%s</select>'
                 '<label class="chk"><input type="checkbox" name="av" value="1"%s> %s</label></div>'
                 '<details%s><summary>%s</summary><div class="grid2">'
                 '<label>%s<select name="lang">%s</select></label>'
                 '<label>%s<select name="sort">%s</select></label></div></details>'
                 % (t("Search in"), fields, " checked" if p["av"] else "", t("Available now"),
                    " open" if (p["lang"] or p["sort"]) else "", t("Language and sorting"),
                    t("Language"), lang_opts, t("Sort by"), sort_opts))
        if p["subj"]:
            form += '<input type="hidden" name="subj" value="%s">' % esc(p["subj"])
        return form + "</form>"

    def ui_search(self):
        t = self.t
        p = self.search_params()
        o = max(0, int(self.query.get("o", "0") or 0))
        browsing = not p["q"]
        order = p["sort"] or ("fechaModifica_dt:desc" if browsing else None)
        res = self.hub.search(p["q"], o, PAGE, field=p["f"], available=bool(p["av"]),
                              language=p["lang"] or None, subject=p["subj"] or None, order=order)
        body = self.search_form(p, res["facets"])
        # Active filters, each removable.
        active = []
        if p["f"] != "all" and p["q"]:
            active.append((t("%s: %s", t(SEARCH_FIELDS[p["f"]]), p["q"]), self.surl(p, f="", o="")))
        if p["av"]:
            active.append((t("Available now"), self.surl(p, av="")))
        if p["lang"]:
            active.append((lang_name(p["lang"]), self.surl(p, lang="")))
        if p["subj"]:
            active.append((p["subj"], self.surl(p, subj="")))
        if active:
            body += '<div class="chips">%s</div>' % "".join(
                '<a class="chip on" href="%s">%s ✕</a>' % (u, esc(x)) for x, u in active)
        # Ways to narrow the results down.
        refine = ""
        if not p["lang"]:
            refine += "".join('<a class="chip" href="%s">%s<span class="n">%d</span></a>'
                              % (self.surl(p, lang=c), esc(lang_name(c, l)), n)
                              for c, l, n in res["facets"].get("idioma_facet_ss", [])[:5])
        subjects = ""
        if not p["subj"]:
            subjects = "".join('<a class="chip" href="%s">%s<span class="n">%d</span></a>'
                               % (self.surl(p, subj=v), esc(l), n)
                               for v, l, n in res["facets"].get("materia_facet_ss", [])[:6 if self.is_kobo else 12])
        total = res["total"]
        if browsing and not p["sort"]:
            heading = t("Newest in eBiblio")
        elif total == 1:
            heading = t("1 book")
        else:
            heading = t("%s books", "{:,}".format(total).replace(",", "."))
        body += '<div class="count">%s%s</div>' % (esc(heading), " · %d–%d" % (o + 1, o + len(res["records"]))
                                                    if res["records"] else "")
        if refine:
            body += '<div class="chips">%s</div>' % refine
        if subjects:
            body += '<div class="chips scroll">%s</div>' % subjects
        if not res["records"]:
            body += '<div class="card">%s</div>' % t("Nothing found. Try fewer words, another field or fewer filters.")
        body += "".join(self.result_card(r) for r in res["records"])
        nav = []
        if o > 0:
            nav.append('<a class="btn" href="%s">%s</a>' % (self.surl(p, o=str(max(0, o - PAGE))), t("‹ Previous")))
        else:
            nav.append("<span></span>")
        if o + PAGE < total:
            nav.append('<a class="btn" href="%s">%s</a>' % (self.surl(p, o=str(o + PAGE)), t("Next ›")))
        body += '<div class="pager">%s</div>' % "".join(nav)
        self.page(t("Search") + (": " + p["q"] if p["q"] else ""), body, "search")

    # ------------------------------------------------------------------ pages

    def ui_home(self):
        t = self.t
        hub = self.hub
        if self.is_kobo:
            return self.kobo_home()
        body = self.update_banner() + self.setup_warning()
        body += self.search_form(self.search_params(), compact=True)
        body += ('<div class="chips"><a class="chip" href="%s">%s</a><a class="chip" href="%s">%s</a>'
                 '<a class="chip" href="%s">%s</a><a class="chip" href="%s">%s</a></div>'
                 % (self.surl({}, av="1"), t("Available now"), self.surl({}, lang="cat", av="1"), t("In Catalan"),
                    self.surl({}, sort="fechapublicacionSingle:desc", av="1"), t("Newest published"),
                    self.surl({}), t("Advanced search")))
        # Reservations ready to borrow.
        for h in hub.holds or []:
            if self.hold_ready(h):
                title, _ = hub.loan_title(h)
                body += '<div class="msg info">%s</div>' % t("“%s” is waiting for you. <a href=\"%s\">Borrow it</a>",
                                                             esc(title), self.prefix + "ui/loans")
        ready = hub.kobo_books()
        body += "<h2>%s</h2>" % t("On the way to your Kobo")
        if ready:
            body += '<div class="card">%s<div class="small" style="margin-top:6px">%s</div></div>' % ("".join(
                '<div class="item" style="margin:6px 0">%s<div><span class="ttl">%s</span><div class="meta">%s</div>'
                '<div class="meta">%s</div></div></div>'
                % (self.cover(hub.cover_for_file(b["file"])), esc(b["title"] or b["file"]), esc(b["author"] or ""),
                   esc(self.human_left(b))) for b in ready), self.sync_hint())
        else:
            body += '<div class="card small">%s</div>' % t("No books yet. Borrow one and it appears here, ready for the Kobo.")
        body += self.documents_section()
        try:
            new = hub.new_arrivals()
        except Exception:
            new = []
        if new:
            body += ('<h2>%s</h2><div class="row">%s</div>'
                     % (t("New in eBiblio, available now"),
                        "".join('<a href="%sui/book?id=%s">%s%s</a>' % (self.prefix, esc(r["id"]), self.cover(r["cover"], ""),
                                                                       esc(r["title"])) for r in new)))
        self.page("eBiblio", body, "", t("Your library, on your Kobo"))

    def kobo_home(self):
        """The Kobo's browser is slow: text only, no covers, no catalogue calls; the sync first."""
        t, hub = self.t, self.hub
        name = esc(i18n.kobo_text(hub.kobo_lang(), "eBiblio sync"))
        books = hub.kobo_books()
        waiting = [d for d in hub.documents() if not d.get("delivered")]
        body = self.setup_warning()
        lines = "".join('<li>%s</li>' % esc(b["title"] or b["file"]) for b in books)
        lines += "".join('<li>%s</li>' % esc(d["name"]) for d in waiting)
        body += ('<div class="card sync"><div class="big">%s</div><p>%s</p>%s</div>'
                 % (t("To get your books: <b>%s</b>", name),
                    t("In the Kobo's main menu, or in this browser's menu (bottom right)."),
                    '<ul class="small">%s</ul>' % lines if lines else ""))
        for h in hub.holds or []:
            if self.hold_ready(h):
                title, _ = hub.loan_title(h)
                body += '<div class="msg info">%s</div>' % t("“%s” is waiting for you. <a href=\"%s\">Borrow it</a>",
                                                             esc(title), self.prefix + "ui/loans")
        body += self.search_form(self.search_params(), compact=True)
        if not books:
            body += '<div class="card small">%s</div>' % t("No books yet. Borrow one and it appears here, ready for the Kobo.")
        self.page("eBiblio", body, "", t("Your library, on your Kobo"))

    def ui_book(self):
        t = self.t
        r = self.hub.record(self.query.get("id", ""))
        try:
            av = self.hub.odilo.availability(r["id"])
            r.update(available=bool(av.get("availableToCheckout")), copies=av.get("availableCopies"),
                     total=av.get("totalCopies"), queue=av.get("holdsQueueSize") or 0,
                     checkout_id=av.get("checkoutId") or "")
        except Exception:
            pass
        rows = [(t("Publisher"), r["publisher"]), (t("Published"), r["year"]), (t("Language"), lang_name(r["language"])),
                (t("Length"), self.pages(r)), (t("ISBN"), r.get("isbn")),
                (t("Copies"), t("%s of %s free", r.get("copies"), r.get("total")) if r.get("total") else ""),
                (t("Waiting"), t("%d people", r["queue"]) if r.get("queue") else "")]
        dl = "".join("<dt>%s</dt><dd>%s</dd>" % (k, esc(v)) for k, v in rows if v)
        subjects = "".join('<a class="chip" href="%s">%s</a>' % (self.surl({}, q=s, f="subject"), esc(s))
                           for s in r.get("subjects") or [])
        body = ('<div class="card"><div class="hero">%s<div><h1>%s</h1><div class="by">%s</div>%s'
                '<div class="acts">%s</div></div></div></div>'
                % (self.cover(r["cover"]), esc(r["title"]), self.author_link(r["author"]),
                   self.status_badge(r), self.action_buttons(r)))
        if subjects:
            body += '<div class="chips">%s</div>' % subjects
        if dl:
            body += '<div class="card"><dl>%s</dl></div>' % dl
        desc = strip_tags(r["description"])
        if desc:
            body += '<div class="card desc">%s</div>' % esc(desc)
        if r["author"]:
            body += '<p><a class="btn" href="%s">%s</a></p>' % (self.surl({}, q=r["author"], f="author"),
                                                               esc(t("More by %s", r["author"])))
        self.page(r["title"], body, None)

    def documents_section(self):
        t, p = self.t, self.prefix
        docs = self.hub.documents()
        body = "<h2>%s</h2>" % t("Your documents")
        if not self.is_kobo:
            body += ('<div class="card"><p class="small" style="margin-top:0">%s</p>'
                     '<form method="post" action="%sui/add-doc" enctype="multipart/form-data">'
                     '<input type="file" name="file" accept=".pdf,.epub,application/pdf,application/epub+zip"> '
                     '<button>%s</button></form></div>'
                     % (t("Share a PDF or EPUB from any app to <b>eBiblio Kobo</b>, or add one here. It goes to "
                          "the Kobo at its next sync, into <i>eBiblio/Documents</i>. The phone keeps its copy "
                          "for 30 days after the Kobo gets it."), p, t("Add")))
        for d in docs:
            state = (t("On the Kobo since %s", datetime.fromtimestamp(d["delivered"]).strftime("%d/%m"))
                     if d.get("delivered") else t("Waiting for the Kobo"))
            body += ('<div class="card item"><div><span class="ttl">%s</span><div class="meta">%s · %.1f MB</div>'
                     '<span class="badge %s">%s</span><div class="acts">%s</div></div></div>'
                     % (esc(d["name"]), d["name"].rsplit(".", 1)[-1].upper(), d["size"] / 1e6,
                        "b-ok" if d.get("delivered") else "b-warn", esc(state),
                        ("" if self.is_kobo else '<a class="btn main" href="%sui/%s?id=%s">%s</a>' % (
                            p, "read-pdf" if d["name"].lower().endswith(".pdf") else "read-doc", esc(d["id"]),
                            t("Read")))
                        + self.post_button("remove-doc", t("Remove"), {"id": d["id"]}, "danger")))
        if self.is_kobo and not docs:
            return ""
        return body

    def can_read_online(self, c):
        try:
            formats = self.hub.record(c.get("recordId"))["formats"] if c.get("recordId") else []
        except Exception:
            formats = []
        return not formats or "EBOOK_STREAMING" in formats

    def ui_confirm_return(self):
        t = self.t
        cid = self.query.get("id", "")
        loan = next((c for c in self.hub.loans or [] if str(c.get("id")) == cid), None)
        if loan is None:
            return self.redirect("loans")
        title, author = self.hub.loan_title(loan)
        body = ('<div class="card"><h1>%s</h1><p>%s</p><div class="acts">%s'
                '<a class="btn" href="%sui/loans">%s</a></div></div>'
                % (esc(t("Return “%s”?", title)),
                   t("The loan ends now, so you can borrow another book. It disappears from the Kobo at its next sync."),
                   self.post_button("return", t("Return"), {"id": cid}, "danger"), self.prefix, t("Cancel")))
        self.page(t("Return"), body, "loans")

    def ui_read_loan(self):
        # The phone app intercepts this link and opens the reader in its own window; another
        # browser just goes to eBiblio's online reader.
        self.send(303, b"", headers={"Location": self.hub.reading_url(self.query.get("id", ""))})

    def ui_read_pdf(self):
        # The phone app intercepts this link and opens its PDF viewer; a browser gets the file.
        path = self.hub.document_path(self.query.get("id", ""))
        if not path or not os.path.exists(path):
            return self.redirect("")
        with open(path, "rb") as f:
            self.send(200, f.read(), "application/pdf")

    # ------------------------------------------------------------------ EPUB reader (shared documents)

    def epub_book(self, did):
        """(zipfile, spine [(path, title)]) of a shared EPUB, or raises ValueError."""
        import posixpath
        import zipfile
        from xml.etree import ElementTree as ET
        path = self.hub.document_path(did)
        if not path or not path.endswith(".epub") or not os.path.exists(path):
            raise ValueError("not found")
        z = zipfile.ZipFile(path)
        names = set(z.namelist())
        if "META-INF/rights.xml" in names:
            raise PermissionError("drm")
        ocf = "{urn:oasis:names:tc:opendocument:xmlns:container}"
        opf_path = ET.fromstring(z.read("META-INF/container.xml")).find(".//" + ocf + "rootfile").get("full-path")
        base = posixpath.dirname(opf_path)
        opf = ET.fromstring(z.read(opf_path))
        ns = "{http://www.idpf.org/2007/opf}"
        items = {i.get("id"): i for i in opf.iter(ns + "item")}
        titles = {}
        ncx = next((i for i in items.values() if i.get("media-type") == "application/x-dtbncx+xml"), None)
        if ncx is not None:
            try:
                nx = "{http://www.daisy.org/z3986/2005/ncx/}"
                doc = ET.fromstring(z.read(posixpath.normpath(posixpath.join(base, ncx.get("href")))))
                for np in doc.iter(nx + "navPoint"):
                    src = np.find(nx + "content").get("src").split("#")[0]
                    titles.setdefault(posixpath.normpath(posixpath.join(base, src)),
                                      (np.findtext(nx + "navLabel/" + nx + "text") or "").strip())
            except Exception:
                pass
        spine = []
        for ref in opf.iter(ns + "itemref"):
            it = items.get(ref.get("idref"))
            if it is not None:
                full = posixpath.normpath(posixpath.join(base, urllib.parse.unquote(it.get("href"))))
                if full in names:
                    spine.append((full, titles.get(full, "")))
        return z, spine

    def ui_read_doc(self):
        t = self.t
        did = self.query.get("id", "")
        name = next((d["name"] for d in self.hub.documents() if d["id"] == did), "")
        try:
            z, spine = self.epub_book(did)
        except PermissionError:
            return self.redirect("", t("This EPUB is protected (DRM): read it on the Kobo."), err=True)
        except Exception:
            return self.redirect("", t("Couldn't open that file: ") + name, err=True)
        rows = "".join('<a class="card" style="display:block" href="%sread/%s/%s">%s</a>'
                       % (self.prefix, esc(did), urllib.parse.quote(path), esc(title or t("Chapter %d", i + 1)))
                       for i, (path, title) in enumerate(spine))
        self.page(name, "<h2>%s</h2>%s" % (t("Contents"), rows), None)

    READER_CSS = ("body{max-width:40em;margin:0 auto;padding:6px 10px 24px;font-size:1.05em;line-height:1.5}"
                  "img,svg{max-width:100%;height:auto}"
                  ".ebk-nav{display:flex;justify-content:space-between;gap:6px;margin:6px 0;font:600 14px sans-serif}"
                  ".ebk-nav a{color:#0d6e62;text-decoration:none;padding:5px 11px;border:1.5px solid #0d6e62;border-radius:999px}")

    def send_epub_part(self, rest):
        did, _, inner = rest.partition("/")
        inner = urllib.parse.unquote(inner)
        try:
            z, spine = self.epub_book(did)
            data = z.read(inner)
        except Exception:
            return self.send(404, "Not found", "text/plain")
        ext = inner.rsplit(".", 1)[-1].lower()
        ctype = {"css": "text/css", "jpg": "image/jpeg", "jpeg": "image/jpeg", "png": "image/png",
                 "gif": "image/gif", "svg": "image/svg+xml", "webp": "image/webp", "ttf": "font/ttf",
                 "otf": "font/otf", "woff": "font/woff", "woff2": "font/woff2"}.get(ext)
        paths = [p for p, _ in spine]
        if inner in paths:
            # A chapter: add a way back to the contents and on to the neighbouring chapters.
            i, t = paths.index(inner), self.t
            link = lambda j, label: ('<a href="%sread/%s/%s">%s</a>' % (self.prefix, did, urllib.parse.quote(paths[j]), label)
                                     if 0 <= j < len(paths) else "<span></span>")
            nav = ('<div class="ebk-nav">%s<a href="%sui/read-doc?id=%s">%s</a>%s</div>'
                   % (link(i - 1, esc(t("‹ Previous"))), self.prefix, did, esc(t("Contents")), link(i + 1, esc(t("Next ›")))))
            text = data.decode("utf-8", "replace")
            head = ('<meta name="viewport" content="width=device-width, initial-scale=1">'
                    '<style>%s</style>' % self.READER_CSS)
            text = re.sub(r"(<head[^>]*>)", lambda m: m.group(1) + head, text, count=1, flags=re.I)
            text = re.sub(r"(<body[^>]*>)", lambda m: m.group(1) + nav, text, count=1, flags=re.I)
            text = re.sub(r"(</body>)", lambda m: nav + m.group(1), text, count=1, flags=re.I)
            return self.send(200, text, "text/html; charset=utf-8")
        return self.send(200, data, ctype or "application/octet-stream")

    @staticmethod
    def hold_ready(h):
        return bool(h.get("available") or h.get("notified") or str(h.get("status", "")).lower() == "informed")

    def loan_cover(self, rid):
        try:
            return self.hub.record(rid)["cover"] if rid else ""
        except Exception:
            return ""

    def ui_loans(self):
        t = self.t
        hub = self.hub
        if not hub.logged_in():
            return self.page(t("My loans"), self.setup_warning(), "loans")
        if hub.loans is None or self.query.get("refresh"):
            hub.refresh()
        body = self.setup_warning()
        if hub.loans_error:
            body += '<div class="msg err">%s</div>' % esc(t("Couldn't update from eBiblio: %s", hub.loans_error))
        body += '<h1>%s</h1>' % t("My loans")
        if not hub.loans:
            body += '<div class="card small">%s</div>' % t('No loans right now. <a href="%s">Find a book</a>',
                                                           self.prefix + "ui/search")
        for c in hub.loans or []:
            cid = str(c.get("id"))
            title, author = hub.loan_title(c)
            st = hub.state["loans"].get(cid, {})
            s = st.get("status")
            if s == "ready":
                kobo = '<span class="badge b-ok">%s</span>' % t("✓ Ready for the Kobo")
            elif s == "working":
                kobo = '<span class="badge b-warn">%s</span> <span class="small">%s</span>' % (
                    t("Preparing the e-book…"), t("reload in a moment"))
            elif s == "error":
                kobo = ('<span class="badge b-bad">%s</span><div class="small">%s</div>'
                        % (t("Couldn't prepare it"), esc(self.t_msg(st.get("error") or ""))))
            elif s == "skipped":
                kobo = '<span class="badge b-warn">%s</span>' % esc(self.t_msg(st.get("error") or ""))
            else:
                kobo = '<span class="badge b-info">%s</span>' % t("Not downloaded")
            end = hub.loan_end(c)
            due = t("Due %s · %s", end.astimezone().strftime("%d/%m"), self.days_left(end)) if end else ""
            buttons = ""
            if s == "error":
                buttons += self.post_button("retry", t("Retry"), {"id": cid}, "main")
            if not self.is_kobo and self.can_read_online(c):
                buttons += '<a class="btn main" href="%sui/read-loan?id=%s">%s</a>' % (self.prefix, esc(cid), t("Read online"))
            buttons += self.post_button("renew", t("Renew"), {"id": cid})
            if c.get("returnable", True) is not False or hub.loan_file(cid):
                buttons += '<a class="btn danger" href="%sui/confirm-return?id=%s">%s</a>' % (self.prefix, esc(cid), t("Return"))
            body += ('<div class="card item">%s<div><a class="ttl" href="%sui/book?id=%s">%s</a><div class="by">%s</div>'
                     '<div class="meta">%s</div>%s<div class="acts">%s</div></div></div>'
                     % (self.cover(self.loan_cover(c.get("recordId"))), self.prefix, esc(c.get("recordId") or ""),
                        esc(title), esc(author), esc(due), kobo, buttons))
        if any(hub.state["loans"].get(str(c.get("id")), {}).get("status") == "ready" for c in hub.loans or []):
            body += '<p class="small">%s</p>' % self.sync_hint()
        if hub.holds:
            body += "<h2>%s</h2>" % t("Reservations")
            for h in hub.holds:
                title, author = hub.loan_title(h)
                pos = h.get("holdQueuePosition") or h.get("position")
                if self.hold_ready(h):
                    state = '<span class="badge b-ok">%s</span>' % t("Available for you now")
                    buttons = self.post_button("borrow", t("Borrow"), {"id": h.get("recordId")}, "main")
                else:
                    state = '<span class="badge b-warn">%s</span>' % (esc(t("Position %s in the queue", pos)) if pos
                                                                     else t("Waiting"))
                    buttons = ""
                buttons += self.post_button("cancel", t("Cancel reservation"), {"id": h.get("id")}, "danger")
                body += ('<div class="card item">%s<div><span class="ttl">%s</span><div class="by">%s</div>%s'
                         '<div class="acts">%s</div></div></div>'
                         % (self.cover(self.loan_cover(h.get("recordId"))), esc(title), esc(author), state, buttons))
        body += '<p><a class="btn" href="%sui/loans?refresh=1">%s</a></p>' % (self.prefix, t("Refresh"))
        self.page(t("My loans"), body, "loans")

    def ui_settings(self):
        t = self.t
        hub = self.hub
        act, user, _ = hub.account()
        p = self.prefix
        body = "<h1>%s</h1>" % t("Settings")
        # Language
        pref = hub.cfg.get("ui_lang", "auto")
        body += ('<h2>%s</h2><div class="card"><form method="post" action="%sui/language"><div class="sbar">'
                 '<select name="lang" style="margin:0;flex:1">%s</select><button>%s</button></div></form>'
                 '<p class="small">%s</p></div>'
                 % (t("Language of the app"), p,
                    "".join('<option value="%s"%s>%s</option>' % (k, " selected" if pref == k else "", t(v))
                            for k, v in i18n.LANGUAGES.items()),
                    t("Save"), t("Automatic follows the phone's language (Catalan if it is in the phone's list). "
                                 "The Kobo's messages follow it too.")))
        # eBiblio
        body += '<h2>%s</h2><div class="card">' % t("eBiblio account")
        if hub.logged_in():
            body += '<p>%s</p>' % t("Signed in as <b>%s</b>.", esc(hub.cfg.get("odilo_user")))
        body += ('<details%s><summary>%s</summary><form method="post" action="%sui/login">'
                 '<label>%s</label><input type="text" name="user" value="%s" autocomplete="username">'
                 '<label>%s</label><input type="password" name="password" autocomplete="current-password">'
                 '<button class="main">%s</button></form></details></div>'
                 % ("" if hub.logged_in() else " open", t("Change user") if hub.logged_in() else t("Sign in"),
                    p, t("User (card number or ID)"), esc(hub.cfg.get("odilo_user") or ""), t("Password"),
                    t("Save and test")))
        # ByteBooks
        body += '<h2>%s</h2><div class="card">' % t("ByteBooks (Adobe DRM) account")
        if act:
            body += "<p>%s</p>" % t("Using <b>%s</b>. The Kobo must be authorized with the same account.",
                                    esc(user or t("an ANONYMOUS authorization (the Kobo can't use it!)")))
        else:
            body += "<p>%s</p>" % t("Not set up yet.")
        body += ('<details%s><summary>%s</summary><form method="post" action="%sui/activate"><p class="small">%s</p>'
                 '<input type="email" name="email" placeholder="%s">'
                 '<input type="password" name="password" placeholder="%s"><button class="main">%s</button></form>'
                 '<form method="post" action="%sui/import" enctype="multipart/form-data">'
                 '<p class="small">%s</p>'
                 '<input type="file" name="file" accept=".zip,application/zip"> <button>%s</button></form>'
                 '</details></div>'
                 % ("" if act else " open", t("Change account") if act else t("Sign in"), p,
                    t("Uses one of the ByteBooks ID's device activations. If the Kobo already has an Adobe ID, "
                      "use a ByteBooks ID with the same email."),
                    t("email"), t("password"), t("Authorize this phone"), p,
                    t("Or import an authorization (ZIP) copied from another phone or made on a computer with <code>ebk phone-export</code>. It uses no new activation:"), t("Import")))
        # Options
        auto = hub.cfg.get("auto_download")
        body += ('<h2>%s</h2><div class="card"><form method="post" action="%sui/option">'
                 '<input type="hidden" name="auto_download" value="%s"><button%s>%s</button></form>'
                 '<p class="small">%s</p></div>'
                 % (t("Downloads"), p, "0" if auto else "1", ' class="main"' if auto else "",
                    t("Automatic download: ON") if auto else t("Automatic download: OFF"),
                    t("Automatic: every loan (also ones made on the website) is prepared for the Kobo. You can "
                      "still return a downloaded book early from My loans.")))
        # Kobo
        urls = hub.lan_urls()
        body += '<h2>%s</h2><div class="card">' % t("Kobo")
        last = hub.last_kobo_check(self.lang)
        if last:
            when = datetime.fromtimestamp(last[0]).strftime("%d/%m %H:%M")
            body += '<div class="msg%s">%s<div class="small">%s</div></div>' % (
                "" if last[1] else " err", esc(last[2]), t("Kobo's last sync: %s", when))
        else:
            body += '<p class="small">%s</p>' % t("The Kobo hasn't synced yet. Its first sync checks that it uses "
                                                  "the same account as this app.")
        if not self.is_kobo:
            body += ('<details><summary>%s</summary><ol><li>%s</li><li>%s</li><li>%s</li><li>%s</li></ol>'
                     '<a class="btn main" href="%sui/kobo-install">%s</a> '
                     '<a class="btn" href="%sui/kobo-save">%s</a><p class="small">%s</p></details>'
                     % (t("Set up a Kobo"),
                        t("Connect the Kobo to this phone with a USB-C cable (or an adapter) and tap <i>Connect</i> "
                          "on the Kobo."),
                        t("Tap <b>Install on the Kobo</b>, open the Kobo's drive (KOBOeReader) and allow access to it."),
                        t("Eject the Kobo and unplug it. It installs NickelMenu and restarts."),
                        t("On the Kobo, join the Wi-Fi (or this phone's hotspot), open <b>eBiblio</b> in the menu, "
                          "then <b>%s</b> in its menu (bottom right).",
                          esc(i18n.kobo_text(hub.kobo_lang(), "eBiblio sync"))),
                        p, t("Install on the Kobo"), p, t("Save setup ZIP"),
                        t("No cable? Save the ZIP and unzip it onto the Kobo's drive from any computer, merging its "
                          "hidden <code>.kobo</code> and <code>.adds</code> folders. The ZIP holds the Kobo's pairing "
                          "secret: delete it afterwards. Installing again is harmless.")))
        if not self.is_kobo:
            body += ('<details><summary>%s</summary><p class="small">%s</p>'
                     '<label>%s</label><div class="sbar"><input type="text" readonly value="%s" '
                     'style="margin:0;font-family:monospace"><a class="btn" href="%sui/share-pairing">%s</a></div>'
                     '<form method="post" action="%sui/pair" style="margin-top:12px"><label>%s</label>'
                     '<input type="text" name="code" autocomplete="off" autocapitalize="off" spellcheck="false" '
                     'style="font-family:monospace"><button>%s</button></form><p class="small">%s</p></details>'
                     % (t("Use with another phone"),
                        t("Two phones can serve the same Kobo if they share one pairing code. On the other "
                          "phone, enter this phone's code; the Kobo then uses whichever phone it finds."),
                        t("This phone's pairing code"), esc(hub.token), p, t("Share"), p,
                        t("Code from the other phone"), t("Use this code"),
                        t("Keep the code private: with it, anyone on the same Wi-Fi can use this app's pages.")))
        body += '<p class="small">%s</p></div>' % t(
            "The Kobo finds this phone by itself on the same Wi-Fi or on its hotspot. Address now: %s",
            esc(", ".join(u.rsplit("/", 1)[0] for u in urls) or "?"))
        # App updates (phone only)
        if not self.is_kobo:
            body += '<h2 id="app">%s</h2><div class="card">' % t("App")
            if hub.app_version:
                body += '<p>%s</p>' % t("Version <b>%s</b>, installed %s.", esc(hub.app_version),
                                        short_date(hub.app_installed))
            u = hub.update
            if u:
                if u.get("error"):
                    body += '<div class="msg err">%s</div>' % esc(t("Couldn't check for updates: %s", u["error"]))
                elif u.get("newer"):
                    body += '<div class="msg info">%s</div>' % t(
                        "A new version is available (published %s%s).", short_date(u.get("modified")),
                        ", %.1f MB" % (u["size"] / 1e6) if u.get("size") else "")
                elif u.get("newer") is False:
                    body += '<div class="msg">%s</div>' % t("You have the latest version (published %s).",
                                                            short_date(u.get("modified")))
                body += '<p class="small">%s</p>' % t("Last checked %s.", short_date(u.get("time")))
            body += ('<a class="btn main" href="%sui/app-update">%s</a>%s'
                     '<details><summary>%s</summary><form method="post" action="%sui/update-url">'
                     '<input type="url" name="url" value="%s"><button>%s</button></form>'
                     '<p class="small">%s</p></details></div>'
                     % (p, t("Download and install"), self.post_button("update-check", t("Check now"), {}),
                        t("Update address"), p, esc(hub.cfg.get("update_url")), t("Save"),
                        t("The app checks this address once a day. Android only installs an update signed like the "
                          "installed app, and asks you to confirm.")))
        self.page(t("Settings"), body, "settings")

    def ui_kobo_install(self):
        # The phone app intercepts this link; any other browser lands here.
        self.redirect("settings", self.t("Installing over a cable only works in the phone app. "
                                         "Use Save setup ZIP instead."), err=True)

    def ui_kobo_save(self):
        # The phone app intercepts this link to save the file; a normal browser just downloads it.
        self.send(303, b"", headers={"Location": self.prefix + "kobo-setup.zip"})

    def ui_share_pairing(self):
        # The phone app intercepts this link and opens Android's share sheet.
        self.redirect("settings", self.t("Pairing code for eBiblio Kobo: ") + self.hub.token)

    def ui_app_update(self):
        # The phone app intercepts this link and installs the APK; a normal browser downloads it.
        self.send(303, b"", headers={"Location": self.hub.cfg.get("update_url")})

    # ------------------------------------------------------------------ actions

    def post_borrow(self, f):
        title = self.hub.borrow(f.get("id", ""))
        self.redirect("loans", self.t("Borrowed “%s”. It's being prepared for the Kobo.", title))

    def post_reserve(self, f):
        title = self.hub.reserve(f.get("id", ""))
        self.redirect("loans", self.t("Reserved “%s”. You'll get it when a copy is free.", title))

    def post_return(self, f):
        self.hub.return_loan(f.get("id", ""))
        self.redirect("loans", self.t("Returned. It will disappear from the Kobo at the next sync."))

    def post_renew(self, f):
        self.hub.renew(f.get("id", ""))
        self.redirect("loans", self.t("Renewed."))

    def post_cancel(self, f):
        self.hub.cancel_hold(f.get("id", ""))
        self.redirect("loans", self.t("Reservation cancelled."))

    def post_retry(self, f):
        self.hub.retry(f.get("id", ""))
        self.redirect("loans", self.t("Trying again…"))

    def post_login(self, f):
        try:
            name = self.hub.set_odilo_login(f.get("user", "").strip(), f.get("password", ""))
        except OdiloError as e:
            return self.redirect("settings", self.t("Login failed: %s", self.t_msg(str(e))), err=True)
        self.redirect("settings", self.t("Signed in to eBiblio as %s.", name))

    def post_import(self, f):
        data = f.get("file")
        if not isinstance(data, bytes) or not data:
            return self.redirect("settings", self.t("Choose the ZIP file first."), err=True)
        before = self.hub.token
        try:
            user = self.hub.import_bundle(data)
        except Exception as e:
            return self.redirect("settings", self.t("Import failed: %s", e), err=True)
        self.hub.refresh_async()
        msg = self.t("Imported the ByteBooks account %s.", user or self.t("(anonymous)"))
        if self.hub.token != before:
            msg += self.t(" It also brought the computer's Kobo pairing: if you set up the Kobo from this "
                          "phone, tap Install on the Kobo again.")
        # The token is part of every URL, so go to the new one.
        self.send(303, b"", headers={"Location": "/%s/ui/settings?%s" % (
            self.hub.token, urllib.parse.urlencode({"msg": msg}))})

    def post_activate(self, f):
        try:
            user = self.hub.activate_account(f.get("email", "").strip(), f.get("password", ""))
        except Exception as e:
            return self.redirect("settings", self.t_msg(str(e)), err=True)
        self.redirect("settings", self.t("This phone is now authorized as %s.", user))

    def post_option(self, f):
        self.hub.set_option("auto_download", f.get("auto_download") == "1")
        if f.get("auto_download") == "1":
            self.hub.refresh_async()
        self.redirect("settings")

    def post_language(self, f):
        lang = f.get("lang", "auto")
        self.hub.set_option("ui_lang", lang if lang in i18n.LANGUAGES else "auto")
        self._lang = i18n.pick(self.hub.cfg["ui_lang"], self.headers.get("Accept-Language"))
        if not self.is_kobo:
            self.hub.saw_phone_language(self._lang)
        self.redirect("settings", self.t("Language saved."))

    def post_pair(self, f):
        code = (f.get("code") or "").strip()
        if code == self.hub.token:
            return self.redirect("settings", self.t("This phone already uses that code."))
        try:
            self.hub.set_token(code)
        except ValueError as e:
            return self.redirect("settings", self.t_msg(str(e)), err=True)
        # The code is part of every URL, so continue on the new one.
        self.send(303, b"", headers={"Location": "/%s/ui/settings?%s" % (self.hub.token, urllib.parse.urlencode(
            {"msg": self.t("Paired: this phone now uses the same code, so it serves the same Kobo.")}))})

    def post_add_doc(self, f):
        data = f.get("file")
        if not isinstance(data, bytes) or not data:
            return self.redirect("", self.t("Choose a file first."), err=True)
        tmp = os.path.join(self.hub.docs_dir, ".incoming-%d" % threading.get_ident())
        with open(tmp, "wb") as out:
            out.write(data)
        try:
            d = self.hub.add_document(tmp, f.get("file.filename") or "Document")
        except ValueError as e:
            return self.redirect("", self.t_msg(str(e)), err=True)
        self.redirect("", self.t("“%s” goes to the Kobo at its next sync.", d["name"]))

    def post_remove_doc(self, f):
        self.hub.remove_document(f.get("id", ""))
        self.redirect("", self.t("Removed from the phone. If the Kobo already has it, delete it there."))

    def post_update_url(self, f):
        try:
            url = self.hub.set_update_url(f.get("url", ""))
        except ValueError as e:
            return self.redirect("settings#app", self.t_msg(str(e)), err=True)
        self.redirect("settings#app", self.t("Update address saved: %s", url))

    def post_update_check(self, f):
        t = self.t
        u = self.hub.check_update()
        if u.get("error"):
            return self.redirect("settings#app", t("Couldn't check: %s", u["error"]), err=True)
        if u.get("newer"):
            return self.redirect("settings#app", t("A new version is available."))
        if u.get("newer") is False:
            return self.redirect("settings#app", t("You have the latest version."))
        self.redirect("settings#app", t("The update file is there (published %s).", short_date(u.get("modified"))))


def serve(hub, host="0.0.0.0", port=None):
    Handler.hub = hub
    srv = http.server.ThreadingHTTPServer((host, port or hub.port), Handler)
    srv.daemon_threads = True
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv
