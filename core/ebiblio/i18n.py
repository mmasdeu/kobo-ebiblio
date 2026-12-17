"""The app's texts in Catalan. English is the source language: tr(lang, text, *args) gives the
Catalan text when lang is "ca" (and the English one otherwise), then fills in the %s.

Every text shown to the user goes through tr(), and test_i18n checks that each one has a
Catalan entry here.
"""

LANGUAGES = {"auto": "Automatic", "ca": "Català", "en": "English"}

CA = {
    # --- navigation and general
    "Home": "Inici",
    "Search": "Cerca",
    "My loans": "Préstecs",
    "Settings": "Configuració",
    "Your library, on your Kobo": "La teva biblioteca, al teu Kobo",
    "Error": "Error",
    "Refresh": "Actualitza",
    "Save": "Desa",
    "‹ Previous": "‹ Anterior",
    "Next ›": "Següent ›",
    "Automatic": "Automàtic",

    # --- setup warnings and banners
    'Add your eBiblio user in <a href="%s">Settings</a>.':
        'Afegeix el teu usuari d\'eBiblio a <a href="%s">Configuració</a>.',
    'Set up your ByteBooks account in <a href="%s">Settings</a>.':
        'Configura el teu compte de ByteBooks a <a href="%s">Configuració</a>.',
    'A new version of the app is available. <a href="%s">Update</a>':
        'Hi ha una versió nova de l\'aplicació. <a href="%s">Actualitza</a>',

    # --- book status and actions
    "On loan to you": "En préstec per a tu",
    "Available": "Disponible",
    "Available · %s of %s": "Disponible · %s de %s",
    "Waiting list: %d": "Llista d'espera: %d",
    "All copies on loan": "Tots els exemplars en préstec",
    "Online reading only (no e-reader download)": "Només lectura en línia (no es pot baixar al lector)",
    "Borrow": "Agafa en préstec",
    "Reserve": "Reserva",

    # --- search
    "Everything": "Tot",
    "Title": "Títol",
    "Author": "Autor",
    "Subject": "Matèria",
    "Publisher": "Editorial",
    "Best match": "Més rellevants",
    "Newest in eBiblio": "Novetats a eBiblio",
    "Newest published": "Publicats més recentment",
    "Title A–Z": "Títol A–Z",
    "Author A–Z": "Autor A–Z",
    "Title, author, subject…": "Títol, autor, matèria…",
    "Search in": "Cerca a",
    "Available now": "Disponibles ara",
    "Language and sorting": "Idioma i ordre",
    "Language": "Idioma",
    "Any language": "Qualsevol idioma",
    "Sort by": "Ordena per",
    "%s: %s": "%s: %s",
    "%s books": "%s llibres",
    "1 book": "1 llibre",
    "Nothing found. Try fewer words, another field or fewer filters.":
        "No s'ha trobat res. Prova amb menys paraules, un altre camp o menys filtres.",
    "In Catalan": "En català",
    "Advanced search": "Cerca avançada",

    # --- home
    "“%s” is waiting for you. <a href=\"%s\">Borrow it</a>":
        "«%s» t'espera. <a href=\"%s\">Agafa'l en préstec</a>",
    "On the way to your Kobo": "Camí del teu Kobo",
    "On the Kobo: open <b>eBiblio</b>, then its menu (bottom right) → <b>%s</b>.":
        "Al Kobo: obre <b>eBiblio</b> i, al seu menú (a baix a la dreta), toca <b>%s</b>.",
    "To bring them to this Kobo: menu at the bottom right → <b>%s</b>.":
        "Per passar-los a aquest Kobo: menú de baix a la dreta → <b>%s</b>.",
    "To get your books: <b>%s</b>": "Per tenir els llibres: <b>%s</b>",
    "In the Kobo's main menu, or in this browser's menu (bottom right).":
        "Al menú principal del Kobo, o al menú d'aquest navegador (a baix a la dreta).",
    "No books yet. Borrow one and it appears here, ready for the Kobo.":
        "Encara no hi ha cap llibre. Agafa'n un en préstec i apareixerà aquí, a punt per al Kobo.",
    "New in eBiblio, available now": "Novetats a eBiblio, disponibles ara",

    # --- documents shared from the phone
    "Your documents": "Els teus documents",
    "Share a PDF or EPUB from any app to <b>eBiblio Kobo</b>, or add one here. It goes to the Kobo at its next sync, into <i>eBiblio/Documents</i>. The phone keeps its copy for 30 days after the Kobo gets it.":
        "Comparteix un PDF o un EPUB des de qualsevol aplicació amb <b>eBiblio Kobo</b>, o afegeix-lo aquí. Passarà al Kobo a la propera sincronització, a <i>eBiblio/Documents</i>. El telèfon en guarda la còpia 30 dies després que el Kobo el rebi.",
    "Add": "Afegeix",
    "Waiting for the Kobo": "Pendent d'enviar al Kobo",
    "On the Kobo since %s": "Al Kobo des del %s",
    "Remove": "Treu",
    "“%s” goes to the Kobo at its next sync.": "«%s» passarà al Kobo a la propera sincronització.",
    "Only PDF and EPUB files can be sent to the Kobo.": "Només es poden enviar al Kobo fitxers PDF i EPUB.",
    "Removed from the phone. If the Kobo already has it, delete it there.":
        "S'ha tret del telèfon. Si el Kobo ja el té, esborra'l allà.",
    "Choose a file first.": "Primer tria un fitxer.",

    # --- returning early, reading in the app
    "Read online": "Llegeix en línia",
    "Read": "Llegeix",
    "Return “%s”?": "Vols retornar «%s»?",
    "The loan ends now, so you can borrow another book. It disappears from the Kobo at its next sync.":
        "El préstec s'acaba ara i podràs agafar un altre llibre. Desapareixerà del Kobo a la propera sincronització.",
    "Cancel": "Cancel·la",
    "This loan can't be read online.": "Aquest préstec no es pot llegir en línia.",
    "This EPUB is protected (DRM): read it on the Kobo.": "Aquest EPUB està protegit (DRM): llegeix-lo al Kobo.",
    "Contents": "Índex",
    "Chapter %d": "Capítol %d",
    "Couldn't open the reader: ": "No s'ha pogut obrir el lector: ",
    "Couldn't open that PDF: ": "No s'ha pogut obrir aquest PDF: ",
    "Page %d of %d": "Pàgina %d de %d",

    # --- book page
    "Published": "Publicat",
    "Length": "Extensió",
    "ISBN": "ISBN",
    "Copies": "Exemplars",
    "%s of %s free": "%s de %s lliures",
    "Waiting": "En espera",
    "%d people": "%d persones",
    "More by %s": "Més de %s",

    # --- loans
    "Couldn't update from eBiblio: %s": "No s'ha pogut actualitzar des d'eBiblio: %s",
    'No loans right now. <a href="%s">Find a book</a>':
        'Ara no tens cap préstec. <a href="%s">Busca un llibre</a>',
    "✓ Ready for the Kobo": "✓ A punt per al Kobo",
    "Preparing the e-book…": "S'està preparant el llibre…",
    "reload in a moment": "torna a carregar d'aquí a un moment",
    "Couldn't prepare it": "No s'ha pogut preparar",
    "Not downloaded": "No baixat",
    "Due %s · %s": "Venç el %s · %s",
    "ended": "acabat",
    "%d days left": "queden %d dies",
    "1 day left": "queda 1 dia",
    "%d h left": "queden %d h",
    "Retry": "Torna-ho a provar",
    "Renew": "Renova",
    "Return": "Retorna",
    "Reservations": "Reserves",
    "Available for you now": "Disponible per a tu ara",
    "Position %s in the queue": "Posició %s a la cua",
    "Cancel reservation": "Cancel·la la reserva",
    "No e-reader download for this book (read online only).":
        "Aquest llibre no es pot baixar al lector (només lectura en línia).",
    "It was downloaded with your previous Adobe/ByteBooks ID, so the Kobo can't open it. Tap Retry to get it again.":
        "Es va baixar amb el teu ID d'Adobe/ByteBooks anterior i el Kobo no el pot obrir. Toca «Torna-ho a provar» per tornar-lo a baixar.",

    # --- settings
    "eBiblio account": "Compte d'eBiblio",
    "Signed in as <b>%s</b>.": "Has iniciat la sessió com a <b>%s</b>.",
    "Change user": "Canvia d'usuari",
    "Sign in": "Inicia la sessió",
    "User (card number or ID)": "Usuari (número de carnet o DNI)",
    "Password": "Contrasenya",
    "Save and test": "Desa i prova",
    "ByteBooks (Adobe DRM) account": "Compte de ByteBooks (DRM d'Adobe)",
    "Using <b>%s</b>. The Kobo must be authorized with the same account.":
        "S'utilitza <b>%s</b>. El Kobo ha d'estar autoritzat amb el mateix compte.",
    "an ANONYMOUS authorization (the Kobo can't use it!)":
        "una autorització ANÒNIMA (el Kobo no la pot fer servir!)",
    "Not set up yet.": "Encara no s'ha configurat.",
    "Change account": "Canvia de compte",
    "Uses one of the ByteBooks ID's device activations. If the Kobo already has an Adobe ID, use a ByteBooks ID with the same email.":
        "Fa servir una de les activacions de dispositiu de l'ID de ByteBooks. Si el Kobo ja té un ID d'Adobe, fes servir un ID de ByteBooks amb el mateix correu.",
    "email": "correu electrònic",
    "password": "contrasenya",
    "Authorize this phone": "Autoritza aquest telèfon",
    "Or import an authorization (ZIP) copied from another phone or made on a computer with <code>ebk phone-export</code>. It uses no new activation:":
        "O importa una autorització (ZIP) copiada d'un altre telèfon o feta en un ordinador amb <code>ebk phone-export</code>. No gasta cap activació nova:",
    "Import": "Importa",
    "Downloads": "Baixades",
    "Automatic download: ON": "Baixada automàtica: ACTIVADA",
    "Automatic download: OFF": "Baixada automàtica: DESACTIVADA",
    "Automatic: every loan (also ones made on the website) is prepared for the Kobo. You can still return a downloaded book early from My loans.":
        "Automàtica: cada préstec (també els fets al web) es prepara per al Kobo. Encara pots retornar un llibre baixat abans d'hora des de Préstecs.",
    "Kobo": "Kobo",
    "Kobo's last sync: %s": "Última sincronització del Kobo: %s",
    "The Kobo hasn't synced yet. Its first sync checks that it uses the same account as this app.":
        "El Kobo encara no s'ha sincronitzat. La primera sincronització comprova que fa servir el mateix compte que aquesta aplicació.",
    "Set up a Kobo": "Configura un Kobo",
    "Connect the Kobo to this phone with a USB-C cable (or an adapter) and tap <i>Connect</i> on the Kobo.":
        "Connecta el Kobo a aquest telèfon amb un cable USB-C (o un adaptador) i toca <i>Connecta</i> al Kobo.",
    "Tap <b>Install on the Kobo</b>, open the Kobo's drive (KOBOeReader) and allow access to it.":
        "Toca <b>Instal·la al Kobo</b>, obre la unitat del Kobo (KOBOeReader) i permet-hi l'accés.",
    "Eject the Kobo and unplug it. It installs NickelMenu and restarts.":
        "Expulsa el Kobo i desconnecta'l. S'instal·la NickelMenu i es reinicia.",
    "On the Kobo, join the Wi-Fi (or this phone's hotspot), open <b>eBiblio</b> in the menu, then <b>%s</b> in its menu (bottom right).":
        "Al Kobo, connecta't a la wifi (o al punt d'accés d'aquest telèfon), obre <b>eBiblio</b> al menú i després toca <b>%s</b> al seu menú (a baix a la dreta).",
    "Use with another phone": "Fes-lo servir amb un altre telèfon",
    "Two phones can serve the same Kobo if they share one pairing code. On the other phone, enter this phone's code; the Kobo then uses whichever phone it finds.":
        "Dos telèfons poden servir el mateix Kobo si comparteixen un codi d'aparellament. A l'altre telèfon, introdueix el codi d'aquest; aleshores el Kobo fa servir el telèfon que trobi.",
    "This phone's pairing code": "Codi d'aparellament d'aquest telèfon",
    "Share": "Comparteix",
    "Code from the other phone": "Codi de l'altre telèfon",
    "Use this code": "Fes servir aquest codi",
    "Keep the code private: with it, anyone on the same Wi-Fi can use this app's pages.":
        "Guarda el codi en privat: amb ell, qualsevol persona a la mateixa wifi pot fer servir les pàgines d'aquesta aplicació.",
    "That isn't a pairing code.": "Això no és un codi d'aparellament.",
    "This phone already uses that code.": "Aquest telèfon ja fa servir aquest codi.",
    "Paired: this phone now uses the same code, so it serves the same Kobo.":
        "Aparellat: aquest telèfon ara fa servir el mateix codi i serveix el mateix Kobo.",
    "Pairing code for eBiblio Kobo: ": "Codi d'aparellament d'eBiblio Kobo: ",
    "Share the pairing code": "Comparteix el codi d'aparellament",
    "Install on the Kobo": "Instal·la al Kobo",
    "Save setup ZIP": "Desa el ZIP d'instal·lació",
    "No cable? Save the ZIP and unzip it onto the Kobo's drive from any computer, merging its hidden <code>.kobo</code> and <code>.adds</code> folders. The ZIP holds the Kobo's pairing secret: delete it afterwards. Installing again is harmless.":
        "No tens cable? Desa el ZIP i descomprimeix-lo a la unitat del Kobo des de qualsevol ordinador, combinant-hi les carpetes ocultes <code>.kobo</code> i <code>.adds</code>. El ZIP conté el secret d'aparellament del Kobo: esborra'l després. Tornar a instal·lar no fa cap mal.",
    "The Kobo finds this phone by itself on the same Wi-Fi or on its hotspot. Address now: %s":
        "El Kobo troba aquest telèfon tot sol a la mateixa wifi o al seu punt d'accés. Adreça actual: %s",
    "App": "Aplicació",
    "Version <b>%s</b>, installed %s.": "Versió <b>%s</b>, instal·lada el %s.",
    "Couldn't check for updates: %s": "No s'ha pogut comprovar si hi ha actualitzacions: %s",
    "A new version is available (published %s%s).": "Hi ha una versió nova (publicada el %s%s).",
    "You have the latest version (published %s).": "Tens l'última versió (publicada el %s).",
    "Last checked %s.": "Última comprovació: %s.",
    "Download and install": "Baixa i instal·la",
    "Check now": "Comprova-ho ara",
    "Update address": "Adreça d'actualització",
    "The app checks this address once a day. Android only installs an update signed like the installed app, and asks you to confirm.":
        "L'aplicació comprova aquesta adreça un cop al dia. Android només instal·la una actualització signada com l'aplicació instal·lada, i et demana que ho confirmis.",
    "Language of the app": "Idioma de l'aplicació",
    "Automatic follows the phone's language (Catalan if it is in the phone's list). The Kobo's messages follow it too.":
        "Automàtic segueix l'idioma del telèfon (català si és a la llista d'idiomes del telèfon). Els missatges del Kobo també el segueixen.",

    # --- action results
    "Borrowed “%s”. It's being prepared for the Kobo.": "Has agafat en préstec «%s». S'està preparant per al Kobo.",
    "Reserved “%s”. You'll get it when a copy is free.": "Has reservat «%s». El tindràs quan hi hagi un exemplar lliure.",
    "Returned. It will disappear from the Kobo at the next sync.":
        "Retornat. Desapareixerà del Kobo a la propera sincronització.",
    "Renewed.": "Renovat.",
    "Reservation cancelled.": "Reserva cancel·lada.",
    "Trying again…": "Es torna a provar…",
    "Login failed: %s": "No s'ha pogut iniciar la sessió: %s",
    "Signed in to eBiblio as %s.": "Has iniciat la sessió a eBiblio com a %s.",
    "Choose the ZIP file first.": "Primer tria el fitxer ZIP.",
    "Import failed: %s": "No s'ha pogut importar: %s",
    "Imported the ByteBooks account %s.": "S'ha importat el compte de ByteBooks %s.",
    "(anonymous)": "(anònim)",
    " It also brought the computer's Kobo pairing: if you set up the Kobo from this phone, tap Install on the Kobo again.":
        " També ha portat l'aparellament del Kobo de l'ordinador: si vas configurar el Kobo des d'aquest telèfon, torna a tocar «Instal·la al Kobo».",
    "This phone is now authorized as %s.": "Aquest telèfon ara està autoritzat com a %s.",
    "Update address saved: %s": "S'ha desat l'adreça d'actualització: %s",
    "Couldn't check: %s": "No s'ha pogut comprovar: %s",
    "A new version is available.": "Hi ha una versió nova.",
    "You have the latest version.": "Tens l'última versió.",
    "The update file is there (published %s).": "El fitxer d'actualització hi és (publicat el %s).",
    "The update address must start with https://": "L'adreça d'actualització ha de començar per https://",
    "Installing over a cable only works in the phone app. Use Save setup ZIP instead.":
        "La instal·lació per cable només funciona des de l'aplicació del telèfon. Fes servir «Desa el ZIP d'instal·lació».",
    "Language saved.": "S'ha desat l'idioma.",

    # --- account check (shown in Settings and on the Kobo)
    "The Kobo has no Adobe/ByteBooks ID, so it can't open eBiblio books yet. Authorizing it needs a computer once (Adobe Digital Editions, or Calibre's ACSM Input plugin) with the same ByteBooks ID as the phone.":
        "El Kobo no té cap ID d'Adobe/ByteBooks i encara no pot obrir llibres d'eBiblio. Per autoritzar-lo cal un ordinador un cop (Adobe Digital Editions, o el connector ACSM Input del Calibre) amb el mateix ID de ByteBooks que el telèfon.",
    "The Kobo is authorized as %s. Sign the phone app in (Settings) with that same ID; for an old Adobe ID, a ByteBooks ID with the same email.":
        "El Kobo està autoritzat com a %s. Inicia la sessió a l'aplicació del telèfon (Configuració) amb aquest mateix ID; si és un ID d'Adobe antic, amb un ID de ByteBooks amb el mateix correu.",
    "The Kobo and the phone use the same account (%s): eBiblio books will open.":
        "El Kobo i el telèfon fan servir el mateix compte (%s): els llibres d'eBiblio s'obriran.",
    "The Kobo is authorized as %s, but the phone app uses %s: eBiblio books won't open on the Kobo. Sign the app in with the Kobo's ID; for an old Adobe ID, a ByteBooks ID with the same email.":
        "El Kobo està autoritzat com a %s, però l'aplicació del telèfon fa servir %s: els llibres d'eBiblio no s'obriran al Kobo. Inicia la sessió a l'aplicació amb l'ID del Kobo; si és un ID d'Adobe antic, amb un ID de ByteBooks amb el mateix correu.",
    "Warning: ": "Avís: ",

    # --- Android (MainActivity, KoboInstaller, notification)
    "Starting…": "S'està iniciant…",
    "Choose the file": "Tria el fitxer",
    "Ready for the Kobo: ": "A punt per al Kobo: ",
    "Couldn't open that file: ": "No s'ha pogut obrir aquest fitxer: ",
    "Installing on the Kobo…": "S'està instal·lant al Kobo…",
    "Couldn't install on the Kobo: ": "No s'ha pogut instal·lar al Kobo: ",
    "Preparing the setup file…": "S'està preparant el fitxer d'instal·lació…",
    "Saved. Unzip it onto the Kobo's drive, then delete it: it holds the Kobo's pairing secret.":
        "Desat. Descomprimeix-lo a la unitat del Kobo i després esborra'l: conté el secret d'aparellament del Kobo.",
    "Couldn't save the setup file: ": "No s'ha pogut desar el fitxer d'instal·lació: ",
    "Allow eBiblio to install apps (the switch that just opened), then tap Download and install again.":
        "Permet que eBiblio instal·li aplicacions (l'interruptor que s'acaba d'obrir) i torna a tocar «Baixa i instal·la».",
    "Downloading the update…": "S'està baixant l'actualització…",
    "Downloaded. Confirm the update when Android asks.": "Baixada. Confirma l'actualització quan Android t'ho demani.",
    "Couldn't update: ": "No s'ha pogut actualitzar: ",
    "The update wasn't installed": "No s'ha instal·lat l'actualització",
    " (it must be signed with the same key as this copy)": " (ha d'estar signada amb la mateixa clau que aquesta còpia)",
    "That isn't the Kobo's drive: it has no .kobo folder. Choose the drive itself (KOBOeReader), not a folder inside it.":
        "Aquesta no és la unitat del Kobo: no té cap carpeta .kobo. Tria la unitat mateixa (KOBOeReader), no una carpeta de dins.",
    "Installed on the Kobo. Now eject it (Android's notification, or Settings → Storage), unplug it and let it restart; then open eBiblio on the Kobo and sync from its menu (bottom right). ":
        "S'ha instal·lat al Kobo. Ara expulsa'l (notificació d'Android, o Configuració → Emmagatzematge), desconnecta'l i deixa que es reiniciï; després obre eBiblio al Kobo i sincronitza des del seu menú (a baix a la dreta). ",
    "%d book ready for the Kobo": "%d llibre a punt per al Kobo",
    "%d books ready for the Kobo": "%d llibres a punt per al Kobo",
    "eBiblio for Kobo": "eBiblio per al Kobo",
}

