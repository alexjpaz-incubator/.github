package com.agentjpaz.updater;

import android.app.job.JobInfo;
import android.app.job.JobParameters;
import android.app.job.JobScheduler;
import android.app.job.JobService;
import android.content.ComponentName;
import android.content.Context;
import android.util.Log;

import org.json.JSONException;

import java.io.IOException;
import java.util.concurrent.TimeUnit;

/** Looks for a new version every few hours, and once after the app was used. */
public final class UpdaterJob extends JobService {
    // Large, so they aren't the numbers of the app's own jobs.
    private static final int REGULAR = 1_970_300_020;
    private static final int AFTER_USE = REGULAR + 1;

    static void schedule(Context context) {
        JobScheduler jobs = context.getSystemService(JobScheduler.class);
        if (jobs.getPendingJob(REGULAR) == null) { // scheduling again would start the wait again
            jobs.schedule(job(context, REGULAR).setPeriodic(TimeUnit.HOURS.toMillis(6)).setPersisted(true).build());
        }
    }

    static void scheduleAfterUse(Context context) {
        context.getSystemService(JobScheduler.class).schedule(job(context, AFTER_USE)
                .setMinimumLatency(UpdaterStart.AWAY + TimeUnit.MINUTES.toMillis(1)).build());
    }

    private static JobInfo.Builder job(Context context, int id) {
        return new JobInfo.Builder(id, new ComponentName(context, UpdaterJob.class))
                .setRequiredNetworkType(JobInfo.NETWORK_TYPE_ANY);
    }

    @Override
    public boolean onStartJob(JobParameters params) {
        new Thread(() -> {
            try {
                Updates.check(getApplicationContext());
            } catch (IOException | JSONException | RuntimeException e) {
                Log.w(Updates.TAG, "No update this time", e); // the next job tries again
            }
            jobFinished(params, false);
        }, "updater").start();
        return true;
    }

    @Override
    public boolean onStopJob(JobParameters params) {
        return true;
    }
}
