import '../widgets/document_import_help_m36c.dart';
import 'academic_feature_r162.dart';
import '../services/academic_image_m39a.dart';
import '../services/document_image_bounds_r214.dart';
import 'academic_allowances_m24.dart';
import '../core/image_memory_r108.dart';
import '../widgets/study_visual_m08.dart';
import '../widgets/remote_feature_gate_r36.dart';
import '../widgets/feature_help_m01.dart';
import '../services/auth_api.dart';
import '../services/account_scope.dart';
import '../services/academic_quota_m24.dart';
import '../services/academic_change056.dart';
import 'dart:typed_data';
import 'package:flutter/material.dart';
import 'shared_materials034e.dart';
import 'package:image_picker/image_picker.dart';
import 'package:file_picker/file_picker.dart';
import '../services/course_storage.dart';
import '../services/lesson_notes_storage.dart';
import '../services/document_text_extractor.dart';
import '../services/photo_text_recognizer.dart';
import 'focus_study_screen.dart';

/// Review-before-save local PDF and photo notes. Source files stay temporary.
class SmartNotesScreen extends StatefulWidget {
  const SmartNotesScreen({super.key});
  @override
  State<SmartNotesScreen> createState() => _SmartNotesScreenState();
}

class _SmartNotesScreenState extends State<SmartNotesScreen> {
  final _generation = AuthApi.sessionGeneration, _scope=AccountScope.generation;
  bool get _sameSession => _generation == AuthApi.sessionGeneration && _scope==AccountScope.generation && AccountScope.active && AuthApi.hasUsableAccess && AuthApi.remoteFeatureEnabled('smart_notes') && !AuthApi.protectedStudyBlocked;
  final titleController = TextEditingController();
  final notesController = TextEditingController();
  final imagePicker = ImagePicker();
  Uint8List? temporaryPhoto;
  String? photoName;
  List<XFile> photoBatch = [];
  bool extracting = false;
  String? importMessage;
  String selectedCourseId = '';
  bool loading = true;
  List<Map<String, dynamic>> savedNotes = [];
  String? activeNoteId;

  @override
  void initState() { super.initState(); AuthApi.sessionEnded.addListener(_accessChanged);AuthApi.remotePolicyChanges.addListener(_accessChanged);LessonNotesStorage.changes.addListener(_notesChanged);_load(); }
  void _accessChanged(){if(mounted&&!_sameSession)setState((){savedNotes=[];activeNoteId=null;titleController.clear();notesController.clear();temporaryPhoto=null;photoBatch=[];photoName=null;importMessage=null;});}
  void _notesChanged(){if(!mounted||!_sameSession)return;setState((){savedNotes=LessonNotesStorage.all();if(activeNoteId!=null&&!savedNotes.any((n)=>n['id']==activeNoteId)){activeNoteId=null;titleController.clear();notesController.clear();}});}
  Future<void> _delete(Map<String,dynamic> item) async {
    if(!_sameSession)return;final id=item['id'];if(id is! String)return;
    final confirmed=await showDialog<bool>(context:context,builder:(ctx)=>AlertDialog(title:const Text('Delete this note?'),content:const Text('Remove this note from this device and local recall. Existing independent copies and exported backups are not deleted. Export first if needed.'),actions:[TextButton(onPressed:()=>Navigator.pop(ctx,false),child:const Text('Cancel')),FilledButton(onPressed:()=>Navigator.pop(ctx,true),child:const Text('Delete'))]));
    if(confirmed!=true||!mounted||!_sameSession)return;
    try{await AuthApi.requireProtectedStudyAccess();if(!mounted||!_sameSession)return;await LessonNotesStorage.remove(id,beforeWrite:(){if(!mounted||!_sameSession)throw StateError('Note access changed.');});if(!mounted||!_sameSession)return;_notesChanged();await AcademicChange056.refresh(generation:_generation,syncCloud:false);}
    catch(_){if(mounted&&_sameSession)setState(()=>importMessage='Unable to finish note deletion. Reopen and retry.');}
  }

