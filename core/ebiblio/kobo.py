"""What runs on the Kobo: the Wi-Fi sync script and the NickelMenu items, plus the manifest
format the server answers with. Shared by the phone app and the laptop `ebk` tool."""

import hashlib
import io
import os
import tarfile
import urllib.request
import zipfile

MAGIC = "EBIBLIO-MANIFEST 1"
DEFAULT_PORT = 8765
KOBO_FOLDER = "eBiblio"
NICKELMENU_URL = "https://github.com/pgaskin/NickelMenu/releases/download/v0.6.0/KoboRoot.tgz"


def book_id(name):
    return hashlib.sha1(name.encode("utf-8")).hexdigest()[:16]


def manifest(books):
    """books: [{"file", "path"}] currently lent. One line per book: id, size, file name."""
    lines = [MAGIC]
    for b in books:
        lines.append("%s\t%d\t%s" % (book_id(b["file"]), os.path.getsize(b["path"]), b["file"]))
    return "\n".join(lines) + "\n"


SYNC_SH = r'''#!/bin/sh
# eBiblio Wi-Fi sync (installed by the eBiblio phone app / ebk). Run from NickelMenu (< 10 s).
# Finds the phone or computer serving the loans, downloads new ones, deletes ended ones.
# Always exits 0, so NickelMenu shows the message; /tmp/ebiblio-changed tells it to refresh.
ADDS=/mnt/onboard/.adds/ebiblio
DIR="/mnt/onboard/__FOLDER__"
DELIV=$ADDS/delivered.lst                 # not .txt: the Kobo would list .txt files as books
TMP=/tmp/ebiblio
CHANGED=/tmp/ebiblio-changed
OUT=/tmp/ebiblio-out
WPID=/tmp/ebiblio-wget.pid               # the download running now, for the watchdog
DOCS=$ADDS/documents.lst                 # documents (shared from the phone) already received
MAGIC="__MAGIC__"
. "$ADDS/ebiblio.conf"                     # TOKEN=..., PORT=...
TAB=$(printf '\t')
START=$(date +%s)
left() { echo $(( 8 - $(date +%s) + START )); }
ok() { [ -s "$1" ] && [ "$(head -n 1 "$1")" = "$MAGIC" ]; }
myip() { ifconfig wlan0 2>/dev/null | sed -n 's/.*inet addr:\([0-9.]*\).*/\1/p'; }
gateway() {   # default route from /proc/net/route: hex, least significant byte first
  while read -r ifc dst g rest; do
    [ "$dst" = 00000000 ] && [ "$g" != 00000000 ] || continue
    set -- $(echo "$g" | sed 's/\(..\)\(..\)\(..\)\(..\)/\4 \3 \2 \1/')
    echo "$((0x$1)).$((0x$2)).$((0x$3)).$((0x$4))"; return
  done < /proc/net/route
}
# Merge loans.xml (from the app: <loanToken>s, <licenseServices>) into activation.xml.
# Prints the new file and exits 0; exits 1 if nothing changes, 2 if the file looks unexpected.
# Tokens of the same library server are replaced; license services the Kobo lacks are added;
# everything else stays byte for byte.
MERGE_AWK='
function opurl(t,  a) {
  if (!match(t, /<(adept:)?operatorURL>[^<]*</)) return ""
  a = substr(t, RSTART, RLENGTH - 1); sub(/^<[^>]*>/, "", a); return a
}
FNR == NR { F = F $0 "\n"; next }
{ A = A $0 "\n" }
END {
  if (index(A, "<activationInfo xmlns=\"http://ns.adobe.com/adept\"") == 0) exit 2
  if (index(A, "</activationInfo>") == 0) exit 2
  NEW = ""; rest = F; n = 0
  while (match(rest, /<loanToken>/)) {
    s = substr(rest, RSTART); e = index(s, "</loanToken>"); if (!e) exit 2
    t = substr(s, 1, e + 11); ops[opurl(t)] = 1; NEW = NEW t "\n"; n++
    rest = substr(s, e + 12)
  }
  if (!n) exit 1
  OUT = ""; rest = A
  while (match(rest, /<(adept:)?loanToken[ >]/)) {
    pre = substr(rest, 1, RSTART - 1); s = substr(rest, RSTART)
    ct = (substr(s, 2, 6) == "adept:") ? "</adept:loanToken>" : "</loanToken>"
    e = index(s, ct); if (!e) exit 2
    t = substr(s, 1, e + length(ct) - 1); rest = substr(s, e + length(ct))
    OUT = OUT pre
    if (opurl(t) in ops) { if (substr(rest, 1, 1) == "\n") rest = substr(rest, 2) }
    else OUT = OUT t
  }
  A2 = OUT rest
  ADD = ""; rest = F
  while (match(rest, /<licenseServiceInfo>/)) {
    s = substr(rest, RSTART); e = index(s, "</licenseServiceInfo>"); if (!e) exit 2
    info = substr(s, 1, e + 20); rest = substr(s, e + 21)
    if (match(info, /<licenseURL>[^<]*</)) {
      u = substr(info, RSTART + 12, RLENGTH - 13)
      if (index(A2, ">" u "<") == 0) ADD = ADD info
    }
  }
  if (ADD != "") {
    c = index(A2, "</licenseServices>"); if (!c) c = index(A2, "</adept:licenseServices>")
    if (c) { A2 = substr(A2, 1, c - 1) ADD substr(A2, c) } else NEW = "<licenseServices>" ADD "</licenseServices>\n" NEW
  }
  c = 0; p = 0
  while ((i = index(substr(A2, p + 1), "</activationInfo>")) > 0) { c = p + i; p = c }
  R = substr(A2, 1, c - 1) NEW substr(A2, c)
  if (R == A) exit 1
  printf "%s", R
}'
stopwget() {
  p=$(cat "$WPID" 2>/dev/null); rm -f "$WPID"
  [ -n "$p" ] && grep -q wget "/proc/$p/cmdline" 2>/dev/null && kill "$p" 2>/dev/null
}
# fetch ID SIZE DEST: download a file from the phone into DEST. Resumes what an earlier tap
# got (each tap has a few seconds); the partial file is $DIR/.part-ID until it is complete.
fetch() {
  part="$DIR/.part-$1"
  [ -f "$part" ] && [ "$(wc -c < "$part")" -gt "$2" ] && rm -f "$part"
  if ! [ -f "$part" ] || [ "$(wc -c < "$part")" -lt "$2" ]; then
    $W -c -O "$part" "$BASE/f/$1" 2>/dev/null &
    echo $! > "$WPID"; wait $!; rm -f "$WPID"
  fi
  [ -f "$part" ] && [ "$(wc -c < "$part")" -eq "$2" ] || return 1
  mkdir -p "${3%/*}" && mv "$part" "$3"
}
urlenc() { sed 's/%/%25/g; s/+/%2B/g; s/&/%26/g; s/#/%23/g; s/ /%20/g; s/=/%3D/g; s/?/%3F/g'; }

main() {
mkdir -p "$DIR" "$TMP"
for f in delivered server; do [ -f "$ADDS/$f.txt" ] && mv "$ADDS/$f.txt" "$ADDS/$f.lst" && touch "$CHANGED"; done
touch "$DELIV" "$DOCS" "$ADDS/server.lst"; rm -f "$TMP"/s.* "$TMP"/u.* "$DIR/.part"; stopwget
W="wget -q -T 3"
wget -T 1 -q -O /dev/null http://127.0.0.1:1/ 2>&1 | grep -qi 'invalid\|unrecognized\|usage' && W="wget -q"

# 1. Wait for Wi-Fi, then try the Wi-Fi's gateway (on the phone's hotspot, that is the phone)
#    and the last known addresses, all at once; the gateway wins if both answer.
while [ -z "$(myip)" ] && [ "$(left)" -gt 4 ]; do sleep 1; done
GW=$(gateway)
SAVED=$(head -n 1 "$ADDS/server.lst")
n=0
for u in ${GW:+http://$GW:$PORT/$TOKEN} $(cat "$ADDS/server.lst"); do
  n=$((n+1)); echo "$u" > "$TMP/u.$n"
  $W -O "$TMP/s.$n" "$u/manifest" 2>/dev/null &
done
wait
BASE=""; i=1
while [ "$i" -le "$n" ]; do
  if ok "$TMP/s.$i"; then BASE=$(cat "$TMP/u.$i"); cp "$TMP/s.$i" "$TMP/manifest"; break; fi
  i=$((i+1))
done
rm -f "$TMP"/s.* "$TMP"/u.*

# 2. Not found: look for it on the local network (the phone's address may have changed).
if [ -z "$BASE" ] && [ -n "$(myip)" ]; then
  NET=$(myip); NET=${NET%.*}
  for range in "1 127" "128 254"; do
    set -- $range; i=$1
    while [ "$i" -le "$2" ]; do
      wget -q -T 2 -O "$TMP/s.$i" "http://$NET.$i:$PORT/$TOKEN/manifest" 2>/dev/null &
      i=$((i+1))
    done
    wait
    for f in "$TMP"/s.*; do
      if ok "$f"; then BASE="http://$NET.${f##*.}:$PORT/$TOKEN"; cp "$f" "$TMP/manifest"; break; fi
    done
    rm -f "$TMP"/s.*
    [ -n "$BASE" ] && break
  done
fi
if [ -z "$BASE" ]; then
  if [ -z "$(myip)" ]; then
    echo "eBiblio: the Kobo isn't on Wi-Fi yet. Wait a moment and tap again."
  else
    echo "eBiblio: can't find the phone with your loans. Is the eBiblio app running, on the same Wi-Fi as the Kobo (or with the Kobo on its hotspot)?"
  fi
  return
fi
# Remember a new address, and point eBiblio search at it.
if [ "$BASE" != "$SAVED" ]; then
  { echo "$BASE"; grep -vxF "$BASE" "$ADDS/server.lst" | grep .; } > "$ADDS/server.tmp"; mv "$ADDS/server.tmp" "$ADDS/server.lst"
  sed "s#__BASE__#$BASE#g" "$ADDS/nm.template" > /mnt/onboard/.adds/nm/ebiblio
fi

# 3. Tell the app which Adobe/ByteBooks ID this Kobo has (no keys, just the account);
#    it answers OK, or a warning to show here.
ACT=/mnt/onboard/.adobe-digital-editions/activation.xml
KUSER=$(sed -n 's/.*<\(adept:\)\{0,1\}user>\([^<]*\)<.*/\2/p' "$ACT" 2>/dev/null | head -n 1)
KNAME=$(sed -n 's/.*<\(adept:\)\{0,1\}username[^>]*>\([^<]*\)<.*/\2/p' "$ACT" 2>/dev/null | head -n 1)
IDMSG=$($W -O - "$BASE/kobo-id?user=$(echo "$KUSER" | urlenc)&name=$(echo "$KNAME" | urlenc)" 2>/dev/null)
[ -n "$IDMSG" ] && [ "$IDMSG" != "OK" ] && echo "$IDMSG"

# 4. Download new loans, delete ended ones.
NEW=0; DEL=0; MORE=0; MSG=""
: > "$TMP/want"; : > "$TMP/ids"
while IFS="$TAB" read -r id size name; do
  [ -n "$name" ] || continue
  echo "$name" >> "$TMP/want"; echo "$id" >> "$TMP/ids"
  [ -f "$DIR/$name" ] && continue        # (a book deleted on the Kobo comes back while lent)
  if [ "$(left)" -lt 1 ]; then MORE=$((MORE+1)); continue; fi
  if fetch "$id" "$size" "$DIR/$name"; then
    echo "$name" >> "$DELIV"; touch "$CHANGED"; NEW=$((NEW+1)); MSG="$MSG
+ ${name%.*}"
  else
    MORE=$((MORE+1))
  fi
done <<EOF
$(tail -n +2 "$TMP/manifest")
EOF

# 4b. Documents shared from the phone (PDF, EPUB): each comes once, into Documents/. The
#     sync never deletes them, and one you delete on the Kobo isn't sent again.
if $W -O "$TMP/docs" "$BASE/docs" 2>/dev/null && ok "$TMP/docs"; then
  while IFS="$TAB" read -r id size name; do
    [ -n "$name" ] || continue
    echo "$id" >> "$TMP/ids"
    grep -Fxq "$id" "$DOCS" && continue
    if [ "$(left)" -lt 1 ]; then MORE=$((MORE+1)); continue; fi
    dest="$DIR/Documents/$name"
    [ -e "$dest" ] && dest="$DIR/Documents/${name%.*} ($id).${name##*.}"
    if fetch "$id" "$size" "$dest"; then
      echo "$id" >> "$DOCS"; touch "$CHANGED"; NEW=$((NEW+1)); MSG="$MSG
+ ${name%.*}"
    else
      MORE=$((MORE+1))
    fi
  done <<EOF
$(tail -n +2 "$TMP/docs")
EOF
  # Partial downloads of things the phone no longer offers (only when both lists arrived).
  for p in "$DIR"/.part-*; do
    [ -f "$p" ] && ! grep -Fxq "${p##*/.part-}" "$TMP/ids" && rm -f "$p"
  done
fi

for f in "$DIR"/*; do
  [ -f "$f" ] || continue
  n=${f##*/}
  if ! grep -Fxq "$n" "$TMP/want"; then rm -f "$f"; touch "$CHANGED"; DEL=$((DEL+1)); MSG="$MSG
- ${n%.*}"; fi
done
grep -Fx -f "$TMP/want" "$DELIV" | sort -u > "$DELIV.tmp"; mv "$DELIV.tmp" "$DELIV"

# 5. A library loan opens only if the Kobo's Adobe authorization also holds the library's
#    signed loan token (Adobe Digital Editions adds it when it copies a loan): add or update it.
LOANMSG=""
if [ -s "$ACT" ] && $W -O "$TMP/loans.xml" "$BASE/loans.xml" 2>/dev/null && [ -s "$TMP/loans.xml" ]; then
  awk "$MERGE_AWK" "$TMP/loans.xml" "$ACT" > "$TMP/act.xml"; rc=$?
  if [ $rc -eq 0 ] && grep -q "</activationInfo>" "$TMP/act.xml" && grep -q "activationToken" "$TMP/act.xml" \
     && grep -q "loanToken" "$TMP/act.xml"; then
    [ -f "$ADDS/activation.xml.before-ebiblio" ] || cp "$ACT" "$ADDS/activation.xml.before-ebiblio"
    cp "$TMP/act.xml" "$ACT.new" && mv "$ACT.new" "$ACT" && touch "$CHANGED" \
      && LOANMSG="Added the library's loan permission to this Kobo. If a book still won't open, restart the Kobo."
  elif [ $rc -eq 2 ]; then
    LOANMSG="Couldn't add the library's loan permission: this Kobo's Adobe authorization has an unexpected format."
  fi
fi
# 6. Keep these files up to date with the app (new versions, the app's language). A new
#    script is used from the next tap on, and only if it is complete and parses.
if $W -O "$TMP/sync.new" "$BASE/kobo/sync.sh" 2>/dev/null && tail -n 1 "$TMP/sync.new" | grep -q "^# EBIBLIO-SYNC-END" \
   && sh -n "$TMP/sync.new" 2>/dev/null && ! cmp -s "$TMP/sync.new" "$ADDS/sync.sh"; then
  cp "$TMP/sync.new" "$ADDS/sync.sh.new" && mv "$ADDS/sync.sh.new" "$ADDS/sync.sh"
fi
if $W -O "$TMP/nm.new" "$BASE/kobo/nm.template" 2>/dev/null && grep -q "__BASE__" "$TMP/nm.new" \
   && grep -q "sync.sh" "$TMP/nm.new" && ! cmp -s "$TMP/nm.new" "$ADDS/nm.template"; then
  cp "$TMP/nm.new" "$ADDS/nm.template" && sed "s#__BASE__#$BASE#g" "$ADDS/nm.template" > /mnt/onboard/.adds/nm/ebiblio
fi
rm -rf "$TMP"
sync

if [ $((NEW+DEL)) -eq 0 ] && [ "$MORE" -eq 0 ]; then
  echo "eBiblio: up to date ($(grep -c . "$DELIV") book(s) from eBiblio on this Kobo)."
else
  echo "eBiblio: $NEW new, $DEL removed.$MSG"
fi
[ "$MORE" -gt 0 ] && echo "$MORE more still to download: tap eBiblio sync again."
[ -n "$LOANMSG" ] && echo "$LOANMSG"
}

# Run with a watchdog: NickelMenu gives up after 10 s and then shows nothing useful.
rm -f "$CHANGED"
main > "$OUT" 2>&1 &
PID=$!
( sleep 9; kill -0 $PID 2>/dev/null && echo "Stopped: the Wi-Fi is slow. Tap eBiblio sync again to continue." >> "$OUT" && stopwget; kill $PID 2>/dev/null ) > /dev/null 2>&1 &
KILLER=$!
wait $PID
kill $KILLER 2>/dev/null
cat "$OUT"
rm -f "$OUT"
exit 0
# EBIBLIO-SYNC-END
'''

