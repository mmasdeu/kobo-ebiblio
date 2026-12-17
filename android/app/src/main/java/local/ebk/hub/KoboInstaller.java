package local.ebk.hub;

import android.content.ContentResolver;
import android.content.Context;
import android.database.Cursor;
import android.net.Uri;
import android.provider.DocumentsContract;
import android.provider.DocumentsContract.Document;

import java.io.ByteArrayInputStream;
import java.io.ByteArrayOutputStream;
import java.io.FileNotFoundException;
import java.io.InputStream;
import java.io.OutputStream;
import java.util.zip.ZipEntry;
import java.util.zip.ZipInputStream;

/**
 * Installs the Kobo setup files onto the Kobo's drive, connected to the phone by USB and
 * opened with the system folder picker (ACTION_OPEN_DOCUMENT_TREE). No computer needed.
 */
final class KoboInstaller {
    private KoboInstaller() {}

    /** Returns {ok ? "1" : "", message}. Throws with a readable message if it can't install. */
    static String[] install(Context c, Uri tree) throws Exception {
        ContentResolver cr = c.getContentResolver();
        Uri root = DocumentsContract.buildDocumentUriUsingTree(tree, DocumentsContract.getTreeDocumentId(tree));
        if (find(cr, tree, root, ".kobo") == null) {
            throw new IllegalArgumentException(Hub.tr(c, "That isn't the Kobo's drive: it has no .kobo folder. "
                    + "Choose the drive itself (KOBOeReader), not a folder inside it."));
        }

        // The Kobo's Adobe/ByteBooks authorization, to check it matches this phone's account.
        byte[] activation = null;
        Uri ade = find(cr, tree, root, ".adobe-digital-editions");
        Uri act = ade == null ? null : find(cr, tree, ade, "activation.xml");
        if (act != null) {
            try (InputStream in = cr.openInputStream(act)) {
                activation = readAll(in);
            }
        }

        byte[] zip = Hub.koboSetupZip(c);
        try (ZipInputStream z = new ZipInputStream(new ByteArrayInputStream(zip))) {
            for (ZipEntry e; (e = z.getNextEntry()) != null; ) {
                if (e.isDirectory()) continue;
                String[] parts = e.getName().split("/");
                Uri dir = root;
                for (int i = 0; i < parts.length - 1; i++) dir = mkdir(cr, tree, dir, parts[i]);
                write(cr, tree, dir, parts[parts.length - 1], z);
            }
        }

        String[] check = Hub.koboAccountCheck(c, activation);
        String msg = Hub.tr(c, "Installed on the Kobo. Now eject it (Android's notification, or Settings → Storage), "
                + "unplug it and let it restart; then open eBiblio on the Kobo and sync from its menu (bottom right). ") + check[1];
        return new String[]{check[0], msg};
    }

    private static Uri find(ContentResolver cr, Uri tree, Uri dir, String name) {
        Uri kids = DocumentsContract.buildChildDocumentsUriUsingTree(tree, DocumentsContract.getDocumentId(dir));
        String[] cols = {Document.COLUMN_DOCUMENT_ID, Document.COLUMN_DISPLAY_NAME};
        try (Cursor cur = cr.query(kids, cols, null, null, null)) {
            while (cur != null && cur.moveToNext()) {
                if (name.equalsIgnoreCase(cur.getString(1))) {        // FAT ignores case
                    return DocumentsContract.buildDocumentUriUsingTree(tree, cur.getString(0));
                }
            }
        }
        return null;
    }

    private static Uri mkdir(ContentResolver cr, Uri tree, Uri dir, String name) throws FileNotFoundException {
        Uri d = find(cr, tree, dir, name);
        if (d != null) return d;
        d = DocumentsContract.createDocument(cr, dir, Document.MIME_TYPE_DIR, name);
        if (d == null) throw new FileNotFoundException("Couldn't create the folder " + name + " on the Kobo.");
        return d;
    }

    private static void write(ContentResolver cr, Uri tree, Uri dir, String name, InputStream data)
            throws Exception {
        Uri old = find(cr, tree, dir, name);
        if (old != null) DocumentsContract.deleteDocument(cr, old);
        // octet-stream keeps the name exactly as given (no extension added).
        Uri f = DocumentsContract.createDocument(cr, dir, "application/octet-stream", name);
        if (f == null) throw new FileNotFoundException("Couldn't write " + name + " on the Kobo.");
        try (OutputStream out = cr.openOutputStream(f)) {
            byte[] buf = new byte[65536];
            for (int n; (n = data.read(buf)) > 0; ) out.write(buf, 0, n);
        }
    }

    static byte[] readAll(InputStream in) throws java.io.IOException {
        ByteArrayOutputStream out = new ByteArrayOutputStream();
        byte[] buf = new byte[8192];
        for (int n; (n = in.read(buf)) > 0; ) out.write(buf, 0, n);
        return out.toByteArray();
    }
}