# The Kobo's own texts (sync.sh messages and NickelMenu labels): replaced in the generated files.
KOBO_CA = {
    # NickelMenu labels can't contain ":" (its field separator).
    "eBiblio sync": "Sincronitza eBiblio",
    ":Close ": ":Tanca ",
    "Stopped: the Wi-Fi is slow. Tap eBiblio sync again to continue.":
        "Aturat: la wifi va lenta. Torna a tocar «Sincronitza eBiblio» per continuar.",
    "eBiblio: the Kobo isn't on Wi-Fi yet. Wait a moment and tap again.":
        "eBiblio: el Kobo encara no és a la wifi. Espera un moment i torna-ho a tocar.",
    "eBiblio: can't find the phone with your loans. Is the eBiblio app running, on the same Wi-Fi as the Kobo (or with the Kobo on its hotspot)?":
        "eBiblio: no es troba el telèfon amb els teus préstecs. L'aplicació eBiblio està oberta, a la mateixa wifi que el Kobo (o amb el Kobo al seu punt d'accés)?",
    'eBiblio: up to date ($(grep -c . "$DELIV") book(s) from eBiblio on this Kobo).':
        'eBiblio: tot al dia ($(grep -c . "$DELIV") llibre(s) d\'eBiblio en aquest Kobo).',
    "eBiblio: $NEW new, $DEL removed.$MSG": "eBiblio: $NEW nou(s), $DEL esborrat(s).$MSG",
    "$MORE more still to download: tap eBiblio sync again.":
        "Encara en queden $MORE per baixar: torna a tocar «Sincronitza eBiblio».",
    "Added the library's loan permission to this Kobo. If a book still won't open, restart the Kobo.":
        "S'ha afegit el permís de préstec de la biblioteca a aquest Kobo. Si un llibre encara no s'obre, reinicia el Kobo.",
    "Couldn't add the library's loan permission: this Kobo's Adobe authorization has an unexpected format.":
        "No s'ha pogut afegir el permís de préstec de la biblioteca: l'autorització d'Adobe d'aquest Kobo té un format inesperat.",
}


def tr(lang, text, *args):
    s = CA.get(text, text) if lang == "ca" else text
    return s % args if args else s


def kobo_text(lang, text):
    """Translate the Kobo's generated files (sync.sh, NickelMenu config)."""
    if lang != "ca":
        return text
    for en, ca in sorted(KOBO_CA.items(), key=lambda kv: -len(kv[0])):
        text = text.replace(en, ca)
    return text


def pick(pref, accept_language):
    """The language to use: the setting, or with "auto" Catalan if the browser (the phone's
    or the Kobo's language list) includes it, else English."""
    if pref in ("ca", "en"):
        return pref
    langs = [p.split(";")[0].strip().lower() for p in (accept_language or "").split(",")]
    return "ca" if any(l == "ca" or l.startswith("ca-") for l in langs) else "en"
