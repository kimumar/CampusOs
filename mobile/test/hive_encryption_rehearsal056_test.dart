import 'dart:io';
import 'package:flutter_test/flutter_test.dart';
import 'package:hive_ce_flutter/hive_flutter.dart';

void main() {
  // Synthetic storage only. No app documents directory, real data or credentials.
  test('copy to encrypted shadow, reopen, verify all records, retain original', () async {
    final folder = await Directory.systemTemp.createTemp('cw-encryption-rehearsal');
    Hive.init(folder.path);
    final key = Hive.generateSecureKey();
    final records = <String, dynamic>{
      'owner-a::course': {'title': 'Synthetic course', 'units': 3},
      'owner-b::course': {'title': 'Other synthetic course', 'units': 2},
      'owner-a::note': {'text': 'Synthetic private marker 05607R', 'tags': ['logic', 'math']},
    };
    try {
      final original = await Hive.openBox<dynamic>('rehearsal_original');
      await original.putAll(records); await original.flush();
      final snapshot = original.toMap();
      await original.close();
      final originalFile = File('${folder.path}/rehearsal_original.hive');
      final originalBytes = await originalFile.readAsBytes();
      final shadow = await Hive.openBox<dynamic>('rehearsal_shadow', encryptionCipher: HiveAesCipher(key));
      await shadow.putAll(snapshot); await shadow.flush(); await shadow.close();
      final reopened = await Hive.openBox<dynamic>('rehearsal_shadow', encryptionCipher: HiveAesCipher(key));
      expect(reopened.toMap(), records);
      await reopened.close();
      expect(await originalFile.readAsBytes(), originalBytes);
    } finally {
      await Hive.close(); await folder.delete(recursive: true);
    }
  });
}
