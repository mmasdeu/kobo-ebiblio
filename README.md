# eBiblio → Kobo Libra 2

> Unofficial personal project, not affiliated with eBiblio Catalunya, Odilo, Kobo, Adobe or ByteBooks.
> Books keep their DRM: the Kobo opens them with its own Adobe/ByteBooks authorization.
> Explanatory page: https://mmasdeu.github.io/kobo-ebiblio/

You can search and borrow on eBiblio from your phone or from the Kobo itself. The book then
reaches the Kobo over Wi-Fi, and it disappears from the Kobo when the loan ends.

Everything runs in the **phone app** (`android/`). No computer is needed, unless the Kobo has
no Adobe/ByteBooks ID yet (see step 2 of the setup). The [laptop tool](#optional-laptop-calibre)
(`ebk`, with Calibre) is an optional alternative.

## Phone app

```
phone app (eBiblio Kobo) ── search / borrow ──► eBiblio (Odilo API)
        │  fetches the .acsm and turns it into the DRM EPUB (ByteBooks account)
        ▼
  serves the loans on the Wi-Fi ◄── Kobo: menu → "eBiblio" (the same pages in the Kobo's browser;
                                    its own menu, bottom right → "eBiblio sync", which finds the phone)
```

The app's pages are **Search** (with Borrow and Reserve), **My loans** (Return, Renew,
reservations) and **Settings**.

- **Automatic download:** every loan is prepared for the Kobo automatically, including ones made on
  the website.
- **Opening `.acsm` files:** you can also open an `.acsm` from another app with *eBiblio Kobo*.

How it works:

- eBiblio (Biblio Digital, run on Odilo) hands out Adobe DRM `.acsm` tickets.
- Since 23 June 2026 the Adobe DRM servers are run by **ByteBooks** (Wipro), and new authorizations
  need a **ByteBooks ID** instead of an Adobe ID.
- The app exchanges the ticket for the EPUB, which keeps its DRM, using its own authorization with
  your ByteBooks ID.
- The Kobo opens the EPUB because it is authorized with the same account, and it enforces the
  21-day loan itself.

### Install

Download `ebiblio-kobo.apk` from the [Releases](https://github.com/mmasdeu/kobo-ebiblio/releases) page, copy it to the phone and open it, or `adb install -r ebiblio-kobo.apk`. To build
it again:

```
cd android && ./gradlew assembleDebug          # → app/build/outputs/apk/debug/app-debug.apk
```

- A local build needs the Android SDK, JDK 17 and Python 3.13 (`-Pebk.buildPython=/path/to/python3.13`
  if it is not on the PATH as `python3.13`).
- The Python code in `core/ebiblio/` runs inside the app via Chaquopy. It is the same code that
  `python3 -m ebiblio.app` runs on a computer.
- Releases are built by GitHub Actions (`.github/workflows/build.yml`): pushing a tag like `v1.2`
  builds the APK, signs it with the key kept in the repository's secrets (`EBK_KEYSTORE_B64`,
  `EBK_KEYSTORE_PASSWORD`, `EBK_KEY_ALIAS`) and publishes it as a release. A local build without
  that key is signed with the debug key; it is for testing and can't update a released install.

### One-time setup

0. **If you installed the laptop tool before**, stop its service first:
   `systemctl --user disable --now ebiblio-kobo`. Older versions deleted the phone's books from
   the Kobo whenever it was plugged into the computer, and overwrote its pairing.
1. **ByteBooks ID.** Create one at <https://dtsbytebooks.com/register>.
   - If the Kobo is already authorized with an Adobe ID, use **that ID's email** and tick
     *I have an existing Adobe account to migrate*. A Kobo holds only one ID, and re-authorizing
     it makes the books of its current ID stop opening, so keep its ID.
