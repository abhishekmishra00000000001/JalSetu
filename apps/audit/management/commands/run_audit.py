"""Calculate water balances and evaluate deterministic audit rules."""
from datetime import date, timedelta

from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

from apps.audit.services import AuditError, run_audit


class Command(BaseCommand):
    help = "Calculate water balances and raise audit alerts for a date range."

    def add_arguments(self, parser):
        parser.add_argument("--scheme-id", type=int)
        parser.add_argument("--start-date", type=date.fromisoformat)
        parser.add_argument("--end-date", type=date.fromisoformat)

    def handle(self, *args, **options):
        today = timezone.localdate()
        period_start = options["start_date"] or (today - timedelta(days=6))
        period_end = options["end_date"] or today
        try:
            results = run_audit(
                period_start=period_start,
                period_end=period_end,
                scheme_id=options["scheme_id"],
            )
        except AuditError as exc:
            raise CommandError(str(exc)) from exc

        total_alerts = 0
        for result in results:
            balance = result.balance
            total_alerts += len(result.alerts)
            self.stdout.write(
                f"{balance.scheme.name}: pumped {balance.pumped_m3} m3, "
                f"crop need {balance.crop_need_m3} m3, "
                f"efficiency {balance.efficiency_pct}%, "
                f"deficit {balance.deficit_m3} m3, "
                f"{len(result.alerts)} alert(s)."
            )
            for alert in result.alerts:
                self.stdout.write(f"  [{alert.severity}] {alert.get_type_display()}: {alert.message}")
        self.stdout.write(self.style.SUCCESS(
            f"Audited {len(results)} scheme(s); created or refreshed {total_alerts} open alert(s)."
        ))
