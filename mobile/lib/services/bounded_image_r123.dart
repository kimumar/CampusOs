import 'dart:typed_data';

/// Bound the actual stream, not only the picker-reported file length.
Future<Uint8List> boundedImageR123(Stream<List<int>> stream,int cap) async {
  if(cap<=0||cap>3*1024*1024)throw ArgumentError('Invalid image limit');
  final out=BytesBuilder(copy:false);
  await for(final chunk in stream){
    if(chunk.length>cap-out.length)throw const FormatException('Image exceeds the size limit');
    out.add(chunk);
  }
  if(out.isEmpty)throw const FormatException('Empty image');
  return out.takeBytes();
}
