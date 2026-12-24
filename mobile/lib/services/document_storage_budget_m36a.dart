import 'dart:convert';
import 'dart:typed_data';

/// Conservative managed-live-record budget. Counts original bytes, all derived
/// fields, keys and framing/encryption allowance without base64-copying originals.
/// Physical append-log/compaction overhead is a separate device acceptance check.
class DocumentStorageBudgetM36A {
  static const maxBytes=64*1024*1024, maxDocuments=500;
  static const pdfBytes=8*1024*1024, imageBytes=3*1024*1024;
  static int warningLevel(int bytes,int count){
    if(bytes<0||count<0)throw StateError('Invalid library accounting.');
    if(bytes*100>=maxBytes*95||count*100>=maxDocuments*95)return 95;
    if(bytes*100>=maxBytes*80||count*100>=maxDocuments*80)return 80;
    return 0;
  }
  static int availableBytes(int bytes)=>bytes>=maxBytes?0:maxBytes-bytes;
  static int availableDocuments(int count)=>count>=maxDocuments?0:maxDocuments-count;
  static void checkImportSize(int size,bool pdf){
    if(size<=0)throw const FormatException('Choose a non-empty document.');
    if(size>(pdf?pdfBytes:imageBytes))throw FormatException(pdf?'PDF exceeds 8 MiB. Compress or split the PDF into smaller sections.':'Image exceeds 3 MiB. Compress or resize the image.');
  }
  static int _size(Object? v,int depth){
    if(depth>12)throw const FormatException('Invalid document metadata.');
    if(v is Uint8List)return 16+v.length;
    if(v is String)return 16+utf8.encode(v).length;
    if(v==null||v is bool||v is int||v is double)return 16;
    if(v is List){var n=32;for(final x in v){n+=_size(x,depth+1);if(n>maxBytes)return n;}return n;}
    if(v is Map){var n=32;for(final e in v.entries){if(e.key is! String)throw const FormatException('Invalid document key.');n+=_size(e.key,depth+1)+_size(e.value,depth+1);if(n>maxBytes)return n;}return n;}
    throw const FormatException('Unsupported document metadata.');
  }
  // 256 bytes per live row covers key framing, padding, authentication/checksum
  // and record bookkeeping conservatively; also round the payload to a block.
  static int rowBytes(String key,Map row)=>256+((_size(key,0)+_size(row,0)+15)~/16)*16;
  static void checkMutation({required int total,required int count,required int oldBytes,required int newBytes,required bool adding}){
    if(total<0||count<0||oldBytes<0||oldBytes>total||newBytes<0)throw StateError('Invalid library accounting.');
    final next=total-oldBytes+newBytes;
    // Existing over-limit libraries remain readable and may shrink or revoke
    // permissions. Do not permit growth, even of metadata, above the cap.
    if(((adding&&count>=maxDocuments)||(count>maxDocuments&&newBytes>oldBytes))||(next>maxBytes&&(adding||newBytes>oldBytes)))throw const FormatException('Library limit: 64 MiB or 500 documents. Remove unused materials before adding or preparing more.');
  }
}
