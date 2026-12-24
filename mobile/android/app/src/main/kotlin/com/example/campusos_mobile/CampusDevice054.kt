package com.example.campusos_mobile

import android.content.Context
import android.security.keystore.KeyGenParameterSpec
import android.security.keystore.KeyProperties
import android.util.Base64
import java.security.KeyPairGenerator
import java.security.KeyStore
import java.security.Signature
import java.security.interfaces.ECPublicKey
import java.security.spec.ECGenParameterSpec

/** Non-exportable AndroidKeyStore key. Hardware backing varies by device; not remote attestation. */
object CampusDevice054 {
    private const val alias = "campuswalk_device_p256_054"
    private const val attestedAlias = "campuswalk_device_p256_055e"
    private fun store(): KeyStore = KeyStore.getInstance("AndroidKeyStore").apply { load(null) }
    private fun preferences(context: Context) = context.getSharedPreferences("campuswalk_device_aliases_055f", Context.MODE_PRIVATE)
    private fun slot(attested: Boolean) = if (attested) "attested" else "standard"
    private fun defaultAlias(attested: Boolean) = if (attested) attestedAlias else alias
    private fun active(context: Context, attested: Boolean) = preferences(context).getString(slot(attested)+"_active", defaultAlias(attested)) ?: defaultAlias(attested)
    private fun selected(context: Context, attested: Boolean) = preferences(context).getString(slot(attested)+"_pending", null) ?: active(context, attested)
    @Synchronized fun currentAlias(context: Context, attested: Boolean): String = selected(context,attested)
    @Synchronized fun selectAlias(context: Context, attested: Boolean, name: String) {
        require(name == defaultAlias(attested) || name.matches(Regex("campuswalk_055f_[0-9a-fA-F-]{36}")))
        val ks=store(); check(ks.containsAlias(name))
        val prefs=preferences(context); val prefix=slot(attested)
        check(prefs.getString(prefix+"_pending",null)==null || prefs.getString(prefix+"_pending",null)==name)
        check(prefs.edit().putString(prefix+"_active",name).remove(prefix+"_pending").commit())
    }
    @Synchronized fun deleteInactiveAlias(context: Context, name: String) {
        require(name.matches(Regex("campuswalk_055f_[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}")))
        for (attested in listOf(false,true)) {
            check(name != active(context,attested) && name != selected(context,attested))
        }
        val ks=store(); if (ks.containsAlias(name)) ks.deleteEntry(name)
    }
    @Synchronized fun cancelReplacement(context: Context, attested: Boolean) {
        check(preferences(context).edit().remove(slot(attested)+"_pending").commit())
        // Do not delete a pending key: the server may have enrolled it before the connection failed.
    }
    @Synchronized fun beginReplacement(context: Context, attested: Boolean) {
        val prefs=preferences(context); val name=slot(attested)+"_pending"
        if (prefs.getString(name,null)==null) {
            val pending="campuswalk_055f_"+java.util.UUID.randomUUID().toString()
            check(prefs.edit().putString(name,pending).commit())
        }
    }
    @Synchronized fun completeReplacement(context: Context, attested: Boolean) {
        val prefs=preferences(context); val prefix=slot(attested)
        val pending=prefs.getString(prefix+"_pending",null) ?: return
        val ks=store()
        check(ks.containsAlias(pending))
        check(prefs.edit().putString(prefix+"_active",pending).remove(prefix+"_pending").commit())
        // Preserve the former alias: another legitimate account may have used it.
        // Revoked server device records remain authoritative.
    }
    @Synchronized private fun ensure(context: Context): KeyStore {
        val ks = store(); val selected=selected(context,false)
        if (!ks.containsAlias(selected)) {
            val generator = KeyPairGenerator.getInstance(KeyProperties.KEY_ALGORITHM_EC, "AndroidKeyStore")
            generator.initialize(KeyGenParameterSpec.Builder(selected, KeyProperties.PURPOSE_SIGN)
                .setAlgorithmParameterSpec(ECGenParameterSpec("secp256r1"))
                .setDigests(KeyProperties.DIGEST_SHA256).build())
            generator.generateKeyPair()
        }
        return ks
    }
    private fun coord(value: java.math.BigInteger): ByteArray {
        val bytes = value.toByteArray()
        require(bytes.size <= 33 && (bytes.size < 33 || bytes[0] == 0.toByte()))
        val tail = if (bytes.size == 33) bytes.copyOfRange(1, 33) else bytes
        return ByteArray(32 - tail.size) + tail
    }
    fun publicKey(context: Context, attested: Boolean = false): String {
        val selected = selected(context,attested)
        val pub = (if (attested) store() else ensure(context)).getCertificate(selected).publicKey as ECPublicKey
        val raw = byteArrayOf(4) + coord(pub.w.affineX) + coord(pub.w.affineY)
        return "p256:" + Base64.encodeToString(raw, Base64.URL_SAFE or Base64.NO_WRAP or Base64.NO_PADDING)
    }
    fun sign(context: Context, data: ByteArray, attested: Boolean = false): ByteArray {
        require(data.size in 1..8192)
        val key = (if (attested) store() else ensure(context)).getKey(selected(context,attested), null) as java.security.PrivateKey
        return Signature.getInstance("SHA256withECDSA").run { initSign(key); update(data); sign() }
    }
    @Synchronized fun prepareAttested(context: Context, nonce: String): Map<String, Any> {
        require(android.os.Build.VERSION.SDK_INT >= 24 && nonce.matches(Regex("[A-Za-z0-9_-]{43}")))
        val challenge = Base64.decode(nonce, Base64.URL_SAFE or Base64.NO_WRAP or Base64.NO_PADDING)
        require(challenge.size == 32)
        val ks = store(); val selected=selected(context,true)
        if (!ks.containsAlias(selected)) {
            val generator = KeyPairGenerator.getInstance(KeyProperties.KEY_ALGORITHM_EC, "AndroidKeyStore")
            generator.initialize(KeyGenParameterSpec.Builder(selected, KeyProperties.PURPOSE_SIGN)
                .setAlgorithmParameterSpec(ECGenParameterSpec("secp256r1"))
                .setDigests(KeyProperties.DIGEST_SHA256).setAttestationChallenge(challenge).build())
            generator.generateKeyPair()
        }
        val chain = store().getCertificateChain(selected) ?: throw IllegalStateException("No attestation chain")
        return mapOf("public_key" to publicKey(context,true), "chain" to chain.map { Base64.encodeToString(it.encoded, Base64.URL_SAFE or Base64.NO_WRAP or Base64.NO_PADDING) })
    }
}
