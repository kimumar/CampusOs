import 'package:flutter_test/flutter_test.dart';
import 'package:campusos_mobile/services/quiet_hours055n.dart';
void main(){
  test('quiet hours cross midnight and use half open interval',(){
    expect(quietAt055n(23*60,22*60,7*60),isTrue);
    expect(quietAt055n(0,22*60,7*60),isTrue);
    expect(quietAt055n(7*60,22*60,7*60),isFalse);
    expect(quietAt055n(12*60,22*60,7*60),isFalse);
    expect(()=>quietAt055n(0,60,60),throwsArgumentError);
  });
}
