from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
from datetime import timedelta

from django.core.files.base import ContentFile
from django.core.management.base import BaseCommand, CommandError
from django.urls import reverse
from django.utils import timezone

from core.models import (
    AIDocumentAnalysis,
    Asset,
    AssetDistribution,
    AuditLog,
    Beneficiary,
    Client,
    Document,
    Notification,
    Task,
    User,
)


# Online storage can be far away, so sample files are sent together, not one after another.
# Kept between visits, because each thread opens its own connection to the storage.
UPLOADERS = ThreadPoolExecutor(max_workers=6)


class Command(BaseCommand):
    help = "Seed polished demo data for one admin user's firm."

    def add_arguments(self, parser):
        parser.add_argument("--username", default="krish39")

    def handle(self, *args, **options):
        username = options["username"]
        admin_user = User.objects.filter(username=username).select_related("firm").first()
        if not admin_user:
            raise CommandError(f"User '{username}' was not found.")
        if not admin_user.firm:
            raise CommandError(f"User '{username}' does not belong to a firm.")

        firm = admin_user.firm
        admin_user.role = User.Role.ADMIN
        admin_user.is_active = True
        admin_user.save(update_fields=["role", "is_active"])

        self.seed_firm(admin_user)

        self.stdout.write(
            self.style.SUCCESS(
                f"Demo data seeded for {username} in firm '{firm.name}'. "
                "Refresh the dashboard to see the populated workspace."
            )
        )

    def seed_firm(self, admin_user, new_firm=False):
        """Fill one firm with sample records. The public demo passes new_firm=True, which is much faster."""
        self.new_firm = new_firm
        firm = admin_user.firm
        clients = self.create_clients(firm)
        beneficiaries = self.create_beneficiaries(firm, clients)
        assets = self.create_assets(firm, clients)
        documents = self.create_documents(firm, admin_user, clients, assets)
        distributions = self.create_distributions(firm, admin_user, assets, beneficiaries)
        self.create_tasks(firm, admin_user, clients)
        self.create_ai_analyses(firm, admin_user, documents)
        self.create_notifications(firm, admin_user, clients, documents, distributions)
        self.create_audit_logs(firm, admin_user, clients, assets, documents, distributions)

    def save_rows(self, model, rows):
        """Save (lookup, other values) pairs. A new firm has nothing to update, so one insert does it."""
        if self.new_firm:
            return model.objects.bulk_create([model(**{**lookup, **values}) for lookup, values in rows])
        return [model.objects.update_or_create(**lookup, defaults=values)[0] for lookup, values in rows]

    def create_clients(self, firm):
        client_rows = [
            {
                "first_name": "Arjun",
                "last_name": "Mehra",
                "email": "arjun.mehra@example.com",
                "phone": "+91 98765 12001",
                "address": "Bandra West, Mumbai",
                "status": Client.Status.ESTATE_PROCESSING,
                "notes": "High-value property estate with multiple supporting documents.",
            },
            {
                "first_name": "Nisha",
                "last_name": "Kapoor",
                "email": "nisha.kapoor@example.com",
                "phone": "+91 98765 12002",
                "address": "Golf Course Road, Gurugram",
                "status": Client.Status.ACTIVE,
                "notes": "Active client preparing future asset distribution plan.",
            },
            {
                "first_name": "Rohan",
                "last_name": "Sethi",
                "email": "rohan.sethi@example.com",
                "phone": "+91 98765 12003",
                "address": "Indiranagar, Bengaluru",
                "status": Client.Status.ESTATE_PROCESSING,
                "notes": "Business and investment assets under review.",
            },
            {
                "first_name": "Priya",
                "last_name": "Raman",
                "email": "priya.raman@example.com",
                "phone": "+91 98765 12004",
                "address": "Adyar, Chennai",
                "status": Client.Status.CLOSED,
                "notes": "Estate workflow completed and closed.",
            },
        ]
        clients = self.save_rows(Client, [({"firm": firm, "email": row["email"]}, row) for row in client_rows])
        return {client.email: client for client in clients}

    def create_beneficiaries(self, firm, clients):
        rows = [
            ("arjun.mehra@example.com", "Aarav", "Mehra", "Son"),
            ("arjun.mehra@example.com", "Isha", "Mehra", "Daughter"),
            ("nisha.kapoor@example.com", "Dev", "Kapoor", "Spouse"),
            ("rohan.sethi@example.com", "Maya", "Sethi", "Sister"),
            ("priya.raman@example.com", "Kavya", "Raman", "Daughter"),
        ]
        beneficiaries = self.save_rows(
            Beneficiary,
            [
                (
                    {
                        "firm": firm,
                        "client": clients[email],
                        "first_name": first_name,
                        "last_name": last_name,
                    },
                    {
                        "email": f"{first_name.lower()}.{last_name.lower()}@example.com",
                        "phone": "+91 90000 12000",
                        "relationship_to_client": relationship,
                        "notes": "Identity proof on file.",
                    },
                )
                for email, first_name, last_name, relationship in rows
            ],
        )
        return {f"{item.client.email}:{item.first_name}": item for item in beneficiaries}

    def create_assets(self, firm, clients):
        rows = [
            ("arjun.mehra@example.com", "Bandra Sea View Apartment", Asset.Category.PROPERTY, "Residential property under transfer review.", "28500000.00"),
            ("arjun.mehra@example.com", "HDFC Estate Savings Account", Asset.Category.BANK, "Bank account linked to estate settlement.", "1250000.00"),
            ("nisha.kapoor@example.com", "Gurugram Commercial Office", Asset.Category.PROPERTY, "Commercial office space with lease documents.", "42000000.00"),
            ("nisha.kapoor@example.com", "Family Insurance Policy", Asset.Category.INSURANCE, "Insurance policy requiring beneficiary confirmation.", "8000000.00"),
            ("rohan.sethi@example.com", "Sethi Textiles LLP Share", Asset.Category.BUSINESS, "Business ownership share awaiting legal confirmation.", "18500000.00"),
            ("rohan.sethi@example.com", "Bluechip Equity Portfolio", Asset.Category.STOCK, "Investment portfolio with nominee details.", "6400000.00"),
            ("priya.raman@example.com", "Chennai Family Home", Asset.Category.PROPERTY, "Closed estate property record.", "17500000.00"),
        ]
        assets = self.save_rows(
            Asset,
            [
                (
                    {"firm": firm, "client": clients[email], "title": title},
                    {
                        "category": category,
                        "description": description,
                        "estimated_value": Decimal(value),
                        "is_active": clients[email].status != Client.Status.CLOSED,
                    },
                )
                for email, title, category, description, value in rows
            ],
        )
        return {asset.title: asset for asset in assets}

    def create_documents(self, firm, admin_user, clients, assets):
        rows = [
            ("Property Ownership Agreement", clients["arjun.mehra@example.com"], assets["Bandra Sea View Apartment"]),
            ("Bank Nominee Confirmation", clients["arjun.mehra@example.com"], assets["HDFC Estate Savings Account"]),
            ("Commercial Lease Certificate", clients["nisha.kapoor@example.com"], assets["Gurugram Commercial Office"]),
            ("Insurance Beneficiary Form", clients["nisha.kapoor@example.com"], assets["Family Insurance Policy"]),
            ("LLP Shareholding Extract", clients["rohan.sethi@example.com"], assets["Sethi Textiles LLP Share"]),
            ("Equity Portfolio Statement", clients["rohan.sethi@example.com"], assets["Bluechip Equity Portfolio"]),
        ]
        existing = {} if self.new_firm else {doc.title: doc for doc in Document.objects.filter(firm=firm)}
        documents = {
            title: existing.get(title)
            or Document(firm=firm, title=title, client=client, asset=asset, uploaded_by=admin_user)
            for title, client, asset in rows
        }

        def upload(document):
            document.file.save(
                f"{document.title.lower().replace(' ', '-')}.pdf",
                ContentFile(self.fake_pdf(document.title, document.client.full_name, document.asset.title)),
                save=False,
            )

        missing = [document for document in documents.values() if not document.file]
        list(UPLOADERS.map(upload, missing))
        Document.objects.bulk_create([document for document in missing if not document.pk])
        Document.objects.bulk_update([document for document in missing if document.title in existing], ["file"])
        return documents

    def create_distributions(self, firm, admin_user, assets, beneficiaries):
        rows = [
            (
                assets["Bandra Sea View Apartment"],
                beneficiaries["arjun.mehra@example.com:Aarav"],
                "50.00",
                AssetDistribution.ApprovalStatus.PENDING,
            ),
            (
                assets["Bandra Sea View Apartment"],
                beneficiaries["arjun.mehra@example.com:Isha"],
                "50.00",
                AssetDistribution.ApprovalStatus.PENDING,
            ),
            (
                assets["Family Insurance Policy"],
                beneficiaries["nisha.kapoor@example.com:Dev"],
                "100.00",
                AssetDistribution.ApprovalStatus.APPROVED,
            ),
            (
                assets["Sethi Textiles LLP Share"],
                beneficiaries["rohan.sethi@example.com:Maya"],
                "40.00",
                AssetDistribution.ApprovalStatus.REJECTED,
            ),
        ]
        distribution_rows = []
        for asset, beneficiary, percentage, status in rows:
            defaults = {
                "ownership_percentage": Decimal(percentage),
                "approval_status": status,
                "rejection_reason": "",
                "approved_by": None,
                "approved_at": None,
            }
            if status == AssetDistribution.ApprovalStatus.APPROVED:
                defaults["approved_by"] = admin_user
                defaults["approved_at"] = timezone.now()
            if status == AssetDistribution.ApprovalStatus.REJECTED:
                defaults["rejection_reason"] = "Ownership proof requires clarification."
            distribution_rows.append(({"firm": firm, "asset": asset, "beneficiary": beneficiary}, defaults))
        return self.save_rows(AssetDistribution, distribution_rows)

    def create_tasks(self, firm, admin_user, clients):
        rows = [
            ("Verify Bandra property signatures", clients["arjun.mehra@example.com"], Task.Priority.HIGH, Task.Status.PENDING, 3),
            ("Request missing bank nominee proof", clients["arjun.mehra@example.com"], Task.Priority.MEDIUM, Task.Status.IN_PROGRESS, 5),
            ("Review commercial lease certificate", clients["nisha.kapoor@example.com"], Task.Priority.MEDIUM, Task.Status.PENDING, 7),
            ("Prepare LLP ownership clarification", clients["rohan.sethi@example.com"], Task.Priority.HIGH, Task.Status.PENDING, 2),
            ("Archive closed estate documents", clients["priya.raman@example.com"], Task.Priority.LOW, Task.Status.COMPLETED, -1),
        ]
        self.save_rows(
            Task,
            [
                (
                    {"firm": firm, "title": title},
                    {
                        "client": client,
                        "description": "Check the linked papers and note anything missing.",
                        "assigned_to": admin_user,
                        "created_by": admin_user,
                        "due_date": timezone.localdate() + timedelta(days=due_offset),
                        "priority": priority,
                        "status": status,
                    },
                )
                for title, client, priority, status, due_offset in rows
            ],
        )

    def create_ai_analyses(self, firm, admin_user, documents):
        rows = [
            documents["Property Ownership Agreement"],
            documents["Commercial Lease Certificate"],
            documents["LLP Shareholding Extract"],
        ]
        analyses = []
        for document in rows:
            analyses.append((
                {
                    "firm": firm,
                    "document": document,
                    "summary": f"{document.title} appears ready for legal review with ownership and supporting proof checks.",
                },
                {
                    "created_by": admin_user,
                    "mode": AIDocumentAnalysis.Mode.MOCK,
                    "important_parties": [
                        document.client.full_name if document.client else "Client",
                        document.asset.title if document.asset else "Asset",
                    ],
                    "important_dates": [timezone.localdate().strftime("%d %b %Y")],
                    "asset_details": {
                        "asset": document.asset.title if document.asset else "Not linked",
                        "category": document.asset.get_category_display() if document.asset else "Not linked",
                        "estimated_value": str(document.asset.estimated_value) if document.asset else "0.00",
                    },
                    "risk_points": [
                        "Confirm ownership proof is complete.",
                        "Verify signature and witness details.",
                        "Match document details with asset record.",
                    ],
                    "suggested_next_action": "Assign a lawyer to verify supporting proof before approval.",
                    "raw_response": {"source": "demo_seed"},
                },
            ))
        self.save_rows(AIDocumentAnalysis, analyses)

    def create_notifications(self, firm, admin_user, clients, documents, distributions):
        rows = [
            ("AI analysis ready: Property Ownership Agreement", Notification.Type.DOCUMENT, reverse("documents")),
            ("New client added: Arjun Mehra", Notification.Type.CLIENT, reverse("client-workspace", kwargs={"pk": clients["arjun.mehra@example.com"].pk})),
            ("Distribution awaiting approval: Bandra Sea View Apartment", Notification.Type.APPROVAL, reverse("approvals")),
            ("Document uploaded: Commercial Lease Certificate", Notification.Type.DOCUMENT, reverse("document-preview", kwargs={"pk": documents["Commercial Lease Certificate"].pk})),
        ]
        self.save_rows(
            Notification,
            [
                (
                    {"firm": firm, "message": message},
                    {
                        "user": None,
                        "notification_type": notification_type,
                        "target_url": target_url,
                        "is_read": False,
                    },
                )
                for message, notification_type, target_url in rows
            ],
        )

    def create_audit_logs(self, firm, admin_user, clients, assets, documents, distributions):
        rows = [
            ("create", "Client", clients["arjun.mehra@example.com"].pk, "Created client Arjun Mehra."),
            ("create", "Asset", assets["Bandra Sea View Apartment"].pk, "Created asset Bandra Sea View Apartment."),
            ("upload", "Document", documents["Property Ownership Agreement"].pk, "Uploaded document Property Ownership Agreement."),
            ("ai_analyze", "AIDocumentAnalysis", documents["Property Ownership Agreement"].pk, "Analyzed document Property Ownership Agreement."),
            ("create", "AssetDistribution", distributions[0].pk, "Created distribution for Bandra Sea View Apartment."),
            ("approve", "AssetDistribution", distributions[2].pk, "Approved distribution Family Insurance Policy."),
            ("reject", "AssetDistribution", distributions[3].pk, "Rejected distribution Sethi Textiles LLP Share."),
        ]
        self.save_rows(
            AuditLog,
            [
                (
                    {
                        "firm": firm,
                        "action": action,
                        "target_model": target_model,
                        "target_id": target_id,
                        "description": description,
                    },
                    {"actor": admin_user, "metadata": {"demo_seed": True}},
                )
                for action, target_model, target_id, description in rows
            ],
        )

    def fake_pdf(self, title, client_name, asset_title):
        """Build a small, valid one-page PDF so the browser preview has something to show."""
        lines = [
            title,
            "",
            f"Client: {client_name}",
            f"Asset: {asset_title}",
            f"Date: {timezone.localdate():%d %B %Y}",
            "",
            "This sample paper records the ownership details of the asset named above.",
            "It is signed by the client and two witnesses.",
            "",
            "Sample document. Not a legal record.",
        ]
        text = "\n".join(
            "({}) Tj T*".format(line.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)"))
            for line in lines
        )
        stream = f"BT /F1 13 Tf 22 TL 64 740 Td\n{text}\nET"
        objects = [
            "<< /Type /Catalog /Pages 2 0 R >>",
            "<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
            "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
            "/Resources << /Font << /F1 5 0 R >> >> /Contents 4 0 R >>",
            f"<< /Length {len(stream)} >>\nstream\n{stream}\nendstream",
            "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
        ]
        pdf, offsets = "%PDF-1.4\n", ""
        for number, body in enumerate(objects, start=1):
            offsets += f"{len(pdf):010d} 00000 n \n"
            pdf += f"{number} 0 obj\n{body}\nendobj\n"
        start = len(pdf)
        pdf += f"xref\n0 6\n0000000000 65535 f \n{offsets}trailer\n<< /Size 6 /Root 1 0 R >>\nstartxref\n{start}\n%%EOF"
        return pdf.encode("ascii", "replace")
