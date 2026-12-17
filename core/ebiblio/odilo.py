"""Client for eBiblio Catalunya / Biblio Digital (Odilo OPAC API v2).

Makes the same calls as the official web app at https://biblioteca.ebiblio.cat:
an anonymous app token (client credentials embedded in the web app), then the
patron's login, search, borrow, reserve, list loans and fetch the .acsm of a loan.
"""

import base64
import http.cookiejar
import json
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

BASE = "https://biblioteca.ebiblio.cat/opac/api/v2"
APP_CLIENT = ("NgOpac", "kvFqFy1i0Y4eUJhM")     # from the web app's environment config
LIBRARY = "BI360"                               # the only login option ("eBiblio Cataluña")
USER_AGENT = "Mozilla/5.0 (Linux; Android 14) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Mobile Safari/537.36"


SEARCH_FIELDS = {"all": "Everything", "title": "Title", "author": "Author", "subject": "Subject",
                 "publisher": "Publisher"}
SORT_ORDERS = {"relevance:desc": "Best match", "fechaModifica_dt:desc": "Newest in eBiblio",
               "fechapublicacionSingle:desc": "Newest published", "tituloExact_s:asc": "Title A–Z",
               "autorExact_s:asc": "Author A–Z"}


class OdiloError(Exception):
    def __init__(self, msg, status=None, code=None):
        super().__init__(msg)
        self.status = status
        self.code = code


ERROR_TEXT = {
    "ERROR_USER_BLOCKED": "Your library account is blocked.",
    "ERROR_USER_END_DATE": "Your library membership has expired.",
    "ERROR_ACCOUNT_PENDING_VERIFY": "Your account still has to be verified.",
    "ERROR_CHECKOUT_LIMIT_BY_LIBRARY_SURPASSED": "You already have the maximum number of loans.",
}


