import os

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.core.management.base import BaseCommand

from store.models import Product


class Command(BaseCommand):
    help = (
        "First-deploy setup for the live site: load the demo store when the "
        "database is empty, and create the admin from DJANGO_SUPERUSER_EMAIL / "
        "DJANGO_SUPERUSER_PASSWORD when they are set. Safe to run on every deploy."
    )

    def handle(self, *args, **options):
        # Only seed an empty store, so later deploys never overwrite admin edits.
        if Product.objects.exists():
            self.stdout.write("Store already has products; skipping demo data.")
        else:
            self.stdout.write("Empty store; loading demo data.")
            call_command("seed_store")

        email = os.getenv("DJANGO_SUPERUSER_EMAIL", "").strip()
        password = os.getenv("DJANGO_SUPERUSER_PASSWORD", "")
        if not (email and password):
            self.stdout.write("DJANGO_SUPERUSER_EMAIL/PASSWORD not set; skipping admin.")
            return

        User = get_user_model()
        if User.objects.filter(email__iexact=email).exists():
            self.stdout.write("Admin account already exists; leaving it unchanged.")
            return
        username = os.getenv("DJANGO_SUPERUSER_USERNAME", "").strip() or email.lower()
        User.objects.create_superuser(username=username, email=email.lower(), password=password)
        self.stdout.write(self.style.SUCCESS("Admin account created."))