  Future<void> _load() async {
    try{await LessonNotesStorage.initialize();}catch(_){if(mounted&&_sameSession)setState((){loading=false;importMessage="Unable to open local notes securely. Existing records have not been intentionally removed.";});return;}
    if (mounted && _sameSession) setState(() { savedNotes = LessonNotesStorage.all(); loading = false; });
  }

  @override
  void dispose() {
    AuthApi.sessionEnded.removeListener(_accessChanged);AuthApi.remotePolicyChanges.removeListener(_accessChanged);LessonNotesStorage.changes.removeListener(_notesChanged);
    titleController.dispose();
    notesController.dispose();
    super.dispose();
  }

  Future<void> _selectImage(ImageSource source) async {
    try {
      final image = await imagePicker.pickImage(source: source);
      if (image == null || !mounted || !_sameSession) return;
      if (await image.length() > 3 * 1024 * 1024) throw const FormatException('Image exceeds 3 MiB. Compress or resize it using the guidance below.');
      if (!mounted || !_sameSession) return;
      final data = await AcademicImageM39A.read(image.openRead(),await image.length(),guard:(){if(!mounted||!_sameSession)throw StateError('Note access changed.');});
      if (!mounted || !_sameSession) return;
      if (data.length > 3 * 1024 * 1024) {
        if (mounted) {
          ScaffoldMessenger.of(context).showSnackBar(
            const SnackBar(content: Text('The selected image is over 3 MB. Choose a smaller image.')));
        }
        return;
      }
      if (mounted) setState(() { temporaryPhoto = data; photoName = image.name; photoBatch = [image]; importMessage = null; });
    } on FormatException catch(e) {
      if(mounted&&_sameSession)setState(()=>importMessage=e.message.toString());
    } catch (_) {
      if (mounted&&_sameSession) {
        ScaffoldMessenger.of(context).showSnackBar(
          const SnackBar(content: Text('Could not open the image picker on this device. You can still type your notes.')));
      }
    }
  }

  Future<void> _selectPhotos() async {
    try {
      final files = await imagePicker.pickMultiImage();
      if (files.isEmpty || !mounted || !_sameSession) return;
      if (files.length > 10) throw const FormatException('Choose no more than ten pages at a time.');
      for (final file in files) {
        if (await file.length() > 3 * 1024 * 1024) {
          throw const FormatException('Each image must be smaller than 3 MB.');
        }
      }
      final preview = await AcademicImageM39A.read(files.first.openRead(),await files.first.length(),guard:(){if(!mounted||!_sameSession)throw StateError('Note access changed.');});
      if (!mounted || !_sameSession) return;
      if (mounted) {
        setState(() {
          photoBatch = files;
          temporaryPhoto = preview;
          photoName = '${files.length} selected ${files.length == 1 ? 'page' : 'pages'}';
          importMessage = null;
        });
      }
    } catch (error) {
      if (mounted) setState(() => importMessage = 'Photo selection: $error');
    }
  }

  void _appendExtractedText(String text, String source) {
    if (!mounted || !_sameSession) return;
    notesController.text = DocumentTextExtractor.appendReviewedText(notesController.text, text);
    if (mounted) setState(() => importMessage = '$source extracted. Review and correct the text before saving or generating recall questions.');
  }

  Future<void> _importPdf() async {
    if (extracting || !_sameSession) return;
    setState(() { extracting = true; importMessage = null; });
    try {
      final result = await FilePicker.platform.pickFiles(
        type: FileType.custom, allowedExtensions: ['pdf'], withData: false, withReadStream: true,
      );
      if (result == null || !mounted || !_sameSession) return;
      final file = result.files.single;
      if (file.size > DocumentTextExtractor.maximumPdfBytes) {
        throw const FormatException('Select a PDF smaller than 8 MB.');
      }
      final bytes = await DocumentTextExtractor.readPdfStream(file.readStream,file.size);
      if (!mounted || !_sameSession) return;
      final text = await DocumentTextExtractor.extractPdf(bytes);
      _appendExtractedText(text, 'PDF');
    } catch (error) {
      if (mounted) setState(() => importMessage = 'PDF import: $error');
    } finally {
      if (mounted) setState(() => extracting = false);
    }
  }