NM_TEMPLATE = '''# eBiblio (written by the eBiblio phone app / ebk; regenerated automatically)
# "eBiblio" in the main menu opens its pages (search, loans, what's ready) in the web browser;
# the sync is in the main menu too, and in the browser's menu (bottom right) with the way out.
# The sync always succeeds and shows its message; the library is refreshed only if
# /tmp/ebiblio-changed exists (the rm fails otherwise, and the skip hides that failure).
menu_item :main    :eBiblio        :nickel_wifi    :autoconnect
  chain_success                    :nickel_browser :__BASE__/ui/
menu_item :main    :eBiblio sync   :nickel_wifi    :autoconnect
  chain_success                    :cmd_output     :9900:/bin/sh /mnt/onboard/.adds/ebiblio/sync.sh
  chain_success                    :cmd_output     :500:quiet:rm /tmp/ebiblio-changed
  chain_success                    :nickel_misc    :rescan_books_full
  chain_failure                    :skip           :-1
menu_item :browser :eBiblio sync   :nickel_wifi    :autoconnect
  chain_success                    :cmd_output     :9900:/bin/sh /mnt/onboard/.adds/ebiblio/sync.sh
  chain_success                    :cmd_output     :500:quiet:rm /tmp/ebiblio-changed
  chain_success                    :nickel_misc    :rescan_books_full
  chain_failure                    :skip           :-1
menu_item :browser :Close          :nickel_misc    :home
'''


