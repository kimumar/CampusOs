import 'package:flutter_test/flutter_test.dart';
import 'package:campusos_mobile/models/campus_course.dart';
import 'package:campusos_mobile/models/lecture_session.dart';

void main() {
  final marker={'id':'deleted-id','updated_at':'2026-12-10T10:00:00Z','is_deleted':true};
  test('A course tombstone can be stored on a device without its original row', () {
    final record=CampusCourse.fromMap(marker);
    expect(record.isDeleted,true);
    expect(CampusCourse.fromMap(record.toMap()).isDeleted,true);
    expect(record.id,'deleted-id');
  });
  test('A lecture tombstone retains identity on a new device', () {
    final record=LectureSession.fromMap(marker);
    expect(record.isDeleted,true);
    expect(LectureSession.fromMap(record.toMap()).isDeleted,true);
    expect(record.id,'deleted-id');
  });
}
