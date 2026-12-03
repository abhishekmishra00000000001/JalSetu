"""Generate advisory schedules for every scheme or a selected scheme."""
from datetime import date

from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

from apps.core.models import Scheme
from apps.scheduler.optimizer import ScheduleGenerationError, generate_schedule


class Command(BaseCommand):
    help = "Generate cost-aware advisory pump schedules for the next seven days."

    def add_arguments(self, parser):
        parser.add_argument("--scheme-id", type=int)
        parser.add_argument("--start-date", type=date.fromisoformat)
        parser.add_argument("--days", type=int, default=7)

    def handle(self, *args, **options):
        start_date = options["start_date"] or timezone.localdate()
        schemes = Scheme.objects.order_by("id")
        if options["scheme_id"]:
            schemes = schemes.filter(pk=options["scheme_id"])
        if not schemes.exists():
            raise CommandError("No matching schemes found.")

        errors = []
        for scheme in schemes:
            try:
                result = generate_schedule(
                    scheme,
                    start_date=start_date,
                    days=options["days"],
                )
                self.stdout.write(
                    f"{scheme.name}: {len(result.schedules)} runs, "
                    f"cost {result.optimized_cost}, baseline {result.baseline_cost}, "
                    f"savings {result.savings_pct}%, "
                    f"unmet water {result.unmet_volume_m3} m3."
                )
            except ScheduleGenerationError as exc:
                errors.append(f"{scheme.name}: {exc}")
        if errors:
            raise CommandError("\n".join(errors))
