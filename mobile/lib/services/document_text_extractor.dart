import 'dart:typed_data';
import 'package:pdfrx/pdfrx.dart';

/// Small, local-only document extraction; callers decide local persistence.
class DocumentTextExtractor {
  DocumentTextExtractor._();
  static const int maximumPdfBytes = 8 * 1024 * 1024;
  static const int maximumPages = 30;
  static const int maximumTextCharacters = 30000;

  /// Stream bounded data before opening the native PDF parser; never request
  /// an unbounded in-memory file from the picker.
  static Future<Uint8List> readPdfStream(Stream<List<int>>? stream,int size) async {
    if(stream==null||size<=0||size>maximumPdfBytes)throw const FormatException('Select a PDF smaller than 8 MB.');
    final data=BytesBuilder(copy:false);
    await for(final chunk in stream){
      if(chunk.length>maximumPdfBytes-data.length)throw const FormatException('PDF exceeds import limit.');
      data.add(chunk);
    }
    if(data.length!=size)throw const FormatException('File size changed while reading.');
    final bytes=data.takeBytes();validatePdf(bytes);return bytes;
  }

  static bool isPdf(Uint8List bytes) => bytes.length >= 5 &&
      bytes[0] == 0x25 && bytes[1] == 0x50 && bytes[2] == 0x44 &&
      bytes[3] == 0x46 && bytes[4] == 0x2D;

  static void validatePdf(Uint8List bytes) {
    if (bytes.isEmpty || bytes.length > maximumPdfBytes) {
      throw const FormatException('Select a PDF smaller than 8 MB.');
    }
    if (!isPdf(bytes)) {
      throw const FormatException('This file is not a valid PDF.');
    }
  }

  static String appendReviewedText(String existing, String extracted) {
    final incoming = extracted.trim();
    if (incoming.isEmpty) throw const FormatException('No readable text detected.');
    final combined = [existing.trim(), incoming]
        .where((value) => value.isNotEmpty).join('\n\n');
    if (combined.length > maximumTextCharacters) {
      throw const FormatException('Combined notes exceed 30,000 characters. Save a separate note for the remaining material.');
    }
    return combined;
  }

  /// Never silently discard scanned, image-only or blank pages. The caller
  /// receives an actionable error before modifying notes or study materials.
  static String combinePdfPages(List<String> pages) {
    if (pages.isEmpty || pages.length > maximumPages) {
      throw const FormatException('Select a PDF containing 1–30 pages.');
    }
    final missing = <int>[];
    final result = StringBuffer();
    for (var i = 0; i < pages.length; i++) {
      final text = pages[i].trim();
      if (text.isEmpty) { missing.add(i + 1); continue; }
      if (result.isNotEmpty) result.write('\n');
      result.write(text);
      if (result.length > maximumTextCharacters) {
        throw const FormatException('Too much extracted text. Choose a shorter document.');
      }
    }
    if (missing.isNotEmpty) {
      throw FormatException('No selectable text on PDF page(s) ${missing.join(", ")}. Import those pages with photo OCR, or split out the readable pages. No text was imported.');
    }
    return result.toString();
  }

  static Future<String> extractPdf(Uint8List bytes) async => (await extractPdfWithPages(bytes))['text'] as String;

  static Map<String,dynamic> preparePages(List<String> pages) {
    final text=combinePdfPages(pages), ranges=<Map<String,int>>[];
    var offset=0;
    for(var i=0;i<pages.length;i++){final length=pages[i].trim().length;ranges.add({'page':i+1,'start':offset,'end':offset+length});offset+=length+1;}
    return {'text':text,'pages':ranges};
  }

  static Future<Map<String,dynamic>> extractPdfWithPages(Uint8List bytes) async {
    validatePdf(bytes);
    await pdfrxFlutterInitialize();
    final document = await PdfDocument.openData(bytes);
    try {
      if (document.pages.length > maximumPages) {
        throw const FormatException('This PDF has more than 30 pages. Split it into smaller sections.');
      }
      final pages = <String>[];
      var characters = 0;
      for (final page in document.pages) {
        final text = (await page.loadText())?.fullText.trim() ?? '';
        characters += text.length + 1;
        if (characters > maximumTextCharacters) {
          throw const FormatException('Too much extracted text. Choose a shorter document.');
        }
        pages.add(text);
      }
      return preparePages(pages);
    } finally {
      await document.dispose();
    }
  }
}
