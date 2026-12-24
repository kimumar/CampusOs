package com.example.campusos_mobile

import android.Manifest
import android.app.AlarmManager
import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.os.Build
import android.security.keystore.KeyGenParameterSpec
import android.security.keystore.KeyProperties
import android.util.Base64
import org.json.JSONArray
import org.json.JSONObject
import java.security.KeyStore
import java.util.Calendar
import javax.crypto.Cipher
import javax.crypto.KeyGenerator
import javax.crypto.SecretKey
import javax.crypto.spec.GCMParameterSpec

/** Existing local alarms and bounded encrypted history; no student data leaves the handset. */
class ReminderReceiver : BroadcastReceiver() {
    override fun onReceive(context: Context, intent: Intent) {
        deliver(context, intent)
    }

    companion object {
        private const val STORAGE = "campusos_local_reminders"
        private const val HISTORY = "recent_encrypted"
        private const val KEY_ALIAS = "campusos_reminder_history_r240"
        private const val LIMIT = 64
        private val aad = "CampusWalk reminder history v1".toByteArray(Charsets.UTF_8)
        private fun prefs(context: Context) = context.getSharedPreferences(STORAGE, Context.MODE_PRIVATE)
        private fun json(raw: String?): JSONArray = try { JSONArray(raw ?: "[]") } catch (_: Exception) { JSONArray() }
        private fun validOwner(owner: String) = owner.length in 1..128 && owner.matches(Regex("[A-Za-z0-9_-]+"))
        private fun key(create: Boolean): SecretKey? {
            val store = KeyStore.getInstance("AndroidKeyStore").apply { load(null) }
            val current = store.getKey(KEY_ALIAS, null) as? SecretKey
            if (current != null || !create) return current
            return KeyGenerator.getInstance(KeyProperties.KEY_ALGORITHM_AES, "AndroidKeyStore").run {
                init(KeyGenParameterSpec.Builder(KEY_ALIAS, KeyProperties.PURPOSE_ENCRYPT or KeyProperties.PURPOSE_DECRYPT)
                    .setBlockModes(KeyProperties.BLOCK_MODE_GCM).setEncryptionPaddings(KeyProperties.ENCRYPTION_PADDING_NONE)
                    .setRandomizedEncryptionRequired(true).build()); generateKey()
            }
        }
        private fun encode(bytes: ByteArray) = Base64.encodeToString(bytes, Base64.NO_WRAP)
        private fun decode(s: String) = Base64.decode(s, Base64.NO_WRAP)
        private fun history(context: Context): JSONArray {
            val raw = prefs(context).getString(HISTORY, null) ?: return JSONArray()
            if (raw.length > 512 * 1024) return JSONArray()
            return try {
                val parts = raw.split('.', limit = 2)
                if (parts.size != 2) return JSONArray()
                val secret = key(false) ?: return JSONArray()
                val cipher = Cipher.getInstance("AES/GCM/NoPadding")
                cipher.init(Cipher.DECRYPT_MODE, secret, GCMParameterSpec(128, decode(parts[0])))
                cipher.updateAAD(aad)
                json(String(cipher.doFinal(decode(parts[1])), Charsets.UTF_8))
            } catch (_: Exception) { JSONArray() }
        }
        private fun remember(context: Context, entry: JSONObject, posted: Boolean, now: Long) {
            try {
                val old = history(context)
                val out = JSONArray().put(JSONObject().put("owner",entry.optString("owner"))
                    .put("id",entry.optInt("id")).put("epochMillis",entry.optLong("epochMillis"))
                    .put("title",entry.optString("title")).put("body",entry.optString("body"))
                    .put("source",entry.optString("source")).put("delivered",posted).put("deliveredAt",now))
                for (i in 0 until old.length()) {
                    if (out.length() >= LIMIT) break
                    val row = old.optJSONObject(i) ?: continue
                    if (row.optLong("deliveredAt") < now - 30L * 24 * 60 * 60 * 1000) continue
                    if (sameEvent(row, entry)) continue
                    out.put(row)
                }
                val secret = key(true) ?: return
                val cipher = Cipher.getInstance("AES/GCM/NoPadding")
                cipher.init(Cipher.ENCRYPT_MODE,secret); cipher.updateAAD(aad)
                val value = encode(cipher.iv) + "." + encode(cipher.doFinal(out.toString().toByteArray(Charsets.UTF_8)))
                prefs(context).edit().putString(HISTORY,value).remove("recent").commit()
            } catch (_: Exception) { /* Never persist private history unencrypted. */ }
        }
        private fun sameEvent(a: JSONObject,b: JSONObject) = a.optString("owner") == b.optString("owner") && a.optInt("id") == b.optInt("id") && a.optLong("epochMillis") == b.optLong("epochMillis")
        private fun alreadyRemembered(context: Context, entry: JSONObject): Boolean {
            val already = history(context)
            return (0 until already.length()).any { i -> already.optJSONObject(i)?.let { sameEvent(it,entry) } == true }
        }
        private fun cancelPosted(context: Context, rows: JSONArray, keepOwner: String? = null) {
            val manager = context.getSystemService(Context.NOTIFICATION_SERVICE) as NotificationManager
            for (i in 0 until rows.length()) {
                val row = rows.optJSONObject(i) ?: continue
                if (keepOwner != null && row.optString("owner") == keepOwner) continue
                val id = row.optInt("id", -1)
                if (id >= 0) manager.cancel(id)
            }
        }
        private fun inQuiet(entry: JSONObject): Boolean {
            val c = Calendar.getInstance()
            val minute = c.get(Calendar.HOUR_OF_DAY)*60+c.get(Calendar.MINUTE)
            val start = entry.optInt("quietStart", -1); val end = entry.optInt("quietEnd", -1)
            if (start !in 0..1439 || end !in 0..1439 || start == end) return true
            return if(start < end) minute >= start && minute < end else minute >= start || minute < end
        }
        @Synchronized private fun deliver(context: Context, intent: Intent) {
            val now = System.currentTimeMillis()
            val owner = intent.getStringExtra("owner") ?: return
            if (!validOwner(owner)) return
            val id = intent.getIntExtra("id", -1); val at = intent.getLongExtra("epochMillis",0L)
            val items = json(prefs(context).getString("items",null))
            val entry = (0 until items.length()).asSequence().mapNotNull { items.optJSONObject(it) }
                .firstOrNull { it.optInt("id") == id && it.optString("owner") == owner && it.optLong("epochMillis") == at } ?: return
            if (at > now || entry.optLong("expiresMillis") <= now) return
            // A queued event cannot cross an account, cancelled schedule or quiet-hour boundary.
            val critical = entry.optBoolean("critical") && entry.optString("kind") == "exam_critical"
            if (alreadyRemembered(context,entry)) return
            if (!critical && inQuiet(entry)) { remember(context,entry,false,now); return }
            val insight = entry.optString("kind") == "insight"
            val manager = context.getSystemService(Context.NOTIFICATION_SERVICE) as NotificationManager
            val permitted = (Build.VERSION.SDK_INT < 24 || manager.areNotificationsEnabled()) && (Build.VERSION.SDK_INT < 33 || context.checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS) == PackageManager.PERMISSION_GRANTED)
            var posted = false
            if (permitted) try {
                val channel = if (insight) "daily_insights056" else "academic"
                if (Build.VERSION.SDK_INT >= 26) manager.createNotificationChannel(NotificationChannel(channel,if(insight) "Daily Insights" else "Academic reminders",NotificationManager.IMPORTANCE_DEFAULT))
                if (Build.VERSION.SDK_INT < 26 || manager.getNotificationChannel(channel)?.importance != NotificationManager.IMPORTANCE_NONE) {
                    val builder = if (Build.VERSION.SDK_INT >= 26) Notification.Builder(context,channel) else Notification.Builder(context)
                    builder.setSmallIcon(context.applicationInfo.icon).setContentTitle(entry.optString("title"))
                        .setContentText(entry.optString("body")).setStyle(Notification.BigTextStyle().bigText(entry.optString("body")))
                        .setAutoCancel(true).setVisibility(Notification.VISIBILITY_PRIVATE)
                    val launch = context.packageManager.getLaunchIntentForPackage(context.packageName)
                    if (launch != null) builder.setContentIntent(PendingIntent.getActivity(context,0,launch,PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE))
                    manager.notify(id,builder.build()); posted = true
                }
            } catch (_: Exception) { /* Keep generic inbox history when the OS refuses posting. */ }
            remember(context,entry,posted,now)
        }
        @Synchronized fun recentDelivered(context: Context, owner: String): List<Map<String, Any>> {
            if (!validOwner(owner)) return emptyList()
            val array = history(context); val cutoff = System.currentTimeMillis()-30L*24*60*60*1000
            return (0 until array.length()).mapNotNull { i ->
                val obj = array.optJSONObject(i) ?: return@mapNotNull null
                if (obj.optString("owner") != owner || obj.optLong("deliveredAt") < cutoff) return@mapNotNull null
                mapOf("title" to obj.optString("title"), "body" to obj.optString("body"), "source" to obj.optString("source"),"deliveredAt" to obj.optLong("deliveredAt"),"delivered" to obj.optBoolean("delivered"))
            }.take(LIMIT)
        }
        @Synchronized fun clearHistory(context: Context) {
            cancelPosted(context, history(context))
            prefs(context).edit().remove("recent").remove(HISTORY).commit()
        }
        private fun pending(context: Context, id: Int, owner: String = "", at: Long = 0L): PendingIntent {
            val intent = Intent(context, ReminderReceiver::class.java).putExtra("id",id).putExtra("owner",owner).putExtra("epochMillis",at)
            return PendingIntent.getBroadcast(context,id,intent,PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE)
        }
        @Synchronized fun replace(context: Context, entries: List<Map<String, Any?>>) {
            replaceInternal(context,entries,false)
        }
        private fun replaceInternal(context: Context, entries: List<Map<String, Any?>>, restoring: Boolean) {
            val prefs = prefs(context); val alarm = context.getSystemService(Context.ALARM_SERVICE) as AlarmManager
            val prior = json(prefs.getString("items",null))
            // Revoke before cancelling; no stale broadcast may read old payloads.
            check(prefs.edit().putString("items","[]").remove("recent").commit()) { "Unable to revoke local reminder schedule" }
            for (i in 0 until prior.length()) { val item = prior.optJSONObject(i) ?: continue; alarm.cancel(pending(context,item.optInt("id"))) }
            val saved = JSONArray(); val missed = mutableListOf<JSONObject>(); val now = System.currentTimeMillis(); val seen = mutableSetOf<Int>(); var account: String? = null
            for (entry in entries.take(LIMIT)) {
                val id = (entry["id"] as? Number)?.toInt() ?: continue
                val owner = entry["owner"] as? String ?: continue
                if (id < 0 || !validOwner(owner) || (account != null && account != owner) || id in seen) continue
                val at = (entry["epochMillis"] as? Number)?.toLong() ?: continue
                val expires = (entry["expiresMillis"] as? Number)?.toLong() ?: continue
                if (expires <= at) continue
                val timing = ReminderRecoveryPolicy.classify(at,expires,now,restoring)
                if (timing == ReminderRecoveryPolicy.State.INVALID) continue
                val start = (entry["quietStart"] as? Number)?.toInt() ?: continue; val end = (entry["quietEnd"] as? Number)?.toInt() ?: continue
                if (start !in 0..1439 || end !in 0..1439 || start == end) continue
                account = owner; seen.add(id)
                val insight = entry["kind"] == "insight"; val critical = entry["kind"] == "exam_critical" && entry["critical"] == true
                val kind = if(insight) "insight" else if(critical) "exam_critical" else ""
                // Public educational insights retain their text; academic/account notifications never carry names, grades or personal details.
                val title = if(insight) (entry["title"] as? String ?: "Daily Insight").take(90) else ReminderRecoveryPolicy.academicTitle(entry["title"] as? String)
                val body = if(insight) (entry["body"] as? String ?: "Open Campus Walk for an insight.").take(180) else if(critical) "An opted-in exam reminder is ready. Open Campus Walk for details." else "Open Campus Walk to review your saved reminders."
                val source = if(insight) (entry["source"] as? String ?: "").take(2048) else ""
                val obj = JSONObject().put("id",id).put("owner",owner).put("epochMillis",at).put("expiresMillis",expires).put("quietStart",start).put("quietEnd",end).put("critical",critical).put("kind",kind).put("title",title).put("body",body).put("source",source)
                if (timing == ReminderRecoveryPolicy.State.MISSED) missed.add(obj) else saved.put(obj)
            }
            // Cancel only this module's old-account or explicitly revoked posted notifications.
            // A routine same-account refresh must not dismiss otherwise valid notifications.
            if (!restoring) {
                cancelPosted(context, prior, account)
                cancelPosted(context, history(context), account)
            }
            if (!prefs.edit().putString("items",saved.toString()).commit()) return
            // Reboot/package replacement can lose a due alarm. Record a history fallback
            // for still-valid events only; do not replay a stale OS notification or overwrite a receipt.
            for (obj in missed) {
                if (!alreadyRemembered(context,obj) && obj.optLong("expiresMillis") > System.currentTimeMillis()) remember(context,obj,false,System.currentTimeMillis())
            }
            for (i in 0 until saved.length()) { val obj=saved.getJSONObject(i); alarm.setAndAllowWhileIdle(AlarmManager.RTC_WAKEUP,obj.getLong("epochMillis"),pending(context,obj.getInt("id"),obj.getString("owner"),obj.getLong("epochMillis"))) }
        }
        @Synchronized fun restore(context: Context) {
            val items = json(prefs(context).getString("items",null)); val records = mutableListOf<Map<String, Any?>>()
            for (i in 0 until items.length()) {
                val o = items.optJSONObject(i) ?: continue
                records.add(mapOf("id" to o.optInt("id"),"owner" to o.optString("owner"),"epochMillis" to o.optLong("epochMillis"),"title" to o.optString("title"),"body" to o.optString("body"),"kind" to o.optString("kind"),"expiresMillis" to o.optLong("expiresMillis"),"source" to o.optString("source"),"quietStart" to o.optInt("quietStart",-1),"quietEnd" to o.optInt("quietEnd",-1),"critical" to o.optBoolean("critical")))
            }
            replaceInternal(context,records,true)
        }
    }
}

class ReminderBootReceiver : BroadcastReceiver() {
    override fun onReceive(context: Context, intent: Intent) {
        if (intent.action == Intent.ACTION_BOOT_COMPLETED || intent.action == Intent.ACTION_MY_PACKAGE_REPLACED) ReminderReceiver.restore(context)
    }
}
