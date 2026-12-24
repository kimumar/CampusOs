package com.example.campusos_mobile

import android.Manifest
import android.content.pm.PackageManager
import android.app.NotificationManager
import io.flutter.plugin.common.MethodChannel.Result
import android.os.Build
import android.view.WindowManager
import com.google.android.play.core.integrity.IntegrityManagerFactory
import com.google.android.play.core.integrity.IntegrityTokenRequest
import androidx.credentials.CredentialManager
import androidx.credentials.CredentialManagerCallback
import androidx.credentials.CustomCredential
import androidx.credentials.GetCredentialRequest
import androidx.credentials.GetCredentialResponse
import androidx.credentials.exceptions.GetCredentialException
import androidx.core.content.ContextCompat
import com.google.android.libraries.identity.googleid.GetSignInWithGoogleOption
import com.google.android.libraries.identity.googleid.GoogleIdTokenCredential
import io.flutter.embedding.android.FlutterFragmentActivity
import io.flutter.embedding.engine.FlutterEngine
import io.flutter.plugin.common.MethodChannel

class MainActivity : FlutterFragmentActivity() {
    private var sponsoredVideo: android.app.Dialog? = null
    override fun onStop() { sponsoredVideo?.dismiss(); super.onStop() }
    private var pendingNotificationResult: Result? = null
    private val protectedAssessmentLeases = mutableSetOf<String>()