def kobo_files(token, urls, port=DEFAULT_PORT, folder=KOBO_FOLDER, lang="en"):
    """Files to write on the Kobo, as {path relative to the Kobo's root: text}. lang: the
    language of its messages and menu items ("en" or "ca")."""
    from .i18n import kobo_text
    base = urls[0] if urls else "http://0.0.0.0:%d/%s" % (port, token)
    nm = kobo_text(lang, NM_TEMPLATE)
    return {
        ".adds/ebiblio/sync.sh": kobo_text(lang, SYNC_SH.replace("__FOLDER__", folder).replace("__MAGIC__", MAGIC)),
        ".adds/ebiblio/ebiblio.conf": "TOKEN=%s\nPORT=%d\n" % (token, port),
        ".adds/ebiblio/server.lst": "\n".join(urls) + "\n",
        ".adds/ebiblio/nm.template": nm,
        ".adds/nm/ebiblio": nm.replace("__BASE__", base),
    }


def write_kobo_files(mnt, token, urls, port=DEFAULT_PORT, folder=KOBO_FOLDER, keep_server_list=True, lang="en"):
    for rel, text in kobo_files(token, urls, port, folder, lang).items():
        path = os.path.join(mnt, rel)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        if rel.endswith("server.lst") and keep_server_list and os.path.exists(path):
            # Keep addresses the Kobo discovered itself (e.g. the phone's), after ours.
            with open(path, encoding="utf-8") as f:
                old = [l.strip() for l in f if l.strip()]
            text = "\n".join(urls + [u for u in old if u not in urls]) + "\n"
        try:
            with open(path, encoding="utf-8") as f:
                if f.read() == text:
                    continue
        except FileNotFoundError:
            pass
        with open(path, "w", encoding="utf-8", newline="\n") as f:
            f.write(text)


