import 'package:flutter_test/flutter_test.dart';
import 'package:campusos_mobile/services/account_scope.dart';
import 'package:campusos_mobile/services/academic_brain_r89.dart';
import 'package:campusos_mobile/services/document_text_extractor.dart';
void main(){
  test('brain exact observation time and returned container isolation',(){
    AccountScope.activate('00000000-0000-0000-0000-000000000001');
    try{
      Map<String,dynamic> read(DateTime at)=>AcademicBrainR89.memory(courses:[],tasks:[],sessions:[],recall:[],attempts:[],bank:{},now:at,historyDays:14);
      final at=DateTime.utc(2026,12,10,10);
      read(at)['as_of']='changed';expect(read(at)['as_of'],at.toIso8601String());
      final later=at.add(const Duration(seconds:1));expect(read(later)['as_of'],later.toIso8601String());
    }finally{AccountScope.clear();}
  });
  test('streamed PDF size and length checks before native parser',()async{
    final data=<int>[37,80,68,70,45,10];
    expect(await DocumentTextExtractor.readPdfStream(Stream.value(data),data.length),data);
    await expectLater(DocumentTextExtractor.readPdfStream(Stream.value(data),1),throwsFormatException);
    await expectLater(DocumentTextExtractor.readPdfStream(Stream.value(data),DocumentTextExtractor.maximumPdfBytes+1),throwsFormatException);
  });
}
