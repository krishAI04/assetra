import tempfile
from datetime import timedelta

from django.test import SimpleTestCase, TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from .templatetags.core_extras import money
from .models import AssetDistribution, Client, Document, Firm, User


class MoneyTests(SimpleTestCase):
    def test_indian_grouping(self):
        cases = {None: "₹0", "999": "₹999", "1000": "₹1,000", "1250000.00": "₹12,50,000", "28500000.00": "₹2,85,00,000"}
        for value, shown in cases.items():
            self.assertEqual(money(value), shown)


@override_settings(MEDIA_ROOT=tempfile.mkdtemp(prefix="assetra-test-"))
class DemoTests(TestCase):
    def open_demo(self):
        self.client.post(reverse("demo"))
        return User.objects.get(pk=self.client.session["_auth_user_id"])

    def test_opening_the_link_alone_creates_nothing(self):
        self.assertEqual(self.client.get(reverse("demo")).status_code, 200)
        self.assertFalse(Firm.objects.exists())

    def test_every_page_opens(self):
        user = self.open_demo()
        client = Client.objects.filter(firm=user.firm).first()
        document = Document.objects.filter(firm=user.firm).first()
        for name in ("dashboard", "clients", "client-create", "tasks", "approvals", "documents", "users", "audit-log", "asset-create", "beneficiary-create", "distribution-create"):
            self.assertContains(self.client.get(reverse(name)), "This is a demo", msg_prefix=name)
        self.assertEqual(self.client.get(reverse("client-workspace", args=[client.pk])).status_code, 200)
        self.assertEqual(self.client.get(reverse("document-preview", args=[document.pk])).status_code, 200)
        self.assertTrue(b"".join(self.client.get(reverse("document-open", args=[document.pk])).streaming_content).startswith(b"%PDF"))

    def test_visitors_cannot_see_each_other(self):
        first = self.open_demo()
        other_client = Client.objects.filter(firm=first.firm).first()
        self.client.logout()
        second = self.open_demo()
        self.assertNotEqual(first.firm, second.firm)
        self.assertEqual(self.client.get(reverse("client-workspace", args=[other_client.pk])).status_code, 404)

    def test_approving_a_share_works(self):
        user = self.open_demo()
        share = AssetDistribution.objects.filter(firm=user.firm, approval_status="pending").first()
        self.client.post(reverse("distribution-approve", args=[share.pk]))
        share.refresh_from_db()
        self.assertEqual((share.approval_status, share.approved_by), ("approved", user))

    @override_settings(ASSETRA_AI_MODE="live", GEMINI_API_KEY="not-a-real-key")
    def test_demo_never_uses_live_ai(self):
        user = self.open_demo()
        document = Document.objects.filter(firm=user.firm).first()
        self.client.post(reverse("document-ai-analyze", args=[document.pk]))
        self.assertEqual(document.ai_analyses.first().mode, "mock")

    def test_a_real_firm_is_never_replaced_or_deleted(self):
        firm = Firm.objects.create(name="Real (demo) Firm")
        Firm.objects.filter(pk=firm.pk).update(created_at=timezone.now() - timedelta(days=400))
        self.client.force_login(User.objects.create(username="real", firm=firm, role="admin"))
        self.client.post(reverse("demo"))
        self.assertEqual(Firm.objects.count(), 1)
        self.client.logout()
        self.open_demo()
        self.assertTrue(Firm.objects.filter(pk=firm.pk).exists())

    def test_old_demos_and_their_files_are_deleted(self):
        old = self.open_demo().firm
        document = Document.objects.filter(firm=old).first()
        storage, name = document.file.storage, document.file.name
        self.assertTrue(storage.exists(name))
        Firm.objects.filter(pk=old.pk).update(created_at=timezone.now() - timedelta(hours=25))
        self.client.logout()
        self.open_demo()
        self.assertFalse(Firm.objects.filter(pk=old.pk).exists())
        self.assertFalse(storage.exists(name))
