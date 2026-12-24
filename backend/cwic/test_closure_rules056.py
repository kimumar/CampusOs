import unittest
from types import SimpleNamespace
from unittest.mock import patch
from .source_fence056 import FIELDS,same_source
from .shared_source055n import retrieve,PublicCache
from .curriculum_html056 import canonical_html
from .registry_rules055n import reviewed_rows

class ClosureRules056(unittest.TestCase):
    def test_permission_change_fences(self):
        a=SimpleNamespace(**{k:'original' for k in FIELDS})
        self.assertTrue(same_source(a,SimpleNamespace(**vars(a))))
        for key in FIELDS:
            b=SimpleNamespace(**vars(a));setattr(b,key,'changed')
            self.assertFalse(same_source(a,b),key)
    def table(self,cell='<td>Engineering</td>'):
        return ('<table><tr><th>Department Code</th><th>Department Name</th><th>Faculty</th><th>Course Code</th><th>Title</th><th>Session</th></tr>'
                '<tr><td>eng</td>'+cell+'<td>Engineering</td><td>ENG101</td><td>Applied <b>Mechanics</b></td><td>2026/27</td></tr></table>').encode()
    def test_html_reviewed_table(self):
        raw=canonical_html(self.table(),'uni','University')
        self.assertEqual(reviewed_rows(raw)[1],[('eng','Engineering','Engineering','ENG101','Applied Mechanics','2026/27')])
    def test_html_invalid_or_ambiguous(self):
        for raw in (b'<p>ENG101</p>',self.table('<td colspan="2">Engineering</td>'),self.table()+self.table(),self.table().replace(b'</table>',b''),b'<template>'+self.table()+b'</template>'):
            with self.assertRaises(ValueError):canonical_html(raw,'uni','University')
    @patch('cwic.shared_source055n.resolve_public',return_value=['8.8.8.8'])
    @patch('cwic.shared_source055n.PinnedConnection')
    def test_no_cache_directives_in_process_cache(self,conn,dns):
        r=conn.return_value.getresponse.return_value;r.status=200
        headers={'Content-Type':'application/json'}
        r.getheader.side_effect=lambda k,d=None:headers.get(k,d)
        args=('https://example.test/feed',{'example.test'},'json')
        for h in ({'Cache-Control':'private'},{'Cache-Control':'no-store'},{'Cache-Control':'no-cache'},{'Set-Cookie':'x'},{'Vary':'Authorization'}):
            with patch('cwic.shared_source055n.CACHE',PublicCache()):
                headers.clear();headers.update({'Content-Type':'application/json',**h})
                r.read1.side_effect=[b'first',b'',b'second',b'']
                self.assertEqual(retrieve(*args),b'first');self.assertEqual(retrieve(*args),b'second')
    @patch('cwic.shared_source055n.resolve_public',return_value=['8.8.8.8'])
    @patch('cwic.shared_source055n.PinnedConnection')
    def test_refresh_invalidates_old_cache(self,conn,dns):
        r=conn.return_value.getresponse.return_value;r.status=200
        headers={'Content-Type':'application/json'};r.getheader.side_effect=lambda k,d=None:headers.get(k,d)
        args=('https://example.test/feed',{'example.test'},'json')
        with patch('cwic.shared_source055n.CACHE',PublicCache()):
            r.read1.side_effect=[b'first',b'',b'second',b'',b'third',b'']
            self.assertEqual(retrieve(*args),b'first');self.assertEqual(retrieve(*args),b'first')
            headers['Cache-Control']='no-store';self.assertEqual(retrieve(*args,fresh=True),b'second')
            self.assertEqual(retrieve(*args),b'third')
