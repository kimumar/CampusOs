import 'dart:typed_data';

/// Validate dimensions before handing user-controlled image bytes to OCR.
class DocumentImageBoundsR214 {
  static String validate(Uint8List bytes) {
    if(bytes.length<24||bytes.length>3*1024*1024)throw const FormatException('Image must be at most 3 MB.');
    final d=ByteData.sublistView(bytes);
    int w=0,h=0;String ext;
    if(bytes[0]==137&&bytes[1]==80&&bytes[2]==78&&bytes[3]==71&&bytes[4]==13&&bytes[5]==10&&bytes[6]==26&&bytes[7]==10&&d.getUint32(12)==0x49484452){
      ext='png';w=d.getUint32(16);h=d.getUint32(20);
    }else if(bytes[0]==255&&bytes[1]==216){
      ext='jpg';var i=2;
      while(i+4<=bytes.length){if(bytes[i++]!=255)break;while(i<bytes.length&&bytes[i]==255){i++;}if(i>=bytes.length)break;final marker=bytes[i++];if(marker==0xda||marker==0xd9||i+2>bytes.length)break;final length=d.getUint16(i);if(length<2||i+length>bytes.length)break;
        if({0xc0,0xc1,0xc2,0xc3,0xc5,0xc6,0xc7,0xc9,0xca,0xcb,0xcd,0xce,0xcf}.contains(marker)){if(length<8)break;h=d.getUint16(i+3);w=d.getUint16(i+5);break;}i+=length;
      }
    }else{throw const FormatException('Select a JPEG or PNG image.');}
    if(w<=0||h<=0||w>6000||h>6000||w*h>16000000)throw const FormatException('Invalid or oversized image dimensions.');
    return ext;
  }
  /// Full structural preflight before native image decoding or OCR. Keep the
  /// original header-only validator for callers that inspect dimensions only.
  static String validateForDecode(Uint8List bytes){
    final ext=validate(bytes);
    if(ext=='png'){
      final d=ByteData.sublistView(bytes);var pos=8,count=0;bool ended=false;
      while(pos<bytes.length){
        if(bytes.length-pos<12)throw const FormatException('Truncated PNG.');
        final length=d.getUint32(pos),kind=d.getUint32(pos+4);count++;
        if(count>512||length>bytes.length-pos-12||{0x7a545874,0x69545874,0x69434350,0x6163544c}.contains(kind))throw const FormatException('Unsupported PNG metadata or animation. Choose a still JPEG or PNG.');
        pos+=12+length;
        if(kind==0x49454e44){if(length!=0||pos!=bytes.length)throw const FormatException('Invalid PNG ending.');ended=true;break;}
      }
      if(!ended)throw const FormatException('Incomplete PNG.');
    }else if(bytes.length<4||bytes[bytes.length-2]!=255||bytes.last!=217){throw const FormatException('Incomplete JPEG.');}
    return ext;
  }
}
