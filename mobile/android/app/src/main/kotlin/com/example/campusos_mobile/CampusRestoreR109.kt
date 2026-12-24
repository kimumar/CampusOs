package com.example.campusos_mobile

import android.os.Build
import android.os.CancellationSignal
import android.os.Handler
import android.os.Looper
import androidx.credentials.*
import androidx.credentials.exceptions.CreateCredentialException
import androidx.credentials.exceptions.GetCredentialException
import androidx.credentials.exceptions.ClearCredentialException
import androidx.credentials.exceptions.restorecredential.E2eeUnavailableException
import androidx.core.content.ContextCompat
import io.flutter.plugin.common.MethodChannel
import java.io.File

/** Android-managed restore keys; never copy a password, bearer or device key. */
class CampusRestoreR109(private val activity: MainActivity) {
    private val manager = CredentialManager.create(activity)
    private val executor = ContextCompat.getMainExecutor(activity)
    private val marker = File(activity.noBackupFilesDir, "cw_restore_local_r109")
    private var running = false
    private val handler = Handler(Looper.getMainLooper())
    // A provider failure must not indefinitely block the sign-in screen.
    private fun bounded(result: MethodChannel.Result, operation: (CancellationSignal, MethodChannel.Result) -> Unit) {
        running = true
        val signal = CancellationSignal()
        var done = false
        val timeout = Runnable {
            if (!done) {
                done = true; running = false
                signal.cancel()
                result.success(null)
            }
        }
        handler.postDelayed(timeout, 12000)
        fun finish(value: Any?) {
            if (done) return
            done = true; running = false
            handler.removeCallbacks(timeout)
            result.success(value)
        }
        val wrapped = object: MethodChannel.Result {
            override fun success(value: Any?) = finish(value)
            override fun error(code: String, message: String?, details: Any?) = finish(null)
            override fun notImplemented() = finish(null)
        }
        try { operation(signal, wrapped) } catch (_: Exception) { finish(null) }
    }
    fun handle(call: io.flutter.plugin.common.MethodCall, result: MethodChannel.Result) {
        if (Build.VERSION.SDK_INT < 28) { result.success(null); return }
        if (call.method == "blockRestore") { marker.writeText("blocked"); result.success(true); return }
        if (running) { result.error("RESTORE_BUSY", "Credential operation already in progress", null); return }
        when (call.method) {
            "mayRestore" -> result.success(!marker.exists())
            "needsRegistration" -> result.success(!marker.exists() || marker.readText() != "registered")
            "registered" -> { marker.writeText("registered"); result.success(true) }
            "create" -> {
                val options = call.arguments as? String
                if (options == null || options.length > 16384) { result.error("RESTORE", "Invalid options", null); return }
                bounded(result) { signal, wrapped -> create(options, true, signal, wrapped) }
            }
            "get" -> {
                val options = call.arguments as? String
                if (marker.exists() || options == null || options.length > 16384) { result.success(null); return }
                bounded(result) { signal, wrapped ->
                try {
                    val request = GetCredentialRequest(listOf(GetRestoreCredentialOption(options)))
                    manager.getCredentialAsync(activity, request, signal, executor,
                        object: CredentialManagerCallback<GetCredentialResponse, GetCredentialException> {
                            override fun onResult(value: GetCredentialResponse) {
                                wrapped.success(if (marker.exists()) null else (value.credential as? RestoreCredential)?.authenticationResponseJson)
                            }
                            override fun onError(e: GetCredentialException) { wrapped.success(null) }
                        })
                } catch (_: Exception) { wrapped.success(null) }
                }
            }
            "clear" -> {
                // A local sign-out tombstone must survive provider clear failure.
                marker.writeText("blocked")
                bounded(result) { signal, wrapped -> clear(ClearCredentialStateRequest(ClearCredentialStateRequest.TYPE_CLEAR_RESTORE_CREDENTIAL), signal, wrapped, false) }
            }
            else -> result.notImplemented()
        }
    }
    private fun create(options: String, cloud: Boolean, signal: CancellationSignal, result: MethodChannel.Result) {
        try {
            manager.createCredentialAsync(activity, CreateRestoreCredentialRequest(options, cloud), signal, executor,
                object: CredentialManagerCallback<CreateCredentialResponse, CreateCredentialException> {
                    override fun onResult(value: CreateCredentialResponse) {
                        result.success((value as? CreateRestoreCredentialResponse)?.responseJson)
                    }
                    override fun onError(e: CreateCredentialException) {
                        if (!signal.isCanceled && cloud && e is E2eeUnavailableException) create(options, false, signal, result)
                        else result.success(null)
                    }
                })
        } catch (_: Exception) { result.success(null) }
    }
    private fun clear(request: ClearCredentialStateRequest, signal: CancellationSignal, result: MethodChannel.Result, restore: Boolean) {
        fun next(ok: Boolean) {
            if (signal.isCanceled) return
            if (!restore) clear(ClearCredentialStateRequest(), signal, result, true)
            else result.success(ok)
        }
        try {
            manager.clearCredentialStateAsync(request, signal, executor,
                object: CredentialManagerCallback<Void?, ClearCredentialException> {
                    override fun onResult(value: Void?) { next(true) }
                    override fun onError(e: ClearCredentialException) { next(false) }
                })
        } catch (_: Exception) { next(false) }
    }
}
