from datetime import timedelta
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APIClient
from accounts.models import StudentProfile, StudentUser
from .models import CareerCategory, DepartmentCareerMatch, JobOpportunity, JobSource


class GigsAccessTests(TestCase):
    def setUp(self):
        self.user = StudentUser.objects.create_user(email="gigs@example.test", password="Strong-Test-Pass23", email_verified=True)
        StudentProfile.objects.create(user=self.user, department="Physics", level="200")
        self.client = APIClient()
        self.client.force_authenticate(user=self.user)
        self.source = JobSource.objects.create(name="test-official", base_url="https://example.org", enabled=True, distribution_permitted=True, terms_checked_at=timezone.now())
        self.category = CareerCategory.objects.create(slug="research", name="Research")
        DepartmentCareerMatch.objects.create(department_name="Physics", category=self.category)

    def make_job(self, **kwargs):
        defaults = dict(source=self.source, external_job_id=str(JobOpportunity.objects.count()+1), title="Paid research internship", employer="Test employer", arrangement="remote", nigeria_eligible=True, undergraduate_eligible=True, paid_confirmed=True, active=True, last_verified=timezone.now(), application_url="https://example.org/jobs/"+str(JobOpportunity.objects.count()+1))
        defaults.update(kwargs)
        job = JobOpportunity.objects.create(**defaults)
        from .test_m17_r133 import verified_fixture
        verified_fixture(job)
        job.categories.add(self.category)
        return job

    def test_trial_does_not_unlock(self):
        self.user.trial_started_at = timezone.now()
        self.user.trial_expires_at = timezone.now() + timedelta(days=2)
        self.user.save()
        self.assertEqual(self.client.get("/api/v1/gigs/jobs/").status_code, 403)

    def test_paid_unlocks_and_excludes_pay_unconfirmed(self):
        self.user.paid_until = timezone.now() + timedelta(days=30)
        self.user.save()
        valid = self.make_job()
        unconfirmed = self.make_job(paid_confirmed=False)
        self.make_job(nigeria_eligible=False)
        self.make_job(undergraduate_eligible=False)
        self.make_job(active=False)
        self.make_job(deadline=timezone.now()-timedelta(days=1))
        resp = self.client.get("/api/v1/gigs/jobs/")
        self.assertEqual(resp.status_code, 200)
        self.assertEqual({x["id"] for x in resp.data["results"]}, {valid.pk})
        self.assertNotIn(unconfirmed.pk, {x["id"] for x in resp.data["results"]})

    def test_state_filter_and_department(self):
        self.user.paid_until = timezone.now() + timedelta(days=30)
        self.user.save()
        remote = self.make_job()
        oyo = self.make_job(arrangement="onsite", state="Oyo")
        self.make_job(arrangement="onsite", state="Lagos")
        self.assertEqual(self.client.patch("/api/v1/gigs/preference/", {"residence_state":"Oyo"}).status_code, 200)
        resp = self.client.get("/api/v1/gigs/jobs/?section=state")
        self.assertEqual([j["id"] for j in resp.data["results"]], [oyo.pk])
        resp = self.client.get("/api/v1/gigs/jobs/?section=department")
        self.assertEqual({x["id"] for x in resp.data["results"]}, {remote.pk, oyo.pk})
        self.assertEqual(self.client.patch("/api/v1/gigs/preference/", {"residence_state":"London"}).status_code, 400)

    def test_lifetime_unlocks(self):
        self.user.complimentary_lifetime = True
        self.user.save()
        self.assertEqual(self.client.get("/api/v1/gigs/jobs/").status_code, 200)

    def test_no_anonymous_access(self):
        self.client.force_authenticate(user=None)
        self.assertIn(self.client.get("/api/v1/gigs/jobs/").status_code, (401,403))


class LinkOnlyPublicationFeedTests(GigsAccessTests):
    def test_link_only_unconfirmed_job_is_not_published_to_student_feed(self):
        from .policy import eligible_jobs
        self.user.paid_until = timezone.now() + timedelta(days=30)
        self.user.save()
        self.source.distribution_permitted = False  # No description redistribution approval
        self.source.save(update_fields=["distribution_permitted"])
        job = self.make_job(title="Research Intern", paid_confirmed=False, compensation="Payment not confirmed", description="", source_evidence="Public factual link index")
        response = self.client.get("/api/v1/gigs/jobs/?section=department")
        self.assertEqual(response.status_code, 200)
        row = next((r for r in response.data["results"] if r["id"] == job.pk), None)
        self.assertIsNone(row)
        self.assertEqual(self.client.get(f"/api/v1/gigs/jobs/{job.pk}/").status_code, 404)
        self.assertEqual(job.description, "")
