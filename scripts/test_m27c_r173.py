"""Portable new rule checks; not a substitute for settlement or permission DB fixtures."""
from datetime import datetime,timezone,timedelta
from pathlib import Path
import unittest
from accounts.business_acquisition_rules_m26a import (university_ad_count_commission,university_ad_policy_version,remaining_university_renewals,UNIVERSITY_AD_POLICY_V3,UNIVERSITY_AD_POLICY_LEGACY,listing_commission,proportional_reversal)
from accounts import placement_rules_m27b as placement
from cwic.policy import announcement_allowed
ROOT=Path(__file__).resolve().parents[1]
class Rules(unittest.TestCase):
    def test_exact_schedule(self):
        self.assertEqual([university_ad_count_commission(700000,i)[0] for i in range(1,8)],[200000,175000,175000,175000,175000,0,0])
        self.assertEqual(sum(university_ad_count_commission(700000,i)[0] for i in range(1,7)),900000)
        self.assertEqual(university_ad_count_commission(900000,1),(200000,'initial'))
        self.assertEqual(university_ad_count_commission(900000,2),(225000,'renewal'))
    def test_count_boundary_and_invalid(self):
        self.assertEqual([remaining_university_renewals(i) for i in range(1,8)],[4,3,2,1,0,0,0])
        for gross,ordinal in [(0,1),(True,1),(199999,1),(700000,0),(700000,True),(700000,-1)]:
            with self.assertRaises(ValueError):university_ad_count_commission(gross,ordinal)
    def test_policy_cutover_and_ordinary_listing(self):
        boundary=datetime(2026,12,12,tzinfo=timezone.utc)
        self.assertEqual(university_ad_policy_version(boundary-timedelta(microseconds=1),boundary),UNIVERSITY_AD_POLICY_LEGACY)
        self.assertEqual(university_ad_policy_version(boundary,boundary),UNIVERSITY_AD_POLICY_V3)
        with self.assertRaises(ValueError):university_ad_policy_version(boundary.replace(tzinfo=None),boundary)
        self.assertEqual(listing_commission(2,200000,100000,4),(100000,'renewal'))
        self.assertEqual(proportional_reversal(700000,200000,350000,0),(100000,100000))
    def test_class_only(self):
        member={'verified':True,'university':1,'department':2,'level':'300'}
        base={'university':1,'department':2,'level':'300'}
        self.assertTrue(announcement_allowed(member,base))
        for changes in [{'level':''},{'department':None},{'university':3},{'level':'200'},{'faculty':'Engineering'},{'course':9}]:self.assertFalse(announcement_allowed(member,{**base,**changes}))
        self.assertFalse(announcement_allowed({**member,'verified':False},base))
    def test_placement_inventory(self):
        for host in ('student_hub','student_finance_overview','career_tools_overview','documents_overview','personal_planner_overview','student_support_overview','profile_overview','notifications_centre'):
            self.assertIn(host,placement.HOSTS)
        for host in ('worklife','worklife_tools','ai_overview','private_chat','payment','push'):
            self.assertNotIn(host,placement.HOSTS)
    def test_authoritative_finance_wiring(self):
        text=(ROOT/'backend/accounts/business_acquisition_m26a.py').read_text()
        self.assertIn('commission, reason = uad_commission(uad_config,gross,ordinal)',text)
        self.assertIn('validate_snapshot(data)',text)
        self.assertIn('q.get("commission_terms")',text)
        self.assertIn('latest_claim.pk != prior.pk',text)
        self.assertIn('if commission:\n        _post_claim(claim, acquisition)',text)
        self.assertIn('BusinessCampaignCommissionClaimM26A.objects.select_for_update()',text)
if __name__=='__main__':unittest.main()
