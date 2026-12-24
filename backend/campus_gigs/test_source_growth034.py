import unittest
from campus_gigs.source_growth034 import summarize, bucket_for, TARGET_MIX

class JobGrowthAuditTests(unittest.TestCase):
    def test_target_mix_is_1000(self):
        self.assertEqual(sum(TARGET_MIX.values()),1000)
    def test_no_candidates_counted(self):
        result=summarize([],1000)
        self.assertEqual(result['active'],0)
        self.assertEqual(result['shortfall'],1000)
    def test_categories_disjoint_and_dedupe(self):
        jobs=[{'title':'Customer Support Intern','external_job_id':'A','source':'one','application_url':'https://jobs.example/a'},
              {'title':'Customer Support Intern','external_job_id':'A','source':'one','application_url':'https://jobs.example/a'},
              {'title':'Junior QA Tester','external_job_id':'B','source':'one','application_url':'https://jobs.example/b'}]
        report=summarize(jobs)
        self.assertEqual(report['active'],2)
        self.assertEqual(sum(report['estimated_bucket_counts'].values()),2)
        self.assertEqual(report['duplicate_source_ids_ignored'],1)
    def test_bucket_is_not_eligibility_verdict(self):
        self.assertEqual(bucket_for('AI response evaluator'),'ai_training_annotation')
        self.assertEqual(bucket_for('Graduate trainee'),'internships_graduate_nysc')
if __name__=='__main__': unittest.main()
