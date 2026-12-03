"""Create the Django groups used by the API's role checks."""
from django.contrib.auth.models import Group
from django.core.management.base import BaseCommand


class Command(BaseCommand):
    help = "Create the admin, official, and operator groups if they do not exist."

    def handle(self, *args, **options):
        created = []
        for role in ("admin", "official", "operator"):
            _, was_created = Group.objects.get_or_create(name=role)
            if was_created:
                created.append(role)
        if created:
            self.stdout.write(self.style.SUCCESS("Created groups: " + ", ".join(created)))
        else:
            self.stdout.write(self.style.SUCCESS("All API role groups already exist."))
