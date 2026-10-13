package app.flex.mobile

import android.Manifest
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import androidx.core.app.NotificationCompat
import androidx.core.app.NotificationManagerCompat
import androidx.core.content.ContextCompat
import androidx.work.CoroutineWorker
import androidx.work.ExistingPeriodicWorkPolicy
import androidx.work.PeriodicWorkRequestBuilder
import androidx.work.WorkManager
import androidx.work.WorkerParameters
import java.time.LocalDate
import java.time.LocalTime
import java.util.concurrent.TimeUnit

/**
 * Checks /api/reminders/status a few times a day and posts one local notification when a
 * photo session is due, around the hour the user usually shoots (same light). No push
 * server: the phone asks its own Flex server over Tailscale.
 */
class ReminderWorker(context: Context, params: WorkerParameters) : CoroutineWorker(context, params) {

    override suspend fun doWork(): Result {
        val container = (applicationContext as FlexApp).container
        val url = container.prefs.serverUrl ?: return Result.success()
        if (container.prefs.token == null) return Result.success()
        if (!app.flex.mobile.data.Prefs.backgroundAllowed(applicationContext, url)) return Result.success()
        val status = runCatching { container.api.reminder() }.getOrElse { return Result.retry() }
        if (!status.due) return Result.success()

        val prefs = applicationContext.getSharedPreferences("flex", Context.MODE_PRIVATE)
        val today = LocalDate.now().toString()
        if (prefs.getString(KEY_LAST, null) == today) return Result.success() // once a day
        val hour = status.usual_hour
        if (hour != null && LocalTime.now().hour < hour - 1) return Result.success() // later today

        notify(status.last_entry_on)
        prefs.edit().putString(KEY_LAST, today).apply()
        return Result.success()
    }

    private fun notify(lastEntry: String?) {
        val context = applicationContext
        if (ContextCompat.checkSelfPermission(context, Manifest.permission.POST_NOTIFICATIONS) !=
            PackageManager.PERMISSION_GRANTED
        ) {
            return
        }
        val manager = context.getSystemService(NotificationManager::class.java)
        manager.createNotificationChannel(
            NotificationChannel(CHANNEL, "Photo reminders", NotificationManager.IMPORTANCE_DEFAULT),
        )
        val open = PendingIntent.getActivity(
            context,
            0,
            Intent(context, MainActivity::class.java),
            PendingIntent.FLAG_IMMUTABLE,
        )
        val text = lastEntry?.let { "Last session: $it" } ?: "Take your first photos"
        val notification = NotificationCompat.Builder(context, CHANNEL)
            .setSmallIcon(R.drawable.ic_launcher_foreground)
            .setContentTitle("Time for a new photo session")
            .setContentText(text)
            .setContentIntent(open)
            .setAutoCancel(true)
            .build()
        NotificationManagerCompat.from(context).notify(1, notification)
    }

    companion object {
        private const val CHANNEL = "reminders"
        private const val KEY_LAST = "last_reminder_day"

        fun schedule(context: Context) {
            val request = PeriodicWorkRequestBuilder<ReminderWorker>(4, TimeUnit.HOURS).build()
            WorkManager.getInstance(context)
                .enqueueUniquePeriodicWork("flex-reminder", ExistingPeriodicWorkPolicy.KEEP, request)
        }
    }
}
