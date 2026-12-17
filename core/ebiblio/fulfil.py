"""Adobe/ByteBooks (ADEPT) account and ACSM fulfilment, without Calibre.

Wraps the ADEPT code vendored from the ACSM Input plugin (ebiblio.adept). The account is
three files (activation.xml, device.xml, devicesalt) in one folder: either cloned from the
Calibre plugin (its "Export account activation data" ZIP, or `ebk phone-export`), or a new
authorization made here with a ByteBooks ID.
"""

import hashlib
import io
import os
import re
import shutil
import tempfile
import threading
import zipfile
from xml.etree import ElementTree as ET

from .adept import libadobe

ADEPT = "{http://ns.adobe.com/adept}"
ACCOUNT_FILES = ("activation.xml", "device.xml", "devicesalt")
_lock = threading.Lock()        # the ADEPT code keeps global state; one operation at a time


def use_account_dir(path):
    os.makedirs(path, exist_ok=True)
    libadobe.update_account_path(path)


def account_info(path):
    """(activated, username or None, user UUID or None)."""
    try:
        x = ET.parse(os.path.join(path, "activation.xml")).getroot()
    except Exception:
        return False, None, None
    cred = x.find(ADEPT + "credentials")
    if cred is None or x.find(ADEPT + "activationToken") is None:
        return False, None, None
    return True, cred.findtext(ADEPT + "username"), cred.findtext(ADEPT + "user")


def import_account_zip(data, path):
    """Install an activation exported from the Calibre plugin (ZIP with the three files,
    possibly inside a folder)."""
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        found = {}
        for n in z.namelist():
            base = n.rsplit("/", 1)[-1]
            if base in ACCOUNT_FILES:
                found[base] = z.read(n)
    missing = [f for f in ACCOUNT_FILES if f not in found]
    if missing:
        raise ValueError("The ZIP has no %s." % ", ".join(missing))
    os.makedirs(path, exist_ok=True)
    for name, content in found.items():
        with open(os.path.join(path, name), "wb") as f:
            f.write(content)
    # Loan tokens kept by the app this came from (only plain file names, nothing else).
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        for n in z.namelist():
            parts = n.split("/")
            if len(parts) >= 2 and parts[-2] == LOAN_TOKENS and re.fullmatch(r"[\w.-]+\.xml", parts[-1]):
                os.makedirs(os.path.join(path, LOAN_TOKENS), exist_ok=True)
                with open(os.path.join(path, LOAN_TOKENS, parts[-1]), "wb") as f:
                    f.write(z.read(n))
    activated, user, _ = account_info(path)
    if not activated:
        raise ValueError("That activation is incomplete.")
    return user


def activate(path, email, password):
    """New authorization with a ByteBooks ID (uses one of the account's activations)."""
    from .adept.libadobe import createDeviceKeyFile
    from .adept.libadobeAccount import createDeviceFile, createUser, signIn, activateDevice
    with _lock:
        use_account_dir(path)
        createDeviceKeyFile()
        if createDeviceFile(True, 0) is False:
            raise RuntimeError("Couldn't create the device file.")
        ok, resp = createUser(0, None, None)
        if ok is False:
            raise RuntimeError("Couldn't create the user: %s" % resp)
        ok, resp = signIn("AdobeID", email, password)
        if ok is False:
            raise RuntimeError("ByteBooks login failed: %s" % resp)
        ok, resp = activateDevice(0, None)
        if ok is False:
            raise RuntimeError("Activation failed: %s" % resp)
    return account_info(path)[1]


def fulfil(acsm_bytes, account_dir, out_dir, name_hint="Book"):
    """Exchange an .acsm for the DRM-protected book. Returns the path of the EPUB/PDF in out_dir."""
    from .adept.libadobe import sendHTTPRequest_DL2FILE, safe_xml_parser, DOWNLOAD_FILE_ERROR
    from .adept.libadobeFulfill import buildRights, fulfill
    from .adept.libpdf import patch_drm_into_pdf
    from lxml import etree

    activated, user, _ = account_info(account_dir)
    if not activated:
        raise RuntimeError("No ByteBooks account set up yet (Settings).")
    os.makedirs(out_dir, exist_ok=True)
    tmpdir = tempfile.mkdtemp(prefix="fulfil-", dir=out_dir)
    try:
        acsm_path = os.path.join(tmpdir, "book.acsm")
        with open(acsm_path, "wb") as f:
            f.write(acsm_bytes)
        with _lock:
            use_account_dir(account_dir)
            ok, reply = fulfill(acsm_path, True)
            if not ok:
                raise RuntimeError("Fulfilment failed: %s" % str(reply)[:400])
            resp = etree.fromstring(reply.encode("utf-8") if isinstance(reply, str) else reply,
                                    parser=safe_xml_parser())
            info = resp.find("./%sfulfillmentResult/%sresourceItemInfo" % (ADEPT, ADEPT))
            src = info.findtext(ADEPT + "src")
            if not src:
                raise RuntimeError("The fulfilment answer has no download link.")
            loan_token = resp.find(".//" + ADEPT + "loanToken")
            if loan_token is not None:
                store_loan_token(account_dir, loan_token)
            rights = buildRights(info.find(ADEPT + "licenseToken"))
            if rights is None:
                raise RuntimeError("Building rights.xml failed.")
            blob = os.path.join(tmpdir, "book.bin")
            status = sendHTTPRequest_DL2FILE(src, blob, False)
            if status == DOWNLOAD_FILE_ERROR or status != 200:
                raise RuntimeError("Book download failed (%s)." % status)
            with open(blob, "rb") as f:
                head = f.read(8)
            if head.startswith(b"PK"):
                out = os.path.join(tmpdir, "book.epub")
                shutil.move(blob, out)
                with zipfile.ZipFile(out, "a") as z:
                    z.writestr("META-INF/rights.xml", rights)
            elif head.startswith(b"%PDF"):
                out = os.path.join(tmpdir, "book.pdf")
                resource = ET.fromstring(rights).findtext("./%slicenseToken/%sresource" % (ADEPT, ADEPT))
                if not patch_drm_into_pdf(blob, rights, out, resource):
                    raise RuntimeError("Patching the PDF failed.")
            else:
                raise RuntimeError("Downloaded file is neither EPUB nor PDF.")
        final = os.path.join(out_dir, "." + name_hint + os.path.splitext(out)[1])
        shutil.move(out, final)
        return final
    finally:
        shutil.rmtree(tmpdir, ignore_errors=True)