class Odilo:
    def __init__(self, user_id=None, password=None):
        self.user_id = user_id
        self.password = password
        self.patron_id = None
        self.patron = None
        self._token = None
        self._token_until = 0
        self._lock = threading.RLock()
        self._jar = http.cookiejar.CookieJar()
        self._opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(self._jar))

    # ------------------------------------------------------------------ plumbing

    def _raw(self, method, path, params=None, form=None, json_body=None, headers=None, auth=True, timeout=30):
        url = path if path.startswith("http") else BASE + path
        if params:
            url += ("&" if "?" in url else "?") + urllib.parse.urlencode(
                {k: v for k, v in params.items() if v is not None})
        data, ctype = None, None
        if form is not None:
            data, ctype = urllib.parse.urlencode(form).encode(), "application/x-www-form-urlencoded;charset=UTF-8"
        elif json_body is not None:
            data, ctype = json.dumps(json_body).encode(), "application/json"
        req = urllib.request.Request(url, data=data, method=method)
        req.add_header("User-Agent", USER_AGENT)
        req.add_header("Accept", "application/json, text/plain, */*")
        if ctype:
            req.add_header("Content-Type", ctype)
        if auth:
            req.add_header("Authorization", "Bearer " + self._app_token())
        for k, v in (headers or {}).items():
            req.add_header(k, v)
        try:
            with self._opener.open(req, timeout=timeout) as r:
                return r.status, r.read(), r.headers.get("Content-Type", "")
        except urllib.error.HTTPError as e:
            return e.code, e.read(), e.headers.get("Content-Type", "")

    def _call(self, method, path, retry=True, **kw):
        status, body, ctype = self._raw(method, path, **kw)
        if status == 401 and retry and kw.get("auth", True):
            # Token or session expired: start over (new token, log in again).
            with self._lock:
                self._token = None
                self.patron_id = None
            if path != "/login" and self.user_id:
                self.login()
            return self._call(method, path, retry=False, **kw)
        if status >= 400:
            code, msg = None, body[:300].decode("utf-8", "replace")
            try:
                j = json.loads(body)
                code = j.get("errorCode") or j.get("ERROR") or j.get("error")
                msg = ERROR_TEXT.get(code) or j.get("message") or j.get("errorMessage") or code or msg
            except Exception:
                pass
            raise OdiloError("%s (HTTP %d)" % (msg, status), status, code)
        if not body:
            return None
        if "json" in ctype or body[:1] in (b"{", b"["):
            try:
                return json.loads(body)
            except ValueError:
                pass
        return body

    def _app_token(self):
        with self._lock:
            if self._token and time.time() < self._token_until:
                return self._token
            basic = base64.b64encode(("%s:%s" % APP_CLIENT).encode()).decode()
            status, body, _ = self._raw("POST", "/token", form={"grant_type": "client_credentials"},
                                        headers={"Authorization": "Basic " + basic}, auth=False)
            if status != 200:
                raise OdiloError("eBiblio refused the app token (HTTP %d)" % status, status)
            j = json.loads(body)
            self._token = j["token"]
            self._token_until = time.time() + int(j.get("expiresIn", 3600)) - 300
            return self._token

    # ------------------------------------------------------------------ account

    def login(self):
        if not self.user_id or not self.password:
            raise OdiloError("No eBiblio user/password configured.")
        with self._lock:
            j = self._call("POST", "/login", retry=False,
                           form={"userId": self.user_id, "password": self.password, "library": LIBRARY})
            if not isinstance(j, dict) or "id" not in j:
                raise OdiloError("Unexpected login answer: %r" % (j,))
            self.patron = j
            self.patron_id = j["id"]
            return j

    def _pid(self):
        if not self.patron_id:
            self.login()
        return self.patron_id

    # ------------------------------------------------------------------ catalogue

    def search(self, query, offset=0, limit=20, field="all", available=False, language=None,
               subject=None, order=None):
        """Ebooks matching `query` (in all fields, or only in one of SEARCH_FIELDS), with
        availability. Returns {"total", "records", "facets": {facet: [(value, label, count)]}}."""
        query = (query or "").strip()
        if query and field in SEARCH_FIELDS and field != "all":
            query = '%s:"%s"' % (field, query.replace('"', " "))
        facets = ['format_facet_ss:"EBOOK"']
        if available:
            facets.append('availability_facet_ss:"Disponible"')
        if language:
            facets.append('idioma_facet_ss:"%s"' % language.replace('"', ""))
        if subject:
            facets.append('materia_facet_ss:"%s"' % subject.replace('"', ""))
        params = {"query": query, "limit": limit, "offset": offset, "faceted": "true",
                  "availability": "true", "facets": ";".join(facets),
                  "order": order if order in SORT_ORDERS else None}
        j = self._call("GET", "/records", params=params) or {}
        out = {}
        for f in j.get("facets") or []:
            out[f.get("name")] = [(v.get("name"), v.get("nameToShow") or v.get("name"), v.get("value") or 0)
                                  for v in f.get("values") or []]
        return {"total": j.get("total") or 0, "facets": out,
                "records": [simplify_record(r) for r in j.get("records") or []]}

    def record(self, record_id):
        return simplify_record(self._call("GET", "/records/%s" % record_id))

    def availability(self, record_id):
        params = {"patronId": self.patron_id} if self.patron_id else None
        return self._call("GET", "/records/%s/availability" % record_id, params=params)

    # ------------------------------------------------------------------ loans

    def checkouts(self):
        return self._call("GET", "/patrons/%s/checkouts" % self._pid()) or []

    def holds(self):
        return self._call("GET", "/patrons/%s/holds" % self._pid()) or []

    def checkout(self, record_id):
        return self._call("POST", "/records/%s/checkout" % record_id,
                          form={"patronId": self._pid(), "from": "RESULT_SCREEN"},
                          headers={"X-Location": "0;0"})

    def hold(self, record_id):
        return self._call("POST", "/records/%s/hold" % record_id,
                          form={"patronId": self._pid(), "from": "RESULT_SCREEN"},
                          headers={"X-Location": "0;0"})

    def cancel_hold(self, hold_id):
        # The web app posts an empty JSON object here; a form body gets HTTP 415.
        self._pid()
        return self._call("POST", "/holds/%s/cancel" % hold_id, json_body={})

    def renew(self, checkout_id):
        return self._call("POST", "/checkouts/%s/renew" % checkout_id, form={"patronId": self._pid()})

    def return_checkout(self, checkout_id):
        return self._call("POST", "/checkouts/%s/return" % checkout_id, form={"patronId": self._pid()})

    def reading_url(self, checkout):
        """Link to eBiblio's online reader (Nubereader) for a loan, as the website opens it."""
        token = None
        url = checkout.get("downloadUrl") or ""
        if url:
            q = urllib.parse.urlparse(url if "//" in url else "//" + url).query
            token = (urllib.parse.parse_qs(q).get("token") or [None])[0]
        j = self._call("GET", "/checkouts/%s/download" % checkout["id"], params={
            "patronId": self._pid(), "format": "EBOOK_STREAMING", "token": token, "redirect": "no",
            "extractUrl": "yes", "recordId": checkout.get("recordId")})
        target = None
        if isinstance(j, dict):
            target = j.get("redirect") or j.get("url")
        elif isinstance(j, (bytes, bytearray)):
            s = bytes(j).decode("utf-8", "replace").strip().strip('"')
            target = s if s.startswith("http") else None
        if not target or not str(target).startswith("https://"):
            raise OdiloError("This loan can't be read online.")
        return target

    def acsm(self, checkout):
        """The .acsm (Adobe fulfilment token) of a loan, as bytes."""
        token = None
        url = checkout.get("downloadUrl") or ""
        if url:
            q = urllib.parse.urlparse(url if "//" in url else "//" + url).query
            token = (urllib.parse.parse_qs(q).get("token") or [None])[0]
        j = self._call("GET", "/checkouts/%s/download" % checkout["id"], params={
            "patronId": self._pid(), "format": "ACSM", "token": token, "redirect": "no",
            "extractUrl": "yes", "recordId": checkout.get("recordId")})
        if isinstance(j, (bytes, bytearray)) and b"fulfillmentToken" in j:
            return bytes(j)
        target = None
        if isinstance(j, dict):
            target = j.get("redirect") or j.get("url") or j.get("downloadUrl")
        elif isinstance(j, (bytes, bytearray)):
            s = bytes(j).decode("utf-8", "replace").strip().strip('"')
            if s.startswith("http"):
                target = s
        if not target:
            raise OdiloError("eBiblio gave no ACSM link: %r" % (j,))
        status, body, _ = self._raw("GET", target, auth=False)
        if status != 200 or b"fulfillmentToken" not in body:
            raise OdiloError("The ACSM download failed (HTTP %d)." % status, status)
        return body


def simplify_record(r):
    av = r.get("availability") or {}
    cover = r.get("coverImageUrl") or ((r.get("coverUrls") or {}).get("medium")) or ""
    return {
        "id": r.get("id"),
        "title": r.get("title") or "?",
        "author": r.get("author") or "",
        "cover": cover,
        "description": r.get("description") or "",
        "language": r.get("language") or "",
        "year": (r.get("publicationDate") or "")[:4],
        "publisher": r.get("publisher") or "",
        "formats": r.get("formats") or av.get("formats") or [],
        "available": bool(av.get("availableToCheckout")),
        "copies": av.get("availableCopies"),
        "total": av.get("totalCopies"),
        "queue": av.get("holdsQueueSize") or 0,
        "checkout_id": av.get("checkoutId") or "",
        "subjects": [x for x in (r.get("subjects") or []) if isinstance(x, str)][:6],
        "pages": str(r.get("fileSize")).split(",")[0].strip() if "page" in str(r.get("fileSize") or "") else "",
        "isbn": r.get("isbn") or "",
    }
