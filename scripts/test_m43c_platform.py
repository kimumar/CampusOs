"""Native platform source gates. Real iOS/Android execution is separate."""
import pathlib, plistlib, re, shutil, subprocess, unittest, json
ROOT=pathlib.Path(__file__).resolve().parents[1]
def text(p):return (ROOT/p).read_text()
class PlatformSource(unittest.TestCase):
 def test_apple_privacy_permissions(self):
  p=plistlib.loads((ROOT/'mobile/ios/Runner/Info.plist').read_bytes())
  for key in ('NSPhotoLibraryUsageDescription','NSCameraUsageDescription','NSFaceIDUsageDescription'):
   self.assertGreater(len(p[key]),12)
  self.assertFalse(p.get('NSAppTransportSecurity',{}).get('NSAllowsArbitraryLoads',False))
 def test_deployment_and_pod_integration(self):
  p=text('mobile/ios/Podfile');self.assertIn("platform :ios, '15.5'",p);self.assertIn('flutter_install_all_ios_pods',p);self.assertIn('flutter_additional_ios_build_settings',p)
  target=re.findall(r'IPHONEOS_DEPLOYMENT_TARGET\s*=\s*([0-9.]+);',text('mobile/ios/Runner.xcodeproj/project.pbxproj'))
  self.assertTrue(target);self.assertTrue(all(tuple(map(int,v.split('.')))>=(15,5) for v in target))
  for mode in ('Debug','Release'):self.assertIn('Pods-Runner.'+mode.lower()+'.xcconfig',text('mobile/ios/Flutter/'+mode+'.xcconfig'))
 def test_backup_guard_before_hive(self):
  c=text('mobile/lib/services/course_storage.dart');self.assertLess(c.index('await AssistantPlatformM43C.protectLocalRecords()'),c.index('await Hive.initFlutter()'))
  a=text('mobile/ios/Runner/AppDelegate.swift').split('case "protectLocalRecords":',1)[1].split('case "vaultAvailable":',1)[0]
  for k in ('call.arguments == nil','.documentDirectory','.userDomainMask','values.isExcludedFromBackup = true','directory.setResourceValues(values)','resourceValues(forKeys: [.isExcludedFromBackupKey])','result(true)'):self.assertIn(k,a)
  self.assertNotIn('removeItem',a);self.assertNotIn('call.arguments as?',a)
  self.assertIn('android:allowBackup="false"',text('mobile/android/app/src/main/AndroidManifest.xml'))
 def test_native_key_no_reset_on_loss(self):
  c=text('mobile/lib/services/chat_vault_r161.dart');self.assertIn('KeychainAccessibility.unlocked_this_device',c);self.assertLess(c.index('if(raw!=null)throw StateError'),c.index('await _secure.write(key:_name(account)'));self.assertIn('if(await _secure.read(key:_name(account),iOptions:_deviceOnlyIos)!=encoded)',c);self.assertIn('box.get(account)!=_raw',c);self.assertIn('AccountScope.generation!=scope',c)
 def test_bounded_native_presentation_not_record_mutation(self):
  s=text('mobile/lib/screens/campus_ai_r161.dart');self.assertIn('pageSize:30',s);self.assertIn('pageSize:20,newestFirst:true',s);self.assertIn('for(final t in turns!.items)',s);self.assertIn('Older turns',s);self.assertIn('Newer turns',s);self.assertIn('MediaQuery.paddingOf(context).bottom',s)
  p=text('mobile/lib/services/assistant_platform_m43c.dart');self.assertIn('records.sublist(start, end)',p);self.assertNotIn('records.remove',p);self.assertIn('requested.clamp(0, count - 1)',p)
 def test_memory_pressure_clears_transient_state(self):
  s=text('mobile/lib/screens/campus_ai_r161.dart');m=s.split('void didHaveMemoryPressure()',1)[1].split('void _policy()',1)[0];self.assertIn('_lock();',m);self.assertIn('imageCache.clear()',m);self.assertIn('Unsaved previews and drafts were cleared.',m);self.assertNotIn('.delete(',m)
  c=s.split('void _clear(){',1)[1].split('void _lock(',1)[0];self.assertIn('_requestCancellation?.cancel()',c);self.assertIn('_clearMemory()',c);self.assertIn('vault=null',c);self.assertIn('revision++',c);self.assertIn('unsaved=null',c)
 def test_readable_history_on_archive_failure(self):
  s=text('mobile/lib/screens/campus_ai_r161.dart').split('Future<void> _open(',1)[1].split('Future<void> _save(',1)[0];self.assertIn('catch(_){check(n);await opened.requireCurrent',s);self.assertIn('History opened without automatic archiving',s);self.assertIn('vault=opened',s);self.assertNotIn('.delete(',s)
 def test_native_picker_fallback_is_bounded(self):
  p=text('mobile/lib/services/assistant_platform_m43c.dart');self.assertIn('if (kIsWeb || file.path == null',p);self.assertIn('XFile(file.path!).openRead()',p);self.assertNotIn('readAsBytes',p)
  s=text('mobile/lib/screens/campus_ai_r161.dart');self.assertIn('AcademicImageM39A.read(AssistantPlatformM43C.selectedImageStream(f),f.size,guard:guard)',s)
  r=text('mobile/lib/services/academic_image_m39a.dart');self.assertIn('boundedImageR123(stream.map',r);self.assertIn('if(bytes.length!=size)',r)
 def test_shared_offline_and_career_gates(self):
  s=text('mobile/lib/screens/campus_ai_r161.dart');self.assertIn('AuthApi.hasUsableAccess',s);self.assertIn('AuthApi.onlineSessionVerified',s);self.assertIn('AccountScope.generation',s);self.assertIn('if(t[\'premium\']==true&&!_careerAllowed',s);self.assertIn('AuthApi.protectedStudyBlocked',s)
  self.assertIn('Live career listings cannot be stored.',text('mobile/lib/services/chat_vault_r161.dart'))
 def test_no_native_model_or_new_service(self):
  pub=text('mobile/pubspec.yaml');self.assertNotRegex(pub,r'(?i)\.gguf|\.safetensors|ollama');self.assertFalse(any(p.suffix.lower() in ('.gguf','.safetensors') for p in (ROOT/'mobile').rglob('*') if p.is_file()))
  s=text('mobile/lib/services/assistant_platform_m43c.dart');self.assertNotIn('http.',s);self.assertNotIn('Timer(',s)
 @unittest.skipUnless(shutil.which('swiftc'),'Swift parser unavailable')
 def test_swift_parse(self):
  subprocess.run(['swiftc','-frontend','-parse',str(ROOT/'mobile/ios/Runner/AppDelegate.swift')],check=True,capture_output=True,timeout=30)
 @unittest.skipUnless(shutil.which('ruby'),'Ruby unavailable')
 def test_podfile_syntax(self):
  subprocess.run(['ruby','-c',str(ROOT/'mobile/ios/Podfile')],check=True,capture_output=True,timeout=10)
if __name__=='__main__':unittest.main()
