package com.agentjpaz.updater;

import android.app.Activity;
import android.app.AlertDialog;
import android.app.Application;
import android.content.ActivityNotFoundException;
import android.content.ContentProvider;
import android.content.ContentValues;
import android.content.Context;
import android.content.Intent;
import android.content.SharedPreferences;
import android.database.Cursor;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.os.SystemClock;
import android.provider.Settings;

import java.util.concurrent.TimeUnit;

/** Starts the updater with the app. It holds no data: a provider is what Android starts by itself. */
public final class UpdaterStart extends ContentProvider implements Application.ActivityLifecycleCallbacks {
    /** Long enough to come back from the camera, or from Android's settings. */
    static final long AWAY = TimeUnit.MINUTES.toMillis(10);
    private static final long ASK_AGAIN = TimeUnit.DAYS.toMillis(30);

    private static volatile int visible;
    private static volatile long left;

    /** An update closes the app, so it waits until nobody has used it for a while. */
    static boolean inUse() {
        return visible > 0 || (left > 0 && SystemClock.elapsedRealtime() - left < AWAY);
    }

    @Override
    public boolean onCreate() {
        if (BuildConfig.UPDATES.isEmpty()) {
            return false;
        }
        ((Application) getContext().getApplicationContext()).registerActivityLifecycleCallbacks(this);
        UpdaterJob.schedule(getContext());
        return true;
    }

    @Override
    public void onActivityStarted(Activity activity) {
        visible++;
    }

    @Override
    public void onActivityStopped(Activity activity) {
        visible--;
        left = SystemClock.elapsedRealtime();
        if (visible == 0) {
            UpdaterJob.scheduleAfterUse(activity);
        }
    }

    @Override
    public void onActivityResumed(Activity activity) {
        // Only when the app is opened from its icon, not over a small window or a notification's page.
        if (!Intent.ACTION_MAIN.equals(activity.getIntent().getAction())
                || activity.getPackageManager().canRequestPackageInstalls()) {
            return;
        }
        SharedPreferences prefs = Updates.prefs(activity);
        long now = System.currentTimeMillis();
        if (now - prefs.getLong("permission_asked", 0) > ASK_AGAIN) {
            prefs.edit().putLong("permission_asked", now).apply();
            ask(activity);
        }
    }

    private static void ask(Activity activity) {
        new AlertDialog.Builder(activity)
                .setTitle(activity.getString(R.string.updater_ask_title, Updates.label(activity)))
                .setMessage(Build.VERSION.SDK_INT >= Build.VERSION_CODES.S
                        ? R.string.updater_ask_text : R.string.updater_ask_text_old)
                .setNegativeButton(R.string.updater_no, null)
                .setPositiveButton(R.string.updater_yes, (dialog, which) -> openSettings(activity))
                .show();
    }

    private static void openSettings(Context context) {
        try {
            context.startActivity(new Intent(Settings.ACTION_MANAGE_UNKNOWN_APP_SOURCES,
                    Uri.fromParts("package", context.getPackageName(), null)));
        } catch (ActivityNotFoundException e) {
            // Without it, each update asks in a notification.
        }
    }

    @Override public void onActivityCreated(Activity activity, Bundle state) {}
    @Override public void onActivityPaused(Activity activity) {}
    @Override public void onActivitySaveInstanceState(Activity activity, Bundle state) {}
    @Override public void onActivityDestroyed(Activity activity) {}

    @Override public Cursor query(Uri uri, String[] columns, String where, String[] args, String order) { return null; }
    @Override public String getType(Uri uri) { return null; }
    @Override public Uri insert(Uri uri, ContentValues values) { return null; }
    @Override public int delete(Uri uri, String where, String[] args) { return 0; }
    @Override public int update(Uri uri, ContentValues values, String where, String[] args) { return 0; }
}
