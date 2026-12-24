import unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
class ConnectedContracts(unittest.TestCase):
 def text(self,p):return (ROOT/p).read_text()
 def test_browser_practice_authorized_before_publication(self):
  s=self.text('backend/accounts/static/accounts/chat_ui_r161.js');s=s[s.index('async function tryLocalM50A'):s.index('async function send(n,generative)')]
  self.assertIn('ev.checkedPractice(q,paid)',s);self.assertIn("request({action:'local_turn'},n,current",s);self.assertLess(s.index('result.local_authorized!==true'),s.index('await persist(v.append'));self.assertLess(s.index('await persist(v.append'),s.index('guidedSession={id,plus:true,localChecked:true'))
  self.assertIn('!practice&&reviewedApi',s);self.assertNotIn('request({action:\'local_turn\',question:q',s)
 def test_browser_simulation_rechecks_identity_and_current_plus(self):
  s=self.text('backend/accounts/static/accounts/chat_ui_r161.js');s=s[s.index('async function renderNumeric'):s.index("if($('numeric-form')")]
  for x in ['cwCheckStudyAccessR155','await refresh(k)','!paid||!navigator.onLine','info.account!==account','info.epoch!==authEpoch','selected!==chat','!slider.isConnected','clearNumericOutput()']:self.assertIn(x,s)
 def test_native_consumers_preserve_debit_and_transient_practice(self):
  s=self.text('mobile/lib/screens/campus_ai_r161.dart');x=s[s.index('Future<bool> _tryLocalM50A'):s.index('Future<void> _send(')]
  self.assertIn('AuthApi.onlineSessionVerified&&AuthApi.currentPremiumAccess',x);self.assertLess(x.index("r['local_authorized']!=true"),x.index('await _save(ChatHistoryR161.append'));self.assertLess(x.index('await _save(ChatHistoryR161.append'),x.index('guidedLocal=true'))
  self.assertIn('!guidedLocal&&!guidedRecorded',s);self.assertIn('guidedSourceCheck!=null||guidedLocal',s)
 def test_native_simulation_rechecks_current_visual_identity(self):
  s=self.text('mobile/lib/screens/campus_ai_r161.dart');x=s[s.index('Future<void> _selectSimulation'):s.index('Future<void> _renderLocalAcademicVisual')]
  for t in ['requireProtectedStudyAccess','requireCurrent','await _refresh(n)','!careerAccess','!AuthApi.canOpenAdvancedAiOnline','!identical(localAcademicVisual,r)','setState(_clearLocalVisual)']:self.assertIn(t,x)
if __name__=='__main__':unittest.main()