  Future<void> _extractPhoto() async {
    if (extracting || photoBatch.isEmpty || !_sameSession) return;
    if (mounted) setState(() { extracting = true; importMessage = null; });
    try {
      final pages = <String>[];
      for (final photo in List<XFile>.of(photoBatch)) {
        if (!mounted || !_sameSession) return;
        void guard(){if(!mounted||!_sameSession)throw StateError('Note access changed.');}
        final bytes=await AcademicImageM39A.read(photo.openRead(),await photo.length(),guard:guard);
        pages.add(await PhotoTextRecognizer.extractFromBytes(bytes,DocumentImageBoundsR214.validateForDecode(bytes),guard:guard));
        if (!mounted || !_sameSession) return;
        if (pages.join('\n\n').length > DocumentTextExtractor.maximumTextCharacters) {
          throw const FormatException('Extracted notes are too long. Try fewer pages.');
        }
      }
      final text = pages.join('\n\n');
      if (text.length > DocumentTextExtractor.maximumTextCharacters) {
        throw const FormatException('Extracted notes are too long. Try a shorter page.');
      }
      await AcademicQuotaM24.use('ocr',amount:pages.length);
      if (!mounted || !_sameSession) return;
      _appendExtractedText(text, 'Photo');
    } catch (error) {
      if (mounted) {setState(() => importMessage = 'Photo OCR: $error');if(error is CampusAuthHttpException&&error.code=='free_quota_exhausted')showAcademicAllowanceNotice(context,error);}
    } finally {
      if (mounted) setState(() => extracting = false);
    }
  }

