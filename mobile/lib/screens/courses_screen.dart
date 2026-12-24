import '../services/academic_change056.dart';
import '../services/auth_api.dart';
import '../widgets/study_visual_m08.dart';
import '../widgets/remote_feature_gate_r36.dart';
import '../widgets/feature_help_m01.dart';
import '../services/cloud_sync.dart';
import '../widgets/campus_section_list056.dart';
import 'package:flutter/material.dart';

import '../models/campus_course.dart';
import '../services/course_storage.dart';
import '../widgets/campus_course_card.dart';
import '../widgets/campus_dialog.dart';
import '../widgets/campus_empty_state.dart';
import '../widgets/campus_form_sheet.dart';
import '../widgets/campus_responsive.dart';

class CoursesScreen extends StatefulWidget {
  const CoursesScreen({super.key});

  @override
  State<CoursesScreen> createState() => _CoursesScreenState();
}

class _CoursesScreenState extends State<CoursesScreen> {
  List<CampusCourse> _courses = [];
  String _search = '';
  bool _busy = false;

  @override
  void initState() {
    super.initState();
    _refresh();
  }

  void _refresh() {
    if (!mounted) return;
    setState(() {
      _courses = CourseStorage.getCourses();
    });
  }

  int get _totalUnits =>
      _courses.fold<int>(0, (total, course) => total + course.units);

  List<CampusCourse> get _visibleCourses {
    final query = _search.trim().toLowerCase();

    return _courses.where((course) {
      return course.code.toLowerCase().contains(query) ||
          course.title.toLowerCase().contains(query);
    }).toList();
  }

  void _message(String message) {
    if (!mounted) return;

    ScaffoldMessenger.of(context).showSnackBar(
      SnackBar(content: Text(message)),
    );
  }

  Future<void> _editCourse({CampusCourse? existing}) async {
    if (_busy) return;

    final codeController = TextEditingController(
      text: existing?.code ?? '',
    );

    final titleController = TextEditingController(
      text: existing?.title ?? '',
    );

    final formKey = GlobalKey<FormState>();

    int units = existing?.units ?? 3;
    bool saving = false;

    try {
      await CampusFormSheet.show<void>(
        context: context,
        builder: (sheetContext) {
          return StatefulBuilder(
            builder: (context, updateSheet) {
              Future<void> save() async {
                if (saving) return;

                if (formKey.currentState?.validate() != true) {
                  return;
                }

                updateSheet(() => saving = true);

                final now = DateTime.now().toUtc();

                final course = CampusCourse(
                  id: existing?.id ??
                      now.microsecondsSinceEpoch.toString(),
                  code: codeController.text.trim().toUpperCase(),
                  title: titleController.text.trim(),
                  units: units,
                  createdAt: existing?.createdAt ?? now,
                  updatedAt: now,
                  isDeleted: false,
                  syncVersion: existing?.syncVersion ?? 0,
                );

                try {
                  final epoch=AuthApi.sessionGeneration;
                  await CourseStorage.saveCourse(course);
                  try{await AcademicChange056.refresh(generation:epoch,syncCloud:false);}catch(_){/* Authoritative edit succeeded; outlook can retry. */}
                  CloudSync.queueSync();

                  if (!mounted) return;

                  _refresh();

                  if (sheetContext.mounted) {
                    Navigator.pop(sheetContext);
                  }
                } catch (_) {
                  _message('Unable to save course. Try again.');

                  if (sheetContext.mounted) {
                    updateSheet(() => saving = false);
                  }
                }
              }

              return CampusFormSheet(
                title: existing == null
                    ? 'Add a course'
                    : 'Edit course',
                subtitle: 'Organize your semester in one place.',
                helpSteps: const ['Enter the course code and title.', 'Choose the credit units.', 'Tap Save to keep the course.'],
                primaryLabel: existing == null
                    ? 'Save course'
                    : 'Save changes',
                onPrimaryPressed: saving ? null : save,
                isSaving: saving,
                child: Form(
                  key: formKey,
                  child: Column(
                    mainAxisSize: MainAxisSize.min,
                    children: [
                      TextFormField(
                        controller: codeController,
                        enabled: !saving,
                        maxLength: 20,
                        textCapitalization:
                            TextCapitalization.characters,
                        textInputAction: TextInputAction.next,
                        decoration: const InputDecoration(
                          labelText: 'Course code',
                          hintText: 'CSC 301',
                          prefixIcon: Icon(Icons.tag_rounded),
                        ),
                        validator: (value) {
                          final code =
                              value?.trim().toUpperCase() ?? '';

                          if (code.isEmpty) {
                            return 'Enter a course code';
                          }

                          if (CourseStorage.courseCodeExists(
                            code,
                            excludeId: existing?.id,
                          )) {
                            return 'This course already exists';
                          }

                          return null;
                        },
                      ),
                      const SizedBox(height: 12),
                      TextFormField(
                        controller: titleController,
                        enabled: !saving,
                        maxLength: 100,
                        textCapitalization:
                            TextCapitalization.words,
                        textInputAction: TextInputAction.done,
                        decoration: const InputDecoration(
                          labelText: 'Course title',
                          hintText: 'Data Structures',
                          prefixIcon:
                              Icon(Icons.menu_book_rounded),
                        ),
                        validator: (value) {
                          if (value == null ||
                              value.trim().isEmpty) {
                            return 'Enter a course title';
                          }

                          return null;
                        },
                      ),
                      const SizedBox(height: 12),
                      DropdownButtonFormField<int>(
                        initialValue: units,
                        isExpanded: true,
                        decoration: const InputDecoration(
                          labelText: 'Credit units',
                          prefixIcon:
                              Icon(Icons.school_outlined),
                        ),
                        items: List.generate(10, (index) {
                          final number = index + 1;

                          return DropdownMenuItem<int>(
                            value: number,
                            child: Text(
                              '$number ${number == 1 ? "unit" : "units"}',
                            ),
                          );
                        }),
                        onChanged: saving
                            ? null
                            : (value) {
                                if (value != null) {
                                  updateSheet(
                                    () => units = value,
                                  );
                                }
                              },
                      ),
                    ],
                  ),
                ),
              );
            },
          );
        },
      );
    } finally {
      await Future<void>.delayed(
        const Duration(milliseconds: 400),
      );

      codeController.dispose();
      titleController.dispose();
    }
  }

