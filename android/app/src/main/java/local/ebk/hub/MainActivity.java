package local.ebk.hub;

import android.Manifest;
import android.app.Activity;
import android.app.PendingIntent;
import android.content.Intent;
import android.content.pm.PackageInstaller;
import android.content.pm.PackageManager;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.provider.Settings;
import android.view.View;
import android.webkit.ValueCallback;
import android.webkit.WebChromeClient;
import android.webkit.WebResourceRequest;
import android.webkit.WebView;
import android.webkit.WebViewClient;

import java.io.InputStream;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.net.URLEncoder;

/** Shows the hub's pages (search, borrow, loans, settings) in a WebView. */
public class MainActivity extends Activity {
    private static final int PICK_FILE = 1;
    private static final int KOBO_TREE = 2;
    private static final int SAVE_ZIP = 3;
    private static final String ACTION_INSTALL_STATUS = "local.ebk.hub.INSTALL_STATUS";
    private WebView web;
    private View loadingBar, loadingCard, cover;
    private final android.os.Handler ui = new android.os.Handler(android.os.Looper.getMainLooper());
    private final Runnable showCard = () -> { if (loadingBar.getVisibility() == View.VISIBLE) loadingCard.setVisibility(View.VISIBLE); };
    private String uiUrl;
    private ValueCallback<Uri[]> fileCallback;

    @Override
    protected void onCreate(Bundle state) {
        super.onCreate(state);
        if (Build.VERSION.SDK_INT >= 33
                && checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS) != PackageManager.PERMISSION_GRANTED) {
            requestPermissions(new String[]{Manifest.permission.POST_NOTIFICATIONS}, 0);
        }
        startForegroundService(new Intent(this, HubService.class));

        web = new WebView(this);
        web.getSettings().setJavaScriptEnabled(false);
        web.getSettings().setAllowFileAccess(false);
        web.setWebViewClient(new WebViewClient() {
            @Override
            public void onPageStarted(WebView view, String url, android.graphics.Bitmap favicon) {
                if (url != null && url.startsWith("http://127.0.0.1")) setLoading(true);
            }

            @Override
            public void onPageFinished(WebView view, String url) {
                setLoading(false);
                if (url != null && !url.startsWith("about:")) hideCover();
            }

            @Override
            public boolean shouldOverrideUrlLoading(WebView view, WebResourceRequest req) {
                Uri u = req.getUrl();
                String path = String.valueOf(u.getPath());
                if ("127.0.0.1".equals(u.getHost()) && path.endsWith("/ui/kobo-install")) {
                    // Pick the Kobo's drive (connected by USB) and write the setup files there.
                    startActivityForResult(new Intent(Intent.ACTION_OPEN_DOCUMENT_TREE), KOBO_TREE);
                    return true;
                }
                if ("127.0.0.1".equals(u.getHost()) && path.endsWith("/ui/kobo-save")) {
                    Intent save = new Intent(Intent.ACTION_CREATE_DOCUMENT);
                    save.addCategory(Intent.CATEGORY_OPENABLE);
                    save.setType("application/zip");
                    save.putExtra(Intent.EXTRA_TITLE, "ebiblio-kobo-setup.zip");
                    startActivityForResult(save, SAVE_ZIP);
                    return true;
                }
                if ("127.0.0.1".equals(u.getHost()) && path.endsWith("/ui/share-pairing")
                        && !u.getPathSegments().isEmpty()) {
                    // Send this phone's pairing code to the other phone (messaging, email, ...).
                    Intent send = new Intent(Intent.ACTION_SEND);
                    send.setType("text/plain");
                    send.putExtra(Intent.EXTRA_TEXT, Hub.tr(MainActivity.this, "Pairing code for eBiblio Kobo: ")
                            + u.getPathSegments().get(0));
                    startActivity(Intent.createChooser(send, Hub.tr(MainActivity.this, "Share the pairing code")));
                    return true;
                }
                if ("127.0.0.1".equals(u.getHost()) && path.endsWith("/ui/read-loan")) {
                    openLoanReader(u.getQueryParameter("id"));
                    return true;
                }
                if ("127.0.0.1".equals(u.getHost()) && path.endsWith("/ui/read-pdf")) {
                    openPdf(u.getQueryParameter("id"));
                    return true;
                }
                if ("127.0.0.1".equals(u.getHost()) && path.endsWith("/ui/app-update")) {
                    installUpdate();
                    return true;
                }
                if ("127.0.0.1".equals(u.getHost())) return false;
                startActivity(new Intent(Intent.ACTION_VIEW, u));    // other links: real browser
                return true;
            }
        });
        web.setWebChromeClient(new WebChromeClient() {
            @Override
            public boolean onShowFileChooser(WebView view, ValueCallback<Uri[]> callback,
                                             FileChooserParams params) {
                if (fileCallback != null) fileCallback.onReceiveValue(null);
                fileCallback = callback;
                Intent pick = new Intent(Intent.ACTION_GET_CONTENT);
                pick.addCategory(Intent.CATEGORY_OPENABLE);
                pick.setType("*/*");
                startActivityForResult(Intent.createChooser(pick, Hub.tr(MainActivity.this, "Choose the file")), PICK_FILE);
                return true;
            }
        });
        web.setBackgroundColor(0xFFFFFFFF);
        setContentView(SystemBars.wrap(this, withLoadingIndicator(web)));

