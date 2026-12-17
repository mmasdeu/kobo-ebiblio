package local.ebk.hub;

import android.content.Context;

import com.chaquo.python.PyObject;
import com.chaquo.python.Python;
import com.chaquo.python.android.AndroidPlatform;

/** Bridge to the Python hub (ebiblio.app): the same code that runs on the computer. */
final class Hub {
    private Hub() {}

    private static PyObject app(Context c) {
        synchronized (Hub.class) {
            if (!Python.isStarted()) {
                Python.start(new AndroidPlatform(c.getApplicationContext()));
            }
        }
        return Python.getInstance().getModule("ebiblio.app");
    }

    /** Starts the hub once (idempotent) and returns the URL of its pages. Slow the first time. */
    static synchronized String start(Context c) {
        String dir = c.getFilesDir().getAbsolutePath() + "/hub";
        String version = null;
        long installed = 0;
        try {
            android.content.pm.PackageInfo pi = c.getPackageManager().getPackageInfo(c.getPackageName(), 0);
            version = pi.versionName;
            installed = pi.lastUpdateTime;
        } catch (Exception ignored) {
        }
        return app(c).callAttr("start", dir, null, version, installed).toString();
    }

    /** The address the app updates itself from (Settings → App). */
    static String updateUrl(Context c) {
        start(c);
        return app(c).callAttr("update_url").toString();
    }

    /** A shared or opened file, already copied to path (Python moves or deletes it):
     *  {ok ? "1" : "", message}. */
    static String[] addFile(Context c, String path, String name) {
        start(c);
        java.util.List<PyObject> r = app(c).callAttr("add_file", path, name).asList();
        return new String[]{r.get(0).toBoolean() ? "1" : "", r.get(1).toString()};
    }

    /** eBiblio's online reader for a loan (throws with eBiblio's message if it can't). */
    static String readingUrl(Context c, String checkoutId) {
        start(c);
        return app(c).callAttr("reading_url", checkoutId).toString();
    }

    static String documentPath(Context c, String docId) {
        start(c);
        return app(c).callAttr("document_path", docId).toString();
    }

    static String addAcsm(Context c, byte[] data) {
        start(c);
        return app(c).callAttr("add_acsm", (Object) data).toString();
    }

    /** The Kobo setup ZIP (NickelMenu, sync script, pairing secret). Downloads NickelMenu once. */
    static byte[] koboSetupZip(Context c) {
        start(c);
        return app(c).callAttr("kobo_setup_zip").toJava(byte[].class);
    }

    /** {ok ? "1" : "", message}: does the Kobo's activation.xml (or null) match this account? */
    static String[] koboAccountCheck(Context c, byte[] activationXml) {
        start(c);
        java.util.List<PyObject> r = app(c).callAttr("kobo_account_check", (Object) activationXml).asList();
        return new String[]{r.get(0).toBoolean() ? "1" : "", r.get(1).toString()};
    }

    /** One of the Android side's texts in the app's language (see ebiblio/i18n.py). */
    static String tr(Context c, String text) {
        try {
            start(c);
            return app(c).callAttr("tr", text).toString();
        } catch (Throwable t) {
            return text;
        }
    }

    static String status(Context c) {
        return app(c).callAttr("status").toString();
    }
}
