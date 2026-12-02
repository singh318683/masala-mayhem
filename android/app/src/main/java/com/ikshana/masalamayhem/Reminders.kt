package com.ikshana.masalamayhem

import android.app.AlarmManager
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.os.Build
import androidx.core.app.NotificationCompat
import androidx.core.app.NotificationManagerCompat

/**
 * Two opt-in local notifications, scheduled by the game (it sends exact timestamps):
 *  - "lives are full" when the 5th life comes back
 *  - one Daily Masala reminder a day (the game moves it to tomorrow once today's is played)
 * Uses inexact alarms (no exact-alarm permission). Re-armed after a reboot from saved prefs.
 */
object Reminders {
    const val CHANNEL = "reminders"
    private const val PREFS = "reminders"
    const val KIND_LIVES = "lives"
    const val KIND_DAILY = "daily"
    const val EXTRA_KIND = "kind"
    const val EXTRA_STREAK = "streak"

    fun ensureChannel(ctx: Context) {
        if (Build.VERSION.SDK_INT < 26) return
        val nm = ctx.getSystemService(NotificationManager::class.java) ?: return
        if (nm.getNotificationChannel(CHANNEL) != null) return
        nm.createNotificationChannel(NotificationChannel(
            CHANNEL, ctx.getString(R.string.channel_reminders), NotificationManager.IMPORTANCE_DEFAULT
        ).apply { description = ctx.getString(R.string.channel_reminders_desc) })
    }

    fun schedule(ctx: Context, enabled: Boolean, livesFullAt: Long, dailyAt: Long, streak: Int) {
        ctx.getSharedPreferences(PREFS, Context.MODE_PRIVATE).edit()
            .putBoolean("enabled", enabled).putLong("livesFullAt", livesFullAt)
            .putLong("dailyAt", dailyAt).putInt("streak", streak).apply()
        arm(ctx, KIND_LIVES, if (enabled) livesFullAt else 0L, streak)
        arm(ctx, KIND_DAILY, if (enabled) dailyAt else 0L, streak)
    }

    fun rearm(ctx: Context) {
        val p = ctx.getSharedPreferences(PREFS, Context.MODE_PRIVATE)
        if (!p.getBoolean("enabled", false)) return
        val streak = p.getInt("streak", 0)
        arm(ctx, KIND_LIVES, p.getLong("livesFullAt", 0L), streak)
        var daily = p.getLong("dailyAt", 0L)
        val now = System.currentTimeMillis()
        while (daily in 1 until now) daily += 24L * 60 * 60 * 1000   // missed while off: next day, same time
        arm(ctx, KIND_DAILY, daily, streak)
    }

    private fun pending(ctx: Context, kind: String, streak: Int): PendingIntent {
        val intent = Intent(ctx, ReminderReceiver::class.java).setAction("com.ikshana.masalamayhem.REMIND.$kind")
            .putExtra(EXTRA_KIND, kind).putExtra(EXTRA_STREAK, streak)
        return PendingIntent.getBroadcast(ctx, kind.hashCode(), intent,
            PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE)
    }

    private fun arm(ctx: Context, kind: String, at: Long, streak: Int) {
        val am = ctx.getSystemService(AlarmManager::class.java) ?: return
        val pi = pending(ctx, kind, streak)
        am.cancel(pi)
        if (at <= System.currentTimeMillis()) return
        am.setAndAllowWhileIdle(AlarmManager.RTC_WAKEUP, at, pi)
    }

    fun show(ctx: Context, kind: String, streak: Int) {
        val nm = NotificationManagerCompat.from(ctx)
        if (!nm.areNotificationsEnabled()) return
        ensureChannel(ctx)
        val (title, text) = when (kind) {
            KIND_LIVES -> ctx.getString(R.string.notif_lives_title) to ctx.getString(R.string.notif_lives_text)
            else -> ctx.getString(R.string.notif_daily_title) to
                (if (streak > 1) ctx.getString(R.string.notif_daily_text_streak, streak) else ctx.getString(R.string.notif_daily_text))
        }
        val open = PendingIntent.getActivity(ctx, 0,
            Intent(ctx, MainActivity::class.java).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_CLEAR_TOP),
            PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE)
        val n = NotificationCompat.Builder(ctx, CHANNEL)
            .setSmallIcon(R.drawable.ic_stat_masala)
            .setColor(0xFFFF9933.toInt())
            .setContentTitle(title)
            .setContentText(text)
            .setContentIntent(open)
            .setAutoCancel(true)
            .setPriority(NotificationCompat.PRIORITY_DEFAULT)
            .build()
        try { nm.notify(kind.hashCode(), n) } catch (_: SecurityException) { }
    }
}

class ReminderReceiver : BroadcastReceiver() {
    override fun onReceive(ctx: Context, intent: Intent) {
        val kind = intent.getStringExtra(Reminders.EXTRA_KIND) ?: return
        // Don't buzz someone who is already playing.
        if (MainActivity.isForeground) return
        Reminders.show(ctx, kind, intent.getIntExtra(Reminders.EXTRA_STREAK, 0))
    }
}

class BootReceiver : BroadcastReceiver() {
    override fun onReceive(ctx: Context, intent: Intent) {
        if (intent.action == Intent.ACTION_BOOT_COMPLETED || intent.action == Intent.ACTION_MY_PACKAGE_REPLACED) {
            Reminders.rearm(ctx)
        }
    }
}
