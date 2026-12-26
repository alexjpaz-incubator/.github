package com.agentjpaz.updater;

import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import android.content.pm.PackageInstaller;
import android.util.Log;

/** What came of an install. After an update it also starts the new version, so it goes on looking. */
public final class UpdaterReceiver extends BroadcastReceiver {
    static final String RESULT = "com.agentjpaz.updater.RESULT";
    static final String VERSION = "version";
    static final String ASKED = "asked";
    private static final String CHANNEL = "updater";

    @Override
    public void onReceive(Context context, Intent intent) {
        NotificationManager manager = context.getSystemService(NotificationManager.class);
        if (!RESULT.equals(intent.getAction())) {
            manager.cancel(CHANNEL, 0);
            return;
        }
        int status = intent.getIntExtra(PackageInstaller.EXTRA_STATUS, PackageInstaller.STATUS_FAILURE);
        if (status == PackageInstaller.STATUS_SUCCESS) {
            return;
        }
        Updates.tried(context, intent.getIntExtra(VERSION, 0));
        if (status == PackageInstaller.STATUS_PENDING_USER_ACTION) {
            ask(context, manager, intent);
        } else {
            Log.w(Updates.TAG, "Not installed: " + intent.getStringExtra(PackageInstaller.EXTRA_STATUS_MESSAGE));
        }
    }

    /** Android wants a tap: it is older than 12, or the person hasn't allowed installs from this app. */
    @SuppressWarnings("deprecation")
    private static void ask(Context context, NotificationManager manager, Intent result) {
        Intent confirm = result.getParcelableExtra(Intent.EXTRA_INTENT);
        if (confirm == null) {
            return;
        }
        Log.i(Updates.TAG, "Android asks for a tap");
        if (result.getBooleanExtra(ASKED, false) && UpdaterStart.inUse()) {
            try { // the person pressed "Update now" and is looking at the app: ask right there
                context.startActivity(confirm.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK));
                return;
            } catch (RuntimeException e) {
                Log.w(Updates.TAG, "Asking in a notification instead", e);
            }
        }
        manager.createNotificationChannel(new NotificationChannel(
                CHANNEL, context.getString(R.string.updater_channel), NotificationManager.IMPORTANCE_DEFAULT));
        manager.notify(CHANNEL, 0, new Notification.Builder(context, CHANNEL)
                .setSmallIcon(android.R.drawable.stat_sys_download_done)
                .setContentTitle(context.getString(R.string.updater_title, Updates.label(context)))
                .setContentText(context.getString(R.string.updater_text))
                .setContentIntent(PendingIntent.getActivity(context, 0, confirm.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK),
                        PendingIntent.FLAG_IMMUTABLE | PendingIntent.FLAG_UPDATE_CURRENT))
                .setAutoCancel(true)
                .build());
    }
}
