import unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
def read(p):return (ROOT/p).read_text(encoding='utf-8')
class PlayQuality(unittest.TestCase):
    def test_release_optimization(self):
        s=read('mobile/android/app/build.gradle.kts')
        self.assertIn('isMinifyEnabled = true',s)
        self.assertIn('isShrinkResources = true',s)
        self.assertIn('proguard-android-optimize.txt',s)
        self.assertIn('Existing reviewed release signing configuration is required',s)
    def test_cache_lifecycle(self):
        s=read('mobile/lib/core/image_memory_r108.dart')
        for marker in ('maximumSizeBytes = maxCacheBytes','maximumSize = maxCacheEntries','didHaveMemoryPressure','AppLifecycleState.hidden','ResizeImagePolicy.fit','allowUpscaling: false','!_visible'):
            self.assertIn(marker,s)
        self.assertIn('CampusImageMemoryR108.instance.start()',read('mobile/lib/main.dart'))
    def test_known_preview_callers(self):
        for path in ('smart_notes_screen.dart','shared_materials034e.dart'):
            s=read('mobile/lib/screens/'+path)
            self.assertIn('CampusStudyPreviewR108(',s)
            self.assertNotIn('Image.memory(',s)
        s=read('mobile/lib/screens/profile_screen.dart')
        self.assertNotIn('MemoryImage(',s)
        self.assertEqual(s.count('campusPreviewProviderR108('),2)
    def test_approval_still_required(self):
        s=read('mobile/android/app/build.gradle.kts')
        self.assertIn('cwSigningReady',s)
        self.assertIn('flutter.versionCode > cwPreviousVersion',s)

    def test_local_dex_inventory_never_certifies_console(self):
        import tempfile
        from zipfile import ZipFile
        from scripts.play_quality_r108 import dex_inventory
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'sample.aab'
            with ZipFile(path,'w') as z:
                z.writestr('base/dex/classes.dex',b'one')
                z.writestr('base/dex/classes2.dex',b'two')
                z.writestr('feature/dex/classes.dex',b'three')
            result=dex_inventory(path)
            self.assertEqual(result['uncompressed_dex_bytes'],11)
            self.assertFalse(result['play_product_requirements_accepted'])
            with ZipFile(path,'w') as z:z.writestr('wrong.txt',b'bad')
            with self.assertRaises(ValueError):dex_inventory(path)