def book_rights(path):
    """The <licenseToken> of a downloaded book (EPUB, or PDF with its rights inside), or None."""
    try:
        if path.lower().endswith(".epub"):
            with zipfile.ZipFile(path) as z:
                data = z.read("META-INF/rights.xml")
        else:
            with open(path, "rb") as f:
                raw = f.read()
            m = re.search(rb"<adept:rights.*?</adept:rights>", raw, re.S)
            if not m:
                return None
            data = m.group(0)
        return ET.fromstring(data).find(ADEPT + "licenseToken")
    except Exception:
        return None


def return_loan(account_dir, book_path):
    """Return a downloaded loan the way Adobe Digital Editions' "Return borrowed item" does:
    tell the library's Adobe server, which ends the loan at the library as well. eBiblio
    refuses its own early return once a book has been downloaded, but accepts this one.
    Returns (ok, message)."""
    from .adept.libadobeFulfill import getAvailableCertTypes, tryReturnBook
    tok = book_rights(book_path)
    if tok is None:
        return False, "No loan information in the book."
    p = ADEPT + "permissions/" + ADEPT + "display/" + ADEPT + "loan"
    data = {"user": tok.findtext(ADEPT + "user"), "device": tok.findtext(ADEPT + "device"),
            "operatorURL": tok.findtext(ADEPT + "operatorURL"),
            "loanID": tok.findtext(p) or tok.findtext(ADEPT + "fulfillment")}
    if not (data["user"] and data["operatorURL"] and data["loanID"]):
        return False, "Incomplete loan information in the book."
    with _lock:
        use_account_dir(account_dir)
        has_bytebooks, has_adobe = getAvailableCertTypes()
        ok, msg = tryReturnBook(dict(data, useByteBooks=has_bytebooks))
        if not ok and has_bytebooks and has_adobe:
            ok, msg = tryReturnBook(dict(data, useByteBooks=False))
    return ok, str(msg)[:300]

# ---------------------------------------------------------------------- library loan tokens
#
# A *loaned* book opens on a reader only if the reader's activation.xml also holds the
# library's signed <loanToken> (bound to the user and the loans, not to a device) and the
# license server's certificate (<licenseServices>). Adobe Digital Editions copies both when
# it transfers a loan; without them a Kobo says W_ADEPT_CORE_NO_LOAN_TOKENS_FOUND. The token
# comes with every fulfilment reply; a newer one from the same operator (library server)
# covers all of that operator's current loans, so one is kept per operator.

LOAN_TOKENS = "loantokens"


def store_loan_token(account_dir, node):
    from lxml import etree
    op = (node.findtext(ADEPT + "operatorURL") or "").strip()
    if not op:
        return
    folder = os.path.join(account_dir, LOAN_TOKENS)
    os.makedirs(folder, exist_ok=True)
    path = os.path.join(folder, hashlib.sha1(op.encode("utf-8")).hexdigest()[:16] + ".xml")
    with open(path + ".tmp", "wb") as f:
        f.write(etree.tostring(node))
    os.replace(path + ".tmp", path)


def loan_tokens(account_dir):
    from lxml import etree
    folder = os.path.join(account_dir, LOAN_TOKENS)
    out = []
    for name in sorted(os.listdir(folder)) if os.path.isdir(folder) else []:
        if name.endswith(".xml"):
            try:
                out.append(etree.parse(os.path.join(folder, name)).getroot())
            except Exception:
                pass
    return out


def loans_with_token(account_dir):
    """Loan IDs (the books' fulfillment IDs) covered by a stored loan token."""
    return {(l.text or "").strip() for t in loan_tokens(account_dir) for l in t.findall(ADEPT + "loan")}


def reader_loan_data(account_dir):
    """The loan tokens and license services to add to a reader's activation.xml, as XML
    elements in the default ADEPT namespace (the reader's <activationInfo> declares it), one
    per line. Empty if there is no token. The tokens' signatures cover only namespaces, names
    and non-blank text, so writing them without a prefix and re-indented keeps them valid."""
    from lxml import etree
    tokens = loan_tokens(account_dir)
    if not tokens:
        return ""
    ns = ADEPT[1:-1]
    root = etree.Element(ADEPT + "activationInfo", nsmap={None: ns})

    def copy(parent, node):
        el = etree.SubElement(parent, node.tag, attrib=dict(node.attrib))
        el.text = (node.text or "").strip() or None
        for child in node:
            if isinstance(child.tag, str):
                copy(el, child)
        return el

    for t in tokens:
        copy(root, t)
    try:
        services = etree.parse(os.path.join(account_dir, "activation.xml")).getroot().find(ADEPT + "licenseServices")
        if services is not None:
            copy(root, services)
    except Exception:
        pass
    lines = []
    for el in root:
        text = etree.tostring(el, encoding="unicode")
        lines.append(text.replace(' xmlns="%s"' % ns, ""))
    return "\n".join(lines) + "\n"
