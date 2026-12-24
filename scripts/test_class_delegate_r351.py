"""Portable permission, cap and fail-closed role tests (actual source)."""
import unittest
from cwic.class_delegate_rules_r351 import permissions,available_roles,reserve
class ClassDelegateRules(unittest.TestCase):
    p=(1,'principal','principal')
    d=(2,'delegate','delegate',frozenset({'announcements'}))
    def test_permissions(self):
        self.assertEqual(permissions(['invitations','announcements']),{'announcements','invitations'})
        for v in (None,[],['staff'],['appoint'],['announcements','announcements'],'invitations',[True]):
            with self.subTest(value=v),self.assertRaises(ValueError):permissions(v)
    def test_access(self):
        self.assertEqual(available_roles([self.p],[self.d],permission='announcements'),[1,2])
        self.assertEqual(available_roles([self.p],[self.d],permission='invitations'),[1])
        self.assertEqual(available_roles([self.p],[self.d],permission='appoint'),[])
        self.assertEqual(available_roles([], [self.d]),[])
        self.assertEqual(available_roles([self.p],[(2,'principal','delegate',{'invitations'})]),[])
    def test_cap(self):
        reserve([self.p],[],'delegate')
        reserve([self.p],[self.d],'second')
        with self.assertRaises(ValueError):reserve([self.p],[self.d,(3,'pending','delegate')],'third')
        with self.assertRaises(ValueError):reserve([self.p],[self.d],'delegate')
        with self.assertRaises(PermissionError):reserve([],[],'new')
if __name__=='__main__':unittest.main()
