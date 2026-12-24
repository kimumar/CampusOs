import 'dart:convert';
import 'dart:io';
import 'package:flutter_test/flutter_test.dart';
import 'package:campusos_mobile/screens/visual_preview_r182.dart';
void main(){
  final rows=jsonDecode(File('../scripts/fixtures/safe_visual_r323.json').readAsStringSync()) as List;
  for(final row in rows){test('structured visual ${row['name']}',(){
    if(row['valid']==true){final d=AcademicVisualR182.validate(row['spec']);expect(d['objects'][0]['text'],'𝑥² + α & β');}
    else{expect(()=>AcademicVisualR182.validate(row['spec']),throwsFormatException);}
  });}
  test('lone UTF-16 surrogate rejected before rendering',(){for(final c in [0xd800,0xdc00]){expect(()=>AcademicVisualR182.label(String.fromCharCode(c),120),throwsFormatException);}});
}
