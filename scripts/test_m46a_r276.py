"""Portable real file-integrity and rollback tests. No real runtime acquisition or activation."""
import hashlib,json,os,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from contextlib import ExitStack
from zipfile import ZipFile
import provision_qwen35_r276 as prep
import managed_ollama_r131 as runtime
from cwic import model_identity_r180 as identity
from cwic.worker_lock_m07 import file_cycle_lock
import dependency_lock_m08 as locks

sha=lambda b:hashlib.sha256(b).hexdigest()

class Provision(unittest.TestCase):
    def setUp(self):
        self.tmp=self.enterContext(tempfile.TemporaryDirectory());self.base=Path(self.tmp).resolve()
        self.source=self.base/'source';self.source.mkdir();self.host=self.base/'host';self.host.mkdir(mode=0o700)
        (self.source/'blobs').mkdir();manifest=self.source/identity.MANIFEST;manifest.parent.mkdir(parents=True)
        def row(kind,content):
            h=sha(content);(self.source/'blobs'/('sha256-'+h)).write_bytes(content)
            return {'mediaType':kind,'digest':'sha256:'+h,'size':len(content)}
        self.doc={'schemaVersion':2,'config':row('application/vnd.docker.container.image.v1+json',b'{"format":"gguf"}'),'layers':[row(kind, data) for kind,data in zip(identity.LAYERS,[b'GGUF-weights',b'GGUF-projector',b'Apache License Version 2.0',b'{}',b'{{.Prompt}}'])]}
        raw=json.dumps(self.doc,separators=(',',':')).encode();manifest.write_bytes(raw);self.pin=sha(raw)
        self.archive=self.host/'ollama-windows-amd64.zip'
        with ZipFile(self.archive,'w') as z:z.writestr('ollama.exe',b'fixture executable, never executed');z.writestr('lib/runner.dll',b'fixture dll')
        self.stack=self.enterContext(ExitStack())
        for obj,key,value in [(identity,'PUBLISHED_MANIFEST_PREFIX',self.pin[:12]),(prep,'PUBLISHED_MANIFEST_PREFIX',self.pin[:12]),(identity,'LAYERS',{kind:(None,1,1024) for kind in identity.LAYERS}),(identity,'TOTAL_CAP',10000)]:self.stack.enter_context(patch.object(obj,key,value))
        self.stack.enter_context(patch.dict(runtime.PINS,{'amd64':(sha(self.archive.read_bytes()),4096,4096)}))
        self.stack.enter_context(patch.object(prep,'preflight',return_value='amd64'))
        self.stack.enter_context(patch.object(prep,'verify_windows_acl'))
        self.dest=self.host/f'qwen35-{self.pin}-{runtime.VERSION}-amd64'
    def run_prepare(self,**kw):return prep.prepare(self.host,self.source,self.pin,reviewed=True,**kw)
    def test_real_file_staging_reuse_and_tamper(self):
        first=self.run_prepare();self.assertFalse(first['activation']);self.assertFalse(first['quality_verified'])
        self.assertEqual(first,self.run_prepare());self.assertEqual(identity.checked_bundle(self.dest/'models',self.pin)['manifest_sha256'],self.pin)
        blob=self.dest/'models'/'blobs'/('sha256-'+self.doc['layers'][0]['digest'][7:]);blob.write_bytes(b'corrupt')
        with self.assertRaises(ValueError):self.run_prepare()
        self.assertEqual(blob.read_bytes(),b'corrupt')
    def test_tampered_source_refused_before_runtime(self):
        blob=self.source/'blobs'/('sha256-'+self.doc['layers'][0]['digest'][7:]);blob.write_bytes(b'corrupt')
        with patch.object(prep,'provision') as call:
            with self.assertRaises(ValueError):self.run_prepare()
            call.assert_not_called()
        self.assertFalse(self.dest.exists())
    def test_missing_runtime_no_download_without_permission(self):
        self.archive.unlink()
        with patch.object(prep,'provision') as call:
            with self.assertRaisesRegex(ValueError,'explicit acquisition'):self.run_prepare()
            call.assert_not_called()
    def test_corrupt_runtime_rejected(self):
        self.archive.write_bytes(b'bad archive')
        with self.assertRaisesRegex(ValueError,'identity mismatch'):self.run_prepare()
        self.assertFalse(self.dest.exists())
    def test_failed_copy_rolls_back_and_retry_succeeds(self):
        with patch('cwic.model_stage_r182.copy_bounded',side_effect=OSError('interrupted')):
            with self.assertRaises(OSError):self.run_prepare()
        self.assertFalse(self.dest.exists());self.assertEqual(list(self.host.glob('.qwen35-stage-*')),[])
        self.assertFalse(self.run_prepare()['activation'])
    def test_no_replacement_of_existing_partial_destination(self):
        self.dest.mkdir();witness=self.dest/'preserve';witness.write_bytes(b'existing')
        with self.assertRaises((ValueError,OSError)):self.run_prepare()
        self.assertEqual(witness.read_bytes(),b'existing')
    def test_concurrent_lock_denied(self):
        with file_cycle_lock(self.host/'.cw-provision.lock') as held:
            self.assertTrue(held)
            with self.assertRaisesRegex(ValueError,'Another host'):self.run_prepare()
        self.assertFalse(self.run_prepare()['activation'])
    def test_full_pin_and_explicit_review_required(self):
        for value,reviewed in [(self.pin[:12],True),('f'*64,True),(self.pin,False)]:
            with self.assertRaises(ValueError):prep.prepare(self.host,self.source,value,reviewed=reviewed)
    def test_provision_requires_separate_host_and_source(self):
        with self.assertRaisesRegex(ValueError,'Separate model'):prep.prepare(self.host,self.host,self.pin,reviewed=True)
    def test_linked_blob_denied(self):
        blob=self.source/'blobs'/('sha256-'+self.doc['layers'][0]['digest'][7:]);data=blob.read_bytes();blob.unlink();other=self.base/'other';other.write_bytes(data);blob.symlink_to(other)
        with self.assertRaises(ValueError):self.run_prepare()
    def test_disk_preflight_rejects_before_runtime(self):
        from collections import namedtuple
        with patch.object(prep.shutil,'disk_usage',return_value=namedtuple('Usage','total used free')(100,99,1)), patch.object(prep,'provision') as call:
            with self.assertRaisesRegex(ValueError,'staging disk'):self.run_prepare()
            call.assert_not_called()
    def test_receipt_tampering_refused(self):
        self.run_prepare();p=self.dest/'STAGING_RECEIPT.json';d=json.loads(p.read_text());d['activation']=True;p.write_text(json.dumps(d))
        with self.assertRaisesRegex(ValueError,'receipt mismatch'):self.run_prepare()

