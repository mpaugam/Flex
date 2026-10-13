package app.flex.mobile

import android.content.Context
import androidx.work.Constraints
import androidx.work.CoroutineWorker
import androidx.work.ExistingPeriodicWorkPolicy
import androidx.work.NetworkType
import androidx.work.PeriodicWorkRequestBuilder
import androidx.work.WorkManager
import androidx.work.WorkerParameters
import app.flex.mobile.data.HealthSync
import app.flex.mobile.data.Prefs
import java.util.concurrent.TimeUnit

/**
 * Background Health Connect sync, twice a day: fills the weight and body fat of sessions
 * that have none. Needs the background-read permission; without it the app still syncs every
 * time it opens.
 */
class HealthSyncWorker(context: Context, params: WorkerParameters) : CoroutineWorker(context, params) {

    override suspend fun doWork(): Result {
        val container = (applicationContext as FlexApp).container
        val url = container.prefs.serverUrl ?: return Result.success()
        if (container.prefs.token == null) return Result.success()
        if (!Prefs.backgroundAllowed(applicationContext, url)) return Result.success()
        val sync = HealthSync(applicationContext, container)
        if (!sync.available() || !sync.grantedInBackground()) return Result.success()
        return runCatching { sync.run() }.fold({ Result.success() }, { Result.retry() })
    }

    companion object {
        fun schedule(context: Context) {
            val request = PeriodicWorkRequestBuilder<HealthSyncWorker>(12, TimeUnit.HOURS)
                .setConstraints(Constraints.Builder().setRequiredNetworkType(NetworkType.CONNECTED).build())
                .build()
            WorkManager.getInstance(context)
                .enqueueUniquePeriodicWork("flex-health-sync", ExistingPeriodicWorkPolicy.KEEP, request)
        }
    }
}