  Future<void> _deleteCourse(CampusCourse course) async {
    if (_busy) return;

    final confirmed = await CampusDialog.confirm(
      context: context,
      title: 'Delete this course?',
      message:
          'Remove ${course.code} from your active courses? '
          'Existing lecture records will not be automatically deleted.',
      confirmLabel: 'Delete',
      destructive: true,
      helpSteps: const ['Check the course code in the message.', 'Choose Delete to remove the active course, or Cancel to keep it.', 'Existing lecture records are not automatically deleted.'],
    );

    if (!confirmed || !mounted) return;

    setState(() => _busy = true);

    try {
      final epoch=AuthApi.sessionGeneration;
                  await CourseStorage.deleteCourse(course);
                  try{await AcademicChange056.refresh(generation:epoch,syncCloud:false);}catch(_){/* Authoritative edit succeeded; outlook can retry. */}
      CloudSync.queueSync();

      if (!mounted) return;

      _refresh();
      _message('${course.code} removed');
    } catch (_) {
      _message('Unable to remove course.');
    } finally {
      if (mounted) {
        setState(() => _busy = false);
      }
    }
  }

  @override
  Widget build(BuildContext context) => RemoteFeatureGateR36(feature:'courses',builder:_buildContent);
  Widget _buildContent(BuildContext context) {
    final visible = _visibleCourses;
    final theme = Theme.of(context);

    return Scaffold(
      appBar: AppBar(
        bottom: PreferredSize(preferredSize: Size.fromHeight(FeatureHelpM01.barHeight(context)), child: const Align(alignment: Alignment.centerRight, child: FeatureHelpM01(feature: 'Courses', steps: ['Tap Add course.', 'Enter the course code, title and credit units.', 'Save and update your courses when needed.']))),
        title: const Text(
          'My Courses',
          style: TextStyle(
            fontWeight: FontWeight.w800,
          ),
        ),
      ),
      floatingActionButton: FloatingActionButton.extended(
        onPressed: _busy ? null : () => _editCourse(),
        icon: const Icon(Icons.add_rounded),
        label: const Text('Add course'),
      ),
      body: Center(
        child: ConstrainedBox(
          constraints: const BoxConstraints(maxWidth: 850),
          child: CampusSectionList056(
            padding: EdgeInsets.fromLTRB(
              CampusResponsive.pagePadding(context),
              18,
              CampusResponsive.pagePadding(context),
              110,
            ),
            header: [
              StudyHeroM08(title:'${_courses.length} registered courses',subtitle:'$_totalUnits total credit units · Your semester at a glance',icon:Icons.school_outlined,eyebrow:'MY COURSES'),
              const SizedBox(height: 24),
              TextField(
                onChanged: (value) {
                  setState(() => _search = value);
                },
                decoration: const InputDecoration(
                  hintText: 'Search your courses',
                  prefixIcon: Icon(Icons.search_rounded),
                ),
              ),
              const SizedBox(height: 22),
              if (_courses.isEmpty)
                _emptyState(context)
              else if (visible.isEmpty)
                Padding(
                  padding: const EdgeInsets.all(30),
                  child: Text(
                    'No matching courses found.',
                    textAlign: TextAlign.center,
                    style: theme.textTheme.bodyLarge,
                  ),
                )
            ],
            itemCount: visible.length,
            itemBuilder: (context, index) => _courseCard(visible[index]),
          ),
        ),
      ),
    );
  }

  Widget _emptyState(BuildContext context) {
    return CampusEmptyState(
      icon: Icons.library_books_outlined,
      title: 'Your courses start here',
      message:
          'Add your semester courses to organize '
          'lectures, notes, and revision.',
      action: _busy ? null : () => _editCourse(),
      actionLabel: 'Add your first course',
    );
  }

  Widget _courseCard(CampusCourse course) {
    return CampusCourseCard(
      course: course,
      onTap: () => _editCourse(existing: course),
      onEdit: () => _editCourse(existing: course),
      onDelete: () => _deleteCourse(course),
      busy: _busy,
    );
  }
}