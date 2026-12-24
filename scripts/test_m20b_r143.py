import json, subprocess, unittest, sys
from pathlib import Path
from types import SimpleNamespace, ModuleType
from unittest.mock import patch
from cwic.assistant_contract_r136 import Authority, ContractDenied, deterministic
from cwic.study_material_assistant_r143 import selected_excerpt
ROOT=Path(__file__).resolve().parents[1]
class Material(unittest.TestCase):
    def setUp(self):
        self.user=SimpleNamespace(pk=7,is_authenticated=True)
        self.auth=Authority('7','r',frozenset({'smart_notes','study','worklife'}))
        self.stub=ModuleType('accounts.academic_workspace_r141'); self.stub.fresh_user=lambda u,f:u
    def invoke(self,name,args,**kw):
        with patch("accounts.assessment_guard_r147.active",return_value=False), patch.dict(sys.modules,{'accounts.academic_workspace_r141':self.stub}):
            return deterministic(name,args,self.auth,kw.get('current',self.auth),user=kw.get('user',self.user))
    def test_guidance(self):
        self.assertEqual(self.invoke('worklife.guidance',{})['url'],'https://worklife-tools.online/')
        self.assertTrue(self.invoke('study.material.guidance',{})['local_only'])
    def test_consent(self):
        self.assertEqual(self.invoke('study.material.preview',{'excerpt':'study facts\n'*5,'consent':True})['characters'],59)
        for text,consent in [('x'*39,True),('x'*2401,True),('x'*50,False),('x'*50,1),('x'*50+'\x00',True)]:
            with self.subTest(text=text[:8],consent=consent),self.assertRaises(ContractDenied):selected_excerpt(text,consent)
    def test_account_and_revocation(self):
        with self.assertRaises(ContractDenied):self.invoke('study.material.guidance',{},user=SimpleNamespace(pk=8,is_authenticated=True))
        with self.assertRaises(ContractDenied):self.invoke('study.material.guidance',{},current=Authority('7','new',self.auth.features))
        self.stub.fresh_user=lambda u,f: (_ for _ in ()).throw(PermissionError()) if f=='study' else u
        with self.assertRaises(ContractDenied):self.invoke('study.material.guidance',{})
    def test_no_raw_upload(self):
        s=(ROOT/'backend/accounts/static/accounts/study_material_r143.js').read_text()
        self.assertEqual(s.count('root.fetch('),2);self.assertIn("root.fetch(u.href,{credentials:'same-origin',cache:'no-store',redirect:'error'})",s);self.assertIn('JSON.stringify({excerpt:source,question,mode,consent:true})',s);self.assertIn('selected(prepared,true)',s);self.assertNotIn('XMLHttpRequest',s);self.assertNotIn('FormData',s)
        self.assertIn('localStorage.setItem(store,encrypted)',s);self.assertIn('cw-private-invalidated',s)
        h=(ROOT/'backend/accounts/templates/accounts/study_material_r143.html').read_text();self.assertEqual(h.count('<form'),1);self.assertIn('generation-auth',h);self.assertNotIn('name="file"',h)
        view=(ROOT/'backend/accounts/study_material_web_r143.py').read_text();self.assertIn('@require_GET',view);self.assertIn('fresh_user(owner',view)
    def test_node_functional(self):
        p=subprocess.run(['node',str(ROOT/'scripts/m20b_browser_r143_test.cjs')],capture_output=True,text=True,timeout=45)
        self.assertEqual(p.returncode,0,p.stdout+p.stderr)
    def test_pulse_amendment(self):
        h=ROOT/'handoff';a=json.loads((h/'APPROVED_CAMPUS_PULSE_R143.json').read_text());self.assertEqual(a['unit']['id'],'M28D');self.assertEqual(a['insert_before'],'M29A');self.assertEqual(set(a['unit']['required_ids']),{'PULSE01','PULSE02','PULSE03','PULSE04'})
