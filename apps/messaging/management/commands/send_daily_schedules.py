"""Queue or send operators their schedule for a selected day."""
from collections import defaultdict
from datetime import date, timedelta

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

from apps.scheduler.models import Schedule
from apps.messaging.models import Message
from apps.messaging.services import (
    MessageDeliveryError,
    build_schedule_message,
    get_message_backend,
)


class Command(BaseCommand):
    help = "Send the daily pump schedule to each scheme's configured operator contact."

    def add_arguments(self, parser):
        parser.add_argument("--date", dest="target_date", help="Schedule date (YYYY-MM-DD); defaults to tomorrow.")
        parser.add_argument(
            "--channel",
            choices=(Message.Channel.CONSOLE, Message.Channel.SMS, Message.Channel.WHATSAPP),
            default=None,
            help="Delivery channel; defaults to MESSAGING_CHANNEL or console.",
        )
        parser.add_argument("--scheme-id", type=int, help="Send for one scheme only.")
        parser.add_argument("--dry-run", action="store_true", help="Print messages without writing or sending them.")

    def handle(self, *args, **options):
        date_value = options["target_date"]
        try:
            target_date = date.fromisoformat(date_value) if date_value else timezone.localdate() + timedelta(days=1)
        except ValueError as exc:
            raise CommandError("--date must use YYYY-MM-DD format.") from exc

        channel = options["channel"] or getattr(settings, "MESSAGING_CHANNEL", "console")
        if getattr(settings, "MESSAGING_BACKEND", "console") == "console":
            channel = Message.Channel.CONSOLE
        schedules = Schedule.objects.filter(date=target_date).select_related("scheme", "pump").order_by(
            "scheme_id", "start_time", "pump__name",
        )
        if options["scheme_id"]:
            schedules = schedules.filter(scheme_id=options["scheme_id"])
        groups = defaultdict(list)
        for schedule in schedules:
            groups[schedule.scheme].append(schedule)

        if not groups:
            self.stdout.write(self.style.WARNING(f"No schedules found for {target_date}."))
            return

        try:
            backend = get_message_backend()
        except MessageDeliveryError as exc:
            raise CommandError(str(exc)) from exc

        sent = skipped = 0
        for scheme, rows in groups.items():
            phone = scheme.operator_phone.strip()
            if not phone:
                skipped += 1
                self.stdout.write(self.style.WARNING(f"Skipped {scheme.name}: no operator phone is configured."))
                continue
            body = build_schedule_message(scheme, rows, target_date, scheme.preferred_language)
            if Message.objects.filter(
                direction=Message.Direction.OUTBOUND,
                phone=phone,
                body=body,
                status__in=(Message.Status.PENDING, Message.Status.SENT),
            ).exists():
                skipped += 1
                self.stdout.write(self.style.WARNING(f"Skipped {scheme.name}: this schedule message was already created today."))
                continue
            self.stdout.write(f"To {phone} ({scheme.name}) via {channel}:\n{body}")
            if options["dry_run"]:
                continue
            try:
                message = backend.send(phone, body, channel)
            except MessageDeliveryError as exc:
                self.stderr.write(self.style.ERROR(f"Failed {scheme.name}: {exc}"))
                skipped += 1
                continue
            sent += 1
            self.stdout.write(f"Message #{message.pk}: {message.status}")
        self.stdout.write(self.style.SUCCESS(f"Finished: {sent} messages recorded; {skipped} skipped."))