class WheelInventory(unittest.TestCase):
    def setUp(self):
        self.tmp=self.enterContext(tempfile.TemporaryDirectory());self.root=Path(self.tmp);self.wheels=self.root/'wheels';self.wheels.mkdir();self.req=self.root/'requirements.txt';self.req.write_text('psycopg[binary]>=3.2,<4\n');self.lock=self.root/'lock';lines=[]
        for name in ('psycopg','psycopg-binary'):
            f=self.wheels/(name.replace('-','_')+'-3.2.1-py3-none-any.whl')
            with ZipFile(f,'w') as z:z.writestr(name+'-3.2.1.dist-info/METADATA',f'Metadata-Version: 2.4\nName: {name}\nVersion: 3.2.1\nLicense-Expression: LGPL-3.0-only\nRequires-Python: >=3.9\n')
            lines.append(f'{name}{"[binary]" if name=="psycopg" else ""}==3.2.1 --hash=sha256:{sha(f.read_bytes())}')
        self.lock.write_text(locks.HEADER+locks.input_hash(self.req)+'\n'+'\n'.join(lines)+'\n')
    def test_inventory_real_wheel_files(self):
        result=locks.wheel_inventory(self.req,self.lock,self.wheels);self.assertEqual(len(result['wheels']),2);self.assertFalse(result['security_review_complete']);self.assertFalse(result['production_authorized']);self.assertTrue(all(x['license_expression']=='LGPL-3.0-only' for x in result['wheels']))
    def test_tamper_missing_extra_and_requirements_change(self):
        f=next(self.wheels.glob('*.whl'));old=f.read_bytes();f.write_bytes(old+b'changed')
        with self.assertRaises(ValueError):locks.wheel_inventory(self.req,self.lock,self.wheels)
        f.unlink()
        with self.assertRaises(ValueError):locks.wheel_inventory(self.req,self.lock,self.wheels)
        f.write_bytes(old);(self.wheels/'unexpected.txt').write_text('x')
        with self.assertRaises(ValueError):locks.wheel_inventory(self.req,self.lock,self.wheels)
        (self.wheels/'unexpected.txt').unlink();self.req.write_text('psycopg[binary]>=3.3,<4\n')
        with self.assertRaises(ValueError):locks.wheel_inventory(self.req,self.lock,self.wheels)

class Roadmap(unittest.TestCase):
    def test_exact_pay11_order_and_original_scope(self):
        root=Path(__file__).resolve().parents[1];old=json.loads((root/'handoff/intelligence-plan/R247-INT1/REVISED_ROADMAP.json').read_text());new=json.loads((root/'handoff/EFFECTIVE_BUILD_ROADMAP_R276_PAY11.json').read_text());a=json.loads((root/'handoff/APPROVED_PAYMENT_GATEWAYS_R276_PAY11.json').read_text());ids=[x['id'] for x in new['units']];self.assertEqual(len(ids),67);self.assertEqual(ids[ids.index('M46A'):ids.index('M46B')+1],['M46A','M51A','M46B']);self.assertEqual([x for x in ids if x!='M51A'],[x['id'] for x in old['units']]);self.assertFalse(a['implementation_started']);self.assertFalse(a['production_authorized']);self.assertFalse(a['recurring_opay_activation_authorized']);self.assertEqual(set(a['requirements']),{f'PAY11-{i:02}' for i in range(1,8)})
        for prev in old['units']:
            current=next(u for u in new['units'] if u['id']==prev['id']);self.assertEqual(current,{**prev,'depends_on':prev['depends_on']+(['M51A'] if prev['id']=='M46B' else [])})
        self.assertEqual(new['live_acceptance']['id'],'M49A');self.assertFalse(new['live_acceptance']['counts_as_source_unit']);self.assertIn('M51A',new['live_acceptance']['depends_on'])

if __name__=='__main__':unittest.main()
