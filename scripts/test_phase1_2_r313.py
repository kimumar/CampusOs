import unittest
from pathlib import Path
R=Path(__file__).resolve().parents[1]
class R313Wiring(unittest.TestCase):
 def test_local_routing_and_entitlement(self):
  js=(R/'backend/accounts/static/accounts/chat_ui_r161.js').read_text();d=(R/'mobile/lib/screens/campus_ai_r161.dart').read_text()
  for s in ['starterApi?.composition(q,c.turns.at(-1))','v.priorStarter(state,info.account,id,q,paid)','!paid||!navigator.onLine','v.guided(starter.items,true,[],false,starterPrior)','generative&&window.CWAcademicKnowledgeR299?.practiceRequest(q)']:self.assertIn(s,js)
  for s in ['AcademicKnowledgeR299.composition(q,last)','ChatHistoryR161.priorStarter','!AuthApi.onlineSessionVerified||!AuthApi.currentPremiumAccess','starterPrior:starterPrior','generated&&AcademicKnowledgeR299.practiceRequest(q)']:self.assertIn(s,d)
 def test_durable_progress_guard_and_no_generated_evidence(self):
  js=(R/'backend/accounts/static/accounts/chat_ui_r161.js').read_text();d=(R/'mobile/lib/screens/campus_ai_r161.dart').read_text()
  for s in ['saveStarterProgress(session,n)','localStorage.getItem(store)!==witness','session.study.starterReview()),n,current)','extraGuard();if(localStorage.getItem(store)!==raw)','!session.localChecked&&!session.starter&&!session.recorded']:self.assertIn(s,js)
  for s in ['_saveStarterProgress','v.requireCurrent(()=>_guard(n)&&current())','g.starterReview()),n,extraGuard:current','guidedTurnIndex!=null&&guidedStarter==null']:self.assertIn(s,d)
 def test_consumers_and_existing_policy(self):
  for path in ['backend/accounts/static/accounts/chat_ui_r161.js','mobile/lib/screens/campus_ai_r161.dart']:
   s=(R/path).read_text()
   for fragment in ['Draft concept practice','Save progress locally','Previous saved session','Not mastery or official marks','Open suggested study activity','Review suggested study plan']:self.assertIn(fragment,s)
  for path in ['backend/accounts/static/accounts/chat_vault_r161.js','mobile/lib/services/chat_vault_r161.dart']:
   s=(R/path).read_text();self.assertIn('starter_evidence',s);self.assertIn('R299',s);self.assertIn('90',s)
if __name__=='__main__':unittest.main()
