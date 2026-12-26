package com.agentjpaz.sample;

import android.app.Activity;
import android.os.Bundle;
import android.util.Log;

import com.agentjpaz.updater.UpdateNow;

/** An empty screen. The updater needs nothing from the app. Opened with "now", it does what an "Update now" button would. */
public final class MainActivity extends Activity {
    @Override
    protected void onCreate(Bundle state) {
        super.onCreate(state);
        if (getIntent().getBooleanExtra("now", false)) {
            UpdateNow.check(this, result -> Log.i("Updater", "On request: " + result));
        }
    }
}
