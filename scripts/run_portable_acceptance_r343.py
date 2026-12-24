"""Run source-only, synthetic acceptance suites in isolated processes; nonzero on any failure.
Historical workspace contracts, real browser/native/database/model runs remain separate.
"""
import os,sys,subprocess,json,re
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
PYTHON_MODULES='''m24b_r158 m24c_r161 m25b_r164:M25BPolicyTests m32a_r209 m35a_queue m35a_runtime_boundary m36b_actions m36c_integration m37a_tutoring m37b_tutoring m37c_compute m38a_verify m38b_practice m40a_source m40b_diagrams m40c_recovery m44c_r263 m44c_r264 m50a_r253 m50a_r255 m50c_r260 m50c_r261 m50c_r262 m52a_r299 m52a_r300 m52a_r301 m52a_r302 m52a_r303 m52a_r304 m52b_r305 phase1_r306 phase1_2_r307 phase1_2_r308 phase1_2_r309 phase1_2_r310 phase1_2_r311 phase1_2_r312 phase1_2_r313 m46c_r298 resource_benchmark_r322 financial_core_m54a_r329 commercial_inventory_r331 cost_inventory_r331 finance_draft_r332 owner1_policy_r328 membership_lifecycle_r328 lesson_verification_r340 course_scoped_planning_r342 reviewed_evidence_r337 safe_visual_r323 knowledge_delta_r327 publication_policy_r343 capacity_policy_r343 portable_acceptance_r343 guided_tutorial_r344 focused_ai_r345 checkout_batch_r346 opay_wallet_r347 finance_completion_r348 finance_source_r349 reward_cost_r350 opay_grouped_r350 security_r350 platform_reminder_r350'''.split()
WORKSPACE_ONLY_JS={'test_resource_optimization_r322.js'}
REQUIRED_JS=frozenset('''test_argument_analysis_r334.js test_chat_browser_r161.js test_chat_vault_r161.js test_comparison_tables_r326.js test_concept_graph_r340.js test_conversation_correction_r341.js test_course_scoped_planning_r342.js test_discipline_cases_r321.js test_document_pair_r338.js test_followup_r186.cjs test_generation_browser_r158.js test_grounding_deduction_r318.js test_humanities_r335.js test_knowledge_expiry_r327.js test_knowledge_lease_r331.js test_m09_browser_r33.js test_m18c_browser_r138.js test_m29b_browser_r200.js test_m32c_r211.js test_m33a_r212.js test_m33b_r213.js test_m33c_r214.js test_m34a_r215.js test_m34b_r216.js test_m35b_reuse.js test_m36a_documents.js test_m36c_storage.js test_m37b_guided.js test_m37c_compute.js test_m38a_verify.js test_m38b_practice.js test_m38c_mastery.js test_m39a_image.js test_m39b_grounding.js test_m40a_visual.js test_m40b_diagrams.js test_m40c_recovery.js test_m41a_planning.js test_m41a_planning_browser.js test_m41b_report.cjs test_m41c_peer.cjs test_m42c_browser.js test_m44a_pwa.js test_m44b_ad_r250.js test_m44b_home_r251.js test_m45b_r269.js test_m45b_r270.js test_m45b_r271.js test_m45b_r272.js test_m45b_r273.js test_m45b_r274.js test_m45c_r275.js test_m50a_r253.js test_m50a_r254.js test_m50a_r255.js test_m50b_r256.js test_m50b_r257.js test_m50b_r258.js test_m50b_r259.js test_m50c_r260.js test_m50c_r261.js test_m50c_r262.js test_m52a_r299.js test_m52a_r301.js test_m52a_r302.js test_m52a_r303.js test_m52a_r304.js test_m52b_r305.js test_material_generation_r162.js test_multidisciplinary_r336.js test_natural_composition_r333.js test_notes_r162.js test_phase1_2_r307.js test_phase1_2_r308.js test_phase1_2_r309.js test_phase1_2_r310.js test_phase1_2_r311.js test_phase1_2_r312.js test_phase1_2_r313.js test_phase1_r306.js test_planner_report_r185.cjs test_propositional_r317.js test_r187_learning_report.cjs test_recovery_workflow_r314.js test_reviewed_comparison_r332.js test_reviewed_evidence_r337.js test_runtime_grounding_r319.js test_safe_visual_r323.js test_source_completion_r320.js test_starter_revision_r339.js test_supplied_charts_r325.js test_visual_accessible_r324.js test_visual_preview_r182.js test_guided_tutorial_r344.js test_focused_ai_r345.js'''.split())

def suites(root):
    root=Path(root);files=sorted(p for p in (root/'scripts').glob('test*') if p.suffix in ('.js','.cjs') and p.name not in WORKSPACE_ONLY_JS)
    if not REQUIRED_JS.issubset({p.name for p in files}):raise ValueError('Portable JavaScript test inventory incomplete')
    modules=['scripts.test_'+n.replace(':','.') for n in PYTHON_MODULES]
    if len(set(modules))!=len(modules) or any(not (root/('/'.join(n.split('.')[:2])+'.py')).is_file() for n in modules):raise ValueError('Portable Python test inventory incomplete')
    return modules,files

def run(root=ROOT):
    root=Path(root).resolve();modules,files=suites(root);env={**os.environ,'PYTHONPATH':os.pathsep.join(map(str,(root/'backend',root/'scripts',root))), 'PYTHONDONTWRITEBYTECODE':'1'}
    results=[]
    def invoke(name,command):
        try:
            p=subprocess.run(command,cwd=root,env=env,text=True,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,timeout=180)
            out=p.stdout or '';code=p.returncode
        except subprocess.TimeoutExpired as exc:
            out=str(exc);code=124
        print(f'\n=== {name} ===\n{out}',flush=True)
        if name=='node':
            m=re.search(r'^# tests (\d+)$',out,re.M);count=int(m[1]) if m else 0
            if not re.search(r'^# fail 0$',out,re.M) or re.search(r'^# (?:skipped|cancelled|todo) [1-9]\d*$',out,re.M):code=code or 1
        else:
            m=re.search(r'^Ran (\d+) tests? in ',out,re.M);count=int(m[1]) if m else 0
            if not re.search(r'^OK$',out,re.M):code=code or 1
        if count==0:code=code or 1
        results.append(dict(suite=name,tests=count,exit_code=code))
    invoke('node',['node','--test','--test-concurrency=4',*[str(p) for p in files]])
    for module in modules:invoke(module,[sys.executable,'-B','-m','unittest',module])
    print('PORTABLE_ACCEPTANCE '+json.dumps(dict(synthetic_only=True,actual_runtime_certification=False,results=results,passed=all(x['exit_code']==0 for x in results))),flush=True)
    return 0 if all(x['exit_code']==0 for x in results) else 1
if __name__=='__main__':raise SystemExit(run())