def nickelmenu(cache_dir):
    """NickelMenu's installer (KoboRoot.tgz): downloaded once from its GitHub release, then cached."""
    path = os.path.join(cache_dir, "NickelMenu-KoboRoot.tgz")
    if not os.path.isfile(path):
        with urllib.request.urlopen(NICKELMENU_URL, timeout=60) as r:
            data = r.read()
        with tarfile.open(fileobj=io.BytesIO(data)) as t:
            names = t.getnames()
        if not any(n.endswith("libnm.so") for n in names):
            raise ValueError("The NickelMenu download doesn't look right; try again later.")
        with open(path + ".part", "wb") as f:
            f.write(data)
        os.replace(path + ".part", path)
    with open(path, "rb") as f:
        return f.read()


def setup_zip(token, urls, port=DEFAULT_PORT, folder=KOBO_FOLDER, nickelmenu_tgz=None, lang="en"):
    """Everything the Kobo needs, as a ZIP to unpack at the root of its drive:
    .kobo/KoboRoot.tgz (NickelMenu, installed when the Kobo is ejected) and the .adds files."""
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        if nickelmenu_tgz:
            z.writestr(".kobo/KoboRoot.tgz", nickelmenu_tgz)
        for rel, text in kobo_files(token, urls, port, folder, lang).items():
            z.writestr(rel, text.encode("utf-8"))
    return buf.getvalue()