        new Thread(() -> {
            String url;
            try {
                url = Hub.start(this);
            } catch (Throwable t) {
                String msg = "<pre>" + android.text.Html.escapeHtml(String.valueOf(t)) + "</pre>";
                runOnUiThread(() -> web.loadData(msg, "text/html", "utf-8"));
                return;
            }
            runOnUiThread(() -> {
                uiUrl = url;
                if (!handleInstallStatus(getIntent()) && !handleAcsm(getIntent())) web.loadUrl(url);
            });
        }, "hub-start").start();
    }

    @Override
    protected void onNewIntent(Intent intent) {
        super.onNewIntent(intent);
        setIntent(intent);
        if (uiUrl != null && !handleInstallStatus(intent)) handleAcsm(intent);
    }

    /** The page plus loading feedback: pages that fetch from eBiblio take a few seconds, so a
     *  thin bar shows at once that the tap was taken, and a spinner if it takes longer. */
    private View withLoadingIndicator(WebView page) {
        float dp = getResources().getDisplayMetrics().density;
        android.widget.FrameLayout frame = new android.widget.FrameLayout(this);
        frame.addView(page, new android.widget.FrameLayout.LayoutParams(-1, -1));

        android.widget.ProgressBar bar = new android.widget.ProgressBar(this, null, android.R.attr.progressBarStyleHorizontal);
        bar.setIndeterminate(true);
        bar.setIndeterminateTintList(android.content.res.ColorStateList.valueOf(0xFF0D6E62));
        android.widget.FrameLayout.LayoutParams top = new android.widget.FrameLayout.LayoutParams(-1, (int) (6 * dp));
        top.gravity = android.view.Gravity.TOP;
        top.topMargin = (int) (-2 * dp);        // the bar's own padding: keep it flush with the top
        bar.setVisibility(View.GONE);
        frame.addView(bar, top);

        android.widget.FrameLayout card = new android.widget.FrameLayout(this);
        android.graphics.drawable.GradientDrawable bg = new android.graphics.drawable.GradientDrawable();
        bg.setColor(0xFFFFFFFF);
        bg.setCornerRadius(16 * dp);
        card.setBackground(bg);
        card.setElevation(6 * dp);
        int pad = (int) (14 * dp);
        card.setPadding(pad, pad, pad, pad);
        android.widget.ProgressBar spinner = new android.widget.ProgressBar(this);
        spinner.setIndeterminateTintList(android.content.res.ColorStateList.valueOf(0xFF0D6E62));
        card.addView(spinner, new android.widget.FrameLayout.LayoutParams((int) (40 * dp), (int) (40 * dp)));
        android.widget.FrameLayout.LayoutParams center = new android.widget.FrameLayout.LayoutParams(-2, -2);
        center.gravity = android.view.Gravity.CENTER;
        card.setVisibility(View.GONE);
        frame.addView(card, center);

        loadingBar = bar;
        loadingCard = card;
        cover = coverView();
        frame.addView(cover, new android.widget.FrameLayout.LayoutParams(-1, -1));
        return frame;
    }

    /** Shown while the app starts (its Python part takes a few seconds the first time). */
    private View coverView() {
        float dp = getResources().getDisplayMetrics().density;
        android.widget.LinearLayout c = new android.widget.LinearLayout(this);
        c.setOrientation(android.widget.LinearLayout.VERTICAL);
        c.setGravity(android.view.Gravity.CENTER);
        c.setBackground(new android.graphics.drawable.GradientDrawable(
                android.graphics.drawable.GradientDrawable.Orientation.TOP_BOTTOM,
                new int[]{0xFF0D6E62, 0xFF0A5A50}));
        c.setClickable(true);                      // nothing underneath reacts to taps meanwhile

        android.widget.ImageView icon = new android.widget.ImageView(this);
        icon.setImageResource(R.drawable.cover_book);
        c.addView(icon, new android.widget.LinearLayout.LayoutParams((int) (96 * dp), (int) (96 * dp)));

        android.widget.TextView title = new android.widget.TextView(this);
        title.setText("eBiblio");
        title.setTextColor(0xFFFFFFFF);
        title.setTextSize(36);
        title.setTypeface(android.graphics.Typeface.DEFAULT_BOLD);
        title.setPadding(0, (int) (12 * dp), 0, 0);
        title.setGravity(android.view.Gravity.CENTER);
        c.addView(title, new android.widget.LinearLayout.LayoutParams(-1, -2));

        android.widget.TextView tag = new android.widget.TextView(this);
        tag.setText(R.string.tagline);
        tag.setTextColor(0xCCFFFFFF);
        tag.setTextSize(16);
        tag.setGravity(android.view.Gravity.CENTER);
        tag.setPadding((int) (24 * dp), 0, (int) (24 * dp), 0);
        c.addView(tag, new android.widget.LinearLayout.LayoutParams(-1, -2));

        android.widget.ProgressBar spin = new android.widget.ProgressBar(this);
        spin.setIndeterminateTintList(android.content.res.ColorStateList.valueOf(0xCCFFFFFF));
        android.widget.LinearLayout.LayoutParams sp = new android.widget.LinearLayout.LayoutParams((int) (28 * dp), (int) (28 * dp));
        sp.topMargin = (int) (40 * dp);
        c.addView(spin, sp);
        return c;
    }

    private void hideCover() {
        if (cover == null || cover.getVisibility() != View.VISIBLE) return;
        cover.animate().alpha(0f).setDuration(250).withEndAction(() -> cover.setVisibility(View.GONE)).start();
    }

    private void setLoading(boolean on) {
        if (loadingBar == null) return;
        ui.removeCallbacks(showCard);
        loadingBar.setVisibility(on ? View.VISIBLE : View.GONE);
        if (on) ui.postDelayed(showCard, 350);
        else loadingCard.setVisibility(View.GONE);
    }

    /** eBiblio's online reader for a loan, in its own window (it needs JavaScript). */
    private void openLoanReader(String checkoutId) {
        setLoading(true);
        new Thread(() -> {
            try {
                String url = Hub.readingUrl(this, checkoutId);
                runOnUiThread(() -> {
                    setLoading(false);
                    startActivity(new Intent(this, ReaderActivity.class).putExtra(ReaderActivity.EXTRA_URL, url));
                });
            } catch (Throwable t) {
                showResult("loans", "err", Hub.tr(this, "Couldn't open the reader: ") + pyMessage(t));
            }
        }, "read-loan").start();
    }

    /** A shared PDF, in the app's own viewer. */
    private void openPdf(String docId) {
        setLoading(true);
        new Thread(() -> {
            String path = Hub.documentPath(this, docId);
            runOnUiThread(() -> {
                setLoading(false);
                if (path != null && !path.isEmpty())
                    startActivity(new Intent(this, PdfActivity.class).putExtra(PdfActivity.EXTRA_PATH, path));
            });
        }, "read-pdf").start();
    }

    /** The message of a Python exception, without Chaquopy's traceback. */
    private static String pyMessage(Throwable t) {
        String m = String.valueOf(t.getMessage());
        int nl = m.indexOf('\n');
        if (nl > 0) m = m.substring(0, nl);
        return m.replaceFirst("^[A-Za-z_.]*(Error|Exception): ", "");
    }

    /** Download the APK from the update address into an install session; Android then asks the
     *  user to confirm, and only accepts it if it is signed like this app. */
    private void installUpdate() {
        if (!getPackageManager().canRequestPackageInstalls()) {
            startActivity(new Intent(Settings.ACTION_MANAGE_UNKNOWN_APP_SOURCES,
                    Uri.parse("package:" + getPackageName())));
            showResult("settings", "err", Hub.tr(this, "Allow eBiblio to install apps (the switch that just opened), "
                    + "then tap Download and install again."));
            return;
        }
        showWorking(Hub.tr(this, "Downloading the update…"));
        new Thread(() -> {
            PackageInstaller installer = getPackageManager().getPackageInstaller();
            int session = -1;
            try {
                String address = Hub.updateUrl(this);
                HttpURLConnection con = null;
                for (int hops = 0; hops < 5; hops++) {     // follow redirects, also http -> https
                    con = (HttpURLConnection) new URL(address).openConnection();
                    con.setInstanceFollowRedirects(false);
                    con.setConnectTimeout(15000);
                    con.setReadTimeout(30000);
                    int code = con.getResponseCode();
                    if (code / 100 == 3 && con.getHeaderField("Location") != null) {
                        address = new URL(new URL(address), con.getHeaderField("Location")).toString();
                        con.disconnect();
                        continue;
                    }
                    if (code != 200) throw new java.io.IOException("the server answered HTTP " + code);
                    break;
                }
                PackageInstaller.SessionParams params =
                        new PackageInstaller.SessionParams(PackageInstaller.SessionParams.MODE_FULL_INSTALL);
                params.setAppPackageName(getPackageName());
                session = installer.createSession(params);
                long size = con.getContentLengthLong();
                try (PackageInstaller.Session s = installer.openSession(session);
                     InputStream in = con.getInputStream();
                     OutputStream out = s.openWrite("update.apk", 0, size)) {
                    byte[] buf = new byte[65536];
                    long done = 0;
                    int n;
                    boolean first = true;
                    while ((n = in.read(buf)) > 0) {
                        if (first && (n < 2 || buf[0] != 'P' || buf[1] != 'K'))
                            throw new java.io.IOException("that address doesn't serve an APK file");
                        first = false;
                        out.write(buf, 0, n);
                        done += n;
                    }
                    s.fsync(out);
                    if (size > 0 && done != size) throw new java.io.IOException("the download was cut short");
                }
                Intent status = new Intent(this, MainActivity.class).setAction(ACTION_INSTALL_STATUS);
                PendingIntent pending = PendingIntent.getActivity(this, 0, status,
                        PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_MUTABLE);
                try (PackageInstaller.Session s = installer.openSession(session)) {
                    s.commit(pending.getIntentSender());
                }
                showResult("settings", "msg", Hub.tr(this, "Downloaded. Confirm the update when Android asks."));
            } catch (Throwable t) {
                if (session >= 0) {
                    try { installer.abandonSession(session); } catch (Throwable ignored) { }
                }
                showResult("settings", "err", Hub.tr(this, "Couldn't update: ") + t.getMessage());
            }
        }, "app-update").start();
    }

    /** Result of an update: ask the user to confirm, or show what went wrong. */
    private boolean handleInstallStatus(Intent intent) {
        if (intent == null || !ACTION_INSTALL_STATUS.equals(intent.getAction())) return false;
        int status = intent.getIntExtra(PackageInstaller.EXTRA_STATUS, PackageInstaller.STATUS_FAILURE);
        intent.setAction(Intent.ACTION_MAIN);          // handle once
        if (status == PackageInstaller.STATUS_PENDING_USER_ACTION) {
            Intent confirm = intent.getParcelableExtra(Intent.EXTRA_INTENT);
            if (confirm != null) startActivity(confirm);
            if (uiUrl != null) web.loadUrl(uiUrl + "settings");
        } else if (status != PackageInstaller.STATUS_SUCCESS) {
            String why = intent.getStringExtra(PackageInstaller.EXTRA_STATUS_MESSAGE);
            showResult("settings", "err", Hub.tr(this, "The update wasn't installed") + (why != null ? ": " + why : ".")
                    + (status == PackageInstaller.STATUS_FAILURE_CONFLICT
                       || status == PackageInstaller.STATUS_FAILURE_INCOMPATIBLE
                       ? Hub.tr(this, " (it must be signed with the same key as this copy)") : ""));
        }
        return true;
    }

    /** An .acsm opened or shared from another app: fulfil it and show the result. */
    /** Files opened or shared from another app: an .acsm (a library loan), or PDFs and EPUBs
     *  to send to the Kobo. Each is copied into the app's storage, then handed to the hub. */
    private boolean handleAcsm(Intent intent) {
        java.util.List<Uri> uris = new java.util.ArrayList<>();
        String action = intent.getAction();
        if (Intent.ACTION_VIEW.equals(action) && intent.getData() != null) {
            uris.add(intent.getData());
        } else if (Intent.ACTION_SEND.equals(action)) {
            Uri u = intent.getParcelableExtra(Intent.EXTRA_STREAM);
            if (u != null) uris.add(u);
        } else if (Intent.ACTION_SEND_MULTIPLE.equals(action)) {
            java.util.ArrayList<Uri> many = intent.getParcelableArrayListExtra(Intent.EXTRA_STREAM);
            if (many != null) uris.addAll(many);
        }
        if (uris.isEmpty()) return false;
        intent.setAction(Intent.ACTION_MAIN);      // handle once
        showWorking("…");
        new Thread(() -> {
            StringBuilder msgs = new StringBuilder();
            boolean allOk = true;
            for (Uri src : uris) {
                String[] r;
                try {
                    java.io.File dir = new java.io.File(getFilesDir(), "hub/incoming");
                    dir.mkdirs();
                    java.io.File tmp = java.io.File.createTempFile("shared", ".tmp", dir);
                    try (InputStream in = getContentResolver().openInputStream(src);
                         OutputStream out = new java.io.FileOutputStream(tmp)) {
                        byte[] buf = new byte[65536];
                        int n;
                        while ((n = in.read(buf)) > 0) out.write(buf, 0, n);
                    }
                    r = Hub.addFile(this, tmp.getAbsolutePath(), displayName(src));
                } catch (Throwable t) {
                    r = new String[]{"", Hub.tr(this, "Couldn't open that file: ") + t.getMessage()};
                }
                if (r[0].isEmpty()) allOk = false;
                if (msgs.length() > 0) msgs.append(" ");
                msgs.append(r[1]);
            }
            showResult("", allOk ? "msg" : "err", msgs.toString());
        }, "incoming").start();
        return true;
    }

    /** The file name another app gives for a shared file (null if it gives none). */
    private String displayName(Uri uri) {
        try (android.database.Cursor c = getContentResolver().query(uri,
                new String[]{android.provider.OpenableColumns.DISPLAY_NAME}, null, null, null)) {
            if (c != null && c.moveToFirst() && !c.isNull(0)) return c.getString(0);
        } catch (Throwable ignored) {
        }
        String last = uri.getLastPathSegment();
        return last != null ? last : null;
    }

    /** Open one of the hub's pages ("" = home, "settings", ...) with a message on top. */
    private void showResult(String page, String key, String msg) {
        try {
            uiUrl = Hub.start(this);           // current address (the pairing secret may have changed)
        } catch (Throwable ignored) {
        }
        String target;
        try {
            target = uiUrl + page + "?" + key + "=" + URLEncoder.encode(msg, "UTF-8");
        } catch (java.io.UnsupportedEncodingException e) {
            target = uiUrl + page;
        }
        final String go = target;
        runOnUiThread(() -> web.loadUrl(go));
    }

    private void showWorking(String what) {
        web.loadData("<html><body style='font:22px sans-serif;padding:24px'>" + what + "</body></html>",
                "text/html", "utf-8");
    }

    private void installOnKobo(Uri tree) {
        showWorking(Hub.tr(this, "Installing on the Kobo…"));
        new Thread(() -> {
            try {
                String[] r = KoboInstaller.install(this, tree);
                showResult("settings", r[0].isEmpty() ? "err" : "msg", r[1]);
            } catch (Throwable t) {
                showResult("settings", "err", Hub.tr(this, "Couldn't install on the Kobo: ") + t.getMessage());
            }
        }, "kobo-install").start();
    }

    private void saveSetupZip(Uri dest) {
        showWorking(Hub.tr(this, "Preparing the setup file…"));
        new Thread(() -> {
            try (java.io.OutputStream out = getContentResolver().openOutputStream(dest)) {
                out.write(Hub.koboSetupZip(this));
                showResult("settings", "msg", Hub.tr(this, "Saved. Unzip it onto the Kobo's drive, then delete it: "
                        + "it holds the Kobo's pairing secret."));
            } catch (Throwable t) {
                showResult("settings", "err", Hub.tr(this, "Couldn't save the setup file: ") + t.getMessage());
            }
        }, "kobo-zip").start();
    }

    @Override
    protected void onActivityResult(int request, int result, Intent data) {
        super.onActivityResult(request, result, data);
        if ((request == KOBO_TREE || request == SAVE_ZIP) && uiUrl != null) {
            if (result != RESULT_OK || data == null || data.getData() == null) return;
            if (request == KOBO_TREE) installOnKobo(data.getData());
            else saveSetupZip(data.getData());
            return;
        }
        if (request == PICK_FILE && fileCallback != null) {
            Uri[] picked = (result == RESULT_OK && data != null && data.getData() != null)
                    ? new Uri[]{data.getData()} : null;
            fileCallback.onReceiveValue(picked);
            fileCallback = null;
        }
    }

    @Override
    public void onBackPressed() {
        if (web.canGoBack()) web.goBack();
        else super.onBackPressed();
    }
}
