import 'package:flutter_test/flutter_test.dart';
import 'package:campusos_mobile/services/academic_reminder_policy_r183.dart';
void main() {
  test('distinct defaults and explicit disable', () {
    expect(AcademicReminderPolicyR183.read('class',null),[60,15]);
    expect(AcademicReminderPolicyR183.read('exam',null),[1440,120]);
    expect(AcademicReminderPolicyR183.read('assignment',null),[1440,120]);
    expect(AcademicReminderPolicyR183.read('study',null),[30,5]);
    expect(AcademicReminderPolicyR183.read('class',[]),isEmpty);
    expect(()=>AcademicReminderPolicyR183.validate('class',[60,60]),throwsArgumentError);
    expect(()=>AcademicReminderPolicyR183.validate('class',[0]),throwsArgumentError);
  });
  test('schedule independent future times, no past replay', () {
    final now=DateTime.utc(2026,12,12,8);final event=DateTime.utc(2026,12,12,10);
    final rows=AcademicReminderPolicyR183.schedule('class',event,now,[60,15]);
    expect(rows.map((r)=>r.value).toList(),[DateTime.utc(2026,12,12,9),DateTime.utc(2026,12,12,9,45)]);
    expect(AcademicReminderPolicyR183.schedule('class',event,DateTime.utc(2026,12,12,9,1),[60,15]).length,1);
  });
}
