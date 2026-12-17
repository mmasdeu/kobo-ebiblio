package local.ebk.hub;

import android.app.Activity;
import android.graphics.Bitmap;
import android.graphics.Color;
import android.graphics.pdf.PdfRenderer;
import android.net.Uri;
import android.os.Bundle;
import android.os.ParcelFileDescriptor;
import android.webkit.WebResourceRequest;
import android.webkit.WebResourceResponse;
import android.webkit.WebView;
import android.webkit.WebViewClient;

import java.io.ByteArrayInputStream;
import java.io.ByteArrayOutputStream;
import java.io.File;

/** Reads a PDF shared to the app, with Android's own PDF renderer. The pages are shown in a
 *  WebView (for scrolling and pinch zoom); each page is rendered only when it comes into view. */
public class PdfActivity extends Activity {
    static final String EXTRA_PATH = "path";
    private static final String HOST = "pdf.invalid";     // never on the network
    private PdfRenderer renderer;
    private ParcelFileDescriptor fd;
    private WebView web;
    private int renderWidth;

    @Override
    protected void onCreate(Bundle state) {
        super.onCreate(state);
        String path = getIntent().getStringExtra(EXTRA_PATH);
        try {
            fd = ParcelFileDescriptor.open(new File(path), ParcelFileDescriptor.MODE_READ_ONLY);
            renderer = new PdfRenderer(fd);
        } catch (Throwable t) {
            android.widget.Toast.makeText(this, Hub.tr(this, "Couldn't open that PDF: ") + t.getMessage(),
                    android.widget.Toast.LENGTH_LONG).show();
            finish();
            return;
        }
        // Rendered a bit wider than the screen, so text stays sharp when zoomed in.
        renderWidth = Math.min(2200, (int) (getResources().getDisplayMetrics().widthPixels * 1.6));

        StringBuilder html = new StringBuilder("<!DOCTYPE html><html><head><meta name='viewport' "
                + "content='width=device-width, initial-scale=1, maximum-scale=6'><style>"
                + "body{margin:0;background:#e9eaee}img{display:block;width:100%;height:auto;margin:0 0 3px;"
                + "background:#fff;box-shadow:0 1px 3px rgba(0,0,0,.25)}</style></head><body>");
        int n = renderer.getPageCount();
        for (int i = 0; i < n; i++) {
            int w, h;
            synchronized (this) {
                PdfRenderer.Page p = renderer.openPage(i);
                w = p.getWidth();
                h = p.getHeight();
                p.close();
            }
            // The size is known up front, so the page keeps its place before it is rendered.
            html.append("<img loading='lazy' width='").append(w).append("' height='").append(h)
                .append("' style='aspect-ratio:").append(w).append('/').append(h)
                .append("' alt='").append(i + 1).append("' src='https://").append(HOST).append("/page/")
                .append(i).append(".jpg'>");
        }
        html.append("</body></html>");

        web = new WebView(this);
        web.getSettings().setJavaScriptEnabled(false);
        web.getSettings().setAllowFileAccess(false);
        web.getSettings().setBuiltInZoomControls(true);
        web.getSettings().setDisplayZoomControls(false);
        web.getSettings().setUseWideViewPort(true);
        web.setWebViewClient(new WebViewClient() {
            @Override
            public WebResourceResponse shouldInterceptRequest(WebView view, WebResourceRequest req) {
                Uri u = req.getUrl();
                if (!HOST.equals(u.getHost())) return null;
                try {
                    String last = u.getLastPathSegment();
                    int page = Integer.parseInt(last.substring(0, last.indexOf('.')));
                    return new WebResourceResponse("image/jpeg", null, new ByteArrayInputStream(render(page)));
                } catch (Throwable t) {
                    return new WebResourceResponse("text/plain", "utf-8", 404, "Not found", null, null);
                }
            }

            @Override
            public boolean shouldOverrideUrlLoading(WebView view, WebResourceRequest req) {
                return true;        // nothing to follow inside a page of pictures
            }
        });
        setContentView(SystemBars.wrap(this, web));
        web.loadDataWithBaseURL("https://" + HOST + "/", html.toString(), "text/html", "utf-8", null);
    }

    /** One page as a JPEG. PdfRenderer can only have one page open, hence synchronized. */
    private synchronized byte[] render(int index) {
        PdfRenderer.Page p = renderer.openPage(index);
        try {
            int w = renderWidth;
            int h = Math.max(1, (int) ((long) w * p.getHeight() / Math.max(1, p.getWidth())));
            Bitmap bmp = Bitmap.createBitmap(w, h, Bitmap.Config.ARGB_8888);
            bmp.eraseColor(Color.WHITE);
            p.render(bmp, null, null, PdfRenderer.Page.RENDER_MODE_FOR_DISPLAY);
            ByteArrayOutputStream out = new ByteArrayOutputStream();
            bmp.compress(Bitmap.CompressFormat.JPEG, 88, out);
            bmp.recycle();
            return out.toByteArray();
        } finally {
            p.close();
        }
    }

    @Override
    protected void onDestroy() {
        if (web != null) web.destroy();
        synchronized (this) {
            try {
                if (renderer != null) renderer.close();
                if (fd != null) fd.close();
            } catch (Throwable ignored) {
            }
        }
        super.onDestroy();
    }
}
