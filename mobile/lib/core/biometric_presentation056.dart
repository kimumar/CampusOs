import 'package:flutter/material.dart';

/// Presentation only. The native cryptographic vault is the sole authority.
enum BiometricKind056 { generic, faceId, touchId, fingerprint, face }

BiometricKind056 biometricKind056(TargetPlatform platform, String? nativeKind) {
  if (platform == TargetPlatform.iOS) {
    if (nativeKind == 'face_id') return BiometricKind056.faceId;
    if (nativeKind == 'touch_id') return BiometricKind056.touchId;
  }
  if (platform == TargetPlatform.android) {
    if (nativeKind == 'fingerprint') return BiometricKind056.fingerprint;
    if (nativeKind == 'face') return BiometricKind056.face;
  }
  return BiometricKind056.generic;
}

extension BiometricPresentation056 on BiometricKind056 {
  String get label => switch (this) {
    BiometricKind056.faceId => 'Face ID',
    BiometricKind056.touchId => 'Touch ID',
    BiometricKind056.fingerprint => 'Fingerprint',
    BiometricKind056.face => 'Face recognition',
    BiometricKind056.generic => 'Biometric',
  };
  IconData get icon => switch (this) {
    BiometricKind056.faceId || BiometricKind056.face => Icons.face,
    BiometricKind056.touchId || BiometricKind056.fingerprint => Icons.fingerprint,
    BiometricKind056.generic => Icons.security,
  };
}
