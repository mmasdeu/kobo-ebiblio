package local.ebk.hub;

import android.app.Activity;
import android.os.Build;
import android.view.View;
import android.view.WindowInsets;
import android.view.WindowInsetsController;
import android.widget.LinearLayout;

/** Since Android 15 apps are drawn behind the status bar and the navigation bar (home/back
 *  buttons), which then cover the top and bottom of the page. This keeps a view between them:
 *  a strip in the header's colour under the status bar, white under the navigation bar. */
final class SystemBars {
    private SystemBars() {}

    static View wrap(Activity a, View content) {
        LinearLayout root = new LinearLayout(a);
        root.setOrientation(LinearLayout.VERTICAL);
        root.setBackgroundColor(0xFFFFFFFF);
        View statusStrip = new View(a);
        statusStrip.setBackgroundColor(0xFF0D6E62);
        root.addView(statusStrip, new LinearLayout.LayoutParams(LinearLayout.LayoutParams.MATCH_PARENT, 0));
        root.addView(content, new LinearLayout.LayoutParams(LinearLayout.LayoutParams.MATCH_PARENT, 0, 1f));
        if (Build.VERSION.SDK_INT >= 30) {
            root.setOnApplyWindowInsetsListener((v, insets) -> {
                android.graphics.Insets bars = insets.getInsets(
                        WindowInsets.Type.systemBars() | WindowInsets.Type.displayCutout() | WindowInsets.Type.ime());
                android.graphics.Insets status = insets.getInsets(WindowInsets.Type.statusBars());
                statusStrip.getLayoutParams().height = status.top;
                statusStrip.requestLayout();
                v.setPadding(bars.left, 0, bars.right, bars.bottom);
                return WindowInsets.CONSUMED;
            });
            // Light status-bar icons on the dark green strip.
            a.getWindow().getInsetsController().setSystemBarsAppearance(0,
                    WindowInsetsController.APPEARANCE_LIGHT_STATUS_BARS);
        }
        return root;
    }
}
