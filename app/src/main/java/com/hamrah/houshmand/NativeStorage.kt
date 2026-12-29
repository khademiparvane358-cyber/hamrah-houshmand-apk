package com.hamrah.houshmand

import android.content.ContentValues
import android.content.Context
import android.database.sqlite.SQLiteDatabase
import android.database.sqlite.SQLiteOpenHelper
import android.webkit.JavascriptInterface

/**
 * Small synchronous key/value bridge for the existing web UI.
 * The UI currently stores one validated JSON document under DBKEY;
 * SQLite makes that document survive WebView cache/data clearing.
 */
class NativeStorage(context: Context) : SQLiteOpenHelper(
    context.applicationContext,
    DATABASE_NAME,
    null,
    DATABASE_VERSION
) {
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
    @Synchronized
    fun clear() {
        writableDatabase.delete(TABLE, null, null)
    }
}