    private fun notificationsAllowed(): Boolean {
        val manager = getSystemService(NOTIFICATION_SERVICE) as NotificationManager
        return (Build.VERSION.SDK_INT < 33 ||
            checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS) == PackageManager.PERMISSION_GRANTED) &&
            (Build.VERSION.SDK_INT < 24 || manager.areNotificationsEnabled())
    }

    override fun onRequestPermissionsResult(requestCode: Int, permissions: Array<out String>, grantResults: IntArray) {
        super.onRequestPermissionsResult(requestCode, permissions, grantResults)
        if (requestCode == 1701) {
            pendingNotificationResult?.success(notificationsAllowed())
            pendingNotificationResult = null
        }
    }

    override fun configureFlutterEngine(flutterEngine: FlutterEngine) {
        super.configureFlutterEngine(flutterEngine)
        java.io.File(cacheDir, "cw_ad_m27b.mp4").delete()
        MethodChannel(flutterEngine.dartExecutor.binaryMessenger, "campuswalk/sponsored-video-m27b")
            .setMethodCallHandler { call, result ->
                when (call.method) {
                    "stop" -> { sponsoredVideo?.dismiss(); result.success(true) }
                    "play" -> {
                        val bytes = call.arguments as? ByteArray
                        if (bytes == null || bytes.isEmpty() || bytes.size > 8 * 1024 * 1024 || protectedAssessmentLeases.isNotEmpty()) {
                            result.error("DENIED", "Video unavailable", null)
                        } else {
                            val file = java.io.File(cacheDir, "cw_ad_m27b.mp4")
                            try {
                                sponsoredVideo?.dismiss()
                                file.delete()
                                file.writeBytes(bytes)
                                val video = android.widget.VideoView(this)
                                val controls = android.widget.MediaController(this)
                                controls.setAnchorView(video); video.setMediaController(controls)
                                val dialog = android.app.Dialog(this)
                                dialog.setContentView(video)
                                dialog.setOnDismissListener { video.stopPlayback(); file.delete(); if (sponsoredVideo === dialog) sponsoredVideo = null }
                                video.setOnPreparedListener { player -> player.setVolume(0f,0f); controls.show(0) }
                                video.setOnErrorListener { _, _, _ -> dialog.dismiss(); true }
                                video.setVideoURI(android.net.Uri.fromFile(file))
                                sponsoredVideo = dialog; dialog.show()
                                dialog.window?.setLayout(android.view.ViewGroup.LayoutParams.MATCH_PARENT, android.view.ViewGroup.LayoutParams.WRAP_CONTENT)
                                result.success(true)
                            } catch (_: Exception) { sponsoredVideo?.dismiss(); file.delete(); result.error("VIDEO", "Video unavailable", null) }
                        }
                    }
                    else -> result.notImplemented()
                }
            }

        MethodChannel(flutterEngine.dartExecutor.binaryMessenger, "campuswalk/protected-assessment")
            .setMethodCallHandler { call, result ->
                val lease = call.argument<String>("lease")
                if (lease == null || !lease.matches(Regex("[a-f0-9]{32}"))) {
                    result.error("INVALID", "Invalid assessment lease", null)
                } else when (call.method) {
                    "acquire" -> {
                        if (protectedAssessmentLeases.size >= 8 && lease !in protectedAssessmentLeases) {
                            result.error("BUSY", "Protected assessment already active", null)
                        } else {
                            sponsoredVideo?.dismiss()
                            protectedAssessmentLeases.add(lease)
                            window.addFlags(WindowManager.LayoutParams.FLAG_SECURE)
                            result.success(true)
                        }
                    }
                    "release" -> {
                        protectedAssessmentLeases.remove(lease)
                        if (protectedAssessmentLeases.isEmpty()) window.clearFlags(WindowManager.LayoutParams.FLAG_SECURE)
                        result.success(true)
                    }
                    else -> result.notImplemented()
                }
            }
        val restore = CampusRestoreR109(this)
        MethodChannel(flutterEngine.dartExecutor.binaryMessenger, "campuswalk/restore109")
            .setMethodCallHandler { call, result ->
                try { restore.handle(call, result) } catch (_: Exception) { result.error("RESTORE", "Restore unavailable", null) }
            }
        MethodChannel(flutterEngine.dartExecutor.binaryMessenger, "campuswalk/device054")
            .setMethodCallHandler { call, result ->
                try {
                    when (call.method) {
                        "googleToken" -> {
                            val nonce=call.argument<String>("nonce") ?: throw IllegalArgumentException()
                            val client=call.argument<String>("client_id") ?: throw IllegalArgumentException()
                            require(nonce.matches(Regex("[A-Za-z0-9_-]{43}")) && client.endsWith(".apps.googleusercontent.com"))
                            val option=GetSignInWithGoogleOption.Builder(client).setNonce(nonce).build()
                            val req=GetCredentialRequest.Builder().addCredentialOption(option).build()
                            CredentialManager.create(this).getCredentialAsync(this,req,null,ContextCompat.getMainExecutor(this),object:CredentialManagerCallback<GetCredentialResponse,GetCredentialException>{
                                override fun onResult(response:GetCredentialResponse){
                                    try {
                                        val credential=response.credential
                                        require(credential is CustomCredential && credential.type==GoogleIdTokenCredential.TYPE_GOOGLE_ID_TOKEN_CREDENTIAL)
                                        result.success(GoogleIdTokenCredential.createFrom(credential.data).idToken)
                                    } catch (_:Exception){result.error("GOOGLE","Invalid Google identity response",null)}
                                }
                                override fun onError(e:GetCredentialException){result.error("GOOGLE","Google sign-in cancelled or unavailable",null)}
                            })
                        }
                        "vaultAvailable" -> result.success(CampusVault055D.available(this))
                        "vaultBiometricKind" -> result.success(CampusVault055D.kind(this))
                        "vaultWrite" -> { CampusVault055D.write(this, call.arguments as? String ?: throw IllegalArgumentException()); result.success(true) }
                        "vaultRead" -> CampusVault055D.read(this, result)
                        "vaultClear" -> { CampusVault055D.clear(this); result.success(true) }
                        "integrity" -> {
                            val nonce = call.argument<String>("binding") ?: throw IllegalArgumentException("Missing challenge")
                            require(nonce.matches(Regex("[A-Za-z0-9_-]{43}")))
                            IntegrityManagerFactory.create(this).requestIntegrityToken(
                                IntegrityTokenRequest.builder().setNonce(nonce).build()
                            ).addOnSuccessListener { value -> result.success(mapOf("provider" to "play", "token" to value.token())) }
                             .addOnFailureListener { result.error("INTEGRITY", "Play Integrity unavailable", null) }
                        }
                        "cancelKeyReplacement" -> { CampusDevice054.cancelReplacement(this,call.arguments as? Boolean ?: false);result.success(true) }
                        "deleteInactiveAlias" -> { CampusDevice054.deleteInactiveAlias(this,call.arguments as? String ?: throw IllegalArgumentException());result.success(true) }
                        "currentKeyAlias" -> result.success(CampusDevice054.currentAlias(this,call.arguments as? Boolean ?: false))
                        "selectKeyAlias" -> { CampusDevice054.selectAlias(this, call.argument<Boolean>("attested") ?: false, call.argument<String>("alias") ?: throw IllegalArgumentException()); result.success(true) }
                        "beginKeyReplacement" -> { CampusDevice054.beginReplacement(this, call.arguments as? Boolean ?: false); result.success(true) }
                        "completeKeyReplacement" -> { CampusDevice054.completeReplacement(this, call.arguments as? Boolean ?: false); result.success(true) }
                        "publicKey" -> result.success(CampusDevice054.publicKey(this))
                        "attestedPublicKey" -> result.success(CampusDevice054.publicKey(this,true))
                        "attestedPrepare" -> result.success(CampusDevice054.prepareAttested(this,call.arguments as? String ?: throw IllegalArgumentException()))
                        "attestedSign" -> result.success(CampusDevice054.sign(this,call.arguments as? ByteArray ?: throw IllegalArgumentException(), true))
                        "sign" -> {
                            val bytes = call.arguments as? ByteArray ?: throw IllegalArgumentException("Expected bytes")
                            result.success(CampusDevice054.sign(this,bytes))
                        }
                        else -> result.notImplemented()
                    }
                } catch (_: Exception) { result.error("DEVICE_KEY", "Native device key unavailable", null) }
            }
        MethodChannel(flutterEngine.dartExecutor.binaryMessenger, "campusos/reminders")
            .setMethodCallHandler { call, result ->
                when (call.method) {
                    "requestPermission" -> {
                        if (Build.VERSION.SDK_INT >= 33 &&
                            checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS) != PackageManager.PERMISSION_GRANTED) {
                            if (pendingNotificationResult != null) {
                                result.error("BUSY", "Permission request already in progress", null)
                            } else {
                                pendingNotificationResult = result
                                requestPermissions(arrayOf(Manifest.permission.POST_NOTIFICATIONS), 1701)
                            }
                        } else result.success(notificationsAllowed())
                    }
                    "permissionStatus" -> result.success(notificationsAllowed())
                    "recentDelivered" -> result.success(ReminderReceiver.recentDelivered(this, call.arguments as? String ?: ""))
                    "clearHistory" -> { ReminderReceiver.clearHistory(this); result.success(true) }
                    "replaceSchedule" -> {
                        @Suppress("UNCHECKED_CAST")
                        val entries = call.arguments as? List<Map<String, Any?>>
                        if (entries == null) result.error("INVALID", "Expected reminders list", null)
                        else {
                            ReminderReceiver.replace(this, entries)
                            result.success(true)
                        }
                    }
                    "cancelAll" -> { ReminderReceiver.replace(this, emptyList()); result.success(true) }
                    else -> result.notImplemented()
                }
            }
    }
}