2. **Kobo without any ID** (skip this if it has one). Authorizing an e-reader needs a computer
   once: Adobe/ByteBooks Digital Editions (*Help → Authorize Device*), or Calibre's ACSM Input
   plugin (see [the laptop section](#one-time-setup-laptop), steps 2–4).
3. **App.** Open **eBiblio Kobo** and allow notifications. In *Settings*:
   1. Enter your eBiblio user and password and tap *Save and test*.
   2. Sign in with your ByteBooks ID and tap *Authorize this phone*.
4. **Battery.** In Android settings, set the app's battery use to **Unrestricted**. Otherwise
   Android may stop the app and the Kobo can't reach it.
5. **Kobo.** Connect the Kobo to the phone with a USB-C cable (or an adapter) and tap *Connect* on
   the Kobo. In *Settings → Kobo*, tap **Install on the Kobo**, open the Kobo's drive
   (KOBOeReader) and allow access.
   - This writes the sync script and pairing secret to `.adds/ebiblio/`, and
     [NickelMenu](https://github.com/pgaskin/NickelMenu) v0.6.0 to `.kobo/KoboRoot.tgz`.
   - It also reads the Kobo's ID and says whether it matches the phone's. If it doesn't, fix that
     before borrowing: eBiblio books won't open on the Kobo.
   - Many phones don't show the Kobo at all (it didn't work on ours), so the ZIP below is the
     reliable route.
   - No cable? Tap **Save setup ZIP** instead and unzip it onto the Kobo's drive from any
     computer, merging the hidden `.kobo` and `.adds` folders. Delete the ZIP afterwards: it holds
     the pairing secret.
6. **Eject** the Kobo (Android's notification, or *Settings → Storage*) and unplug it. It installs
   NickelMenu and restarts. **eBiblio** and **eBiblio sync** appear in the bottom-right menu.
   **eBiblio** opens the app's pages in the Kobo's browser, whose own menu (bottom right) also has
   **eBiblio sync**, and **Close**.
7. On the Kobo, join the Wi-Fi (or the phone's hotspot), open **eBiblio** and, in its menu, tap
   **eBiblio sync** once. Each sync
   also tells the app which ID the Kobo has. If it isn't the app's account, the Kobo shows a
   warning, and so does the app's *Settings → Kobo*. Only the account name and ID are sent, never
   keys.

Using it:

- Borrow from the app or from **eBiblio** on the Kobo, then tap **eBiblio sync** in eBiblio's
  menu on the Kobo.
- **Returning early:** *My loans → Return* (it asks first). eBiblio itself refuses to take back
  a book once it's downloaded for an e-reader, so for those the app returns it through Adobe, as
  Adobe Digital Editions' *Return borrowed item* does; that ends the loan at the library too. The
  book leaves the Kobo at its next sync.
- **Reading on the phone:** loans: *Read online* opens eBiblio's own online reader (the same as
  the website's), restyled by the app to use the whole screen; tap the middle-left or middle-right of the screen to turn pages. The downloaded copies stay Adobe-protected, so they are read on the Kobo; the
  app doesn't decrypt them. Your own documents: *Read* opens PDFs in the app's viewer (pinch to
  zoom) and EPUBs in a simple chapter reader; a DRM-protected EPUB is only readable on the Kobo.
- **Your own PDFs and EPUBs:** share one from any app to **eBiblio Kobo** (or add it on the
  home page, *Your documents*). The next sync puts it in `eBiblio/Documents/` on the Kobo, which
  opens PDFs in its own reader (pages and zoom, no reflowing). Documents come once: the sync never
  deletes them, and one you delete on the Kobo isn't sent again. The phone drops its copy 30 days
  after the Kobo got it. Big files arrive over several taps: each tap continues where the last
  one stopped.
- **Two phones, one Kobo:** sign both in with the same eBiblio user and ByteBooks ID (each phone
  uses one of the ID's device activations), then on the second phone enter the first one's
  pairing code: *Settings → Kobo → Use with another phone* (the **Share** button sends it). The
  Kobo then syncs with whichever phone it finds. Keep automatic download on in both, so both
  have every loan ready.
- Search can look in everything or only in title, author, subject or publisher, show only books
  available now, filter by language or subject (with counts), and sort by newest, title, author
  or publication year. With an empty search box it lists what's new in eBiblio. Tap an author or
  a subject on a book's page to see more like it.
- **Updating the app:** *Settings → App → Download and install* fetches the APK from the update
  address (default: the newest [release](https://github.com/mmasdeu/kobo-ebiblio/releases/latest), changeable under *Update
  address*) and hands it to Android, which asks you to confirm. The app checks that address once
  a day and says on the home page when a newer file is there. The first time, Android asks to
  allow eBiblio to install apps. Updates install only if signed with the same key, so use the
  releases built by GitHub Actions.
- The phone and the Kobo must be on the same Wi-Fi. Away from home, turn on the phone's hotspot
  and connect the Kobo to it once (it remembers it). The sync tries the hotspot first, so
  this is instant.
- On other networks, if the phone's address changes, the Kobo scans the network for it, which
  takes a few seconds. Reserving the phone's IP in the router avoids that.
- The Kobo gets about 9 seconds per tap (NickelMenu's limit is 10), so with several big books or
  slow Wi-Fi it may say "tap again".
- The `eBiblio/` folder on the Kobo is managed by the app, so don't put other books there. If you
  delete a book on the Kobo, the next sync downloads it again while the loan lasts; return it
  in the app to get rid of it.
- Library loans need more than an authorized Kobo: the Kobo's Adobe authorization
  (`.adobe-digital-editions/activation.xml`) must also hold the library's signed *loan token*.
  Adobe Digital Editions adds it when it copies a loan; without it the Kobo says the book isn't
  authorized (`W_ADEPT_CORE_NO_LOAN_TOKENS_FOUND`). The app keeps the token from every download
  and the sync adds it to that file, changing nothing else. The first time, it keeps the original
  as `.adds/ebiblio/activation.xml.before-ebiblio`. Restart the Kobo if a book still won't open
  right after that.
- The Kobo's sync script and menu update themselves: each sync fetches the current ones from the
  app and uses them from the next tap on, after checking that the new script is complete and
  parses. So after updating the app nothing needs copying to the Kobo.
- The app is in English and Catalan: *Settings → Language of the app*. *Automatic* uses Catalan
  when it is in the phone's language list. The Kobo's messages and menu items follow the app's
  language (in Catalan the sync is **Sincronitza eBiblio**).
- Covers are kept on the phone after the first time they are shown.
- A Kobo firmware update can remove NickelMenu. If that happens, install the setup files again.
  To uninstall NickelMenu, create a file `.adds/nm/uninstall` on the Kobo.
- Once a book is downloaded for the e-reader, eBiblio may not let you return it early. Automatic
  download can be turned off in *Settings*.

## Optional: laptop (Calibre)

Not needed with the phone app. The laptop tool does the same work on a computer instead: it
fulfils `.acsm` files downloaded in the browser, and the Kobo gets the books by USB or over Wi-Fi
while the computer is on. It is also one way to authorize a Kobo that has no ID.

```
browser ──.acsm──► ~/Downloads ──(ebk watch)──► ~/.local/share/ebiblio-kobo/books/*.epub
                                                     │  plug in the Kobo
                                                     ▼
                                          KOBOeReader/eBiblio/  → notification [Eject Kobo]

Wi-Fi:  Kobo menu "eBiblio sync" ──wget──► http://<this PC>:8765/<secret>/  (served by ebk watch)
        → downloads new loans, deletes ended ones → Kobo refreshes its library
```

`ebk` uses Calibre's **ACSM Input** plugin (v0.1.1 or newer) to exchange the ticket for the
EPUB, which keeps its DRM.

### One-time setup (laptop)

1. **ByteBooks ID.** Create one at <https://dtsbytebooks.com/register>. If you have an old Adobe ID
   with books, use the same email and tick *I have an existing Adobe account to migrate*.
2. **Plugin.** Download `ACSM_Input_v0.1.1.zip` from
   <https://github.com/Leseratte10/acsm-calibre-plugin/releases>. Install it in Calibre:
   *Preferences → Plugins → Load plugin from file*. Then restart Calibre.
   - The old 2023 DeACSM plugin is renamed `.BAK` automatically.
   - Its anonymous authorization can't be used by a Kobo.
   - Its files stay in `~/.config/calibre/plugins/DeACSM/`.
3. **Link the account.** In Calibre, open *Preferences → Plugins → ACSM Input → Customize plugin*,
   click *Link to Digital Editions account* and enter your ByteBooks ID.
4. **Authorize the Kobo.** If the Kobo is already authorized with an Adobe ID, skip this step:
   create the ByteBooks ID in step 1 with that Adobe ID's email, link the plugin to it, and check
   with `ebk doctor` (step 6) that both use the same account. A Kobo holds only one ID, so
   re-authorizing it makes the books of its current ID stop opening.
   Otherwise, plug in the Kobo by USB. In the same dialog click *Authorize eReader over
   USB* and pick the `KOBOeReader` drive.
   - This option is experimental upstream (tested on PocketBook).
   - If it can't find the Kobo, authorize it once with Adobe/ByteBooks Digital Editions under Wine
     (*Help → Authorize Device*), using the same ByteBooks ID.
5. **Install the watcher.** Run `./install.sh`.
6. **Check everything.** With the Kobo plugged in, run `ebk doctor`. It checks the plugin version
   and the account, and that the **Kobo and the computer use the same account**, which is the
   usual reason a library book won't open.
7. **Wi-Fi sync.** With the Kobo plugged in, run `ebk kobo-install`. It does two things:
   - It writes the sync script, this PC's address and a secret to `.adds/ebiblio/` on the Kobo.
   - It installs [NickelMenu](https://github.com/pgaskin/NickelMenu) v0.6.0 by placing its
     `KoboRoot.tgz` in `.kobo/`.

   Then eject the Kobo. It installs NickelMenu and restarts. **eBiblio** appears in the
   bottom-right menu; **eBiblio sync** is in its own menu.
   - A Kobo firmware update can remove NickelMenu. If that happens, run `ebk kobo-install` again.
   - To uninstall, create a file `.adds/nm/uninstall` on the Kobo.
8. **Firefox.** Make `.acsm` downloads save without asking: *Settings → Files and Applications →
   Applications → "ACSM" → Save File*.

### Daily use (laptop)

Borrow the book, then click **Descarregar** on the website. A notification tells you the book is
ready. Then do one of the following:

- **Wi-Fi:** on the Kobo, tap **eBiblio sync**. It connects to Wi-Fi, downloads the book and refreshes
  *My Books*.
- **USB:** plug in the Kobo. The book is copied; click **Eject Kobo** and it appears in *My Books*.

For Wi-Fi sync the PC must be awake, on the same network, with the service running. The Kobo learns
the PC's address over USB. If your router gives the PC a different IP, plug the Kobo in once, or
reserve the IP in the router. The Kobo gets about 8 seconds per tap, so with several big books it
may say "tap again".

| command | what it does |
|---|---|
| `ebk list` | your loans, days left, whether each is on the Kobo |
| `ebk sync [--eject]` | sync now, and optionally eject afterwards |
| `ebk add FILE.acsm` | fulfil an ACSM that's somewhere other than ~/Downloads |
| `ebk return N` | return loan N early (frees it for others) and delete it everywhere |
| `ebk forget N` | delete loan N without returning it (e.g. you returned it on the website) |
| `ebk kobo-install` | set up Wi-Fi sync on the plugged-in Kobo |
| `ebk phone-export [--adb]` | give the phone app this computer's ByteBooks authorization and Kobo pairing (optional; the app can sign in itself) |
| `ebk doctor` | diagnose the setup |

Notes:

- The `eBiblio/` folder on the Kobo is managed by `ebk`, so don't put other books there. If you
  delete a book on the Kobo, it isn't copied again by `ebk` over USB; the Kobo keeps that list in
  `.adds/ebiblio/delivered.lst`. `ebk` doesn't add library loan tokens (see the phone app notes):
  for loans, use the phone app's Wi-Fi sync.
- Settings go in `~/.config/ebiblio-kobo/config.json`. The keys are `downloads_dir`, `kobo_folder`,
  `auto_eject` (eject automatically after copying), `archive_acsm`, `wireless`, `port` and
  `server_hosts` (the addresses the Kobo tries; by default this PC's LAN IP and host name).
- Logs: `journalctl --user -u ebiblio-kobo -f`.
- The plugin and ByteBooks Digital Editions versions from before ByteBooks stop working after
  **June 2027**, which is one more reason to move to 0.1.1 now.

## License

GPL v3 (see `LICENSE`). `core/ebiblio/adept` comes from the ACSM Input plugin for Calibre, also GPL v3.
