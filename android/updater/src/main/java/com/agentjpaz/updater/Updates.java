package com.agentjpaz.updater;

import android.app.PendingIntent;
import android.content.Context;
import android.content.Intent;
import android.content.IntentSender;
import android.content.SharedPreferences;
import android.content.pm.PackageInfo;
import android.content.pm.PackageInstaller;
import android.content.pm.PackageManager;
import android.os.Build;
import android.os.FileUtils;
import android.util.Log;

import org.json.JSONException;
import org.json.JSONObject;

import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.util.concurrent.TimeUnit;

/**
 * Installs the newest release over this app. Android accepts it only if it has this app's name, was signed
 * with the same key and is not older, so a wrong file can't get in.
 */
final class Updates {
    static final String TAG = "Updater";
    private static final long TRY_AGAIN = TimeUnit.DAYS.toMillis(3);

    private Updates() {}

    static SharedPreferences prefs(Context context) {
        return context.getSharedPreferences("updater", Context.MODE_PRIVATE);
    }

    static CharSequence label(Context context) {
        return context.getApplicationInfo().loadLabel(context.getPackageManager());
    }

    static synchronized void check(Context context) throws IOException, JSONException {
        if (BuildConfig.UPDATES.isEmpty() || UpdaterStart.inUse()) {
            return;
        }
        JSONObject latest = new JSONObject(text(BuildConfig.UPDATES + "/latest/download/version.json"));
        int version = latest.getInt("version");
        if (version <= installed(context) || triedLately(context, version)) {
            return;
        }
        install(context, url(latest), version, false);
    }

    /** The person asked for it, so it goes ahead while the app is open, and tries a version again. */
    static synchronized int now(Context context) throws IOException, JSONException {
        if (BuildConfig.UPDATES.isEmpty()) {
            return UpdateNow.OFF;
        }
        JSONObject latest = new JSONObject(text(BuildConfig.UPDATES + "/latest/download/version.json"));
        int version = latest.getInt("version");
        if (version <= installed(context)) {
            return UpdateNow.NEWEST;
        }
        install(context, url(latest), version, true);
        return UpdateNow.INSTALLING;
    }

    private static String url(JSONObject latest) throws JSONException {
        return BuildConfig.UPDATES + "/download/android-" + latest.getInt("version") + "/" + latest.getString("file");
    }

    private static long installed(Context context) {
        try {
            PackageInfo info = context.getPackageManager().getPackageInfo(context.getPackageName(), 0);
            return info.getLongVersionCode();
        } catch (PackageManager.NameNotFoundException e) {
            throw new IllegalStateException(e); // it is this app
        }
    }

    /** A version that waits for a tap, or that failed, isn't downloaded again every few hours. */
    private static boolean triedLately(Context context, int version) {
        return prefs(context).getInt("tried", 0) == version
                && System.currentTimeMillis() - prefs(context).getLong("tried_at", 0) < TRY_AGAIN;
    }

    static void tried(Context context, int version) {
        prefs(context).edit().putInt("tried", version).putLong("tried_at", System.currentTimeMillis()).apply();
    }

    private static void install(Context context, String url, int version, boolean asked) throws IOException {
        PackageInstaller installer = context.getPackageManager().getPackageInstaller();
        for (PackageInstaller.SessionInfo old : installer.getMySessions()) {
            installer.abandonSession(old.getSessionId());
        }
        PackageInstaller.SessionParams params =
                new PackageInstaller.SessionParams(PackageInstaller.SessionParams.MODE_FULL_INSTALL);
        params.setAppPackageName(context.getPackageName());
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.S) {
            params.setRequireUserAction(PackageInstaller.SessionParams.USER_ACTION_NOT_REQUIRED);
        }
        int id = installer.createSession(params);
        boolean committed = false;
        try (PackageInstaller.Session session = installer.openSession(id)) {
            download(url, session);
            if (!asked && UpdaterStart.inUse()) {
                return; // opened meanwhile
            }
            Log.i(TAG, "Installing version " + version);
            session.commit(result(context, version, asked));
            committed = true;
        } finally {
            if (!committed) {
                installer.abandonSession(id);
            }
        }
    }

    private static void download(String url, PackageInstaller.Session session) throws IOException {
        HttpURLConnection connection = open(url);
        try (InputStream in = connection.getInputStream();
                OutputStream out = session.openWrite("app", 0, connection.getContentLengthLong())) {
            FileUtils.copy(in, out);
            session.fsync(out);
        } finally {
            connection.disconnect();
        }
    }

    private static IntentSender result(Context context, int version, boolean asked) {
        Intent intent = new Intent(context, UpdaterReceiver.class)
                .setAction(UpdaterReceiver.RESULT).putExtra(UpdaterReceiver.VERSION, version)
                .putExtra(UpdaterReceiver.ASKED, asked);
        int flags = PendingIntent.FLAG_UPDATE_CURRENT;
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.S) {
            flags |= PendingIntent.FLAG_MUTABLE; // Android adds the result to it
        }
        return PendingIntent.getBroadcast(context, 0, intent, flags).getIntentSender();
    }

    private static String text(String url) throws IOException {
        HttpURLConnection connection = open(url);
        try (InputStream in = connection.getInputStream()) {
            ByteArrayOutputStream text = new ByteArrayOutputStream();
            FileUtils.copy(in, text);
            return text.toString("UTF-8");
        } finally {
            connection.disconnect();
        }
    }

    private static HttpURLConnection open(String url) throws IOException {
        HttpURLConnection connection = (HttpURLConnection) new URL(url).openConnection();
        connection.setConnectTimeout(15_000);
        connection.setReadTimeout(30_000);
        connection.setUseCaches(false);
        if (connection.getResponseCode() != 200) {
            throw new IOException(url + " answered " + connection.getResponseCode());
        }
        return connection;
    }
}
