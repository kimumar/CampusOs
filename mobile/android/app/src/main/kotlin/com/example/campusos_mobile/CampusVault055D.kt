package com.example.campusos_mobile

import android.content.Context
import android.os.Build
import android.security.keystore.KeyGenParameterSpec
import android.security.keystore.KeyProperties
import android.util.Base64
import androidx.biometric.BiometricManager
import androidx.biometric.BiometricPrompt
import androidx.core.content.ContextCompat
import androidx.fragment.app.FragmentActivity
import io.flutter.plugin.common.MethodChannel.Result
import java.security.KeyPairGenerator
import java.security.KeyStore
import java.security.SecureRandom
import java.security.spec.MGF1ParameterSpec
import javax.crypto.Cipher
import javax.crypto.spec.GCMParameterSpec
import javax.crypto.spec.OAEPParameterSpec
import javax.crypto.spec.PSource
import javax.crypto.spec.SecretKeySpec

/** Hybrid vault: only the biometric-authorized AndroidKeyStore private key can unwrap the AES key. */
object CampusVault055D {
    private const val alias = "campuswalk_biometric_vault_055d"
    private const val prefs = "cw_biometric_ciphertext_055d"
    private val oaep = OAEPParameterSpec("SHA-256", "MGF1", MGF1ParameterSpec.SHA1, PSource.PSpecified.DEFAULT)
    private val aad = "CampusWalk/refresh/v1".toByteArray(Charsets.UTF_8)
    private fun store() = KeyStore.getInstance("AndroidKeyStore").apply { load(null) }
    private fun prefs(ctx: Context) = ctx.getSharedPreferences(prefs, Context.MODE_PRIVATE)
    private fun b64(raw: ByteArray) = Base64.encodeToString(raw, Base64.NO_WRAP)
    private fun unb64(raw: String) = Base64.decode(raw, Base64.NO_WRAP)
    fun available(activity: FragmentActivity): Boolean = Build.VERSION.SDK_INT >= 24 && BiometricManager.from(activity).canAuthenticate(BiometricManager.Authenticators.BIOMETRIC_STRONG) == BiometricManager.BIOMETRIC_SUCCESS
    // Android exposes hardware features, not the modality selected by a strong prompt.
    // Only use a specific presentation hint for one declared modality on API 29+.
    fun kind(activity: FragmentActivity): String {
        if (Build.VERSION.SDK_INT < 29 || !available(activity)) return "generic"
        val pm = activity.packageManager
        val fingerprint = pm.hasSystemFeature("android.hardware.fingerprint")
        val face = pm.hasSystemFeature("android.hardware.biometrics.face")
        val iris = pm.hasSystemFeature("android.hardware.biometrics.iris")
        return when {
            fingerprint && !face && !iris -> "fingerprint"
            face && !fingerprint && !iris -> "face"
            else -> "generic"
        }
    }
    private fun requireSupported(activity: FragmentActivity) { require(available(activity)) }
    @Synchronized fun clear(ctx: Context) {
        require(prefs(ctx).edit().clear().commit())
        val ks=store(); if (ks.containsAlias(alias)) ks.deleteEntry(alias)
    }
    @Synchronized fun write(activity: FragmentActivity, token: String) {
        require(token.length in 1..16384)
        requireSupported(activity)
        val ks=store()
        if (!ks.containsAlias(alias)) {
            val spec=KeyGenParameterSpec.Builder(alias,KeyProperties.PURPOSE_DECRYPT)
                .setKeySize(2048).setDigests(KeyProperties.DIGEST_SHA256)
                .setEncryptionPaddings(KeyProperties.ENCRYPTION_PADDING_RSA_OAEP)
                .setUserAuthenticationRequired(true)
            if (Build.VERSION.SDK_INT >= 30) spec.setUserAuthenticationParameters(0,KeyProperties.AUTH_BIOMETRIC_STRONG)
            else { @Suppress("DEPRECATION") spec.setUserAuthenticationValidityDurationSeconds(-1) }
            if (Build.VERSION.SDK_INT >= 24) spec.setInvalidatedByBiometricEnrollment(true)
            KeyPairGenerator.getInstance(KeyProperties.KEY_ALGORITHM_RSA,"AndroidKeyStore").apply { initialize(spec.build()); generateKeyPair() }
        }
        val publicKey=store().getCertificate(alias).publicKey
        val aes=ByteArray(32).also { SecureRandom().nextBytes(it) }
        try {
            val wrap=Cipher.getInstance("RSA/ECB/OAEPWithSHA-256AndMGF1Padding").apply { init(Cipher.ENCRYPT_MODE,publicKey,oaep) }.doFinal(aes)
            val cipher=Cipher.getInstance("AES/GCM/NoPadding").apply { init(Cipher.ENCRYPT_MODE,SecretKeySpec(aes,"AES")); updateAAD(aad) }
            val encrypted=cipher.doFinal(token.toByteArray(Charsets.UTF_8))
            require(prefs(activity).edit().putString("wrap",b64(wrap)).putString("iv",b64(cipher.iv)).putString("cipher",b64(encrypted)).commit())
        } finally { aes.fill(0) }
    }
    fun read(activity: FragmentActivity, result: Result) {
        requireSupported(activity)
        val saved=prefs(activity)
        val wrap=saved.getString("wrap",null); val iv=saved.getString("iv",null); val encrypted=saved.getString("cipher",null)
        if (wrap==null || iv==null || encrypted==null) { result.success(null);return }
        val privateKey=store().getKey(alias,null) as java.security.PrivateKey
        val cipher=Cipher.getInstance("RSA/ECB/OAEPWithSHA-256AndMGF1Padding").apply { init(Cipher.DECRYPT_MODE,privateKey,oaep) }
        val prompt=BiometricPrompt(activity,ContextCompat.getMainExecutor(activity),object:BiometricPrompt.AuthenticationCallback(){
            override fun onAuthenticationError(errorCode:Int,errString:CharSequence){result.error("BIOMETRIC","Biometric verification cancelled or unavailable",null)}
            override fun onAuthenticationSucceeded(auth:BiometricPrompt.AuthenticationResult){
                try {
                    val aes=auth.cryptoObject?.cipher?.doFinal(unb64(wrap)) ?: throw IllegalStateException()
                    try {
                        val gcm=Cipher.getInstance("AES/GCM/NoPadding").apply {init(Cipher.DECRYPT_MODE,SecretKeySpec(aes,"AES"),GCMParameterSpec(128,unb64(iv)));updateAAD(aad)}
                        result.success(String(gcm.doFinal(unb64(encrypted)),Charsets.UTF_8))
                    } finally { aes.fill(0) }
                } catch (_:Exception){result.error("VAULT","Credential unavailable; sign in again",null)}
            }
        })
        prompt.authenticate(BiometricPrompt.PromptInfo.Builder().setTitle("Unlock Campus Walk").setSubtitle("Verify your biometric to unlock the saved session").setNegativeButtonText("Cancel").setAllowedAuthenticators(BiometricManager.Authenticators.BIOMETRIC_STRONG).build(),BiometricPrompt.CryptoObject(cipher))
    }
}
