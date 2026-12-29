package com.hamrah.houshmand

import android.content.ContentValues
import android.content.Context
import android.app.Activity
import android.app.AlarmManager
import android.app.PendingIntent
import android.content.Intent
import android.content.pm.PackageManager
import android.net.Uri
import android.os.Build
import android.widget.Toast
import java.io.OutputStreamWriter
import java.nio.charset.StandardCharsets
import android.database.sqlite.SQLiteDatabase
import android.database.sqlite.SQLiteOpenHelper
import android.webkit.JavascriptInterface

/**
 * Small synchronous key/value bridge for the existing web UI.
 * The UI currently stores one validated JSON document under DBKEY;
 * SQLite makes that document survive WebView cache/data clearing.
 */
class NativeStorage(context: Context, private val activity: Activity) : SQLiteOpenHelper(
    context.applicationContext,
    DATABASE_NAME,
    null,
    DATABASE_VERSION
) {
    private var pendingFileName = "export.txt"
    private var pendingMimeType = "text/plain"
    private var pendingContents: String? = null
    private val reminderPrefs = context.applicationContext.getSharedPreferences("plan_reminders", Context.MODE_PRIVATE)

    companion object {
        private const val DATABASE_NAME = "hamrah_houshmand.db"
        private const val DATABASE_VERSION = 1
        private const val TABLE = "app_storage"
        private const val MAX_VALUE_CHARS = 6 * 1024 * 1024
    }

    override fun onCreate(db: SQLiteDatabase) {
        db.execSQL(
            "CREATE TABLE $TABLE (storage_key TEXT PRIMARY KEY NOT NULL, storage_value TEXT NOT NULL, updated_at INTEGER NOT NULL)"
        )
    }

    override fun onUpgrade(db: SQLiteDatabase, oldVersion: Int, newVersion: Int) {
        // Versioned migrations belong here. Never drop learner data automatically.
    }

    @JavascriptInterface
    @Synchronized
    fun getItem(key: String?): String? {
        if (key.isNullOrBlank() || key.length > 200) return null
        readableDatabase.rawQuery(
            "SELECT storage_value FROM $TABLE WHERE storage_key = ? LIMIT 1",
            arrayOf(key)
        ).use { cursor ->
            return if (cursor.moveToFirst()) cursor.getString(0) else null
        }
    }

    @JavascriptInterface
    @Synchronized
    fun setItem(key: String?, value: String?): Boolean {
        if (key.isNullOrBlank() || key.length > 200 || value == null || value.length > MAX_VALUE_CHARS) {
            return false
        }
        val values = ContentValues().apply {
            put("storage_key", key)
            put("storage_value", value)
            put("updated_at", System.currentTimeMillis())
        }
        return writableDatabase.insertWithOnConflict(
            TABLE, null, values, SQLiteDatabase.CONFLICT_REPLACE
        ) != -1L
    }

    @JavascriptInterface
    @Synchronized
    fun removeItem(key: String?) {
        if (!key.isNullOrBlank() && key.length <= 200) {
            writableDatabase.delete(TABLE, "storage_key = ?", arrayOf(key))
        }
    }

    @JavascriptInterface
    fun saveTextFile(fileName: String?, mimeType: String?, contents: String?): Boolean {
        if (contents == null || contents.length > MAX_VALUE_CHARS) return false
        val safeName = (fileName ?: "export.txt").replace(Regex("[^\\p{L}\\p{N}._-]"), "_").take(100).ifBlank { "export.txt" }
        synchronized(this) {
            pendingFileName = safeName
            pendingMimeType = (mimeType ?: "text/plain").take(100)
            pendingContents = contents
        }
        activity.runOnUiThread {
            val intent = Intent(Intent.ACTION_CREATE_DOCUMENT).apply {
                addCategory(Intent.CATEGORY_OPENABLE)
                type = pendingMimeType
                putExtra(Intent.EXTRA_TITLE, pendingFileName)
            }
            try { activity.startActivityForResult(intent, 4103) }
            catch (_: Exception) { synchronized(this) { pendingContents = null }; Toast.makeText(activity, "ذخیره فایل در این دستگاه در دسترس نیست.", Toast.LENGTH_LONG).show() }
        }
        return true
    }

    fun handleSaveResult(resultCode: Int, uri: Uri?) {
        val contents = synchronized(this) { pendingContents.also { pendingContents = null } } ?: return
        if (resultCode != Activity.RESULT_OK || uri == null) return
        try {
            activity.contentResolver.openOutputStream(uri)?.use { stream ->
                OutputStreamWriter(stream, StandardCharsets.UTF_8).use { it.write(contents) }
            } ?: throw IllegalStateException("No output stream")
            Toast.makeText(activity, "فایل با موفقیت ذخیره شد.", Toast.LENGTH_LONG).show()
        } catch (_: Exception) {
            Toast.makeText(activity, "ذخیره فایل ناموفق بود.", Toast.LENGTH_LONG).show()
        }
    }

    @JavascriptInterface
    fun hasNotificationPermission(): Boolean {
        return Build.VERSION.SDK_INT < 33 ||
            activity.checkSelfPermission(android.Manifest.permission.POST_NOTIFICATIONS) == PackageManager.PERMISSION_GRANTED
    }

    @JavascriptInterface
    fun requestNotificationPermission(): Boolean {
        if (Build.VERSION.SDK_INT < 33 || hasNotificationPermission()) return true
        activity.runOnUiThread {
            activity.requestPermissions(arrayOf(android.Manifest.permission.POST_NOTIFICATIONS), 4104)
        }
        return false
    }

    @JavascriptInterface
    fun scheduleReminder(id: String?, title: String?, triggerAtMillis: Long): Boolean {
        if (id.isNullOrBlank() || title.isNullOrBlank() || triggerAtMillis <= System.currentTimeMillis() || !hasNotificationPermission()) return false
        return try {
            val alarmManager = activity.getSystemService(Context.ALARM_SERVICE) as AlarmManager
            val requestId = id.hashCode()
            val intent = Intent(activity, PlanReminderReceiver::class.java).apply {
                putExtra("reminder_id", requestId)
                putExtra("title", title.take(180))
            }
            val pending = PendingIntent.getBroadcast(
                activity, requestId, intent,
                PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE
            )
            alarmManager.setAndAllowWhileIdle(AlarmManager.RTC_WAKEUP, triggerAtMillis, pending)
            val ids = reminderPrefs.getStringSet("ids", emptySet())?.toMutableSet() ?: mutableSetOf()
            ids.add(id)
            reminderPrefs.edit().putStringSet("ids", ids).apply()
            true
        } catch (_: Exception) {
            false
        }
    }

    @JavascriptInterface
    fun cancelReminder(id: String?) {
        if (id.isNullOrBlank()) return
        try {
            val requestId = id.hashCode()
            val intent = Intent(activity, PlanReminderReceiver::class.java)
            val pending = PendingIntent.getBroadcast(
                activity, requestId, intent,
                PendingIntent.FLAG_NO_CREATE or PendingIntent.FLAG_IMMUTABLE
            )
            if (pending != null) {
                (activity.getSystemService(Context.ALARM_SERVICE) as AlarmManager).cancel(pending)
                pending.cancel()
            }
            val ids = reminderPrefs.getStringSet("ids", emptySet())?.toMutableSet() ?: mutableSetOf()
            ids.remove(id)
            reminderPrefs.edit().putStringSet("ids", ids).apply()
        } catch (_: Exception) { }
    }

    @JavascriptInterface
    fun cancelAllReminders() {
        val ids = reminderPrefs.getStringSet("ids", emptySet())?.toSet() ?: emptySet()
        ids.forEach { id ->
            try {
                val requestId = id.hashCode()
                val pending = PendingIntent.getBroadcast(
                    activity, requestId, Intent(activity, PlanReminderReceiver::class.java),
                    PendingIntent.FLAG_NO_CREATE or PendingIntent.FLAG_IMMUTABLE
                )
                if (pending != null) {
                    (activity.getSystemService(Context.ALARM_SERVICE) as AlarmManager).cancel(pending)
                    pending.cancel()
                }
            } catch (_: Exception) { }
        }
        reminderPrefs.edit().remove("ids").apply()
    }

    @JavascriptInterface
    @Synchronized
    fun clear() {
        writableDatabase.delete(TABLE, null, null)
    }
}
