"""Load Open-Meteo/NASA POWER weather for all or selected schemes."""
from datetime import date, timedelta

from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

from apps.core.models import Scheme
from apps.data_ingest.services import WeatherDataError, fetch_weather_for_scheme


class Command(BaseCommand):
    help = "Fetch daily weather for schemes; offline sample data is used on failure by default."

    def add_arguments(self, parser):
        parser.add_argument("--scheme-id", type=int, help="Fetch only this scheme ID.")
        parser.add_argument("--start-date", type=date.fromisoformat)
        parser.add_argument("--end-date", type=date.fromisoformat)
        parser.add_argument(
            "--provider",
            choices=("auto", "open-meteo", "nasa-power"),
            default="auto",
        )
        parser.add_argument(
            "--no-fallback",
            action="store_true",
            help="Fail if the provider is unavailable instead of using the sample dataset.",
        )

    def handle(self, *args, **options):
        today = timezone.localdate()
        start_date = options["start_date"] or today
        end_date = options["end_date"] or (start_date + timedelta(days=6))
        if end_date < start_date:
            raise CommandError("--end-date must be on or after --start-date.")
        if options["provider"] == "nasa-power" and end_date >= today:
            raise CommandError("NASA POWER can only be used for dates before today.")

        schemes = Scheme.objects.select_related("district").order_by("id")
        if options["scheme_id"]:
            schemes = schemes.filter(pk=options["scheme_id"])
        if not schemes.exists():
            raise CommandError("No matching schemes found.")

        fetched = 0
        fallback_count = 0
        errors = []
        for scheme in schemes:
            try:
                count, used_fallback = fetch_weather_for_scheme(
                    scheme,
                    start_date,
                    end_date,
                    provider=options["provider"],
                    fallback=False if options["no_fallback"] else None,
                )
                fetched += count
                fallback_count += int(used_fallback)
                label = "sample fallback" if used_fallback else options["provider"]
                self.stdout.write(f"{scheme.name}: loaded {count} days ({label}).")
            except (WeatherDataError, OSError, ValueError) as exc:
                errors.append(f"{scheme.name}: {exc}")

        if errors:
            raise CommandError("\n".join(errors))
        summary = f"Loaded {fetched} weather rows for {schemes.count()} schemes."
        if fallback_count:
            summary += f" Sample fallback was used for {fallback_count} scheme(s)."
        self.stdout.write(self.style.SUCCESS(summary))
