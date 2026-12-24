import 'dart:typed_data';
class PhotoTextRecognizer {
  static Future<void> cleanupStaleImports() async {}
  static Future<String> extractFromBytes(Uint8List bytes,String extension,{void Function()? guard}) async => throw UnsupportedError('Use the installed application for local OCR.');
  static Future<String> extractFromPath(String path) async {
    throw UnsupportedError('On-device photo OCR is available in the installed Android/iOS application. Browser preview can still use manually entered notes.');
  }
}