  Future<String?> _save() async {
    if (!_sameSession) return null;
    final generation = _generation;
    if (notesController.text.trim().isEmpty) {
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(content: Text('Add readable notes first. Photos by themselves do not produce text questions.')));
      return null;
    }
    final selected = CourseStorage.allForSync().where((course) => course.id == selectedCourseId);
    final course = selected.isNotEmpty ? selected.first : null;
    String id;try{id = await LessonNotesStorage.save(
      id: activeNoteId, title: titleController.text.trim().isEmpty ? 'Study notes' : titleController.text.trim(),
      text: notesController.text,
      courseId: selectedCourseId, courseName: course?.title ?? '', courseCode: course?.code ?? '', beforeWrite:(){if(!mounted||!_sameSession)throw StateError('Note access changed.');},
    );}catch(_){if(mounted&&_sameSession)setState(()=>importMessage='Unable to save notes. Check storage limits or export/delete unused notes.');return null;}
    if (!mounted||!_sameSession||generation != AuthApi.sessionGeneration) return null;
    activeNoteId = id;
    await AcademicChange056.refresh(generation: generation);
    if (mounted) await _load();
    return id;
  }

  Future<void> _startStudying() async {
    final id = await _save();
    if (id == null || !mounted || !_sameSession) return;
    final selected = CourseStorage.allForSync().where((course) => course.id == selectedCourseId);
    final course = selected.isNotEmpty ? selected.first : null;
    await Navigator.of(context).push(MaterialPageRoute<void>(builder: (_) => FocusStudyScreen(
      missionId: 'notes::$id',
      title: course?.title ?? 'Independent study',
      courseId: selectedCourseId,
      initialNotes: notesController.text,
      initialTopic: titleController.text,
    )));
  }

  void _openSaved(Map<String, dynamic> item) {
    if(!_sameSession)return;
    setState(() {
      titleController.text = (item['title'] ?? '').toString();
      notesController.text = (item['text'] ?? '').toString();
      selectedCourseId = (item['course_id'] ?? '').toString();
      activeNoteId = (item['id'] ?? '').toString();
      temporaryPhoto = null;
      photoName = null;
      photoBatch = [];
      importMessage = null;
    });
  }

  @override
  Widget build(BuildContext context) => RemoteFeatureGateR36(feature:'smart_notes',builder:_buildContent);
  Widget _buildContent(BuildContext context) {
    if(!_sameSession)return const Scaffold(body:Center(child:Text('Note access unavailable.')));
    final courses = CourseStorage.getCourses();
    final value = courses.any((course) => course.id == selectedCourseId) ? selectedCourseId : '';
    return Scaffold(
      appBar: AppBar(title: const Text('Smart Notes'), bottom: PreferredSize(preferredSize: Size.fromHeight(FeatureHelpM01.barHeight(context)), child: const Align(alignment: Alignment.centerRight, child: FeatureHelpM01(feature: "Smart Notes", steps: ["Choose a course and enter or paste your notes.", "Import PDF text or extract text from a photo if needed.", "Save text notes or save and start studying."])))),
      body: loading ? const Center(child: CircularProgressIndicator()) :
        ListView(padding: const EdgeInsets.fromLTRB(16, 12, 16, 32), children: [
const StudyHeroM08(title:'Capture ideas worth keeping',subtitle:'Write, extract and organize notes before turning them into revision.',icon:Icons.edit_note,eyebrow:'SMART NOTES'),const SizedBox(height:12),
          const SizedBox.shrink(),
          const Text('Import PDF text or photograph notes. Review extracted text before saving and generating recall questions. Direct imports are temporary; use Shared study materials to retain originals.'),
          const SizedBox(height: 14),
          DropdownButtonFormField<String>(
            initialValue: value, isExpanded: true,
            decoration: const InputDecoration(labelText: 'Course (optional)', border: OutlineInputBorder()),
            items: [
              const DropdownMenuItem(value: '', child: Text('Independent study')),
              for (final course in courses)
                DropdownMenuItem(value: course.id, child: Text('${course.code} · ${course.title}', overflow: TextOverflow.ellipsis)),
            ],
            onChanged: (courseId) => setState(() => selectedCourseId = courseId ?? ''),
          ),
          const SizedBox(height: 14),
          TextField(controller: titleController, maxLength: 120,
            decoration: const InputDecoration(labelText: 'Topic / note title', border: OutlineInputBorder())),
          const SizedBox(height: 10),
          OutlinedButton.icon(icon: const Icon(Icons.folder_open), label: const Text('Shared study materials'), onPressed: () async {
            final course=selectedCourseId, owner=AccountScope.id, scope=AccountScope.generation;
            final text = await Navigator.of(context).push<String>(MaterialPageRoute(builder: (_) => SharedMaterials034e(pickText:true,courseId:course)));
            if (!context.mounted || !mounted || !_sameSession || owner!=AccountScope.id || scope!=AccountScope.generation || selectedCourseId!=course || !AuthApi.remoteFeatureEnabled('smart_notes') || AuthApi.protectedStudyBlocked || text == null || text.isEmpty) return;
            if(course.isNotEmpty&&(!AuthApi.remoteFeatureEnabled('courses')||!CourseStorage.getCourses().any((c)=>c.id==course)))return;
            try{notesController.text=DocumentTextExtractor.appendReviewedText(notesController.text,text);}
            on FormatException catch(e){if(mounted)setState(()=>importMessage=e.message.toString());}
          }),
          TextField(controller: notesController, minLines: 7, maxLines: 15,
            decoration: const InputDecoration(labelText: 'Readable study notes', alignLabelWithHint: true,
              hintText: 'Type or paste text from your PDF, lecture notes or textbook...', border: OutlineInputBorder())),
          const SizedBox(height: 14),
          Wrap(spacing: 8, runSpacing: 6, children: [
            OutlinedButton.icon(onPressed: extracting ? null : _importPdf,
              icon: const Icon(Icons.picture_as_pdf_outlined), label: const Text('Import PDF text')),
            OutlinedButton.icon(onPressed: () => _selectImage(ImageSource.gallery),
              icon: const Icon(Icons.image_outlined), label: const Text('Choose a photo')),
            OutlinedButton.icon(onPressed: _selectPhotos,
              icon: const Icon(Icons.collections_outlined), label: const Text('Choose up to 10 pages')),
            OutlinedButton.icon(onPressed: () => _selectImage(ImageSource.camera),
              icon: const Icon(Icons.photo_camera_outlined), label: const Text('Take a photo')),
            TextButton.icon(onPressed: () => setState(() { temporaryPhoto = null; photoName = null; photoBatch = []; }),
              icon: const Icon(Icons.delete_outline), label: const Text('Clear temporary photo')),
          ]),
          if (temporaryPhoto != null) ...[
            const SizedBox(height: 8),
            Text(photoName ?? 'Temporary image', style: Theme.of(context).textTheme.bodySmall),
            ClipRRect(borderRadius: BorderRadius.circular(12), child: CampusStudyPreviewR108(
              bytes: temporaryPhoto!, edge: 720, height: 180)),
            const SizedBox(height: 6),
            FilledButton.icon(onPressed: extracting ? null : _extractPhoto,
              icon: const Icon(Icons.document_scanner_outlined), label: const Text('Extract text from photo')),
            const Text('Photo OCR works in installed Android/iOS apps. Chrome preview does not have native OCR. Clear printed text works best; handwriting may need manual correction.'),
          ],
          if (extracting) const Padding(padding: EdgeInsets.all(8), child: LinearProgressIndicator()),
          const DocumentImportHelpM36C(),
          if (importMessage != null) Padding(padding: const EdgeInsets.symmetric(vertical: 8),
            child: Text(importMessage!, style: Theme.of(context).textTheme.bodySmall)),
          const SizedBox(height: 8),
          OutlinedButton.icon(onPressed: extracting?null:() async {final selection=notesController.selection;final selected=selection.isValid&&!selection.isCollapsed?selection.textInside(notesController.text):'';await Navigator.of(context).push(MaterialPageRoute(builder:(_)=>AcademicFeatureR162(origin:'smart_notes',selectedExcerpt:selected)));},icon:const Icon(Icons.auto_awesome),label:const Text('Explain selected text / practice with AI')),
          FilledButton.icon(onPressed: _startStudying, icon: const Icon(Icons.menu_book_outlined),
            label: const Text('Save notes and start studying')),
          const SizedBox(height: 8),
          OutlinedButton.icon(onPressed: () async {
            final id = await _save();
            if (id != null && context.mounted) {
              ScaffoldMessenger.of(context).showSnackBar(
                const SnackBar(content: Text('Text notes saved on this device.')));
            }
          }, icon: const Icon(Icons.save_outlined), label: const Text('Save text notes')),
          const SizedBox(height: 22),
          const SizedBox.shrink(),
          Text('My saved notes', style: Theme.of(context).textTheme.titleMedium),
          if (savedNotes.isEmpty) const Padding(padding: EdgeInsets.all(12), child: Text('No saved notes yet.')),
          for (final item in savedNotes)
            Card(child: ListTile(
              title: Text((item['title'] ?? 'Notes').toString()),
              subtitle: Text((item['course_name'] ?? '').toString().isEmpty
                ? 'Independent notes' : item['course_name'].toString()),
              trailing: IconButton(tooltip:'Delete note',onPressed:extracting?null:()=>_delete(item),icon:const Icon(Icons.delete_outline)),
              onTap: () => _openSaved(item),
            )),
          const SizedBox(height: 12),
          const Text('PDF text extraction runs locally. Scanned PDFs without a text layer need a different OCR step. No paid AI or remote document upload is used.'),
        ]),
    );
  }
}
