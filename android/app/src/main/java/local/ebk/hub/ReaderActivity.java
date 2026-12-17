package local.ebk.hub;

import android.app.Activity;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.webkit.WebResourceRequest;
import android.webkit.WebView;
import android.webkit.WebViewClient;

import java.io.InputStream;

/** eBiblio's own online reader (Nubereader) for a loan. It needs JavaScript, which the app's
 *  main window keeps off, so it gets this separate window.
 *
 *  The reader shows each page as a card with wide margins and arrows at the sides, leaving the
 *  text about 60% of a phone's width. This window restyles it to use the whole screen and adds
 *  page turns on taps on the middle-left / middle-right of the text (assets/reader-fullscreen.js:
 *  it runs inside the page, so taps on the reader's menus are never taken for page turns). */
public class ReaderActivity extends Activity {
    static final String EXTRA_URL = "url";
    private WebView web;
    private String fullscreenJs = "";
    private final Handler handler = new Handler(Looper.getMainLooper());

    @Override
    protected void onCreate(Bundle state) {
        super.onCreate(state);
        String url = getIntent().getStringExtra(EXTRA_URL);
        if (url == null || !url.startsWith("https://")) {
            finish();
            return;
        }
        try (InputStream in = getAssets().open("reader-fullscreen.js")) {
            fullscreenJs = new String(KoboInstaller.readAll(in), "UTF-8");
        } catch (Exception ignored) {
        }
        web = new WebView(this);
        web.getSettings().setJavaScriptEnabled(true);
        web.getSettings().setDomStorageEnabled(true);
        web.getSettings().setAllowFileAccess(false);
        web.setWebViewClient(new WebViewClient() {
            @Override
            public boolean shouldOverrideUrlLoading(WebView view, WebResourceRequest req) {
                return !"https".equals(req.getUrl().getScheme());    // stay on https pages
            }

            @Override
            public void onPageFinished(WebView view, String url) {
                // The reader keeps building its page after loading: restyle now and a bit later.
                for (int ms : new int[]{0, 1500, 4000, 8000}) handler.postDelayed(ReaderActivity.this::fullscreen, ms);
            }
        });
        setContentView(SystemBars.wrap(this, web));
        if (state == null) web.loadUrl(url);
        else web.restoreState(state);
    }

    /** Only eBiblio's reader gets restyled, not any other page it might link to. */
    private void fullscreen() {
        if (web == null || fullscreenJs.isEmpty()) return;
        String url = web.getUrl();
        android.net.Uri u = url != null ? android.net.Uri.parse(url) : null;
        String host = u != null ? String.valueOf(u.getHost()) : "";
        if (host.startsWith("nubereader") && (host.endsWith(".odilotk.es") || host.endsWith(".odilo.io"))) {
            web.evaluateJavascript(fullscreenJs, null);
        }
    }

    @Override
    protected void onSaveInstanceState(Bundle out) {
        super.onSaveInstanceState(out);
        if (web != null) web.saveState(out);
    }

    @Override
    public void onBackPressed() {
        if (web != null && web.canGoBack()) web.goBack();
        else super.onBackPressed();
    }

    @Override
    protected void onDestroy() {
        handler.removeCallbacksAndMessages(null);
        if (web != null) web.destroy();
        super.onDestroy();
    }
}
