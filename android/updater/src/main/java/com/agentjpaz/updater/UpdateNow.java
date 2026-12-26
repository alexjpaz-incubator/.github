package com.agentjpaz.updater;

import android.content.Context;
import android.os.Handler;
import android.os.Looper;
import android.util.Log;

import org.json.JSONException;

import java.io.IOException;

/**
 * For an app's own "Update now" button. The updater needs no code otherwise: it updates by itself while the app
 * isn't used. This looks right away, and installs over the open app, which Android closes to do so.
 */
public final class UpdateNow {
    /** This build has nowhere to update from, such as one that was built by hand. */
    public static final int OFF = 0;
    /** The installed version is the newest. */
    public static final int NEWEST = 1;
    /** A newer one is downloaded and Android is installing it: the app closes, or a notification asks for a tap. */
    public static final int INSTALLING = 2;
    /** No answer, or the download broke. */
    public static final int FAILED = 3;

    /** Told on the main thread, once. */
    public interface Result {
        void is(int state);
    }

    private UpdateNow() {}

    public static void check(Context context, Result result) {
        Context app = context.getApplicationContext();
        Handler main = new Handler(Looper.getMainLooper());
        new Thread(() -> {
            int state;
            try {
                state = Updates.now(app);
            } catch (IOException | JSONException | RuntimeException e) {
                Log.w(Updates.TAG, "No update on request", e);
                state = FAILED;
            }
            int found = state;
            main.post(() -> result.is(found));
        }, "updater-now").start();
    }
}
