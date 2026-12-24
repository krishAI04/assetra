"""
The public demo at /demo/. Every visitor gets their own sample firm, so they can click,
edit and approve freely without seeing (or spoiling) anyone else's demo.
"""
import secrets
from datetime import timedelta

from django.db import transaction
from django.utils import timezone

from .management.commands.seed_demo_data import Command as SeedCommand
from .models import AuditLog, Client, ClientAssignment, Document, DocumentVersion, Firm, User

DEMO_LIFETIME = timedelta(hours=24)
MAX_DEMO_FIRMS = 100
CLEAN_UP_PER_VISIT = 5

TEAM = [
    ("meera", "Meera", "Rao", User.Role.LAWYER, True),
    ("kabir", "Kabir", "Shah", User.Role.LAWYER, False),
    ("tara", "Tara", "Nair", User.Role.INTERN, False),
]


def delete_firm(firm):
    """Delete a demo firm and the files it stored (Django leaves files behind on its own)."""
    for model in (DocumentVersion, Document):
        for item in model.objects.filter(firm=firm):
            item.file.delete(save=False)
    firm.delete()


def remove_old_demos():
    demos = Firm.objects.filter(is_demo=True).order_by("-created_at")
    newest = list(demos.values_list("pk", flat=True)[: MAX_DEMO_FIRMS - 1])
    expired = demos.filter(created_at__lt=timezone.now() - DEMO_LIFETIME)
    # A few at a time, so one visitor never waits for a big clean-up.
    for firm in (expired | demos.exclude(pk__in=newest))[:CLEAN_UP_PER_VISIT]:
        delete_firm(firm)


def create_demo_user():
    """Create one sample firm and return its admin, ready to be signed in."""
    remove_old_demos()
    tag = secrets.token_hex(4)

    with transaction.atomic():
        firm = Firm.objects.create(name=f"Rao & Shah Legal (demo {tag})", is_demo=True)

        def add_user(username, first_name, last_name, role, is_senior=False):
            user = User(
                username=f"{username}-{tag}",
                first_name=first_name,
                last_name=last_name,
                email=f"{username}@example.com",
                firm=firm,
                role=role,
                is_senior_lawyer=is_senior,
            )
            # No password: a demo account can only be opened through /demo/.
            user.set_unusable_password()
            user.save()
            return user

        admin = add_user("anita", "Anita", "Rao", User.Role.ADMIN)
        team = [add_user(*row) for row in TEAM]
        SeedCommand().seed_firm(admin, new_firm=True)

        ClientAssignment.objects.bulk_create(
            ClientAssignment(firm=firm, client=client, lawyer=team[index % 2], assigned_by=admin)
            for index, client in enumerate(Client.objects.filter(firm=firm))
        )

        # Spread the history over a few months so the activity chart has a shape.
        logs = list(AuditLog.objects.filter(firm=firm).order_by("pk"))
        for log, days in zip(logs, (118, 96, 90, 64, 35, 31, 6)):
            log.created_at = timezone.now() - timedelta(days=days)
        AuditLog.objects.bulk_update(logs, ["created_at"])

    return admin
