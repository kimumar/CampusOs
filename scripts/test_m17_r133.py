"""Portable execution of browser validation and lifecycle, plus source integration checks."""
import importlib.util
import pathlib
import subprocess
import shutil
import unittest

ROOT=pathlib.Path(__file__).resolve().parents[1]
def source(path):return (ROOT/path).read_text()
spec=importlib.util.spec_from_file_location('m17_rules',ROOT/'backend/accounts/student_web_rules_r133.py')
rules=importlib.util.module_from_spec(spec);spec.loader.exec_module(rules)

class BrowserRules(unittest.TestCase):
    def test_secure_origin(self):
        settings=dict(secure=True,debug=False,host='campus.example',session_secure=True,session_http_only=True,csrf_secure=True)
        self.assertTrue(rules.secure_origin(**settings))
        for key in ('secure','session_secure','session_http_only','csrf_secure'):
            self.assertFalse(rules.secure_origin(**{**settings,key:False}))
        self.assertTrue(rules.secure_origin(**{**settings,'secure':False,'debug':True,'host':'localhost'}))
        self.assertFalse(rules.secure_origin(**{**settings,'secure':False,'debug':True,'host':'192.168.0.2'}))
    def test_filters(self):
        sections={'recommended':'Recommended','general':'General'}
        self.assertEqual(rules.catalogue_filters({},sections)['offset'],'0')
        self.assertEqual(rules.catalogue_filters({'q':'intern','offset':'100000','section':'general'},sections)['q'],'intern')
        for params in ({'offset':'100001'},{'offset':'-1'},{'offset':'١'},{'section':'private'},{'q':'x'*121},{'arrangement':'wrong'},{'pay':'unpaid'},{'eligibility':'excluded'}):
            with self.subTest(params=params),self.assertRaises(ValueError):rules.catalogue_filters(params,sections)
    def test_https_links(self):
        self.assertEqual(rules.public_https_link('https://example.test/apply?q=1'),'https://example.test/apply?q=1')
        for url in ('http://example.test','javascript:alert(1)','//example.test','https://user:pass@example.test','https://example.test:81','https://example.test/\n','https://example.test\\evil','https://[bad'):
            self.assertEqual(rules.public_https_link(url),'')
    def test_shared_gates_and_publication(self):
        web=source('backend/accounts/student_web_r133.py');api=source('backend/campus_gigs/views.py');policy=source('backend/campus_gigs/policy.py')
        for fn in ('gigs','detail','preference','save_job','promoted'):
            body=web.split('def '+fn+'(',1)[1].split('\ndef ',1)[0]
            self.assertIn('_gigs_gate(request)',body)
            self.assertIn('if denied is not None:return denied',body)
        self.assertIn('premium_eligible(request.user)',web)
        self.assertIn('pending_required(request.user,feature_legal_keys',web)
        self.assertIn('UserRateThrottle()',web)
        self.assertIn('catalogue(SimpleNamespace',web)
        self.assertIn('catalogue_detail(SimpleNamespace',web)
        self.assertIn('return catalogue(request)',api)
        self.assertIn('return catalogue_detail(request,pk)',api.replace('request, pk','request,pk'))
        self.assertNotIn('CW_GIGS_STRICT_EVIDENCE',policy)
        for x in ('source__distribution_permitted=True','verification036__evidence__http_verified=True','verification036__observed_at__lte=now','review_status="rejected"','permission_expires__lte=now'):
            self.assertIn(x,policy)
        self.assertIn('publication_catalogue(now)',source('backend/campus_gigs/engine036.py'))
    def test_legacy_repair_scope(self):
        s=source('backend/campus_gigs/legacy055k.py')
        for x in (".exclude(review_status='published')","review_status='published').update(review_status='pending'",'checkpoint()','pk__gt=cursor','[:limit]','last_verified__lt','verification036__observed_at__gt=now'):
            self.assertIn(x,s)
    def test_browser_storage_and_routes(self):
        js=source('backend/accounts/static/accounts/student_web_r133.js');web=source('backend/accounts/student_web_r133.py');urls=source('backend/config/urls.py')
        self.assertNotIn('setInterval(',js)
        # R274 introduced one explicitly consented deletion-metadata transport.
        # Preserve the original prohibition everywhere outside that boundary.
        head,transport=js.split('window.CWPrivateDeletionTransport=async ',1)
        transport,tail=transport.split("  const signal = 'cw.student.session.r133';",1)
        self.assertNotIn('fetch(',head+tail)
        self.assertEqual(transport.count('window.fetch('),1)
        for guard in ('endpoint.origin!==location.origin',"endsWith('/student/private-deletion-sync/')",'data.consent!==true',"credentials:'same-origin'","cache:'no-store'","redirect:'error'",'X-CSRFToken','X-CW-Account-Marker','Unexpected deletion metadata'):
            self.assertIn(guard,transport)
        self.assertGreaterEqual(transport.count('guard();'),3)
        self.assertEqual(js.count('localStorage.setItem('),1)
        self.assertIn("localStorage.setItem(signal, 'changed'); localStorage.removeItem(signal)",js)
        self.assertIn('constant_time_compare',web);self.assertIn('@csrf_protect',web);self.assertIn("response.url==reverse('cw_welcome')",web)
        self.assertIn('app/gigs/',urls);self.assertIn('app/sign-in/',urls)
    @unittest.skipUnless(shutil.which('node'),'Node unavailable')
    def test_browser_lifecycle_real_js(self):
        code=r'''const vm=require('vm'), fs=require('fs'), assert=require('assert');
const code=fs.readFileSync(process.argv[1],'utf8');
let win={},doc={},reloads=0,wipes=0,signals=[],writes=[],channel;
const workspace={replaceChildren(){wipes++},appendChild(){},textContent:''};
const document={currentScript:{dataset:{accountEvent:'changed'}},visibilityState:'visible',querySelector(){return workspace},createElement(){return {}},addEventListener(k,v){doc[k]=v}};
const navigator={onLine:true};
vm.runInNewContext(code,{document,navigator,location:{reload(){reloads++}},window:{addEventListener(k,v){win[k]=v}},BroadcastChannel:class {constructor(){channel=this}postMessage(v){signals.push(v)}},localStorage:{setItem(k,v){writes.push([k,v])},removeItem(k){writes.push([k])}}});
assert.equal(signals.length,1);assert.equal(writes.length,2);
document.visibilityState='hidden';doc.visibilitychange();assert.equal(wipes,1);assert.equal(reloads,0);
channel.onmessage();assert.equal(reloads,0);document.visibilityState='visible';navigator.onLine=false;doc.visibilitychange();assert.equal(reloads,0);assert.match(workspace.textContent,/Connect/);
navigator.onLine=true;win.online();channel.onmessage();win.storage({key:'cw.student.session.r133'});assert.equal(reloads,1);
'''
        subprocess.run(['node','-e',code,str(ROOT/'backend/accounts/static/accounts/student_web_r133.js')],check=True,capture_output=True,timeout=10)
