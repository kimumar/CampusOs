import 'dart:typed_data';
import 'package:flutter/material.dart';
import '../services/academic_revision_cache_r98.dart';

/// Bound retained decoded images, not total process memory or native plugin heaps.
class CampusImageMemoryR108 with WidgetsBindingObserver {
  static final instance = CampusImageMemoryR108._();
  CampusImageMemoryR108._();
  static const maxCacheBytes = 32 * 1024 * 1024;
  static const maxCacheEntries = 96;
  bool _started = false;

  void start() {
    if (_started) return;
    _started = true;
    final cache = PaintingBinding.instance.imageCache;
    cache.maximumSizeBytes = maxCacheBytes;
    cache.maximumSize = maxCacheEntries;
    WidgetsBinding.instance.addObserver(this);
  }

  @override
  void didHaveMemoryPressure() {
    PaintingBinding.instance.imageCache.clear();
    AcademicRevisionCacheR98.clear();
  }

  @override
  void didChangeAppLifecycleState(AppLifecycleState state) {
    if (state == AppLifecycleState.hidden || state == AppLifecycleState.paused ||
        state == AppLifecycleState.detached) {
      PaintingBinding.instance.imageCache.clear();
      AcademicRevisionCacheR98.clear();
    }
  }
}

/// Aspect-preserving bounded preview. Original data and OCR stay unchanged.
ImageProvider<Object> campusPreviewProviderR108(Uint8List bytes, int edge) =>
    ResizeImage(MemoryImage(bytes), width: edge, height: edge,
        policy: ResizeImagePolicy.fit, allowUpscaling: false);

/// Stop rendering temporary decoded previews when the app is hidden.
/// ImageCache.clear cannot release images still owned by a live widget.
class CampusStudyPreviewR108 extends StatefulWidget {
  const CampusStudyPreviewR108({super.key, required this.bytes,
    required this.edge, this.height});
  final Uint8List bytes;
  final int edge;
  final double? height;
  @override
  State<CampusStudyPreviewR108> createState() => _CampusStudyPreviewR108State();
}

class _CampusStudyPreviewR108State extends State<CampusStudyPreviewR108>
    with WidgetsBindingObserver {
  bool _visible = true;
  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addObserver(this);
    final state = WidgetsBinding.instance.lifecycleState;
    _visible = state == null || state == AppLifecycleState.resumed ||
        state == AppLifecycleState.inactive;
  }
  @override
  void didChangeAppLifecycleState(AppLifecycleState state) {
    final visible = state == AppLifecycleState.resumed || state == AppLifecycleState.inactive;
    if (_visible != visible && mounted) {
      setState(() => _visible = visible);
      if (!visible) {
        PaintingBinding.instance.imageCache.clear();
      }
    }
  }
  @override
  void dispose() {
    WidgetsBinding.instance.removeObserver(this);
    super.dispose();
  }
  @override
  Widget build(BuildContext context) => !_visible
      ? SizedBox(height: widget.height)
      : Image(image: campusPreviewProviderR108(widget.bytes, widget.edge),
          height: widget.height, fit: BoxFit.contain,
          errorBuilder: (_, _, _) => const Text('Preview unavailable. The original has not been changed.'));
}
