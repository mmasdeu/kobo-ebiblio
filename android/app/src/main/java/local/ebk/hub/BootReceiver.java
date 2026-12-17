package local.ebk.hub;

import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;

/** Starts the hub after the phone restarts or the app is updated. */
public class BootReceiver extends BroadcastReceiver {
    @Override
    public void onReceive(Context context, Intent intent) {
        context.startForegroundService(new Intent(context, HubService.class));
    }
}
